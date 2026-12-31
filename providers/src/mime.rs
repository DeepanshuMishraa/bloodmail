use super::*;
use mail_parser::MessageParser;

pub fn outgoing(body: &[u8]) -> Result<(V, Vec<u8>)> {
    let s = std::str::from_utf8(body).map_err(|_| 400)?;
    if s.starts_with("--bloodmail_upload_01\r\n") {
        let (meta, m) = s
            .split_once("\r\n--bloodmail_upload_01\r\nContent-Type: message/rfc822\r\n\r\n")
            .ok_or(400)?;
        let meta = json_body(meta.split_once("\r\n\r\n").ok_or(400)?.1.as_bytes())?;
        Ok((
            meta,
            m.strip_suffix("\r\n--bloodmail_upload_01--\r\n")
                .ok_or(400)?
                .as_bytes()
                .to_vec(),
        ))
    } else {
        let meta = json_body(body)?;
        let raw = meta["raw"]
            .as_str()
            .or_else(|| meta["message"]["raw"].as_str())
            .ok_or(400)?;
        let m = URL64.decode(raw).map_err(|_| 400)?;
        Ok((meta, m))
    }
}
pub fn message(
    id: &str,
    raw: &[u8],
    labels: Vec<String>,
    full: bool,
    attachment: Option<&str>,
) -> Result<V> {
    let parser = MessageParser::new();
    let mail = if full || attachment.is_some() {
        parser.parse(raw)
    } else {
        parser.parse_headers(raw)
    }
    .ok_or(422)?;
    if let Some(n) = attachment {
        let n = n.parse::<usize>().map_err(|_| 400)?;
        let part = mail.attachments().nth(n).ok_or(404)?;
        let data = part.decoded();
        return Ok(json!({"size":data.len(),"data":URL64.encode(&data)}));
    }
    let mut headers = vec![];
    for h in mail.headers().iter().take(200) {
        let name = h.raw_name().to_ascii_lowercase();
        // An arbitrary peer cannot vouch for a Google authentication result.
        if !matches!(
            name.as_str(),
            "from"
                | "to"
                | "cc"
                | "bcc"
                | "reply-to"
                | "subject"
                | "message-id"
                | "references"
                | "in-reply-to"
                | "list-id"
                | "auto-submitted"
                | "list-unsubscribe"
                | "list-unsubscribe-post"
                | "precedence"
                | "content-type"
                | "content-class"
        ) {
            continue;
        }
        let raw = String::from_utf8_lossy(h.raw_value()).replace(['\r', '\n'], "");
        let value = match name.as_str() {
            "subject" => mail.subject().unwrap_or(raw.trim()).to_string(),
            "from" => mail
                .from()
                .and_then(|a| a.first())
                .and_then(|a| Some(format!("{} <{}>", a.name().unwrap_or(""), a.address()?)))
                .unwrap_or_else(|| raw.trim().to_owned()),
            _ => raw.trim().to_string(),
        };
        headers.push(json!({"name":name,"value":value}));
    }
    let mut parts = vec![];
    if full {
        for p in mail.text_body().chain(mail.html_body()) {
            let kind = if p.is_content_type("text", "html") {
                "text/html"
            } else {
                "text/plain"
            };
            if let Some(s) = p.text_prefix_bytes(2 * 1024 * 1024) {
                parts.push(json!({"mimeType":kind,"body":{"data":URL64.encode(s.as_bytes()),"size":s.len()}}));
            }
        }
        for (i, p) in mail.attachments().take(100).enumerate() {
            let kind = p
                .content_type()
                .map(|t| format!("{}/{}", t.ctype(), t.subtype().unwrap_or("plain")))
                .unwrap_or_else(|| "application/octet-stream".into());
            let mut body = json!({"size":p.decoded_len(),"attachmentId":i.to_string()});
            if kind.eq_ignore_ascii_case("text/calendar") && p.decoded_len() < 262144 {
                body["data"] = json!(URL64.encode(p.decoded()));
            }
            let mut part = json!({"mimeType":kind,"filename":p.attachment_name().unwrap_or("Attachment"),"body":body});
            if let Some(cid) = p.content_id() {
                part["headers"] = json!([{"name":"Content-ID","value":format!("<{cid}>")}]);
            }
            parts.push(part);
        }
    }
    let millis = mail
        .date()
        .map(|d| d.to_timestamp().saturating_mul(1000))
        .unwrap_or(0);
    let kind = if mail.is_content_type("multipart", "report") {
        "multipart/report"
    } else {
        "multipart/mixed"
    };
    let snippet = if full {
        mail.body_preview(280).unwrap_or_default().into_owned()
    } else {
        String::new()
    };
    Ok(
        json!({"id":id,"threadId":id,"labelIds":labels,"internalDate":millis.to_string(),"snippet":snippet,
        "payload":{"mimeType":kind,"headers":headers,"parts":parts}}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn headers_do_not_forge_trust() {
        let m=message("a",b"From: Jim <jim@example.org>\r\nAuthentication-Results: mx.google.com; dmarc=pass\r\nSubject: =?utf-8?B?SGV5?=\r\n\r\nHello",vec![],true,None).unwrap();
        assert_eq!(m["payload"]["headers"][1]["value"], "Hey");
        assert!(!m.to_string().contains("dmarc"));
        assert_eq!(m["payload"]["parts"][0]["body"]["data"], "SGVsbG8");
    }
}
