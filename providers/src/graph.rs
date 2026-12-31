//! Outlook mail, contacts and calendar through delegated Microsoft Graph.
//! Remote continuations are data, never an authority for where to send tokens.
use super::*;
use http::Http;
use std::collections::BTreeMap;
const BASE: &str = "https://graph.microsoft.com/v1.0";
const PREFER: &str = "IdType=\"ImmutableId\"";
const FOLDERS: [(&str, &str); 6] = [
    ("inbox", "INBOX"),
    ("sentitems", "SENT"),
    ("drafts", "DRAFT"),
    ("deleteditems", "TRASH"),
    ("junkemail", "SPAM"),
    ("archive", "ARCHIVE"),
];
const FIELDS: &str = "id,conversationId,receivedDateTime,internetMessageId,subject,from,toRecipients,ccRecipients,bodyPreview,parentFolderId,isRead,isDraft,flag,importance,internetMessageHeaders";
fn continuation(url: &str, prefix: &str) -> Result<String> {
    let s = url.strip_prefix(BASE).ok_or(400)?;
    if s.contains(['\\', '\n', '\r', '#'])
        || !s
            .to_ascii_lowercase()
            .starts_with(&prefix.to_ascii_lowercase())
        || s.len() > 3000
    {
        return Err(400);
    }
    Ok(s.to_owned())
}
fn next(data: &V) -> String {
    data["@odata.nextLink"]
        .as_str()
        .map(encode)
        .unwrap_or_default()
}
fn graph_id(id: &str) -> String {
    format!("g{}", encode(id))
}
fn raw(id: &str) -> Result<String> {
    let value = decode(id.strip_prefix('g').ok_or(404)?)?;
    if value.is_empty() || value == "." || value == ".." {
        return Err(400);
    }
    Ok(esc(&value))
}
fn path(id: &str) -> Result<String> {
    Ok(format!("/me/messages/{}", raw(id)?))
}
fn items(v: &V) -> Result<&Vec<V>> {
    v["value"].as_array().ok_or(-1)
}
fn status(v: &V) -> Result<&V> {
    match v["status"].as_i64().unwrap_or(502) {
        200..=299 => Ok(&v["body"]),
        code => Err(code as i32),
    }
}
fn batch_req(method: &str, url: String, body: V) -> V {
    let mut req = json!({"method":method,"url":url,"headers":{"Prefer":PREFER}});
    if !body.is_null() {
        req["body"] = body;
        req["headers"]["Content-Type"] = json!("application/json")
    }
    req
}
struct Graph<'a> {
    http: Http,
    r: &'a Request<'a>,
}
impl Graph<'_> {
    fn call(
        &self,
        method: &str,
        resource: &str,
        data: &[u8],
        mime: &str,
        zone: &str,
    ) -> Result<Vec<u8>> {
        self.r.check()?;
        if !resource.starts_with('/') {
            return Err(400);
        }
        let pref = if zone.is_empty() {
            PREFER.into()
        } else {
            if !zone
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_/ +-:".contains(&b))
            {
                return Err(400);
            }
            format!("{PREFER}, outlook.timezone=\"{zone}\", outlook.body-content-type=\"text\"")
        };
        let etag = if matches!(method, "DELETE" | "PATCH") {
            self.r.etag
        } else {
            ""
        };
        Ok(self
            .http
            .send(
                method,
                &format!("{BASE}{resource}"),
                &[
                    ("Content-Type", mime),
                    ("Prefer", &pref),
                    ("If-Match", etag),
                ],
                data,
            )?
            .data)
    }
    fn json(&self, method: &str, path: &str, data: V, zone: &str) -> Result<V> {
        let body = if data.is_null() { vec![] } else { bytes(data) };
        let out = self.call(method, path, &body, "application/json", zone)?;
        if out.is_empty() {
            Ok(V::Null)
        } else {
            json_body(&out)
        }
    }
    fn get(&self, path: &str) -> Result<V> {
        self.json("GET", path, V::Null, "")
    }
    fn batch(&self, mut reqs: Vec<V>) -> Result<Vec<V>> {
        let mut results = vec![];
        for chunk in reqs.chunks_mut(20) {
            for (i, v) in chunk.iter_mut().enumerate() {
                v["id"] = json!(i.to_string());
            }
            let mut answer = self.json("POST", "/$batch", json!({"requests":chunk}), "")?;
            let res = answer["responses"].as_array_mut().ok_or(-1)?;
            res.sort_by_key(|v| text(&v["id"]).parse::<usize>().unwrap_or(99));
            if res.len() != chunk.len()
                || res
                    .iter()
                    .enumerate()
                    .any(|(i, row)| text(&row["id"]) != i.to_string())
            {
                return Err(-1);
            }
            results.append(res)
        }
        Ok(results)
    }
    fn roles(&self) -> Result<BTreeMap<String, String>> {
        let reqs = FOLDERS
            .iter()
            .map(|(f, _)| batch_req("GET", format!("/me/mailFolders/{f}?$select=id"), V::Null))
            .collect();
        let mut out = BTreeMap::new();
        for (res, (_, role)) in self.batch(reqs)?.iter().zip(FOLDERS) {
            let item = match status(res) {
                Ok(v) => v,
                Err(404) => continue,
                Err(e) => return Err(e),
            };
            out.insert(item["id"].as_str().ok_or(-1)?.to_string(), role.to_owned());
        }
        Ok(out)
    }
    fn profile(&self) -> Result<V> {
        let me = self.get("/me?$select=id,displayName,mail,userPrincipalName")?;
        let email = me["mail"]
            .as_str()
            .filter(|v| !v.is_empty())
            .or(me["userPrincipalName"].as_str())
            .ok_or(401)?;
        let sub = me["id"].as_str().filter(|s| !s.is_empty()).ok_or(401)?;
        Ok(
            json!({"email":email,"emailAddress":email,"name":me["displayName"],"sub":format!("ms:{sub}"),
          "email_verified":true,"historyId":start_cursor()}),
        )
    }
    fn listing(&self) -> Result<V> {
        let r = self.r;
        let page = r.param("pageToken");
        let draft = r.path == "drafts";
        let target = if !r.param("term").is_empty() {
            ""
        } else if draft {
            "drafts"
        } else {
            match folder(&r.param("q")) {
                "INBOX" => "inbox",
                "TRASH" => "deleteditems",
                "SPAM" => "junkemail",
                "SENT" => "sentitems",
                _ => "",
            }
        };
        let base = if target.is_empty() {
            "/me/messages".into()
        } else {
            format!("/me/mailFolders/{target}/messages")
        };
        let search = r.param("term");
        let url = if page.is_empty() && !search.is_empty() {
            let terms = search.replace(['"', '\r', '\n'], " ");
            let filter = if r.param("unread") == "1" {
                " AND isread:false"
            } else {
                ""
            };
            format!(
                "/me/messages?$select=id&$top={}&$search={}",
                r.page_size(),
                esc(&format!("\"{terms}{filter}\""))
            )
        } else if page.is_empty() {
            format!(
                "{base}?$select=id&$top={}&$orderby=receivedDateTime%20desc",
                r.page_size()
            )
        } else {
            continuation(&decode(&page)?, &format!("{base}?"))?
        };
        let data = self.get(&url)?;
        let mut rows = vec![];
        for m in items(&data)? {
            let id = graph_id(m["id"].as_str().ok_or(-1)?);
            rows.push(if draft {
                json!({"id":id,"message":{"id":id}})
            } else {
                json!({"id":id})
            })
        }
        Ok(
            json!({(if draft{"drafts"}else{"messages"}):rows,"resultSizeEstimate":rows.len(),"nextPageToken":next(&data)}),
        )
    }
    fn history(&self) -> Result<V> {
        let r = self.r;
        let old = r.param("startHistoryId");
        let page = r.param("pageToken");
        let cursor = if page.is_empty() { old.clone() } else { page };
        let prefix = "/me/mailFolders/inbox/messages/delta?";
        let resource = if let Some(date) = cursor.strip_prefix("since_") {
            let stamp =
                chrono::DateTime::from_timestamp(date.parse().map_err(|_| 404)?, 0).ok_or(404)?;
            format!(
                "{prefix}$select=id,receivedDateTime&$filter=receivedDateTime%20ge%20{}",
                stamp.format("%Y-%m-%dT%H:%M:%SZ")
            )
        } else {
            continuation(&decode(&cursor)?, prefix)?
        };
        let data = self
            .get(&resource)
            .map_err(|c| if c == 410 { 404 } else { c })?;
        let mut changes = vec![];
        for v in items(&data)? {
            // A move out of Inbox still has the same immutable ID. Refetch it
            // to get the new folder, letting a real 404 retire the message.
            changes.push(json!({"message":{"id":graph_id(v["id"].as_str().ok_or(-1)?)}}));
        }
        let delta = data["@odata.deltaLink"]
            .as_str()
            .map(encode)
            .unwrap_or_default();
        Ok(
            json!({"historyId":delta,"nextPageToken":next(&data),"history":[{"messagesAdded":changes}]}),
        )
    }
    fn messages(&self, ids: &[(&str, bool)], attachment: Option<&str>) -> Result<Vec<Result<V>>> {
        let roles = self.roles()?;
        let mut reqs = vec![];
        for (id, _) in ids {
            reqs.push(batch_req(
                "GET",
                format!("{}?$select={FIELDS}", path(id)?),
                V::Null,
            ))
        }
        let replies = self.batch(reqs)?;
        let mut results = vec![];
        for ((id, full), reply) in ids.iter().zip(replies) {
            let m = match status(&reply) {
                Ok(m) => m,
                Err(c) => {
                    results.push(Err(c));
                    continue;
                }
            };
            if graph_id(text(&m["id"])) != *id {
                return Err(409);
            }
            let labels = labels(m, &roles);
            let mut row = if *full {
                let data = self.call("GET", &format!("{}/$value", path(id)?), &[], "", "")?;
                mime::message(id, &data, labels, true, attachment)?
            } else {
                let headers = m["internetMessageHeaders"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter(|h| {
                        !matches!(
                            text(&h["name"]).to_ascii_lowercase().as_str(),
                            "authentication-results" | "dkim-signature"
                        )
                    })
                    .collect::<Vec<_>>();
                json!({"id":id,"labelIds":labels,"payload":{"headers":headers},"snippet":m["bodyPreview"]})
            };
            if attachment.is_none() {
                row["threadId"] = json!(graph_id(text(&m["conversationId"])));
                if let Ok(date) = chrono::DateTime::parse_from_rfc3339(text(&m["receivedDateTime"]))
                {
                    row["internalDate"] = json!(date.timestamp_millis().to_string())
                }
            }
            results.push(Ok(row));
        }
        Ok(results)
    }
    fn change(&self, ids: &[&str], path_name: &str) -> Result<V> {
        let b = if self.r.body.is_empty() {
            V::Null
        } else {
            json_body(self.r.body)?
        };
        let mut reqs = vec![];
        for id in ids {
            reqs.push(mutation(&path(id)?, path_name, &b)?)
        }
        let mut confirmed = vec![];
        let mut failed = None;
        for (chunk_ids, chunk_reqs) in ids.chunks(20).zip(reqs.chunks(20)) {
            match self.batch(chunk_reqs.to_vec()) {
                Ok(responses) => {
                    for (&id, res) in chunk_ids.iter().zip(responses.iter()) {
                        match status(res) {
                            Ok(_) => confirmed.push(id),
                            Err(code) => {
                                if failed.is_none() {
                                    failed = Some(code);
                                }
                            }
                        }
                    }
                    if failed.is_some() {
                        break;
                    }
                }
                Err(code) => {
                    failed = Some(code);
                    break;
                }
            }
        }
        if let Some(code) = failed {
            if !confirmed.is_empty() {
                self.r.set_partial(json!({"confirmed": confirmed}));
            }
            return Err(code);
        }
        Ok(json!({"confirmed": confirmed}))
    }
    fn attach(&self, id: &str, name: &str, file: &[u8]) -> Result<()> {
        let resource = format!("{}/attachments", path(id)?);
        if file.len() < 3 * 1024 * 1024 {
            self.json(
                "POST",
                &resource,
                json!({"@odata.type":"#microsoft.graph.fileAttachment",
                "name":name,"contentBytes":B64.encode(file)}),
                "",
            )?;
            return Ok(());
        }
        let session = self.json(
            "POST",
            &format!("{resource}/createUploadSession"),
            json!({"AttachmentItem":{"attachmentType":"file","name":name,"size":file.len()}}),
            "",
        )?;
        let url = session["uploadUrl"].as_str().ok_or(-1)?;
        if !allowed_upload(url) {
            return Err(400);
        }
        // A pre-authorized upload URL must never receive the Graph bearer.
        let upload = Http::new(String::new());
        let mut start = 0;
        for chunk in file.chunks(10 * 320 * 1024) {
            self.r.check()?;
            let end = start + chunk.len();
            let range = format!("bytes {}-{}/{}", start, end - 1, file.len());
            let response = upload.send(
                "PUT",
                url,
                &[
                    ("Content-Type", "application/octet-stream"),
                    ("Content-Range", &range),
                ],
                chunk,
            )?;
            if end == file.len() {
                if response.status != 201 {
                    return Err(409);
                }
            } else {
                let next = json_body(&response.data)?;
                let expected = text(&next["nextExpectedRanges"][0]).trim_end_matches('-');
                if expected.parse::<usize>().ok() != Some(end) {
                    return Err(409);
                }
            }
            start = end;
        }
        Ok(())
    }
    fn deliver(&self) -> Result<V> {
        let (meta, m) = mime::outgoing(self.r.body)?;
        let sent = self.r.path.ends_with("/send");
        let old = self
            .r
            .path
            .strip_prefix("drafts/")
            .filter(|p| *p != "send")
            .unwrap_or(text(&meta["id"]));
        // Creating a MIME draft first lets us retain its immutable ID after send.
        let source = if m.len() >= 3_000_000 {
            let input = std::str::from_utf8(&m).map_err(|_| 400)?;
            let (prefix,parts)=input.split_once("Content-Type: multipart/mixed; boundary=\"bloodmail_part_01\"\r\n\r\n--bloodmail_part_01\r\n").ok_or(413)?;
            let (body, _) = parts.split_once("\r\n--bloodmail_part_01\r\n").ok_or(413)?;
            Some(format!("{prefix}{body}"))
        } else {
            None
        };
        let payload = B64.encode(source.as_ref().map(|s| s.as_bytes()).unwrap_or(&m));
        if payload.len() > 4 * 1024 * 1024 {
            return Err(413);
        }
        let draft =
            json_body(&self.call("POST", "/me/messages", payload.as_bytes(), "text/plain", "")?)?;
        let id = graph_id(draft["id"].as_str().ok_or(-1)?);
        if source.is_some() {
            let attached = (|| -> Result<()> {
                let parsed = mail_parser::MessageParser::new().parse(&m).ok_or(400)?;
                if parsed.attachments().len() == 0 {
                    return Err(400);
                }
                for part in parsed.attachments() {
                    let name = part.attachment_name().unwrap_or("Attachment");
                    self.attach(&id, name, &part.decoded())?;
                }
                Ok(())
            })();
            if let Err(code) = attached {
                if let Ok(url) = path(&id) {
                    let _ = self
                        .http
                        .send("DELETE", &format!("{BASE}{url}"), &[("If-Match", "")], &[]);
                }
                return Err(code);
            }
        }
        if sent {
            self.json("POST", &format!("{}/send", path(&id)?), V::Null, "")?;
        }
        if !old.is_empty()
            && old != id
            && let Ok(url) = path(old)
            && let Ok(item) = self.get(&format!("{url}?$select=isDraft"))
            && item["isDraft"] == true
        {
            let _ = self.json("DELETE", &url, V::Null, "");
        }
        Ok(json!({"id":id,"threadId":graph_id(text(&draft["conversationId"])),"message":{"id":id}}))
    }
}
fn allowed_upload(url: &str) -> bool {
    let Some((host, _)) = url.strip_prefix("https://").and_then(|u| u.split_once('/')) else {
        return false;
    };
    matches!(
        host,
        "outlook.office.com"
            | "outlook.office365.com"
            | "outlook.live.com"
            | "outlook-dod.office365.us"
            | "outlook.office365.us"
    ) && !url.contains(['\\', '\r', '\n', '#'])
}
fn start_cursor() -> String {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    format!("since_{}", now.saturating_sub(60))
}
fn labels(m: &V, roles: &BTreeMap<String, String>) -> Vec<String> {
    let mut out = vec![];
    if let Some(parent) = m["parentFolderId"].as_str() {
        match roles.get(parent) {
            Some(role) if role == "ARCHIVE" => (),
            Some(role) => out.push(role.clone()),
            None => out.push(graph_id(parent)),
        }
    }
    if m["isRead"] == false {
        out.push("UNREAD".into())
    }
    if m["flag"]["flagStatus"] == "flagged" {
        out.push("STARRED".into())
    }
    if m["importance"] == "high" {
        out.push("IMPORTANT".into())
    }
    if m["isDraft"] == true && !out.iter().any(|v| v == "DRAFT") {
        out.push("DRAFT".into())
    }
    out
}
fn mutation(path: &str, route: &str, b: &V) -> Result<V> {
    let has = |k: &str, v: &str| b[k].as_array().is_some_and(|a| a.iter().any(|s| s == v));
    let target = if route.ends_with("/trash") {
        "deleteditems"
    } else if route.ends_with("/untrash") || has("addLabelIds", "INBOX") {
        "inbox"
    } else if has("addLabelIds", "SPAM") {
        "junkemail"
    } else if has("removeLabelIds", "INBOX") {
        "archive"
    } else {
        ""
    };
    let label = b["addLabelIds"]
        .as_array()
        .and_then(|v| v.iter().find_map(|s| text(s).strip_prefix('g')));
    if !target.is_empty() || label.is_some() {
        let folder = if let Some(name) = label {
            decode(name)?
        } else {
            target.to_string()
        };
        return Ok(batch_req(
            "POST",
            format!("{path}/move"),
            json!({"destinationId":folder}),
        ));
    }
    let mut data = json!({});
    for role in ["UNREAD", "STARRED", "IMPORTANT"] {
        let add = has("addLabelIds", role);
        if !add && !has("removeLabelIds", role) {
            continue;
        }
        match role {
            "UNREAD" => data["isRead"] = json!(!add),
            "STARRED" => data["flag"] = json!({"flagStatus":if add{"flagged"}else{"notFlagged"}}),
            _ => data["importance"] = json!(if add { "high" } else { "normal" }),
        }
    }
    if data == json!({}) {
        return Err(400);
    }
    Ok(batch_req("PATCH", path.to_string(), data))
}

fn event(x: &V, me: &str) -> V {
    let dt = |k: &str| {
        let s = text(&x[k]["dateTime"]);
        if x["isAllDay"] == true {
            json!({"date":s.get(..10)})
        } else {
            json!({"dateTime":s,"timeZone":x[k]["timeZone"]})
        }
    };
    let mut guests = vec![];
    for a in x["attendees"].as_array().into_iter().flatten() {
        let email = text(&a["emailAddress"]["address"]);
        let mine = email.eq_ignore_ascii_case(me);
        let response = if mine {
            &x["responseStatus"]
        } else {
            &a["status"]
        };
        let state = match text(&response["response"]) {
            "accepted" => "accepted",
            "declined" => "declined",
            "tentativelyAccepted" => "tentative",
            _ => "needsAction",
        };
        guests.push(json!({"email":email,"displayName":a["emailAddress"]["name"],"responseStatus":state,"self":mine}))
    }
    let alerts = if x["isReminderOn"] == true {
        vec![json!({"method":"popup","minutes":x["reminderMinutesBeforeStart"]})]
    } else {
        vec![]
    };
    json!({"id":graph_id(text(&x["id"])),"summary":x["subject"],"iCalUID":x["iCalUId"],"etag":x["@odata.etag"],
        "htmlLink":x["webLink"],"description":x["body"]["content"],"location":x["location"]["displayName"],
        "start":dt("start"),"end":dt("end"),"hangoutLink":x["onlineMeeting"]["joinUrl"],"recurringEventId":x["seriesMasterId"],
        "organizer":{"email":x["organizer"]["emailAddress"]["address"],"self":x["isOrganizer"]},"attendees":guests,
        "transparency":if x["showAs"]=="free"{"transparent"}else{"opaque"},"visibility":x["sensitivity"],
        "reminders":{"useDefault":false,"overrides":alerts},"status":if x["isCancelled"]==true{"cancelled"}else{"confirmed"}})
}
fn event_body(b: &V) -> Result<V> {
    let all = b["start"]["date"].is_string();
    let mut data = json!({"subject":b["summary"],"location":{"displayName":b["location"]},
        "body":{"contentType":"text","content":b["description"]},"isAllDay":all});
    for k in ["start", "end"] {
        data[k] = if all {
            json!({"dateTime":format!("{}T00:00:00",b[k]["date"].as_str().ok_or(400)?),"timeZone":"UTC"})
        } else {
            json!({"dateTime":b[k]["dateTime"],"timeZone":b[k]["timeZone"]})
        };
    }
    if let Some(guests) = b["attendees"].as_array() {
        data["attendees"] = V::Array(
            guests
                .iter()
                .map(|a| json!({"emailAddress":{"address":a["email"]},"type":"required"}))
                .collect(),
        );
    }
    if let Some(t) = b["reminders"]["overrides"].as_array() {
        data["isReminderOn"] = json!(!t.is_empty());
        if let Some(m) = t.first() {
            data["reminderMinutesBeforeStart"] = m["minutes"].clone()
        }
    }
    if let Some(rule) = b["recurrence"][0].as_str() {
        let start = chrono::NaiveDate::parse_from_str(
            text(&data["start"]["dateTime"]).get(..10).ok_or(400)?,
            "%Y-%m-%d",
        )
        .map_err(|_| 400)?;
        let freq = rule.strip_prefix("RRULE:FREQ=").ok_or(400)?;
        let mut pattern = json!({"interval":1});
        use chrono::Datelike;
        pattern["type"] = match freq {
            "DAILY" => json!("daily"),
            "WEEKLY" => {
                pattern["daysOfWeek"] = json!([start.format("%A").to_string().to_lowercase()]);
                json!("weekly")
            }
            "MONTHLY" => {
                pattern["dayOfMonth"] = json!(start.day());
                json!("absoluteMonthly")
            }
            "YEARLY" => {
                pattern["dayOfMonth"] = json!(start.day());
                pattern["month"] = json!(start.month());
                json!("absoluteYearly")
            }
            _ => return Err(400),
        };
        data["recurrence"] =
            json!({"pattern":pattern,"range":{"type":"noEnd","startDate":start.to_string()}});
    }
    Ok(data)
}
impl Graph<'_> {
    fn calendar(&self) -> Result<V> {
        let r = self.r;
        let page = r.param("pageToken");
        let zone = r.param("timeZone");
        if r.path == "users/me/calendarList" {
            let url = if page.is_empty() {
                "/me/calendars?$top=100".into()
            } else {
                continuation(&decode(&page)?, "/me/calendars?")?
            };
            let data = self.get(&url)?;
            let list = items(&data)?
                .iter()
                .map(|c| {
                    json!({"id":graph_id(text(&c["id"])),"summary":c["name"],
                "backgroundColor":c["hexColor"],"primary":c["isDefaultCalendar"],"selected":true,
                "accessRole":if c["canEdit"]==true{"writer"}else{"reader"}})
                })
                .collect::<Vec<_>>();
            return Ok(json!({"items":list,"nextPageToken":next(&data)}));
        }
        let fields = r.path.split('/').collect::<Vec<_>>();
        if fields.len() < 3 || fields[2] != "events" {
            return Err(400);
        }
        let base = format!("/me/calendars/{}", raw(fields[1])?);
        let me = text(&r.cfg["address"]);
        if fields.len() == 3 && r.method == "GET" {
            let prefix = format!("{base}/calendarView?");
            let url = if page.is_empty() {
                format!(
                    "{prefix}startDateTime={}&endDateTime={}&$top=150",
                    esc(&r.param("timeMin")),
                    esc(&r.param("timeMax"))
                )
            } else {
                continuation(&decode(&page)?, &prefix)?
            };
            let data = self.json("GET", &url, V::Null, &zone)?;
            return Ok(
                json!({"items":items(&data)?.iter().map(|v|event(v,me)).collect::<Vec<_>>(),"nextPageToken":next(&data)}),
            );
        }
        let mut url = format!("{base}/events");
        if let Some(id) = fields.get(3) {
            url.push('/');
            url.push_str(&raw(id)?);
        }
        if r.method == "DELETE" {
            return self.json("DELETE", &url, V::Null, "");
        }
        if r.method == "GET" {
            return Ok(event(&self.get(&url)?, me));
        }
        let b = json_body(r.body)?;
        if b["attendeesOmitted"] == true {
            let action = match text(&b["attendees"][0]["responseStatus"]) {
                "accepted" => "accept",
                "declined" => "decline",
                "tentative" => "tentativelyAccept",
                _ => return Err(400),
            };
            self.json(
                "POST",
                &format!("{url}/{action}"),
                json!({"sendResponse":true}),
                "",
            )?;
            return Ok(json!({}));
        }
        let event_data = event_body(&b)?;
        let zone = text(&event_data["start"]["timeZone"]).to_owned();
        Ok(event(&self.json(r.method, &url, event_data, &zone)?, me))
    }
    fn contacts(&self) -> Result<V> {
        let page = self.r.param("pageToken");
        let url = if page.is_empty() {
            "/me/contacts?$top=500&$select=displayName,emailAddresses".into()
        } else {
            continuation(&decode(&page)?, "/me/contacts?")?
        };
        let data = self.get(&url)?;
        let rows = items(&data)?
            .iter()
            .map(|c| {
                let addresses = c["emailAddresses"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .map(|e| json!({"value":e["address"]}))
                    .collect::<Vec<_>>();
                json!({"names":[{"displayName":c["displayName"]}],"emailAddresses":addresses})
            })
            .collect::<Vec<_>>();
        Ok(json!({"connections":rows,"nextPageToken":next(&data)}))
    }
}
pub fn run(r: &Request) -> Result<Vec<u8>> {
    if r.path == "token" {
        return Ok(Http::new(String::new())
            .send(
                "POST",
                TOKEN,
                &[("Content-Type", "application/x-www-form-urlencoded")],
                r.body,
            )?
            .data);
    }
    if r.secret.is_empty() {
        return Err(401);
    }
    let g = Graph {
        http: Http::new(format!("Bearer {}", r.secret)),
        r,
    };
    let v = match r.path {
        "profile" | "identity" => g.profile()?,
        "contacts" => g.contacts()?,
        "history" => g.history()?,
        "labels/INBOX" => {
            json!({"messagesUnread":g.get("/me/mailFolders/inbox?$select=unreadItemCount")?["unreadItemCount"]})
        }
        "labels" if r.method == "GET" => {
            let roles = g.roles()?;
            let mut rows = vec![];
            let mut seen = std::collections::BTreeSet::new();
            let mut queue = std::collections::VecDeque::new();
            queue.push_back((
                "/me/mailFolders?$top=250&$select=id,displayName,childFolderCount".to_owned(),
                String::new(),
            ));
            while let Some((mut url, prefix)) = queue.pop_front() {
                for _ in 0..50 {
                    let page = g.get(&url)?;
                    for v in items(&page)? {
                        let id = text(&v["id"]);
                        if id.is_empty() || !seen.insert(id.to_owned()) {
                            continue;
                        }
                        let display = text(&v["displayName"]);
                        let full = if prefix.is_empty() {
                            display.to_owned()
                        } else {
                            format!("{prefix}/{display}")
                        };
                        if !roles.contains_key(id) {
                            rows.push(json!({"id":graph_id(id),"name":full,"type":"user"}));
                        }
                        if v["childFolderCount"].as_i64().unwrap_or(0) > 0 && seen.len() < 1000 {
                            queue.push_back((
                                format!(
                                    "/me/mailFolders/{}/childFolders?$top=250&$select=id,displayName,childFolderCount",
                                    esc(id)
                                ),
                                full,
                            ));
                        }
                    }
                    let Some(link) = page["@odata.nextLink"].as_str() else {
                        break;
                    };
                    url = continuation(link, "/me/mailFolders")?;
                }
            }
            json!({"labels":rows})
        }
        "messages" | "drafts" if r.method == "GET" => g.listing()?,
        "batch" => return batch_output(g.messages(&batch_input(r.body)?, None)?),
        "messages/batchModify" => {
            let b = json_body(r.body)?;
            let ids = b["ids"]
                .as_array()
                .ok_or(400)?
                .iter()
                .map(text)
                .collect::<Vec<_>>();
            g.change(&ids, r.path)?
        }
        route if r.method == "DELETE" && !route.starts_with("calendars/") => {
            let (role, id) = cleanup_target(route, &r.param("folder"))?;
            let (folder, _) = FOLDERS.iter().find(|(_, name)| *name == role).ok_or(400)?;
            let url = format!("/me/mailFolders/{folder}/messages/{}", raw(&id)?);
            if role == "DRAFT" {
                if g.get(&format!("{url}?$select=isDraft"))?["isDraft"] != true {
                    return Err(409);
                }
                g.json("DELETE", &url, V::Null, "")?
            } else {
                g.json("POST", &format!("{url}/permanentDelete"), V::Null, "")?
            }
        }
        "messages/send" | "drafts/send" | "drafts" => g.deliver()?,
        path if path.starts_with("drafts/") && r.method == "PUT" => g.deliver()?,
        path if path.starts_with("calendars/") || path == "users/me/calendarList" => {
            g.calendar()?
        }
        path if path.starts_with("messages/") => {
            let fields = path.split('/').collect::<Vec<_>>();
            let id = fields[1];
            if r.method == "GET" {
                let attachment = fields.get(3).copied();
                g.messages(
                    &[(id, r.param("format") == "full" || attachment.is_some())],
                    attachment,
                )?
                .pop()
                .ok_or(404)??
            } else {
                g.change(&[id], path)?
            }
        }
        path if path.starts_with("threads/") => {
            let conversation = decode(path[8..].strip_prefix('g').ok_or(404)?)?;
            let q = esc(&format!(
                "conversationId eq '{}'",
                conversation.replace('\'', "''")
            ));
            let mut ids = vec![];
            let mut url = format!("/me/messages?$filter={q}&$select=id&$top=50");
            for _ in 0..50 {
                let rows = g.get(&url)?;
                for m in items(&rows)? {
                    let id = text(&m["id"]);
                    if !id.is_empty() {
                        ids.push(graph_id(id));
                    }
                }
                let Some(link) = rows["@odata.nextLink"].as_str() else {
                    break;
                };
                url = continuation(link, "/me/messages?")?;
            }
            let refs = ids.iter().map(|i| (i.as_str(), false)).collect::<Vec<_>>();
            json!({"messages":g.messages(&refs,None)?.into_iter().collect::<Result<Vec<_>>>()?})
        }
        _ => return Err(400),
    };
    Ok(bytes(v))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn no_redirected_credentials() {
        for u in [
            "http://graph.microsoft.com/v1.0/me/messages?",
            "https://graph.microsoft.com.bad/v1.0/me/messages?",
            "https://elsewhere.test/me/messages?",
            "https://graph.microsoft.com/v1.0/me/calendar?",
        ] {
            assert!(continuation(u, "/me/messages?").is_err())
        }
        assert_eq!(
            continuation(&format!("{BASE}/me/messages?$skip=30"), "/me/messages?").unwrap(),
            "/me/messages?$skip=30"
        );
        assert_eq!(raw(&graph_id("a+/=")).unwrap(), "a%2B%2F%3D");
    }
    #[test]
    fn upload_endpoints_and_bulk_failures() {
        assert!(allowed_upload(
            "https://outlook.office.com/api/attachment?token=sample"
        ));
        for url in [
            "https://outlook.office.com.example.org/control",
            "http://outlook.office.com/path",
            "https://outlook.office.com@other.test/path",
        ] {
            assert!(!allowed_upload(url));
        }
        assert_eq!(status(&json!({"status":429})), Err(429));
        assert_eq!(status(&json!({"status":401})), Err(401));
    }
    #[test]
    fn mail_actions() {
        let b = json!({"removeLabelIds":["UNREAD"]});
        assert_eq!(
            mutation("/a", "modify", &b).unwrap()["body"]["isRead"],
            true
        );
        assert_eq!(
            mutation("/a", "messages/x/trash", &V::Null).unwrap()["body"]["destinationId"],
            "deleteditems"
        );
    }
    #[test]
    fn calendar_roundtrip() {
        let b = json!({"summary":"One","start":{"date":"2026-03-22"},"end":{"date":"2026-03-23"},"recurrence":["RRULE:FREQ=WEEKLY"]});
        let e = event_body(&b).unwrap();
        assert_eq!(e["recurrence"]["pattern"]["daysOfWeek"][0], "sunday");
        assert_eq!(event(&e, "")["end"]["date"], "2026-03-23")
    }
}
