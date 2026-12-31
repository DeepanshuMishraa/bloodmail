//! Optional, account-scoped DAV collections. Never follow a server supplied
//! URL off the configured origin, even for an authenticated REPORT response.
use super::*;
use roxmltree::{Document, Node};
fn field<'a>(node: Node<'a, '_>, name: &str) -> &'a str {
    node.descendants()
        .find(|n| n.is_element() && n.tag_name().name() == name)
        .and_then(|n| n.text())
        .unwrap_or_default()
}
fn collection(url: &str) -> Result<(&str, &str)> {
    let rest = url.strip_prefix("https://").ok_or(400)?;
    let (authority, _) = rest.split_once('/').ok_or(400)?;
    if !valid_host(authority.split(':').next().unwrap_or(""))
        || authority
            .split_once(':')
            .is_some_and(|(_, p)| p.parse::<u16>().is_err())
        || url.contains(['?', '#', '@', '\\', '\r', '\n', ' '])
    {
        return Err(400);
    }
    Ok(url.split_at(8 + authority.len()))
}
fn child(origin: &str, base: &str, href: &str) -> Result<String> {
    let path = href.strip_prefix(origin).unwrap_or(href);
    if !base.ends_with('/')
        || !path.starts_with(base)
        || path.starts_with("//")
        || path.contains(['#', '?', '\\', '\r', '\n', ' '])
        || unesc(path)?.split('/').any(|c| c == ".." || c == ".")
    {
        return Err(400);
    }
    Ok(format!("{origin}{path}"))
}
fn property_entry<'a>(s: &'a str, name: &str) -> Option<(&'a str, &'a str)> {
    s.lines()
        .filter_map(|line| line.split_once(':'))
        .find(|(k, _)| {
            k.split(';')
                .next()
                .is_some_and(|p| p.eq_ignore_ascii_case(name))
        })
}
fn property<'a>(s: &'a str, name: &str) -> Option<&'a str> {
    property_entry(s, name).map(|(_, v)| v)
}
fn prop_tzid(key: &str) -> Option<&str> {
    key.split(';').skip(1).find_map(|p| {
        let (k, v) = p.split_once('=')?;
        if k.eq_ignore_ascii_case("TZID") {
            let v = v.trim().trim_matches('"');
            if !v.is_empty() {
                return Some(v);
            }
        }
        None
    })
}
fn plain(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if c == '\\' {
            match chars.next() {
                Some('n' | 'N') => out.push('\n'),
                Some(',') => out.push(','),
                Some(';') => out.push(';'),
                Some('\\') => out.push('\\'),
                Some(other) => {
                    out.push('\\');
                    out.push(other);
                }
                None => out.push('\\'),
            }
        } else {
            out.push(c);
        }
    }
    out
}
fn escaped(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('\r', "")
        .replace('\n', "\\n")
        .replace(',', "\\,")
        .replace(';', "\\;")
}
fn format_time(t: chrono::NaiveDateTime, utc: bool, tzid: Option<&str>) -> V {
    if utc {
        return json!({"dateTime": format!("{}Z", t.format("%Y-%m-%dT%H:%M:%S"))});
    }
    if let Some(tz) = tzid {
        if tz.eq_ignore_ascii_case("UTC") || tz.eq_ignore_ascii_case("Etc/UTC") {
            return json!({"dateTime": format!("{}Z", t.format("%Y-%m-%dT%H:%M:%S"))});
        }
        return json!({"dateTime": t.format("%Y-%m-%dT%H:%M:%S").to_string(), "timeZone": tz});
    }
    json!({"dateTime": t.format("%Y-%m-%dT%H:%M:%S").to_string()})
}
fn time_prop(key: &str, s: &str) -> Option<V> {
    let d = chrono::NaiveDate::parse_from_str(s.get(..8)?, "%Y%m%d").ok()?;
    if s.len() == 8 {
        return Some(json!({"date": d.to_string()}));
    }
    let t = chrono::NaiveDateTime::parse_from_str(s.trim_end_matches('Z'), "%Y%m%dT%H%M%S").ok()?;
    Some(format_time(t, s.ends_with('Z'), prop_tzid(key)))
}
fn parse_duration(s: &str) -> Option<chrono::Duration> {
    let (neg, rest) = if let Some(r) = s.strip_prefix('-') {
        (true, r)
    } else if let Some(r) = s.strip_prefix('+') {
        (false, r)
    } else {
        (false, s)
    };
    let mut b = rest.strip_prefix('P')?.as_bytes();
    let mut in_time = false;
    let mut seen = false;
    let mut total: i64 = 0;
    while !b.is_empty() {
        if b[0] == b'T' {
            if in_time {
                return None;
            }
            in_time = true;
            b = &b[1..];
            continue;
        }
        let mut n: i64 = 0;
        let mut digits = 0;
        while digits < b.len() && b[digits].is_ascii_digit() {
            n = n.checked_mul(10)?.checked_add((b[digits] - b'0') as i64)?;
            digits += 1;
        }
        if digits == 0 || digits >= b.len() {
            return None;
        }
        let mult = match (in_time, b[digits]) {
            (false, b'W') => 7 * 86_400,
            (false, b'D') => 86_400,
            (true, b'H') => 3_600,
            (true, b'M') => 60,
            (true, b'S') => 1,
            _ => return None,
        };
        total = total.checked_add(n.checked_mul(mult)?)?;
        seen = true;
        b = &b[digits + 1..];
    }
    if !seen {
        return None;
    }
    chrono::Duration::try_seconds(if neg { total.checked_neg()? } else { total })
}
fn derive_end(start_key: &str, start_val: &str, duration: Option<&str>) -> Option<V> {
    let d = chrono::NaiveDate::parse_from_str(start_val.get(..8)?, "%Y%m%d").ok()?;
    if start_val.len() == 8 {
        if let Some(dur_str) = duration {
            let dur = parse_duration(dur_str)?;
            let secs = dur.num_seconds();
            if secs % 86_400 == 0 {
                let end_d = d.checked_add_signed(chrono::Duration::days(secs / 86_400))?;
                return Some(json!({"date": end_d.to_string()}));
            }
            return None;
        }
        let next = d.succ_opt()?;
        return Some(json!({"date": next.to_string()}));
    }
    let t = chrono::NaiveDateTime::parse_from_str(start_val.trim_end_matches('Z'), "%Y%m%dT%H%M%S")
        .ok()?;
    let end_t = if let Some(dur_str) = duration {
        t.checked_add_signed(parse_duration(dur_str)?)?
    } else {
        t
    };
    Some(format_time(
        end_t,
        start_val.ends_with('Z'),
        prop_tzid(start_key),
    ))
}
fn stamp(value: &V) -> Result<String> {
    if let Some(s) = value["date"].as_str() {
        let d = chrono::NaiveDate::parse_from_str(s, "%Y-%m-%d").map_err(|_| 400)?;
        return Ok(format!(";VALUE=DATE:{}", d.format("%Y%m%d")));
    }
    let t = chrono::NaiveDateTime::parse_from_str(text(&value["dateTime"]), "%Y-%m-%dT%H:%M:%S")
        .map_err(|_| 400)?;
    let tz = text(&value["timeZone"]);
    if !tz
        .bytes()
        .all(|c| c.is_ascii_alphanumeric() || b"/_+-".contains(&c))
    {
        return Err(400);
    }
    let z = if tz.is_empty() {
        String::new()
    } else {
        format!(";TZID={tz}")
    };
    Ok(format!("{z}:{}", t.format("%Y%m%dT%H%M%S")))
}
fn ics(data: &V, uid: &str) -> Result<String> {
    calendar_data(data, uid, Some((&data["start"], &data["end"])))
}
fn calendar_data(data: &V, uid: &str, times: Option<(&V, &V)>) -> Result<String> {
    if uid.chars().any(char::is_control) || uid.is_empty() {
        return Err(400);
    }
    let mut lines = vec![
        "BEGIN:VCALENDAR".into(),
        "VERSION:2.0".into(),
        "PRODID:-//Bloodmail//Calendar//EN".into(),
        "BEGIN:VEVENT".into(),
        format!("UID:{uid}"),
        format!(
            "DTSTAMP:{}",
            chrono::DateTime::<chrono::Utc>::from(std::time::SystemTime::now())
                .format("%Y%m%dT%H%M%SZ")
        ),
    ];
    if let Some((start, end)) = times {
        lines.push(format!("DTSTART{}", stamp(start)?));
        lines.push(format!("DTEND{}", stamp(end)?));
    }
    for (field, name) in [
        ("summary", "SUMMARY"),
        ("location", "LOCATION"),
        ("description", "DESCRIPTION"),
    ] {
        if let Some(value) = data.get(field) {
            lines.push(format!("{name}:{}", escaped(text(value))));
        }
    }
    if let Some(rule) = data["recurrence"][0].as_str() {
        if !rule.starts_with("RRULE:FREQ=") || rule.chars().any(char::is_control) {
            return Err(400);
        }
        lines.push(rule.to_owned())
    }
    lines.extend(["END:VEVENT".into(), "END:VCALENDAR".into(), String::new()]);
    Ok(lines.join("\r\n"))
}
// PUT replaces the complete resource. Preserve alarms, timezone definitions,
// privacy and vendor properties outside the set the editor actually changes.
fn editable_parts(source: &str) -> Result<(&str, &str, &str)> {
    let (before, tail) = source.split_once("BEGIN:VEVENT\n").ok_or(409)?;
    let (original, after) = tail.split_once("END:VEVENT").ok_or(409)?;
    let clean = strip_alarms(original);
    if after.contains("BEGIN:VEVENT")
        || [
            "ORGANIZER",
            "ATTENDEE",
            "RRULE",
            "RECURRENCE-ID",
            "RDATE",
            "EXDATE",
        ]
        .iter()
        .any(|k| property(&clean, k).is_some())
    {
        return Err(409);
    }
    Ok((before, original, after))
}
fn unfold(source: &str) -> String {
    source
        .replace("\r\n", "\n")
        .replace("\n ", "")
        .replace("\n\t", "")
}
fn edit_ics(source: &str, data: &V) -> Result<String> {
    let source = unfold(source);
    let (before, original, after) = editable_parts(&source)?;
    let uid = property(original, "UID").ok_or(409)?;
    let times = match (data.get("start"), data.get("end")) {
        (Some(start), Some(end)) => Some((start, end)),
        (None, None) => None,
        _ => return Err(400),
    };
    let fresh = calendar_data(data, uid, times)?;
    let updates = fresh
        .split_once("BEGIN:VEVENT\r\n")
        .and_then(|(_, v)| v.split_once("END:VEVENT"))
        .ok_or(409)?
        .0;
    let mut out = format!("{before}BEGIN:VEVENT\n");
    out.push_str(&updates.replace("\r\n", "\n"));
    let mut alarm = false;
    for l in original.lines() {
        if l.eq_ignore_ascii_case("BEGIN:VALARM") {
            alarm = true;
        }
        if l.eq_ignore_ascii_case("END:VALARM") {
            alarm = false;
        }
        let key = l
            .split([';', ':'])
            .next()
            .unwrap_or("")
            .to_ascii_uppercase();
        let replaced = match key.as_str() {
            "UID" | "DTSTAMP" | "LAST-MODIFIED" => true,
            "DTSTART" | "DTEND" | "DURATION" => times.is_some(),
            "SUMMARY" => data.get("summary").is_some(),
            "LOCATION" => data.get("location").is_some(),
            "DESCRIPTION" => data.get("description").is_some(),
            _ => false,
        };
        if alarm || !replaced {
            out.push_str(l);
            out.push('\n')
        }
    }
    out.push_str("END:VEVENT");
    out.push_str(after);
    Ok(out.replace('\n', "\r\n"))
}
fn strip_alarms(v: &str) -> String {
    let mut out = String::with_capacity(v.len());
    let mut depth = 0usize;
    for line in v.lines() {
        if line.eq_ignore_ascii_case("BEGIN:VALARM") {
            depth += 1;
            continue;
        }
        if line.eq_ignore_ascii_case("END:VALARM") {
            depth = depth.saturating_sub(1);
            continue;
        }
        if depth == 0 {
            out.push_str(line);
            out.push('\n');
        }
    }
    out
}
fn parse_vevent(v: &str, id: &str, etag: &str, multi: bool) -> Option<V> {
    let clean = strip_alarms(v);
    let get = |k| plain(property(&clean, k).unwrap_or(""));
    let (sk, sv) = property_entry(&clean, "DTSTART")?;
    let start = time_prop(sk, sv)?;
    let end = if let Some((ek, ev)) = property_entry(&clean, "DTEND") {
        time_prop(ek, ev)?
    } else {
        derive_end(sk, sv, property(&clean, "DURATION"))?
    };
    let recurring = multi
        || !get("RRULE").is_empty()
        || !get("RECURRENCE-ID").is_empty()
        || !get("RDATE").is_empty();
    Some(json!({
        "id": id,
        "iCalUID": get("UID"),
        "summary": get("SUMMARY"),
        "start": start,
        "end": end,
        "location": get("LOCATION"),
        "description": get("DESCRIPTION"),
        "etag": etag,
        "locked": !get("ORGANIZER").is_empty() || !get("ATTENDEE").is_empty() || recurring,
        "status": if get("STATUS") == "CANCELLED" { "cancelled" } else { "confirmed" }
    }))
}
fn to_events(s: &str, href_path: &str, etag: &str) -> Vec<V> {
    let unfolded = s
        .replace("\r\n", "\n")
        .replace("\n ", "")
        .replace("\n\t", "");
    let mut blocks = vec![];
    let mut rest = unfolded.as_str();
    while let Some((_, tail)) = rest.split_once("BEGIN:VEVENT") {
        let Some((block, after)) = tail.split_once("END:VEVENT") else {
            break;
        };
        blocks.push(block);
        rest = after;
    }
    let multi = blocks.len() > 1;
    let mut out = vec![];
    for (idx, block) in blocks.into_iter().enumerate() {
        let rec = property(block, "RECURRENCE-ID");
        let id = if multi || rec.is_some() {
            let suffix = rec
                .or_else(|| property(block, "DTSTART"))
                .map(str::to_owned)
                .unwrap_or_else(|| idx.to_string());
            encode(&format!("{href_path}\n{suffix}"))
        } else {
            encode(href_path)
        };
        if let Some(ev) = parse_vevent(block, &id, etag, multi) {
            out.push(ev);
        }
    }
    out
}
fn to_event(s: &str, id: &str, etag: &str) -> Option<V> {
    let unfolded = s
        .replace("\r\n", "\n")
        .replace("\n ", "")
        .replace("\n\t", "");
    let v = unfolded
        .split_once("BEGIN:VEVENT")?
        .1
        .split_once("END:VEVENT")?
        .0;
    parse_vevent(v, id, etag, false)
}
fn card(s: &str) -> V {
    let addresses = s
        .lines()
        .filter_map(|line| property(line, "EMAIL"))
        .map(|v| json!({"value":v}))
        .collect::<Vec<_>>();
    json!({"names":[{"displayName":plain(property(s,"FN").unwrap_or(""))}],"emailAddresses":addresses})
}
pub fn run(r: &Request) -> Result<Vec<u8>> {
    let people = r.path == "contacts";
    let url = text(&r.cfg[if people { "carddav" } else { "caldav" }]);
    if r.path == "users/me/calendarList" {
        return Ok(bytes(if url.is_empty() {
            json!({"items":[]})
        } else {
            collection(url)?;
            json!({"items":[{"id":"dav","summary":"Calendar","accessRole":"writer","primary":true}]})
        }));
    }
    let (origin, base) = collection(url)?;
    if !base.ends_with('/') {
        return Err(400);
    }
    let user = r.cfg["username"]
        .as_str()
        .filter(|v| !v.is_empty())
        .unwrap_or(text(&r.cfg["id"]));
    let http = http::Http::new(format!(
        "Basic {}",
        B64.encode(format!("{user}:{}", r.secret))
    ));
    if r.method == "GET" {
        let body = if people {
            r#"<addressbook-query xmlns="urn:ietf:params:xml:ns:carddav" xmlns:d="DAV:"><d:prop><address-data/></d:prop></addressbook-query>"#.into()
        } else {
            let compact = |k| r.param(k).replace(['-', ':'], "");
            let (lo, hi) = (compact("timeMin"), compact("timeMax"));
            if [&lo, &hi].iter().any(|s| {
                s.len() != 16
                    || !s
                        .bytes()
                        .all(|c| c.is_ascii_digit() || c == b'T' || c == b'Z')
            }) {
                return Err(400);
            }
            format!(
                r#"<calendar-query xmlns="urn:ietf:params:xml:ns:caldav" xmlns:d="DAV:"><d:prop><d:getetag/><calendar-data><expand start="{lo}" end="{hi}"/></calendar-data></d:prop><filter><comp-filter name="VCALENDAR"><comp-filter name="VEVENT"><time-range start="{lo}" end="{hi}"/></comp-filter></comp-filter></filter></calendar-query>"#
            )
        };
        let res = http.send(
            "REPORT",
            url,
            &[
                ("Content-Type", "application/xml; charset=utf-8"),
                ("Depth", "1"),
            ],
            body.as_bytes(),
        )?;
        let source = std::str::from_utf8(&res.data).map_err(|_| -1)?;
        let doc = Document::parse_with_options(
            source,
            roxmltree::ParsingOptions {
                nodes_limit: 250000,
                ..Default::default()
            },
        )
        .map_err(|_| -1)?;
        let mut rows = vec![];
        for item in doc
            .descendants()
            .filter(|n| n.is_element() && n.tag_name().name() == "response")
        {
            let raw = field(
                item,
                if people {
                    "address-data"
                } else {
                    "calendar-data"
                },
            )
            .replace("\r\n", "\n")
            .replace("\n ", "")
            .replace("\n\t", "");
            if people {
                rows.push(card(&raw))
            } else {
                let href = child(origin, base, field(item, "href"))?;
                let href_path = &href[origin.len()..];
                rows.extend(to_events(&raw, href_path, field(item, "getetag")));
            }
        }
        return Ok(bytes(if people {
            json!({"connections":rows,"totalItems":rows.len()})
        } else {
            json!({"items":rows})
        }));
    }
    let new = r.method == "POST";
    let uid = format!(
        "{}-{}@bloodmail",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos()
    );
    let path = if new {
        format!("{base}{uid}.ics")
    } else {
        let decoded = decode(r.path.strip_prefix("calendars/dav/events/").ok_or(400)?)?;
        if decoded.contains('\n') {
            return Err(409);
        }
        decoded
    };
    let target = child(origin, base, &path)?;
    if target == url || (!new && r.etag.is_empty()) {
        return Err(409);
    }
    if r.method == "DELETE" {
        // An expanded first occurrence can look exactly like a standalone
        // appointment. Check the original under the same ETag before deletion.
        let old = http.send("GET", &target, &[("If-Match", r.etag)], &[])?;
        editable_parts(&unfold(std::str::from_utf8(&old.data).map_err(|_| 400)?))?;
        http.send("DELETE", &target, &[("If-Match", r.etag)], &[])?;
        return Ok(bytes(json!({})));
    }
    let b = json_body(r.body)?;
    if b["attendees"].as_array().is_some_and(|a| !a.is_empty()) || !new && r.method != "PATCH" {
        return Err(400);
    }
    let ical = if new {
        ics(&b, &uid)?
    } else {
        let old = http.send("GET", &target, &[("If-Match", r.etag)], &[])?;
        edit_ics(std::str::from_utf8(&old.data).map_err(|_| 400)?, &b)?
    };
    let condition = if new {
        ("If-None-Match", "*")
    } else {
        ("If-Match", r.etag)
    };
    let updated = http.send(
        "PUT",
        &target,
        &[("Content-Type", "text/calendar; charset=utf-8"), condition],
        ical.as_bytes(),
    )?;
    Ok(bytes(
        to_event(&ical, &encode(&path), &updated.etag).ok_or(-1)?,
    ))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn safe_hrefs() {
        let origin = "https://mail.example";
        let base = "/cal/";
        for bad in [
            "https://evil.example/",
            "//bad",
            "/cal/%2e%2e/key",
            "/other/file",
        ] {
            assert!(child(origin, base, bad).is_err())
        }
        assert_eq!(
            child(origin, base, "/cal/a.ics").unwrap(),
            "https://mail.example/cal/a.ics"
        )
    }
    #[test]
    fn replace_only_editable_fields() {
        let patch =
            json!({"summary":"Revised","start":{"date":"2026-03-22"},"end":{"date":"2026-03-23"}});
        let old = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:one\r\nCLASS:PRIVATE\r\nSUMMARY:Lost\r\nBEGIN:VALARM\r\nDESCRIPTION:Stay\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n";
        let new = edit_ics(old, &patch).unwrap();
        assert!(
            new.contains("CLASS:PRIVATE")
                && new.contains("SUMMARY:Revised")
                && new.contains("DESCRIPTION:Stay")
        );
        assert!(!new.contains("Lost"));
        assert!(edit_ics(&old.replace("CLASS:PRIVATE", "RRULE:FREQ=DAILY"), &patch).is_err());
        let with_email_alarm = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:one\r\nSUMMARY:Old\r\nBEGIN:VALARM\r\nACTION:EMAIL\r\nATTENDEE:mailto:me@example.org\r\nDESCRIPTION:Remind\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n";
        let edited = edit_ics(with_email_alarm, &patch).unwrap();
        assert!(edited.contains("SUMMARY:Revised") && edited.contains("ATTENDEE:mailto:me@example.org"));
        let spoofed_alarm = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:one\r\nSUMMARY:BEGIN:VALARM\r\nORGANIZER:mailto:host@example.org\r\nLOCATION:END:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n";
        assert!(edit_ics(spoofed_alarm, &patch).is_err());
    }
    #[test]
    fn patch_keeps_unedited_times_text_and_alarm_fields() {
        let old = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:one\nDTSTART;TZID=America/New_York:20260115T090030\nDURATION:PT1H\nSUMMARY:Hello\nBEGIN:VALARM\nDESCRIPTION:Alarm\nEND:VALARM\nDESCRIPTION:Notes\nEND:VEVENT\nEND:VCALENDAR\n";
        let renamed = edit_ics(old, &json!({"summary":"Revised"})).unwrap();
        assert!(renamed.contains("DTSTART;TZID=America/New_York:20260115T090030\r\nDURATION:PT1H"));
        assert!(!renamed.contains("DTEND"));
        let moved = edit_ics(
            &renamed,
            &json!({"start":{"date":"2026-03-22"},"end":{"date":"2026-03-23"}}),
        )
        .unwrap();
        assert!(
            moved.contains("SUMMARY:Revised")
                && moved.contains("DESCRIPTION:Notes")
                && moved.contains("DESCRIPTION:Alarm")
        );
        assert!(!moved.contains("DURATION:PT1H"));
        assert!(editable_parts(&old.replace("UID:one", "UID:one\nRRULE:FREQ=DAILY")).is_err());
        assert!(derive_end("DTSTART", "20260115T090000", Some("PT9223372036854775807S")).is_none());
        assert!(derive_end("DTSTART", "20260115T090000", Some("P100000000D")).is_none());
    }
    #[test]
    fn dav_data() {
        let b =
            json!({"summary":"Hi\nBye","start":{"date":"2026-03-22"},"end":{"date":"2026-03-23"}});
        let s = ics(&b, "test").unwrap();
        assert_eq!(
            to_event(&s, "key", "etag").unwrap()["summary"],
            b["summary"]
        );
        assert_eq!(
            card("BEGIN:VCARD\nFN:Al\nEMAIL;TYPE=internet:al@example.org\nEND:VCARD")["emailAddresses"]
                [0]["value"],
            "al@example.org"
        )
    }
    #[test]
    fn single_pass_unescape() {
        let original = "C:\\new\\,semi\\;end\nnext";
        assert_eq!(plain(&escaped(original)), original);
        assert_eq!(plain("C:\\\\new"), "C:\\new");
    }
    #[test]
    fn preserves_tzid_and_derives_missing_dtend() {
        let with_tz_and_dur = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:u1\nSUMMARY:Call\nDTSTART;TZID=America/New_York:20260115T090000\nDURATION:PT1H30M\nEND:VEVENT\nEND:VCALENDAR\n";
        let ev = to_event(with_tz_and_dur, "k", "e").unwrap();
        assert_eq!(
            ev["start"],
            json!({"dateTime":"2026-01-15T09:00:00","timeZone":"America/New_York"})
        );
        assert_eq!(
            ev["end"],
            json!({"dateTime":"2026-01-15T10:30:00","timeZone":"America/New_York"})
        );
        assert_eq!(ev["locked"], false);

        let date_only = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:u2\nSUMMARY:Holiday\nDTSTART;VALUE=DATE:20260322\nEND:VEVENT\nEND:VCALENDAR\n";
        let ev2 = to_event(date_only, "k2", "e").unwrap();
        assert_eq!(ev2["start"], json!({"date":"2026-03-22"}));
        assert_eq!(ev2["end"], json!({"date":"2026-03-23"}));

        let instant = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:u3\nSUMMARY:Ping\nDTSTART:20260322T140000Z\nEND:VEVENT\nEND:VCALENDAR\n";
        let ev3 = to_event(instant, "k3", "e").unwrap();
        assert_eq!(ev3["start"], json!({"dateTime":"2026-03-22T14:00:00Z"}));
        assert_eq!(ev3["end"], json!({"dateTime":"2026-03-22T14:00:00Z"}));
    }
    #[test]
    fn expands_recurring_vevents_with_distinct_locked_ids() {
        let expanded = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:series\nRECURRENCE-ID:20260115T140000Z\nDTSTART:20260115T140000Z\nDTEND:20260115T150000Z\nSUMMARY:Standup\nEND:VEVENT\nBEGIN:VEVENT\nUID:series\nRECURRENCE-ID:20260122T140000Z\nDTSTART:20260122T140000Z\nDTEND:20260122T150000Z\nSUMMARY:Standup\nEND:VEVENT\nEND:VCALENDAR\n";
        let items = to_events(expanded, "/cal/series.ics", "e");
        assert_eq!(items.len(), 2);
        assert_ne!(items[0]["id"], items[1]["id"]);
        assert_eq!(items[0]["locked"], true);
        assert_eq!(items[1]["locked"], true);
        for item in &items {
            let decoded = decode(item["id"].as_str().unwrap()).unwrap();
            assert_eq!(decoded.split('\n').next().unwrap(), "/cal/series.ics");
        }
    }
}
