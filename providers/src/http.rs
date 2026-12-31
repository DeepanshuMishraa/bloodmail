use super::*;
use ureq::{
    Agent,
    tls::{RootCerts, TlsConfig, TlsProvider},
};

pub struct Http {
    pub auth: String,
    agent: Agent,
}
thread_local! {
    static RETRY_AFTER: std::cell::Cell<i64> = const { std::cell::Cell::new(0) };
}

pub fn clear_retry_after() {
    RETRY_AFTER.with(|c| c.set(0));
}

pub fn take_retry_after() -> i64 {
    RETRY_AFTER.with(|c| c.replace(0))
}

fn parse_retry_after(raw: &str) -> Option<i64> {
    let s = raw.trim();
    if let Ok(n) = s.parse::<i64>() {
        return (n > 0).then_some(n.min(86400));
    }
    // RFC 9110 §5.6.7 IMF-fixdate: "Wed, 21 Oct 2026 07:28:00 GMT"
    let parts: Vec<&str> = s.split_whitespace().collect();
    if parts.len() != 6 || parts[5] != "GMT" {
        return None;
    }
    let day: i64 = parts[1].parse().ok()?;
    let month: i64 = match parts[2] {
        "Jan" => 1, "Feb" => 2, "Mar" => 3, "Apr" => 4, "May" => 5, "Jun" => 6,
        "Jul" => 7, "Aug" => 8, "Sep" => 9, "Oct" => 10, "Nov" => 11, "Dec" => 12,
        _ => return None,
    };
    let year: i64 = parts[3].parse().ok()?;
    let mut hms = parts[4].split(':');
    let hour: i64 = hms.next()?.parse().ok()?;
    let min: i64 = hms.next()?.parse().ok()?;
    let sec: i64 = hms.next()?.parse().ok()?;
    if hms.next().is_some() || !(1..=31).contains(&day) || hour > 23 || min > 59 || sec > 59 {
        return None;
    }
    let y = year - i64::from(month <= 2);
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let doy = (153 * (month + if month > 2 { -3 } else { 9 }) + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe - 719468;
    let target = days * 86400 + hour * 3600 + min * 60 + sec;
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .ok()?
        .as_secs() as i64;
    let delta = target - now;
    (delta > 0).then_some(delta.min(86400))
}

pub struct Response {
    pub status: i32,
    pub data: Vec<u8>,
    pub etag: String,
}
impl Http {
    pub fn new(auth: String) -> Self {
        let tls = TlsConfig::builder()
            .provider(TlsProvider::NativeTls)
            .root_certs(RootCerts::PlatformVerifier)
            .build();
        let config = Agent::config_builder()
            .tls_config(tls)
            .https_only(true)
            .max_redirects(0)
            .timeout_global(Some(Duration::from_secs(30)))
            .http_status_as_error(false)
            .allow_non_standard_methods(true)
            .build();
        Self {
            auth,
            agent: config.into(),
        }
    }
    pub fn send(
        &self,
        method: &str,
        url: &str,
        headers: &[(&str, &str)],
        body: &[u8],
    ) -> Result<Response> {
        let mut builder = ureq::http::Request::builder().method(method).uri(url);
        if !self.auth.is_empty() {
            builder = builder.header("Authorization", &self.auth)
        }
        for &(name, val) in headers {
            if !val.is_empty() {
                builder = builder.header(name, val)
            }
        }
        let req = builder.body(body).map_err(|_| 400)?;
        let mut response = self.agent.run(req).map_err(|_| -1)?;
        let code = response.status().as_u16() as i32;
        if !(200..300).contains(&code) {
            if let Some(secs) = response
                .headers()
                .get("retry-after")
                .and_then(|v| v.to_str().ok())
                .and_then(parse_retry_after)
            {
                RETRY_AFTER.with(|c| c.set(c.get().max(secs)));
            }
            return Err(code);
        }
        let etag = response
            .headers()
            .get("etag")
            .and_then(|v| v.to_str().ok())
            .unwrap_or_default()
            .to_owned();
        let data = response
            .body_mut()
            .with_config()
            .limit(if self.auth.is_empty() && method == "GET" {
                262144
            } else {
                LIMIT as u64
            })
            .read_to_vec()
            .map_err(|_| -3)?;
        Ok(Response {
            data,
            etag,
            status: code,
        })
    }
}
