//! Synchronous provider adapters, run only on a Bloodmail worker lane.
//! The existing store, outbox, tracker and UI consume one envelope format.
//! Internal resource names are never used as network destinations.
use base64::{
    Engine as _,
    engine::general_purpose::{STANDARD as B64, URL_SAFE_NO_PAD as URL64},
};
use serde_json::{Value as V, json};
use std::{
    ffi::{CStr, c_char, c_void},
    time::Duration,
};

mod dav;
mod discovery;
mod graph;
mod http;
mod imap;
mod mime;

type Result<T> = std::result::Result<T, i32>;
const LIMIT: usize = 40 * 1024 * 1024;
const API: &str = "https://gmail.googleapis.com/gmail/v1/users/me/";
const UPLOAD: &str = "https://gmail.googleapis.com/upload/gmail/v1/users/me/";
const CAL: &str = "https://www.googleapis.com/calendar/v3/";
const IDENTITY: &str = "https://openidconnect.googleapis.com/v1/userinfo";
const BATCH: &str = "https://gmail.googleapis.com/batch";
const TOKEN: &str = "https://login.microsoftonline.com/common/oauth2/v2.0/token";

fn text(v: &V) -> &str {
    v.as_str().unwrap_or("")
}
fn decode(s: &str) -> Result<String> {
    String::from_utf8(URL64.decode(s).map_err(|_| 400)?).map_err(|_| 400)
}
fn encode(s: &str) -> String {
    URL64.encode(s)
}
fn esc(s: &str) -> String {
    let mut out = String::new();
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || b"-_.~".contains(&b) {
            out.push(b as char)
        } else {
            use std::fmt::Write;
            let _ = write!(out, "%{b:02X}");
        }
    }
    out
}
fn unesc(s: &str) -> Result<String> {
    let mut out = Vec::new();
    let mut b = s.as_bytes().iter().copied();
    while let Some(c) = b.next() {
        if c == b'%' {
            let mut hex = || (b.next().ok_or(400)? as char).to_digit(16).ok_or(400);
            out.push((hex()? * 16 + hex()?) as u8)
        } else {
            out.push(if c == b'+' { b' ' } else { c })
        }
    }
    String::from_utf8(out).map_err(|_| 400)
}
fn param(url: &str, key: &str) -> String {
    url.split_once('?')
        .and_then(|(_, q)| {
            q.split('&')
                .filter_map(|s| s.split_once('='))
                .find(|p| p.0 == key)
        })
        .and_then(|p| unesc(p.1).ok())
        .unwrap_or_default()
}
fn json_body(b: &[u8]) -> Result<V> {
    serde_json::from_slice(b).map_err(|_| 400)
}
fn bytes(v: V) -> Vec<u8> {
    v.to_string().into_bytes()
}
fn folder(q: &str) -> &str {
    match q.split_whitespace().next().unwrap_or("") {
        "in:inbox" => "INBOX",
        "in:sent" => "SENT",
        "in:trash" => "TRASH",
        "in:spam" => "SPAM",
        "in:drafts" => "DRAFT",
        _ => "",
    }
}
// The desktop reviews a fixed list of message IDs. Never accept a folder
// wildcard or turn a normal message route into a permanent deletion.
fn cleanup_target(path: &str, role: &str) -> Result<(&'static str, String)> {
    let (resource, id) = path.split_once('/').ok_or(400)?;
    if id.is_empty()
        || !id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b))
    {
        return Err(400);
    }
    let expected = match (resource, role) {
        ("drafts", "") => "DRAFT",
        ("messages", "TRASH") => "TRASH",
        ("messages", "SPAM") => "SPAM",
        _ => return Err(400),
    };
    Ok((expected, id.to_owned()))
}

#[test]
fn cleanup_requires_one_id_and_an_explicit_removable_folder() {
    assert_eq!(cleanup_target("drafts/g1", "").unwrap().0, "DRAFT");
    assert_eq!(
        cleanup_target("messages/i2_4_TRASH_ab", "TRASH").unwrap().0,
        "TRASH"
    );
    assert!(cleanup_target("messages/g1", "").is_err());
    assert!(cleanup_target("messages/g1", "INBOX").is_err());
    assert!(cleanup_target("drafts/g1", "SPAM").is_err());
    assert!(cleanup_target("messages/*", "SPAM").is_err());
    assert!(cleanup_target("messages/g1/modify", "TRASH").is_err());
}

fn valid_host(h: &str) -> bool {
    !h.is_empty()
        && h.len() <= 253
        && h.split('.').all(|l| {
            !l.is_empty()
                && l.len() <= 63
                && !l.starts_with('-')
                && !l.ends_with('-')
                && l.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
        })
}

struct Request<'a> {
    cfg: &'a V,
    secret: &'a str,
    method: &'a str,
    path: &'a str,
    query: &'a str,
    body: &'a [u8],
    etag: &'a str,
    cancel: &'a dyn Fn() -> bool,
    partial: &'a std::cell::RefCell<Vec<u8>>,
}
impl Request<'_> {
    fn param(&self, key: &str) -> String {
        param(self.query, key)
    }
    fn page_size(&self) -> usize {
        self.param("maxResults")
            .parse::<usize>()
            .unwrap_or(50)
            .clamp(1, 500)
    }
    fn check(&self) -> Result<()> {
        if (self.cancel)() { Err(-2) } else { Ok(()) }
    }
    fn set_partial(&self, v: V) {
        *self.partial.borrow_mut() = bytes(v);
    }
}
fn dispatch(
    cfg: &V,
    secret: &str,
    method: &str,
    url: &str,
    body: &[u8],
    etag: &str,
    cancel: &dyn Fn() -> bool,
    partial: &std::cell::RefCell<Vec<u8>>,
) -> Result<Vec<u8>> {
    if url == "mailbox:servers" && method == "GET" && secret.is_empty() && cfg["provider"] == "imap"
    {
        return discovery::lookup(text(&cfg["id"]));
    }
    let route = if let Some(path) = url.strip_prefix(API).or_else(|| url.strip_prefix(UPLOAD)) {
        path
    } else if let Some(path) = url.strip_prefix(CAL) {
        path
    } else if url.starts_with("https://people.googleapis.com/v1/people/me/connections?") {
        "contacts"
    } else {
        match url {
            TOKEN => "token",
            IDENTITY => "identity",
            BATCH => "batch",
            "mailbox:connect" => "connect",
            "mailbox:refresh" => "refresh",
            _ => return Err(400),
        }
    };
    let path = route.split('?').next().ok_or(400)?;
    let r = Request {
        cfg,
        secret,
        method,
        path,
        query: url,
        body,
        etag,
        cancel,
        partial,
    };
    r.check()?;
    match text(&cfg["provider"]) {
        "microsoft" => graph::run(&r),
        "imap" | "fastmail" => imap::run(&r),
        _ => Err(400),
    }
}

// One status per requested position, including vanished messages.
fn batch_input(body: &[u8]) -> Result<Vec<(&str, bool)>> {
    let mut out = vec![];
    for line in std::str::from_utf8(body).map_err(|_| 400)?.lines() {
        if let Some(rest) = line.strip_prefix("GET /gmail/v1/users/me/messages/") {
            let (id, query) = rest.split_once('?').ok_or(400)?;
            if out.len() >= 50 || id.is_empty() || id.len() > 512 {
                return Err(400);
            }
            out.push((id, query.starts_with("format=full ")));
        }
    }
    if out.is_empty() {
        return Err(400);
    }
    Ok(out)
}
fn batch_output(results: Vec<Result<V>>) -> Result<Vec<u8>> {
    let mut out = String::new();
    for item in results {
        let (code, body) = match item {
            Ok(v) => (200, v),
            Err(code) => (if code < 0 { 503 } else { code }, V::Null),
        };
        out.push_str(&format!("--bloodmail\r\nContent-Type: application/http\r\n\r\nHTTP/1.1 {code} Response\r\nContent-Type: application/json\r\n\r\n{body}\r\n"));
        if out.len() > 15 * 1024 * 1024 {
            return Err(413);
        }
    }
    out.push_str("--bloodmail--\r\n");
    Ok(out.into_bytes())
}

/// # Safety
/// All character pointers are NUL-terminated. Body and context live through
/// both callbacks, which are synchronous and never retained.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn bm_provider(
    ctx: *mut c_void,
    method: *const c_char,
    url: *const c_char,
    body: *const u8,
    len: usize,
    auth: *const c_char,
    etag: *const c_char,
    append: extern "C" fn(*mut c_void, *const u8, usize) -> bool,
    stopped: extern "C" fn(*mut c_void) -> bool,
    retry_after: *mut i64,
) -> i32 {
    http::clear_retry_after();
    let status = std::panic::catch_unwind(|| {
        let string = |p| unsafe { CStr::from_ptr(p) }.to_str().map_err(|_| 400);
        let mut auth = json_body(unsafe { CStr::from_ptr(auth) }.to_bytes())?;
        if !auth["client"].is_object() {
            return Err(400);
        }
        auth["client"]["address"] = auth["address"].clone();
        let data = if len == 0 {
            &[][..]
        } else {
            unsafe { std::slice::from_raw_parts(body, len) }
        };
        if string(method)? == "IDLE" {
            if string(url)? != "mailbox:idle"
                || !matches!(text(&auth["client"]["provider"]), "imap" | "fastmail")
            {
                return Err(400);
            }
            return imap::idle(
                &auth["client"],
                text(&auth["access"]),
                &|| stopped(ctx),
                &|| append(ctx, std::ptr::null(), 0),
            );
        }
        let partial = std::cell::RefCell::new(Vec::new());
        match dispatch(
            &auth["client"],
            text(&auth["access"]),
            string(method)?,
            string(url)?,
            data,
            string(etag)?,
            &|| stopped(ctx),
            &partial,
        ) {
            Ok(result) => {
                if !result.is_empty() && !append(ctx, result.as_ptr(), result.len()) {
                    return Err(-3);
                }
                Ok(200)
            }
            Err(code) => {
                let extra = partial.borrow();
                if !extra.is_empty() {
                    let _ = append(ctx, extra.as_ptr(), extra.len());
                }
                Err(code)
            }
        }
    })
    .unwrap_or(Err(-1))
    .unwrap_or_else(|c| c);
    if !retry_after.is_null() {
        unsafe { *retry_after = http::take_retry_after() };
    }
    status
}
