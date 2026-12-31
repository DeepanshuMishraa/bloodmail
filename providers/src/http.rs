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
                .and_then(|s| s.trim().parse::<i64>().ok())
                .filter(|&n| n > 0)
            {
                RETRY_AFTER.with(|c| c.set(c.get().max(secs.min(86400))));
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
