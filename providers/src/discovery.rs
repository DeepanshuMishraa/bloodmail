//! Fetch public mail settings only. Sending credentials remains a separate,
//! explicit action after the user can review both hosts and ports.
use super::*;

pub fn lookup(domain: &str) -> Result<Vec<u8>> {
    if !valid_host(domain) || !domain.contains('.') || domain.parse::<std::net::IpAddr>().is_ok() {
        return Err(400);
    }
    let http = http::Http::new(String::new());
    for url in [
        format!("https://autoconfig.{domain}/mail/config-v1.1.xml"),
        format!("https://{domain}/.well-known/autoconfig/mail/config-v1.1.xml"),
    ] {
        if let Ok(resp) = http.send("GET", &url, &[], &[])
            && resp.data.len() <= 256 * 1024
            && let Ok(xml) = std::str::from_utf8(&resp.data)
            && let Ok(v) = parse(xml, domain)
        {
            return Ok(bytes(v));
        }
    }
    Err(404)
}

fn parse(xml: &str, domain: &str) -> Result<V> {
    let doc = roxmltree::Document::parse_with_options(
        xml,
        roxmltree::ParsingOptions {
            nodes_limit: 4000,
            ..Default::default()
        },
    )
    .map_err(|_| 400)?;
    for provider in doc
        .descendants()
        .filter(|n| n.has_tag_name("emailProvider"))
    {
        if !provider.children().any(|n| {
            n.has_tag_name("domain") && n.text().is_some_and(|s| s.eq_ignore_ascii_case(domain))
        }) {
            continue;
        }
        let server = |tag: &str, protocol: &str| {
            provider
                .children()
                .filter(|n| n.has_tag_name(tag) && n.attribute("type") == Some(protocol))
                .find_map(|s| {
                    let get = |k: &str| {
                        s.children()
                            .find(|c| c.has_tag_name(k))?
                            .text()
                            .map(str::trim)
                    };
                    let host = get("hostname")?.replace("%EMAILDOMAIN%", domain);
                    let port = get("port")?.parse::<u16>().ok()?;
                    if !valid_host(&host) || port == 0 {
                        return None;
                    }
                    let upgrade = if protocol == "imap" {
                        port == 143
                    } else {
                        port == 587 || port == 25
                    };
                    if get("socketType")? != if upgrade { "STARTTLS" } else { "SSL" } {
                        return None;
                    }
                    Some(format!("{host}:{port}"))
                })
        };
        if let (Some(incoming), Some(outgoing)) = (
            server("incomingServer", "imap"),
            server("outgoingServer", "smtp"),
        ) {
            return Ok(json!({"incoming":incoming,"outgoing":outgoing}));
        }
    }
    Err(404)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_suggest_encrypted_matching_services() {
        let xml = r#"<clientConfig><emailProvider><domain>studio.test</domain>
          <incomingServer type="imap"><hostname>imap.%EMAILDOMAIN%</hostname><socketType>SSL</socketType><port>993</port></incomingServer>
          <outgoingServer type="smtp"><hostname>smtp.example.test</hostname><socketType>STARTTLS</socketType><port>587</port></outgoingServer>
        </emailProvider></clientConfig>"#;
        let addresses = parse(xml, "studio.test").unwrap();
        assert_eq!(addresses["incoming"], "imap.studio.test:993");
        assert_eq!(addresses["outgoing"], "smtp.example.test:587");
        assert!(parse(xml, "other.test").is_err());
        assert!(parse(&xml.replace("STARTTLS", "plain"), "studio.test").is_err());
        assert!(
            parse(
                &xml.replace("smtp.example.test", "server@other.test"),
                "studio.test"
            )
            .is_err()
        );
        assert!(parse("<bad>", "studio.test").is_err());
    }
}
