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
fn property<'a>(s: &'a str, name: &str) -> Option<&'a str> {
    s.lines()
        .filter_map(|line| line.split_once(':'))
        .find(|(k, _)| {
            k.split(';')
                .next()
                .is_some_and(|p| p.eq_ignore_ascii_case(name))
        })
        .map(|(_, v)| v)
}
fn plain(s: &str) -> String {
    s.replace("\\n", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
}
fn escaped(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('\r', "")
        .replace('\n', "\\n")
        .replace(',', "\\,")
        .replace(';', "\\;")
}
fn time(s: &str) -> Option<V> {
    let d = chrono::NaiveDate::parse_from_str(s.get(..8)?, "%Y%m%d").ok()?;
    if s.len() == 8 {
        return Some(json!({"date":d.to_string()}));
    }
    let t = chrono::NaiveDateTime::parse_from_str(s.trim_end_matches('Z'), "%Y%m%dT%H%M%S").ok()?;
    Some(
        json!({"dateTime":format!("{}{}",t.format("%Y-%m-%dT%H:%M:%S"),if s.ends_with('Z'){"Z"}else{""})}),
    )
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
        format!("DTSTART{}", stamp(&data["start"])?),
        format!("DTEND{}", stamp(&data["end"])?),
        format!("SUMMARY:{}", escaped(text(&data["summary"]))),
        format!("LOCATION:{}", escaped(text(&data["location"]))),
        format!("DESCRIPTION:{}", escaped(text(&data["description"]))),
    ];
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
fn edit_ics(source: &str, data: &V) -> Result<String> {
    let source = source
        .replace("\r\n", "\n")
        .replace("\n ", "")
        .replace("\n\t", "");
    let (before, tail) = source.split_once("BEGIN:VEVENT\n").ok_or(409)?;
    let (original, after) = tail.split_once("END:VEVENT").ok_or(409)?;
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
        .any(|k| property(original, k).is_some())
    {
        return Err(409);
    }
    let uid = property(original, "UID").ok_or(409)?;
    let fresh = ics(data, uid)?;
    let updates = fresh
        .split_once("BEGIN:VEVENT\r\n")
        .and_then(|(_, v)| v.split_once("END:VEVENT"))
        .ok_or(409)?
        .0;
    let (props, alarms) =
        original.split_at(original.find("BEGIN:VALARM").unwrap_or(original.len()));
    let mut out = format!("{before}BEGIN:VEVENT\n");
    for l in props.lines() {
        let key = l
            .split([';', ':'])
            .next()
            .unwrap_or("")
            .to_ascii_uppercase();
        if !matches!(
            key.as_str(),
            "UID"
                | "DTSTAMP"
                | "DTSTART"
                | "DTEND"
                | "DURATION"
                | "SUMMARY"
                | "LOCATION"
                | "DESCRIPTION"
                | "LAST-MODIFIED"
        ) {
            out.push_str(l);
            out.push('\n')
        }
    }
    out.push_str(&updates.replace("\r\n", "\n"));
    out.push_str(alarms);
    out.push_str("END:VEVENT");
    out.push_str(after);
    Ok(out.replace('\n', "\r\n"))
}
fn to_event(s: &str, id: &str, etag: &str) -> Option<V> {
    let v = s.split_once("BEGIN:VEVENT")?.1.split_once("END:VEVENT")?.0;
    let get = |k| plain(property(v, k).unwrap_or(""));
    Some(
        json!({"id":id,"iCalUID":get("UID"),"summary":get("SUMMARY"),"start":time(property(v,"DTSTART")?)?,
        "end":time(property(v,"DTEND")?)?,"location":get("LOCATION"),"description":get("DESCRIPTION"),"etag":etag,
        "locked":!get("ORGANIZER").is_empty()||!get("RRULE").is_empty()||!get("ATTENDEE").is_empty(),
        "status":if get("STATUS")=="CANCELLED"{"cancelled"}else{"confirmed"}}),
    )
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
                r#"<calendar-query xmlns="urn:ietf:params:xml:ns:caldav" xmlns:d="DAV:"><d:prop><d:getetag/><calendar-data/></d:prop><filter><comp-filter name="VCALENDAR"><comp-filter name="VEVENT"><time-range start="{lo}" end="{hi}"/></comp-filter></comp-filter></filter></calendar-query>"#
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
                let key = encode(&href[origin.len()..]);
                if let Some(event) = to_event(&raw, &key, field(item, "getetag")) {
                    rows.push(event)
                }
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
        decode(r.path.strip_prefix("calendars/dav/events/").ok_or(400)?)?
    };
    let target = child(origin, base, &path)?;
    if target == url || (!new && r.etag.is_empty()) {
        return Err(409);
    }
    if r.method == "DELETE" {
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
}
