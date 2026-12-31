//! IMAP UIDs are scoped to a mailbox AND its UIDVALIDITY generation.
//! Folder names on the wire remain opaque, even for localized servers.
use super::*;
use native_tls::{TlsConnector, TlsStream};
use std::{
    collections::BTreeMap,
    io::{BufRead, BufReader, Read, Write},
    net::{TcpStream, ToSocketAddrs},
};

type Socket = BufReader<TlsStream<TcpStream>>;
fn quote(s: &str) -> Result<String> {
    if s.is_empty() || s.len() > 4096 || s.chars().any(char::is_control) {
        return Err(400);
    }
    Ok(format!(
        "\"{}\"",
        s.replace('\\', "\\\\").replace('"', "\\\"")
    ))
}
fn line_bounded(reader: &mut impl BufRead, max: u64) -> Result<String> {
    let mut bytes = vec![];
    if reader
        .take(max)
        .read_until(b'\n', &mut bytes)
        .map_err(|_| -1)?
        == 0
        || !bytes.ends_with(b"\r\n")
    {
        return Err(-1);
    }
    bytes.truncate(bytes.len() - 2);
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}
fn line(reader: &mut impl BufRead) -> Result<String> {
    line_bounded(reader, 65536)
}
fn send(w: &mut impl Write, s: &str) -> Result<()> {
    if s.contains(['\r', '\n', '\0']) {
        return Err(400);
    }
    write!(w, "{s}\r\n").map_err(|_| -1)
}
fn endpoint(addr: &str, default: u16) -> Result<(&str, u16)> {
    let (h, p) = match addr.rsplit_once(':') {
        Some((h, p)) => (h, p.parse::<u16>().map_err(|_| 400)?),
        None => (addr, default),
    };
    if !valid_host(h) || p == 0 {
        return Err(400);
    }
    Ok((h, p))
}
fn smtp_status(reader: &mut impl BufRead) -> Result<u16> {
    for _ in 0..128 {
        let reply = line(reader)?;
        let code = reply.get(..3).ok_or(-1)?.parse().map_err(|_| -1)?;
        match reply.as_bytes().get(3) {
            Some(b'-') => continue,
            Some(b' ') | None => return Ok(code),
            _ => return Err(-1),
        }
    }
    Err(-1)
}
fn open(addr: &str, smtp: bool) -> Result<Socket> {
    let (host, port) = endpoint(addr, if smtp { 465 } else { 993 })?;
    let tcp = (host, port)
        .to_socket_addrs()
        .map_err(|_| -1)?
        .take(4)
        .find_map(|s| TcpStream::connect_timeout(&s, Duration::from_secs(5)).ok())
        .ok_or(-1)?;
    tcp.set_read_timeout(Some(Duration::from_secs(20)))
        .map_err(|_| -1)?;
    tcp.set_write_timeout(Some(Duration::from_secs(20)))
        .map_err(|_| -1)?;
    let upgrade = if smtp {
        port == 587 || port == 25
    } else {
        port == 143
    };
    if upgrade {
        let mut reader = BufReader::new(&tcp);
        if smtp {
            if smtp_status(&mut reader)? != 220 {
                return Err(-1);
            }
            send(&mut &tcp, "EHLO [127.0.0.1]")?;
            if smtp_status(&mut reader)? != 250 {
                return Err(-1);
            }
            send(&mut &tcp, "STARTTLS")?;
            if smtp_status(&mut reader)? != 220 {
                return Err(-7);
            }
        } else {
            if !line(&mut reader)?.starts_with("* OK") {
                return Err(-1);
            }
            send(&mut &tcp, "T STARTTLS")?;
            if !line(&mut reader)?.starts_with("T OK") {
                return Err(-7);
            }
        }
        if !reader.buffer().is_empty() {
            return Err(-7);
        }
    }
    let tls = TlsConnector::builder()
        .min_protocol_version(Some(native_tls::Protocol::Tlsv12))
        .build()
        .map_err(|_| -7)?;
    let mut sock = BufReader::new(tls.connect(host, tcp).map_err(|_| -7)?);
    if !upgrade {
        if smtp {
            if smtp_status(&mut sock)? != 220 {
                return Err(-1);
            }
        } else if !line(&mut sock)?.starts_with("* OK") {
            return Err(-1);
        }
    }
    Ok(sock)
}
fn login<'a>(cfg: &'a V, key: &str) -> &'a str {
    cfg[key]
        .as_str()
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| text(&cfg["id"]))
}

struct Frame {
    line: String,
    body: Vec<u8>,
}
fn receive(reader: &mut impl BufRead) -> Result<Vec<Frame>> {
    receive_bounded(reader, 65536)
}
fn receive_bounded(reader: &mut impl BufRead, line_max: u64) -> Result<Vec<Frame>> {
    let mut frames: Vec<Frame> = vec![];
    let mut total = 0;
    loop {
        let mut l = line_bounded(reader, line_max)?;
        if l.starts_with("A ") {
            return match l.split_ascii_whitespace().nth(1) {
                Some("OK") => {
                    if l.contains("[COPYUID ") {
                        frames.push(Frame {
                            line: l,
                            body: vec![],
                        });
                    }
                    Ok(frames)
                }
                Some("NO") => Err(403),
                _ => Err(400),
            };
        }
        if !l.starts_with("* ") || frames.len() > 10000 {
            return Err(-1);
        }
        total += l.len();
        if total > LIMIT {
            return Err(-3);
        }
        let mut body = vec![];
        if let Some((_, n)) = l.strip_suffix('}').and_then(|a| a.rsplit_once('{')) {
            let length = n.parse::<usize>().map_err(|_| -1)?;
            if length > LIMIT - total {
                return Err(-3);
            }
            body.resize(length, 0);
            reader.read_exact(&mut body).map_err(|_| -1)?;
            total += length;
            let rest = line(reader)?;
            if l.starts_with("* LIST ") {
                l.truncate(l.rfind('{').ok_or(-1)?);
                l.push_str(&quote(std::str::from_utf8(&body).map_err(|_| 400)?)?);
            }
            l.push_str(&rest)
        }
        frames.push(Frame { line: l, body });
    }
}
fn command(sock: &mut Socket, s: &str) -> Result<Vec<Frame>> {
    send(sock.get_mut(), &format!("A {s}"))?;
    receive(sock)
}
fn command_search(sock: &mut Socket, s: &str) -> Result<Vec<Frame>> {
    send(sock.get_mut(), &format!("A {s}"))?;
    receive_bounded(sock, 8 * 1024 * 1024)
}
fn number(s: &str, key: &str) -> Option<u64> {
    s.split_once(key)?
        .1
        .split(|c: char| !c.is_ascii_digit())
        .next()?
        .parse()
        .ok()
}
fn flag(s: &str, key: &str) -> bool {
    s.split(['(', ')', ' '])
        .any(|v| v.eq_ignore_ascii_case(key))
}
fn role(attrs: &str, name: &str) -> &'static str {
    if name.eq_ignore_ascii_case("INBOX") {
        return "INBOX";
    }
    for (name, tag) in [
        ("\\Sent", "SENT"),
        ("\\Junk", "SPAM"),
        ("\\Trash", "TRASH"),
        ("\\Archive", "ARCHIVE"),
        ("\\Drafts", "DRAFT"),
    ] {
        if flag(attrs, name) {
            return tag;
        }
    }
    match name.to_ascii_lowercase().as_str() {
        "sent" | "sent items" | "sent messages" => "SENT",
        "trash" | "deleted items" | "deleted messages" => "TRASH",
        "junk" | "spam" | "junk email" => "SPAM",
        "drafts" => "DRAFT",
        "archive" => "ARCHIVE",
        _ => "",
    }
}
fn list_entry(l: &str) -> Option<(String, String)> {
    let (attrs, rest) = l.strip_prefix("* LIST (")?.split_once(") ")?;
    if ["\\Noselect", "\\All", "\\Flagged", "\\NonExistent"]
        .iter()
        .any(|k| flag(attrs, k))
    {
        return None;
    }
    let raw = rest.split_once(' ')?.1;
    let name = if let Some(raw) = raw.strip_prefix('"') {
        let mut name = String::new();
        let mut chars = raw.chars();
        loop {
            match chars.next()? {
                '"' => break,
                '\\' => name.push(chars.next()?),
                c => name.push(c),
            }
        }
        name
    } else {
        raw.split_whitespace().next()?.to_owned()
    };
    if name.len() > 300 || quote(&name).is_err() {
        return None;
    }
    Some((name.clone(), role(attrs, &name).into()))
}
fn folders(sock: &mut Socket) -> Result<Vec<(String, String)>> {
    let mut v: Vec<_> = command(sock, "LIST \"\" \"*\"")?
        .iter()
        .filter_map(|f| list_entry(&f.line))
        .collect();
    if !v.iter().any(|(_, tag)| tag == "INBOX") {
        v.push(("INBOX".into(), "INBOX".into()))
    }
    v.sort_by_key(|(name, tag)| (tag != "INBOX", name.clone()));
    v.dedup();
    Ok(v)
}
#[derive(Debug, Clone, PartialEq)]
struct Folder {
    name: String,
    epoch: u64,
    role: String,
}
impl Folder {
    fn uid(&self, uid: u64) -> String {
        format!(
            "i{}_{}_{}_{}",
            self.epoch,
            uid,
            self.role,
            encode(&self.name)
        )
    }
    fn parse(id: &str) -> Result<(Self, u64)> {
        let mut fields = id.strip_prefix('i').ok_or(404)?.splitn(4, '_');
        let mut num = || {
            fields
                .next()
                .and_then(|n| n.parse::<u32>().ok())
                .filter(|v| *v != 0)
                .map(u64::from)
                .ok_or(404)
        };
        let epoch = num()?;
        let uid = num()?;
        let role = fields.next().ok_or(404)?.to_string();
        let name = decode(fields.next().ok_or(404)?)?;
        quote(&name)?;
        Ok((Self { name, epoch, role }, uid))
    }
    fn labels(&self, flags: &str) -> Vec<String> {
        let mut labels = vec![];
        if self.role.is_empty() {
            labels.push(format!("f{}", encode(&self.name)))
        } else if self.role != "ARCHIVE" {
            labels.push(self.role.clone())
        }
        if flag(flags, "\\Flagged") {
            labels.push("STARRED".into())
        }
        if flag(flags, "$Important") {
            labels.push("IMPORTANT".into())
        }
        if !flag(flags, "\\Seen") {
            labels.push("UNREAD".into())
        }
        labels
    }
}
struct Selected {
    folder: Folder,
    count: u64,
    next: u64,
    modseq: u64,
}
fn select(
    sock: &mut Socket,
    name: &str,
    role: &str,
    write: bool,
    expected: Option<u64>,
) -> Result<Selected> {
    let cmd = if write { "SELECT" } else { "EXAMINE" };
    let data = command(sock, &format!("{cmd} {}", quote(name)?))?;
    let val = |key| data.iter().find_map(|f| number(&f.line, key));
    let epoch = val("[UIDVALIDITY ").filter(|v| *v > 0).ok_or(-1)?;
    if expected.is_some_and(|v| v != epoch) {
        return Err(404);
    }
    let count = data
        .iter()
        .find(|f| f.line.ends_with(" EXISTS"))
        .and_then(|f| number(&f.line, "* "))
        .ok_or(-1)?;
    Ok(Selected {
        folder: Folder {
            name: name.into(),
            role: role.into(),
            epoch,
        },
        count,
        next: val("[UIDNEXT ").unwrap_or(0),
        modseq: val("[HIGHESTMODSEQ ").unwrap_or(0),
    })
}
fn by_id(sock: &mut Socket, id: &str, write: bool) -> Result<(Folder, u64)> {
    let (f, uid) = Folder::parse(id)?;
    select(sock, &f.name, &f.role, write, Some(f.epoch))?;
    Ok((f, uid))
}
fn delete_one(sock: &mut Socket, r: &Request) -> Result<V> {
    let (role, id) = cleanup_target(r.path, &r.param("folder"))?;
    let (folder, uid) = Folder::parse(&id)?;
    if folder.role != role || !folders(sock)?.contains(&(folder.name, role.to_string())) {
        return Err(409);
    }
    // Plain EXPUNGE would also remove messages flagged by other clients.
    if !command(sock, "CAPABILITY")?
        .iter()
        .any(|f| flag(&f.line, "UIDPLUS") || flag(&f.line, "IMAP4rev2"))
    {
        return Err(501);
    }
    by_id(sock, &id, true)?;
    let had_deleted = command(sock, &format!("UID FETCH {uid} (FLAGS)"))
        .ok()
        .map(|frames| frames.iter().any(|f| flag(&f.line, "\\Deleted")))
        .unwrap_or(false);
    command(sock, &format!("UID STORE {uid} +FLAGS.SILENT (\\Deleted)"))?;
    if let Err(code) = command(sock, &format!("UID EXPUNGE {uid}")) {
        if !had_deleted {
            let _ = command(sock, &format!("UID STORE {uid} -FLAGS.SILENT (\\Deleted)"));
        }
        return Err(code);
    }
    Ok(V::Null)
}
fn list(sock: &mut Socket, r: &Request) -> Result<V> {
    let draft = r.path == "drafts";
    let query = r.param("q");
    let term = r.param("term");
    let filter = if !term.is_empty() {
        ""
    } else if draft {
        "DRAFT"
    } else {
        folder(&query)
    };
    let mut all = folders(sock)?;
    all.retain(|(_, role)| filter.is_empty() || role == filter);
    let cursor = r.param("pageToken");
    let (mut index, mut before) = if cursor.is_empty() {
        (0, 0)
    } else {
        let (i, seq) = cursor.split_once('_').ok_or(400)?;
        (
            i.parse::<usize>().map_err(|_| 400)?,
            seq.parse::<u64>().map_err(|_| 400)?,
        )
    };
    let mut items = vec![];
    let mut next = String::new();
    while let Some((name, role)) = all.get(index) {
        r.check()?;
        let selected = select(sock, name, role, false, None)?;
        let end = if before == 0 {
            selected.count
        } else {
            before.min(selected.count)
        };
        if !term.is_empty() && selected.count != 0 {
            let unread = if r.param("unread") == "1" {
                "UNSEEN "
            } else {
                ""
            };
            let text = quote(&term)?;
            let records = command_search(
                sock,
                &format!("UID SEARCH CHARSET UTF-8 UNDELETED {unread}TEXT {text}"),
            )?;
            let mut found = records
                .iter()
                .filter_map(|v| v.line.strip_prefix("* SEARCH "))
                .flat_map(|s| s.split_ascii_whitespace())
                .filter_map(|v| v.parse::<u32>().ok())
                .map(u64::from)
                .filter(|v| *v != 0 && (before == 0 || *v < before))
                .collect::<Vec<_>>();
            found.sort_unstable_by(|a, b| b.cmp(a));
            found.dedup();
            for uid in found.iter().take(r.page_size()) {
                items.push(json!({"id":selected.folder.uid(*uid)}));
            }
            if found.len() > r.page_size() {
                next = format!("{index}_{}", found[r.page_size() - 1]);
                break;
            }
        } else if end != 0 {
            let first = end.saturating_sub(r.page_size() as u64 - 1).max(1);
            let records = command(sock, &format!("FETCH {first}:{end} (UID FLAGS)"))?;
            for rec in records.iter().rev() {
                let Some(uid) = number(&rec.line, "UID ") else {
                    continue;
                };
                if flag(&rec.line, "\\Deleted") {
                    continue;
                }
                let id = selected.folder.uid(uid);
                items.push(if draft {
                    json!({"id":id,"message":{"id":id}})
                } else {
                    json!({"id":id})
                });
            }
            if first > 1 {
                next = format!("{index}_{}", first - 1);
                break;
            }
        }
        index += 1;
        before = 0;
        if !items.is_empty() {
            if index < all.len() {
                next = format!("{index}_0")
            }
            break;
        }
    }
    Ok(
        json!({(if draft{"drafts"}else{"messages"}):items,"nextPageToken":next,"resultSizeEstimate":items.len()}),
    )
}
fn fetch(
    sock: &mut Socket,
    ids: &[(&str, bool)],
    attachment: Option<&str>,
) -> Result<Vec<Result<V>>> {
    let mut groups = BTreeMap::<(String, u64, String, bool), Vec<(usize, u64)>>::new();
    let mut rows = vec![Err(404); ids.len()];
    for (i, (id, full)) in ids.iter().enumerate() {
        if let Ok((f, uid)) = Folder::parse(id) {
            groups
                .entry((f.name, f.epoch, f.role, *full))
                .or_default()
                .push((i, uid))
        }
    }
    for ((name, epoch, role, full), group) in groups {
        let f = select(sock, &name, &role, false, Some(epoch))?.folder;
        let set = group
            .iter()
            .map(|(_, u)| u.to_string())
            .collect::<Vec<_>>()
            .join(",");
        let section = if full { "" } else { "HEADER" };
        for frame in command(
            sock,
            &format!("UID FETCH {set} (UID FLAGS INTERNALDATE BODY.PEEK[{section}])"),
        )? {
            let Some(uid) = number(&frame.line, "UID ") else {
                continue;
            };
            let Some(&(i, _)) = group.iter().find(|(_, u)| *u == uid) else {
                continue;
            };
            if frame.body.is_empty() || flag(&frame.line, "\\Deleted") {
                continue;
            }
            let mut row = mime::message(
                ids[i].0,
                &frame.body,
                f.labels(&frame.line),
                full,
                attachment,
            )?;
            if let Some(d) = frame
                .line
                .split_once("INTERNALDATE \"")
                .and_then(|(_, s)| s.split('"').next())
                .and_then(|d| {
                    chrono::DateTime::parse_from_str(d.trim(), "%d-%b-%Y %H:%M:%S %z").ok()
                })
            {
                row["internalDate"] = json!(d.timestamp_millis().to_string());
            }
            rows[i] = Ok(row)
        }
    }
    Ok(rows)
}

fn fastmail(cfg: &V) -> bool {
    cfg["provider"] == "fastmail"
}

fn mail_server(cfg: &V, smtp: bool) -> &str {
    match (fastmail(cfg), smtp) {
        (true, false) => "imap.fastmail.com:993",
        (true, true) => "smtp.fastmail.com:465",
        (false, false) => text(&cfg["incoming"]),
        (false, true) => text(&cfg["outgoing"]),
    }
}

fn xoauth2(cfg: &V, token: &str) -> Result<String> {
    let id = text(&cfg["id"]);
    if !matches!(id.split_once('@'), Some((local, domain)) if !local.is_empty() && !domain.is_empty() && !domain.contains('@'))
        || id.chars().any(|c| c.is_control() || c.is_whitespace())
    {
        return Err(400);
    }
    if token.is_empty() || token.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err(401);
    }
    Ok(B64.encode(format!("user={id}\x01auth=Bearer {token}\x01\x01")))
}

fn imap_oauth(sock: &mut BufReader<impl Read + Write>, payload: &str) -> Result<()> {
    send(sock.get_mut(), "A AUTHENTICATE XOAUTH2")?;
    let mut sent = false;
    for _ in 0..128 {
        let reply = line(sock)?;
        if !sent && matches!(reply.as_str(), "+" | "+ ") {
            send(sock.get_mut(), payload)?;
            sent = true;
            continue;
        }
        if reply.starts_with('+') {
            // XOAUTH2 failure challenge; terminate the exchange, never retry with a password.
            send(sock.get_mut(), "")?;
            return Err(401);
        }
        if let Some(tagged) = reply.strip_prefix("A ") {
            return match tagged.split_ascii_whitespace().next() {
                Some("OK") if sent => Ok(()),
                Some("NO") => Err(401),
                _ => Err(400),
            };
        }
        if !reply.starts_with("* ") {
            return Err(-1);
        }
    }
    Err(-1)
}

fn smtp_oauth(sock: &mut BufReader<impl Read + Write>, payload: &str) -> Result<()> {
    send(sock.get_mut(), &format!("AUTH XOAUTH2 {payload}"))?;
    match smtp_status(sock)? {
        235 => Ok(()),
        334 => {
            send(sock.get_mut(), "")?;
            Err(401)
        }
        535 => Err(401),
        _ => Err(-8),
    }
}

fn connect(r: &Request) -> Result<Socket> {
    let server = mail_server(r.cfg, false);
    if fastmail(r.cfg) {
        let payload = xoauth2(r.cfg, r.secret)?;
        let mut sock = open(server, false)?;
        imap_oauth(&mut sock, &payload)?;
        return Ok(sock);
    }
    let mut sock = open(server, false)?;
    let name = quote(login(r.cfg, "username"))?;
    let password = quote(r.secret)?;
    command(&mut sock, &format!("LOGIN {name} {password}"))
        .map_err(|e| if e == 403 { 401 } else { e })?;
    Ok(sock)
}
fn smtp(r: &Request) -> Result<Socket> {
    let payload = fastmail(r.cfg)
        .then(|| xoauth2(r.cfg, r.secret))
        .transpose()?;
    let mut sock = open(mail_server(r.cfg, true), true)?;
    send(sock.get_mut(), "EHLO [127.0.0.1]")?;
    if smtp_status(&mut sock)? != 250 {
        return Err(-8);
    }
    if let Some(payload) = payload {
        smtp_oauth(&mut sock, &payload)?;
        return Ok(sock);
    }
    let name = login(r.cfg, "smtp_user");
    let pw = r.cfg["smtp_secret"]
        .as_str()
        .filter(|s| !s.is_empty())
        .unwrap_or(r.secret);
    send(
        sock.get_mut(),
        &format!("AUTH PLAIN {}", B64.encode(format!("\0{name}\0{pw}"))),
    )?;
    let code = smtp_status(&mut sock)?;
    if code == 334 {
        send(sock.get_mut(), &B64.encode(format!("\0{name}\0{pw}")))?;
        if smtp_status(&mut sock)? != 235 {
            return Err(-8);
        }
    } else if code != 235 {
        send(sock.get_mut(), "AUTH LOGIN")?;
        for field in [name, pw] {
            if smtp_status(&mut sock)? != 334 {
                return Err(-8);
            }
            send(sock.get_mut(), &B64.encode(field))?;
        }
        if smtp_status(&mut sock)? != 235 {
            return Err(-8);
        }
    }
    Ok(sock)
}
// Extract envelope recipients before removing Bcc from the submitted MIME.
fn envelope(m: &[u8]) -> Result<(Vec<String>, Vec<u8>)> {
    let parsed = mail_parser::MessageParser::new()
        .parse_headers(m)
        .ok_or(400)?;
    let mut recipients = vec![];
    for list in parsed
        .all_to()
        .chain(parsed.all_cc())
        .chain(parsed.all_bcc())
    {
        for entry in list.mailboxes() {
            let email = entry.address().ok_or(400)?;
            if email.contains(['<', '>', '\r', '\n', '\0']) || !email.contains('@') {
                return Err(400);
            }
            if !recipients.iter().any(|e| e == email) {
                recipients.push(email.to_owned())
            }
        }
    }
    if recipients.is_empty() {
        return Err(400);
    }
    let input = std::str::from_utf8(m).map_err(|_| 400)?;
    let mut output = String::new();
    let mut header = true;
    let mut omit = false;
    for l in input.split_terminator("\r\n") {
        if l.contains(['\r', '\n', '\0']) {
            return Err(400);
        }
        if header {
            if !l.starts_with([' ', '\t']) {
                omit = l
                    .split_once(':')
                    .is_some_and(|(k, _)| k.eq_ignore_ascii_case("bcc"))
            }
            if l.is_empty() {
                header = false
            }
            if omit {
                continue;
            }
        }
        if l.starts_with('.') {
            output.push('.')
        }
        output.push_str(l);
        output.push_str("\r\n");
    }
    if header {
        return Err(400);
    }
    Ok((recipients, output.into_bytes()))
}
fn submit(r: &Request, m: &[u8]) -> Result<()> {
    let (to, data) = envelope(m)?;
    let mut sock = smtp(r)?;
    let from = text(&r.cfg["id"]);
    if from.contains(['<', '>', '\r', '\n', '\0']) || !from.contains('@') {
        return Err(400);
    }
    send(sock.get_mut(), &format!("MAIL FROM:<{from}>"))?;
    if smtp_status(&mut sock)? != 250 {
        return Err(403);
    }
    for dest in to {
        send(sock.get_mut(), &format!("RCPT TO:<{dest}>"))?;
        if !matches!(smtp_status(&mut sock)?, 250..=252) {
            return Err(422);
        }
    }
    r.check()?;
    send(sock.get_mut(), "DATA")?;
    if smtp_status(&mut sock)? != 354 {
        return Err(422);
    }
    sock.get_mut().write_all(&data).map_err(|_| -1)?;
    send(sock.get_mut(), ".")?;
    if smtp_status(&mut sock)? != 250 {
        return Err(422);
    }
    let _ = send(sock.get_mut(), "QUIT");
    Ok(())
}
fn copy_into(sock: &mut Socket, folder: &str, raw: &[u8], draft: bool) -> Result<String> {
    let name = quote(folder)?;
    let msg = mail_parser::MessageParser::new()
        .parse_headers(raw)
        .ok_or(400)?;
    // Some submission servers file a Sent copy themselves.
    if !draft && let Some(mid) = msg.message_id() {
        let sel = select(sock, folder, "SENT", false, None)?;
        let q = quote(&format!("<{mid}>"))?;
        if let Ok(rows) = command(sock, &format!("UID SEARCH HEADER Message-ID {q}")) {
            for row in rows {
                if let Some(uid) = number(&row.line, "* SEARCH ") {
                    return Ok(sel.folder.uid(uid));
                }
            }
        }
    }
    let flags = if draft { "\\Draft \\Seen" } else { "\\Seen" };
    send(
        sock.get_mut(),
        &format!("A APPEND {name} ({flags}) {{{}}}", raw.len()),
    )?;
    if !line(sock)?.starts_with('+') {
        return Err(403);
    }
    sock.get_mut().write_all(raw).map_err(|_| -1)?;
    send(sock.get_mut(), "")?;
    for _ in 0..256 {
        let l = line(sock)?;
        if l.starts_with("* ") {
            continue;
        }
        if !l.starts_with("A OK") {
            return Err(403);
        }
        let role = if draft { "DRAFT" } else { "SENT" };
        if let Some(pair) = l
            .split_once("[APPENDUID ")
            .and_then(|(_, s)| s.split_once(']'))
            .map(|(p, _)| p)
            && let Some((epoch, uid)) = pair.split_once(' ')
            && let (Ok(epoch), Ok(uid)) = (epoch.parse(), uid.parse())
        {
            let f = Folder {
                name: folder.into(),
                epoch,
                role: role.into(),
            };
            return Ok(f.uid(uid));
        }
        if let Some(mid) = msg.message_id()
            && let Ok(sel) = select(sock, folder, role, false, None)
            && let Ok(q) = quote(&format!("<{mid}>"))
            && let Ok(rows) = command(sock, &format!("UID SEARCH HEADER Message-ID {q}"))
        {
            let mut best = None;
            for row in rows {
                if let Some(rest) = row.line.strip_prefix("* SEARCH") {
                    for tok in rest.split_ascii_whitespace() {
                        if let Ok(uid) = tok.parse::<u64>() {
                            best = Some(best.map_or(uid, |prev: u64| prev.max(uid)));
                        }
                    }
                }
            }
            if let Some(uid) = best {
                return Ok(sel.folder.uid(uid));
            }
        }
        if draft {
            return Ok(String::new());
        }
        return Ok(format!(
            "sent_{}",
            encode(msg.message_id().unwrap_or("unknown"))
        ));
    }
    Err(-1)
}
fn deliver(sock: &mut Socket, r: &Request) -> Result<V> {
    let (meta, m) = mime::outgoing(r.body)?;
    let draft = !r.path.ends_with("/send");
    let mut data = format!(
        "Date: {}\r\n",
        chrono::DateTime::<chrono::Utc>::from(std::time::SystemTime::now()).to_rfc2822()
    )
    .into_bytes();
    if draft
        && mail_parser::MessageParser::new()
            .parse_headers(&m)
            .and_then(|h| h.message_id().map(str::to_owned))
            .is_none()
    {
        let mid = format!(
            "Message-ID: <draft-{}-{}@bloodmail.local>\r\n",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        );
        data.extend(mid.into_bytes());
    }
    data.extend(m);
    let role = if draft { "DRAFT" } else { "SENT" };
    let set = folders(sock)?;
    let dest = set
        .iter()
        .find(|v| v.1 == role)
        .map(|v| v.0.as_str())
        .unwrap_or(if draft { "Drafts" } else { "Sent" });
    if !draft {
        submit(r, &data)?
    }
    let id = match copy_into(sock, dest, &data, draft) {
        Ok(id) => id,
        Err(e) if draft => return Err(e),
        // Never repeat an accepted SMTP submission because filing failed.
        Err(_) => format!(
            "sent_{}",
            encode(
                mail_parser::MessageParser::new()
                    .parse_headers(&data)
                    .and_then(|m| m.message_id().map(str::to_owned))
                    .as_deref()
                    .unwrap_or("unknown")
            )
        ),
    };
    let old = r
        .path
        .strip_prefix("drafts/")
        .filter(|p| *p != "send")
        .unwrap_or(text(&meta["id"]));
    if let Ok((f, uid)) = Folder::parse(old)
        && f.role == "DRAFT"
        && old != id
        && set.iter().any(|item| item.0 == f.name && item.1 == "DRAFT")
        && by_id(sock, old, true).is_ok()
        && command(sock, &format!("UID STORE {uid} +FLAGS.SILENT (\\Deleted)")).is_ok()
    {
        let _ = command(sock, &format!("UID EXPUNGE {uid}"));
    }
    Ok(json!({"id":id,"message":{"id":id}}))
}
// Never put '*' in a confirmed operation. Compress adjacent IDs, retaining
// every gap, so new arrivals and unselected messages are unaffected.
fn uid_set(mut uids: Vec<u64>) -> String {
    uids.sort_unstable();
    uids.dedup();
    let mut ranges = vec![];
    let mut i = 0;
    while i < uids.len() {
        let start = uids[i];
        let mut end = start;
        i += 1;
        while i < uids.len() && uids[i] == end + 1 {
            end = uids[i];
            i += 1;
        }
        ranges.push(if start == end {
            start.to_string()
        } else {
            format!("{start}:{end}")
        })
    }
    ranges.join(",")
}
fn expand_uid_set(s: &str) -> Option<Vec<u64>> {
    let mut out = vec![];
    for part in s.split(',') {
        if let Some((a, b)) = part.split_once(':') {
            let lo: u64 = a.parse().ok()?;
            let hi: u64 = b.parse().ok()?;
            let count = lo.abs_diff(hi);
            if count > 1024 || out.len() + count as usize + 1 > 2048 {
                return None;
            }
            if lo <= hi {
                for u in lo..=hi {
                    out.push(u);
                }
            } else {
                for u in (hi..=lo).rev() {
                    out.push(u);
                }
            }
        } else {
            out.push(part.parse().ok()?);
        }
        if out.len() > 2048 {
            return None;
        }
    }
    Some(out)
}
fn parse_copyuid(frames: &[Frame]) -> Option<(u64, Vec<u64>, Vec<u64>)> {
    for f in frames {
        let Some((_, rest)) = f.line.split_once("[COPYUID ") else {
            continue;
        };
        let Some((inside, _)) = rest.split_once(']') else {
            continue;
        };
        let mut parts = inside.split_ascii_whitespace();
        let epoch: u64 = parts.next()?.parse().ok()?;
        let src = expand_uid_set(parts.next()?)?;
        let dst = expand_uid_set(parts.next()?)?;
        if src.len() == dst.len() && !src.is_empty() {
            return Some((epoch, src, dst));
        }
    }
    None
}
fn change(sock: &mut Socket, r: &Request, ids: &[&str], path: &str, b: &V) -> Result<V> {
    let has = |k: &str, v: &str| b[k].as_array().is_some_and(|a| a.iter().any(|s| s == v));
    let target = if path.ends_with("/trash") || has("addLabelIds", "TRASH") {
        "TRASH"
    } else if path.ends_with("/untrash") || has("addLabelIds", "INBOX") {
        "INBOX"
    } else if has("addLabelIds", "SPAM") {
        "SPAM"
    } else if has("removeLabelIds", "INBOX") {
        "ARCHIVE"
    } else {
        ""
    };
    let mut groups: BTreeMap<(String, u64), Vec<(u64, String)>> = BTreeMap::new();
    for &id in ids {
        let (f, uid) = Folder::parse(id)?;
        groups
            .entry((f.name, f.epoch))
            .or_default()
            .push((uid, id.to_owned()));
    }
    let label = b["addLabelIds"]
        .as_array()
        .and_then(|v| v.iter().find_map(|s| text(s).strip_prefix('f')));
    let dest: Option<(String, String)> = if let Some(name) = label {
        let decoded = decode(name)?;
        let role_name = folders(sock)?
            .into_iter()
            .find(|v| v.0 == decoded)
            .map(|v| v.1)
            .unwrap_or_default();
        Some((decoded, role_name))
    } else if target.is_empty() {
        None
    } else {
        Some(
            folders(sock)?
                .into_iter()
                .find(|v| v.1 == target)
                .map(|v| (v.0, v.1))
                .ok_or(409)?,
        )
    };
    let (has_move, has_uidplus) = if dest.is_some() {
        let caps = command(sock, "CAPABILITY")?;
        (
            caps.iter().any(|f| flag(&f.line, "MOVE")),
            caps.iter().any(|f| flag(&f.line, "UIDPLUS")),
        )
    } else {
        (false, false)
    };
    let mut changed = false;
    let mut confirmed: Vec<String> = vec![];
    let mut unverified: Vec<String> = vec![];
    let mut moved: Vec<(String, String)> = vec![];
    let run_groups = (|| -> Result<()> {
        for ((name, epoch), entries) in groups {
            select(sock, &name, "", true, Some(epoch))?;
            for group in entries.chunks(300) {
                let set = uid_set(group.iter().map(|(u, _)| *u).collect());
                let mut step_changed = false;
                let mut flag_confirmed: Option<std::collections::HashSet<u64>> = None;
                for (role, flag, inv) in [
                    ("UNREAD", "\\Seen", true),
                    ("STARRED", "\\Flagged", false),
                    ("IMPORTANT", "$Important", false),
                ] {
                    let add = has("addLabelIds", role);
                    if !add && !has("removeLabelIds", role) {
                        continue;
                    }
                    let sign = if add ^ inv { '+' } else { '-' };
                    let frames = command(
                        sock,
                        &format!("UID STORE {set} {sign}FLAGS ({flag})"),
                    )?;
                    let mut seen: std::collections::HashSet<u64> = frames
                        .iter()
                        .filter_map(|f| number(&f.line, "UID "))
                        .collect();
                    let missing: Vec<u64> = group
                        .iter()
                        .map(|(u, _)| *u)
                        .filter(|u| !seen.contains(u))
                        .collect();
                    if !missing.is_empty() {
                        let mset = uid_set(missing);
                        let check = command(sock, &format!("UID FETCH {mset} (FLAGS)"))?;
                        for f in &check {
                            if let Some(u) = number(&f.line, "UID ") {
                                let has_flag = super::imap::flag(&f.line, flag);
                                if (sign == '+') == has_flag {
                                    seen.insert(u);
                                }
                            }
                        }
                    }
                    flag_confirmed = Some(match flag_confirmed {
                        Some(prev) => prev.intersection(&seen).copied().collect(),
                        None => seen,
                    });
                    step_changed = true;
                }
                let mut moved_group = false;
                if let Some((dest_name, dest_role)) = &dest {
                    if *dest_name != name {
                        moved_group = true;
                        let dest_q = quote(dest_name)?;
                        let frames = if has_move {
                            command(sock, &format!("UID MOVE {set} {dest_q}"))?
                        } else {
                            let copied = command(sock, &format!("UID COPY {set} {dest_q}"))?;
                            let copy_map = parse_copyuid(&copied);
                            if let Err(code) = command(
                                sock,
                                &format!("UID STORE {set} +FLAGS.SILENT (\\Deleted)"),
                            ) {
                                if has_uidplus
                                    && let Some((dst_epoch, _, dst_uids)) = copy_map
                                    && !dst_uids.is_empty()
                                {
                                    let dst_set = uid_set(dst_uids);
                                    if select(sock, dest_name, dest_role, true, Some(dst_epoch))
                                        .is_ok()
                                        && command(
                                            sock,
                                            &format!(
                                                "UID STORE {dst_set} +FLAGS.SILENT (\\Deleted)"
                                            ),
                                        )
                                        .is_ok()
                                    {
                                        let _ = command(sock, &format!("UID EXPUNGE {dst_set}"));
                                    }
                                }
                                return Err(code);
                            }
                            if has_uidplus {
                                let _ = command(sock, &format!("UID EXPUNGE {set}"));
                            }
                            copied
                        };
                        if let Some((dst_epoch, src_uids, dst_uids)) = parse_copyuid(&frames) {
                            let dst_folder = Folder {
                                name: dest_name.clone(),
                                epoch: dst_epoch,
                                role: dest_role.clone(),
                            };
                            for (src_uid, dst_uid) in src_uids.into_iter().zip(dst_uids) {
                                for (u, orig_id) in group {
                                    if *u == src_uid {
                                        moved.push((orig_id.clone(), dst_folder.uid(dst_uid)));
                                        confirmed.push(orig_id.clone());
                                    }
                                }
                            }
                        } else if !has_move && !has_uidplus {
                            unverified.extend(group.iter().map(|(_, id)| id.clone()));
                        }
                    } else {
                        let frames = command(sock, &format!("UID FETCH {set} (UID)"))?;
                        let present: std::collections::HashSet<u64> = frames
                            .iter()
                            .filter_map(|f| number(&f.line, "UID "))
                            .collect();
                        for (u, orig_id) in group {
                            if present.contains(u)
                                && flag_confirmed.as_ref().is_none_or(|s| s.contains(u))
                            {
                                confirmed.push(orig_id.clone());
                            }
                        }
                    }
                    step_changed = true;
                }
                if step_changed {
                    changed = true;
                    if !moved_group && dest.is_none() {
                        if let Some(ref ok_uids) = flag_confirmed {
                            for (u, orig_id) in group {
                                if ok_uids.contains(u) {
                                    confirmed.push(orig_id.clone());
                                }
                            }
                        }
                    }
                }
            }
        }
        Ok(())
    })();
    if let Err(code) = run_groups {
        if !confirmed.is_empty() || !moved.is_empty() {
            let pairs: Vec<V> = moved
                .iter()
                .map(|(from, to)| json!({"from": from, "to": to}))
                .collect();
            r.set_partial(json!({"confirmed": confirmed, "moved": pairs}));
        }
        return Err(code);
    }
    if !changed {
        return Err(400);
    }
    if ids.len() == 1
        && let Some((_, new_id)) = moved.iter().find(|(from, _)| from == ids[0])
    {
        return Ok(json!({
            "id": new_id,
            "confirmed": confirmed,
            "moved": [{"from": ids[0], "to": new_id}]
        }));
    }
    if !moved.is_empty() {
        let pairs: Vec<V> = moved
            .into_iter()
            .map(|(from, to)| json!({"from": from, "to": to}))
            .collect();
        return Ok(json!({"moved": pairs, "confirmed": confirmed, "unverified": unverified}));
    }
    if !unverified.is_empty() {
        return Ok(json!({"confirmed": confirmed, "unverified": unverified}));
    }
    Ok(json!({"confirmed": confirmed}))
}

fn flag_fingerprint(frames: &[Frame]) -> (u64, Vec<u64>) {
    let mut rows: Vec<(u64, u8)> = vec![];
    for f in frames {
        if let Some(uid) = number(&f.line, "UID ") {
            let mut bits = 0u8;
            if flag(&f.line, "\\Seen") {
                bits |= 1;
            }
            if flag(&f.line, "\\Flagged") {
                bits |= 2;
            }
            if flag(&f.line, "$Important") {
                bits |= 4;
            }
            if flag(&f.line, "\\Deleted") {
                bits |= 8;
            }
            rows.push((uid, bits));
        }
    }
    rows.sort_unstable();
    let mut hash: u64 = 0xcbf29ce484222325;
    let mut uids = Vec::with_capacity(rows.len());
    for (uid, bits) in rows {
        for b in uid.to_le_bytes() {
            hash ^= u64::from(b);
            hash = hash.wrapping_mul(0x100000001b3);
        }
        hash ^= u64::from(bits);
        hash = hash.wrapping_mul(0x100000001b3);
        if bits & 8 == 0 {
            uids.push(uid);
        }
    }
    (hash, uids)
}
fn recent_flags(sock: &mut Socket, s: &Selected) -> Result<(u64, Vec<u64>)> {
    if s.count == 0 {
        return Ok((0, vec![]));
    }
    let first = s.count.saturating_sub(199).max(1);
    let frames = command(sock, &format!("FETCH {first}:{} (UID FLAGS)", s.count))?;
    Ok(flag_fingerprint(&frames))
}
fn history(sock: &mut Socket, r: &Request, s: &Selected) -> Result<V> {
    let old = r
        .param("startHistoryId")
        .split('_')
        .map(str::parse::<u64>)
        .collect::<std::result::Result<Vec<_>, _>>()
        .map_err(|_| 404)?;
    let (epoch, next, count, modseq, old_digest) = match old[..] {
        [epoch, next, count, modseq] => (epoch, next, count, modseq, None),
        [epoch, next, count, modseq, digest] => (epoch, next, count, modseq, Some(digest)),
        _ => return Err(404),
    };
    if epoch != s.folder.epoch || next == 0 || s.next < next || s.count < count {
        return Err(404);
    }
    let mut added = vec![];
    let mut changed = vec![];
    if s.next > next {
        if s.next - next > 500 {
            return Err(404);
        }
        for f in command(sock, &format!("UID FETCH {next}:* (UID FLAGS)"))? {
            if let Some(uid) = number(&f.line, "UID ")
                && uid >= next
                && !flag(&f.line, "\\Deleted")
            {
                added.push(json!({"message":{"id":s.folder.uid(uid)}}))
            }
        }
        if count + added.len() as u64 != s.count {
            return Err(404);
        }
    }
    let mut digest = None;
    if modseq > 0 && s.modseq > modseq && s.count > 0 {
        for f in command(
            sock,
            &format!("UID FETCH 1:* (UID FLAGS) (CHANGEDSINCE {modseq})"),
        )? {
            if let Some(uid) = number(&f.line, "UID ")
                && uid < next
            {
                changed.push(json!({"message":{"id":s.folder.uid(uid)}}))
            }
        }
    } else if (modseq == 0 || s.modseq == 0) && s.count > 0 {
        let (new_digest, uids) = recent_flags(sock, s)?;
        digest = Some(new_digest);
        if old_digest != Some(new_digest) {
            for uid in uids {
                if uid < next {
                    changed.push(json!({"message":{"id":s.folder.uid(uid)}}));
                }
            }
        }
    }
    Ok(json!({"historyId":cursor(s, digest),"history":[{"messagesAdded":added,"labelsAdded":changed}]}))
}
fn cursor(s: &Selected, digest: Option<u64>) -> String {
    if let Some(d) = digest {
        format!("{}_{}_{}_{}_{}", s.folder.epoch, s.next, s.count, s.modseq, d)
    } else {
        format!("{}_{}_{}_{}", s.folder.epoch, s.next, s.count, s.modseq)
    }
}
pub fn idle(
    cfg: &V,
    secret: &str,
    cancel: &dyn Fn() -> bool,
    hint: &dyn Fn() -> bool,
) -> Result<i32> {
    let partial = std::cell::RefCell::new(Vec::new());
    let req = Request {
        cfg,
        secret,
        method: "IDLE",
        path: "",
        query: "",
        body: &[],
        etag: "",
        cancel,
        partial: &partial,
    };
    let mut sock = connect(&req)?;
    let capabilities = command(&mut sock, "CAPABILITY")?;
    if !capabilities.iter().any(|f| flag(&f.line, "IDLE")) {
        return Err(400);
    }
    select(&mut sock, "INBOX", "INBOX", false, None)?;
    send(sock.get_mut(), "A IDLE")?;
    if !line(&mut sock)?.starts_with('+') {
        return Err(400);
    }
    if !hint() {
        return Err(-2);
    }
    let start = std::time::Instant::now();
    sock.get_ref()
        .get_ref()
        .set_read_timeout(Some(Duration::from_secs(2)))
        .map_err(|_| -1)?;
    let mut buf = vec![];
    while !cancel() && start.elapsed() < Duration::from_secs(24 * 60) {
        match (&mut sock)
            .take(65536 - buf.len() as u64)
            .read_until(b'\n', &mut buf)
        {
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut
                ) =>
            {
                continue;
            }
            Ok(0) | Err(_) => return Err(-1),
            _ => {}
        }
        if !buf.ends_with(b"\r\n") || !buf.starts_with(b"* ") {
            return Err(-1);
        }
        let s = String::from_utf8_lossy(&buf);
        if (s.contains(" EXISTS") || s.contains(" FETCH") || s.contains(" EXPUNGE")) && !hint() {
            return Err(-2);
        }
        buf.clear();
    }
    send(sock.get_mut(), "DONE")?;
    Ok(200)
}

pub fn run(r: &Request) -> Result<Vec<u8>> {
    if r.secret.is_empty() {
        return Err(401);
    }
    let address = text(&r.cfg["id"]);
    if r.path == "refresh" || r.path == "connect" {
        if r.path == "connect" {
            connect(r)?;
            if fastmail(r.cfg) {
                smtp(r)?;
                return Ok(bytes(json!({"access_token":r.secret})));
            }
            smtp(r).map_err(|_| -8)?;
        } else if fastmail(r.cfg) {
            // Fastmail token exchange/refresh is owned by the OAuth caller.
            return Err(400);
        }
        return Ok(bytes(
            json!({"access_token":r.secret,"refresh_token":r.secret,"expires_in":86400}),
        ));
    }
    if r.path.starts_with("calendars/") || matches!(r.path, "users/me/calendarList" | "contacts") {
        if fastmail(r.cfg) {
            return Err(400);
        }
        return dav::run(r);
    }
    let mut sock = connect(r)?;
    let row = match r.path {
        "identity" => {
            json!({"email":address,"name":address.split('@').next(),"email_verified":true,
            "sub":format!("imap:{}:{}", mail_server(r.cfg, false),
                if fastmail(r.cfg) { address } else { login(r.cfg, "username") })})
        }
        "profile" | "history" | "labels/INBOX" => {
            let _ = command(&mut sock, "ENABLE CONDSTORE");
            let s = select(&mut sock, "INBOX", "INBOX", false, None)?;
            match r.path {
                "history" => history(&mut sock, r, &s)?,
                "labels/INBOX" => {
                    let rows = command(&mut sock, "STATUS INBOX (UNSEEN)")?;
                    json!({"messagesUnread":rows.iter().find_map(|v|number(&v.line,"UNSEEN ")).ok_or(-1)?})
                }
                _ => {
                    let digest = if s.modseq == 0 && s.count > 0 {
                        recent_flags(&mut sock, &s).ok().map(|(d, _)| d)
                    } else {
                        None
                    };
                    json!({"emailAddress":address,"historyId":cursor(&s, digest),"messagesTotal":s.count})
                }
            }
        }
        "labels" if r.method == "GET" => {
            let items=folders(&mut sock)?.into_iter().filter(|(_,tag)|tag.is_empty()).map(|(name,_)|json!({"name":name,"id":format!("f{}",encode(&name)),"type":"user"})).collect::<Vec<_>>();
            json!({"labels":items})
        }
        "batch" => return batch_output(fetch(&mut sock, &batch_input(r.body)?, None)?),
        "messages" | "drafts" if r.method == "GET" => list(&mut sock, r)?,
        _ if r.method == "DELETE" => delete_one(&mut sock, r)?,
        "messages/send" | "drafts/send" | "drafts" => deliver(&mut sock, r)?,
        "messages/batchModify" => {
            let b = json_body(r.body)?;
            let ids = b["ids"]
                .as_array()
                .ok_or(400)?
                .iter()
                .map(text)
                .collect::<Vec<_>>();
            change(&mut sock, r, &ids, r.path, &b)?
        }
        path if path.starts_with("drafts/") && r.method == "PUT" => deliver(&mut sock, r)?,
        path if path.starts_with("messages/") || path.starts_with("threads/") => {
            let fields: Vec<_> = path.split('/').collect();
            let id = fields[1];
            if r.method == "GET" {
                let attachment = fields.get(3).copied();
                let result = fetch(
                    &mut sock,
                    &[(id, r.param("format") == "full" || attachment.is_some())],
                    attachment,
                )?
                .pop()
                .ok_or(404)??;
                if fields[0] == "threads" {
                    json!({"messages":[result]})
                } else {
                    result
                }
            } else {
                change(
                    &mut sock,
                    r,
                    &[id],
                    path,
                    &if r.body.is_empty() {
                        V::Null
                    } else {
                        json_body(r.body)?
                    },
                )?
            }
        }
        _ => return Err(400),
    };
    Ok(bytes(row))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fastmail_access_token_is_not_treated_as_a_refresh_token_or_dav_password() {
        let cfg = json!({"provider":"fastmail","id":"owner@example.net"});
        let partial = std::cell::RefCell::new(Vec::new());
        for path in ["refresh", "contacts", "users/me/calendarList"] {
            assert_eq!(
                run(&Request {
                    cfg: &cfg,
                    secret: "oauth-token",
                    method: "GET",
                    path,
                    query: "",
                    body: &[],
                    etag: "",
                    cancel: &|| false,
                    partial: &partial,
                }),
                Err(400),
                "{path}"
            );
        }
    }
    #[test]
    fn fastmail_oauth_uses_fixed_tls_servers_and_the_supplied_email() {
        let cfg = json!({
            "provider":"fastmail", "id":"owner@example.net", "username":"other", "smtp_user":"other",
            "incoming":"example.net:143", "outgoing":"example.net:587", "smtp_secret":"password"
        });
        assert_eq!(mail_server(&cfg, false), "imap.fastmail.com:993");
        assert_eq!(mail_server(&cfg, true), "smtp.fastmail.com:465");
        assert_eq!(
            B64.decode(xoauth2(&cfg, "oauth-token").unwrap()).unwrap(),
            b"user=owner@example.net\x01auth=Bearer oauth-token\x01\x01"
        );
        assert_eq!(xoauth2(&cfg, "oauth\x01token"), Err(401));
        assert_eq!(xoauth2(&json!({"id":""}), "oauth-token"), Err(400));
        let mut cfg = cfg;
        cfg["provider"] = json!("imap");
        assert_eq!(mail_server(&cfg, false), "example.net:143");
        assert_eq!(mail_server(&cfg, true), "example.net:587");
    }

    struct Exchange {
        replies: std::io::Cursor<&'static [u8]>,
        sent: Vec<u8>,
    }
    impl Read for Exchange {
        fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
            self.replies.read(buf)
        }
    }
    impl Write for Exchange {
        fn write(&mut self, buf: &[u8]) -> std::io::Result<usize> {
            self.sent.write(buf)
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }
    fn exchange(replies: &'static [u8]) -> BufReader<Exchange> {
        BufReader::new(Exchange {
            replies: std::io::Cursor::new(replies),
            sent: Vec::new(),
        })
    }

    #[test]
    fn imap_requires_success_after_sending_xoauth2_credentials() {
        let mut sock = exchange(b"+ \r\n* CAPABILITY IMAP4rev1 IDLE\r\nA OK Authenticated\r\n");
        assert_eq!(imap_oauth(&mut sock, "dGVzdA=="), Ok(()));
        assert_eq!(
            sock.get_ref().sent,
            b"A AUTHENTICATE XOAUTH2\r\ndGVzdA==\r\n"
        );

        let mut sock = exchange(b"A OK Missing exchange\r\n");
        assert!(imap_oauth(&mut sock, "dGVzdA==").is_err());

        let mut sock = exchange(b"+ \r\nA NO Rejected\r\n");
        assert_eq!(imap_oauth(&mut sock, "dGVzdA=="), Err(401));
    }

    #[test]
    fn smtp_xoauth2_does_not_fall_back_to_password_authentication() {
        let mut sock = exchange(b"235 2.7.0 Authenticated\r\n");
        assert_eq!(smtp_oauth(&mut sock, "dGVzdA=="), Ok(()));
        assert_eq!(sock.get_ref().sent, b"AUTH XOAUTH2 dGVzdA==\r\n");

        let mut sock = exchange(b"334 eyJzdGF0dXMiOiI0MDEifQ==\r\n535 5.7.8 Rejected\r\n");
        assert_eq!(smtp_oauth(&mut sock, "dGVzdA=="), Err(401));
        assert_eq!(sock.get_ref().sent, b"AUTH XOAUTH2 dGVzdA==\r\n\r\n");
    }

    #[test]
    fn confirmed_ranges_exclude_holes() {
        assert_eq!(uid_set(vec![1, 2, 7, 9, 10, 7, 5]), "1:2,5,7,9:10");
        assert_eq!(uid_set((1..=1000).collect()), "1:1000");
    }
    #[test]
    fn literal_framing() {
        let mut raw =
            &b"* 1 FETCH (BODY[] {8}\r\nA OK\r\nhi UID 23 FLAGS (\\Seen))\r\nA OK done\r\n"[..];
        let f = receive(&mut raw).unwrap();
        assert_eq!(f.len(), 1);
        assert_eq!(f[0].body, b"A OK\r\nhi");
        assert_eq!(number(&f[0].line, "UID "), Some(23));
        for line in [
            "* 1 FETCH (BODY[] {999999999}\r\n",
            "* 1 FETCH (BODY[] {2}\r\nx",
            "A NO failed\r\n",
            "* 2 EXISTS\r\n",
        ] {
            assert!(receive(&mut line.as_bytes()).is_err())
        }
    }
    #[test]
    fn identities() {
        let (name, role) =
            list_entry("* LIST (\\HasNoChildren \\Sent) \"/\" \"Envois pro\"").unwrap();
        let f = Folder {
            name,
            role,
            epoch: 43,
        };
        assert_eq!(f.labels("(\\Seen \\Flagged)"), ["SENT", "STARRED"]);
        assert_eq!(Folder::parse(&f.uid(23)).unwrap(), (f, 23));
        assert!(quote("foo\r\nNOOP").is_err());
        assert!(endpoint("example.org/x", 993).is_err());
    }
    #[test]
    fn private_recipients() {
        let (to,data)=envelope(b"To: x@example.org\r\nCc: cc@example.org\r\nBcc: secret@example.org,\r\n two@example.org\r\nSubject: ok\r\n\r\n.hello\r\n").unwrap();
        assert_eq!(to.len(), 4);
        let m = String::from_utf8(data).unwrap();
        assert!(!m.contains("secret"));
        assert!(!m.contains("two@"));
        assert!(m.contains("..hello"));
    }
    #[test]
    fn parses_copyuid_from_untagged_and_tagged_ok() {
        let mut untagged = &b"* OK [COPYUID 77 10:12 40:42] Moved\r\n* 1 EXPUNGE\r\nA OK MOVE done\r\n"[..];
        let frames = receive(&mut untagged).unwrap();
        assert_eq!(
            parse_copyuid(&frames),
            Some((77, vec![10, 11, 12], vec![40, 41, 42]))
        );

        let mut tagged = &b"* 1 EXPUNGE\r\nA OK [COPYUID 99 5 88] MOVE done\r\n"[..];
        let frames2 = receive(&mut tagged).unwrap();
        assert_eq!(parse_copyuid(&frames2), Some((99, vec![5], vec![88])));
    }
    #[test]
    fn search_reader_handles_lines_above_64k_and_flag_digest_detects_changes() {
        let mut big = String::from("* SEARCH");
        for uid in 100_000..112_000 {
            big.push(' ');
            big.push_str(&uid.to_string());
        }
        assert!(big.len() > 65536);
        big.push_str("\r\nA OK SEARCH done\r\n");
        let frames = receive_bounded(&mut big.as_bytes(), 8 * 1024 * 1024).unwrap();
        assert_eq!(frames.len(), 1);
        assert!(frames[0].line.starts_with("* SEARCH 100000"));

        let unread = vec![Frame {
            line: "* 1 FETCH (UID 42 FLAGS ())".into(),
            body: vec![],
        }];
        let read = vec![Frame {
            line: "* 1 FETCH (UID 42 FLAGS (\\Seen))".into(),
            body: vec![],
        }];
        let (d1, u1) = flag_fingerprint(&unread);
        let (d2, u2) = flag_fingerprint(&read);
        assert_ne!(d1, d2);
        assert_eq!(u1, vec![42]);
        assert_eq!(u2, vec![42]);
    }
}
