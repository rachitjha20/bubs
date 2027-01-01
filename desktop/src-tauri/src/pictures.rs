//! Pictures with a request and pointing at a page ("show what you mean", Bubs app 2.0.0b49). The page
//! shrinks a picture and sends it here; Rust checks its shape and hands it to the app, which checks the
//! bytes again. Pointing: the app opens the page in a headless browser on this computer and returns a
//! screenshot plus the boxes of what is on it (bubs_core/pointing.py). Pictures come back to the page as
//! data: URLs (its CSP allows images from data: and nothing else outside the app).

use crate::appprojects::call;
use crate::backend::{app_base, client, describe, read_token};
#[allow(unused_imports)]
use crate::backend::clip;
use crate::browsertest::{b64, check_run_id};
use crate::settings::Settings;
use serde_json::{json, Value};
use std::time::Duration;

pub const MAX_PICTURES: usize = 4;
const MAX_B64: usize = 7 * 1024 * 1024;          // 5 MB of picture is about 6.7 MB of base64
const MAX_POINTED: usize = 4096;
const MAX_PICTURE: usize = 5 * 1024 * 1024;

/// The pictures a page sends with a request: at most four, each with base64 data, a short name and,
/// for a pointed-at part, a small object describing it. Anything else is refused here.
pub fn check_pictures(v: &Value) -> Result<Value, String> {
    let list = match v {
        Value::Null => return Ok(Value::Array(vec![])),
        Value::Array(l) => l,
        _ => return Err("The pictures weren't sent the right way.".into()),
    };
    if list.len() > MAX_PICTURES {
        return Err(format!("Up to {MAX_PICTURES} pictures go with one message."));
    }
    let mut out = Vec::with_capacity(list.len());
    for (n, p) in list.iter().enumerate() {
        let data = p["data"].as_str().unwrap_or("");
        let data = data.split_once("base64,").map(|(_, d)| d).unwrap_or(data);
        if data.is_empty() || data.len() > MAX_B64
            || !data.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'+' || c == b'/' || c == b'=') {
            return Err(format!("Picture {} isn't one Bubs can send (too big, or not a picture).", n + 1));
        }
        let name: String = p["name"].as_str().unwrap_or("Picture").chars().filter(|c| !c.is_control()).take(80).collect();
        let mut item = json!({"data": data, "name": if name.trim().is_empty() { "Picture".to_string() } else { name }});
        if let Some(pt) = p.get("pointed").filter(|x| x.is_object()) {
            if serde_json::to_string(pt).map(|s| s.len()).unwrap_or(usize::MAX) > MAX_POINTED {
                return Err("What you pointed at is too long to send.".into());
            }
            item["pointed"] = pt.clone();
        }
        out.push(item);
    }
    Ok(Value::Array(out))
}

/// Can the main AI look at pictures, and the limits the page keeps to.
pub async fn support(s: &Settings) -> Result<Value, String> {
    call(s, "GET", "/api/pictures/support", None, 10).await
}

/// About how many tokens pictures of these sizes cost.
pub async fn estimate(s: &Settings, sizes: &Value) -> Result<Value, String> {
    let sizes: Vec<Value> = sizes.as_array().map(|l| l.iter().take(MAX_PICTURES).map(|x| json!({
        "w": x["w"].as_u64().unwrap_or(0).min(20000), "h": x["h"].as_u64().unwrap_or(0).min(20000)})).collect())
        .unwrap_or_default();
    call(s, "POST", "/api/pictures/estimate", Some(json!({"sizes": sizes})), 10).await
}

/// "files:/path" for a page in the team's folder, or an address on this computer. Other sites never
/// reach the app (it refuses them too).
pub fn check_address(raw: &str) -> Result<String, String> {
    let a = raw.trim();
    if a.is_empty() || a.len() > 2000 || a.chars().any(|c| c.is_control()) {
        return Err("Say which page to point at.".into());
    }
    if let Some(rest) = a.strip_prefix("files:") {
        if rest.split('/').any(|p| p == "..") {
            return Err("That page is outside the team's folder.".into());
        }
        return Ok(format!("files:/{}", rest.trim_start_matches('/')));
    }
    let with = if a.contains("://") { a.to_string() } else { format!("http://{a}") };
    let u = url::Url::parse(&with).map_err(|_| "That isn't an address Bubs can open.".to_string())?;
    let local = matches!(u.host_str(), Some("localhost") | Some("127.0.0.1") | Some("[::1]") | Some("::1"));
    if !matches!(u.scheme(), "http" | "https") || !local {
        return Err("Bubs can point only at pages the team built: its files, or an app on this computer. For any other site, paste a screenshot instead.".into());
    }
    Ok(u.to_string())
}

/// A screenshot of the page with the boxes of what's on it, for the person to point at.
pub async fn snapshot(s: &Settings, address: &str, run: Option<&str>, width: u32, height: u32) -> Result<Value, String> {
    let address = check_address(address)?;
    let run = run.filter(|r| !r.is_empty()).map(check_run_id).transpose()?;
    let v = call(s, "POST", "/api/point", Some(json!({"address": address, "run": run,
        "width": width.clamp(320, 1920), "height": height.clamp(320, 1600)})), 90).await?;
    let img = v["image"].as_str().unwrap_or("");
    if img.is_empty() || img.len() > 12 * 1024 * 1024 || !img.starts_with("iVBORw0KGgo") {
        return Err("Bubs couldn't take a picture of that page.".into());
    }
    Ok(json!({
        "image": format!("data:image/png;base64,{img}"),
        "width": v["width"].as_u64().unwrap_or(0), "height": v["height"].as_u64().unwrap_or(0),
        "page": clip(v["page"].as_str().unwrap_or(""), 300),
        "boxes": v["boxes"].as_array().map(|l| Value::Array(l.iter().take(600).cloned().collect())).unwrap_or(json!([])),
    }))
}

/// The file (and line) a pointed-at part most likely comes from.
pub async fn where_is(s: &Settings, info: &Value, run: Option<&str>) -> Result<Value, String> {
    let run = run.filter(|r| !r.is_empty()).map(check_run_id).transpose()?;
    let mut body = json!({"run": run});
    for k in ["page", "id", "classes", "own", "text"] {
        body[k] = json!(clip(info[k].as_str().unwrap_or(""), 300));
    }
    call(s, "POST", "/api/point/where", Some(body), 30).await
}

/// The names and details of a run's pictures.
pub async fn list(s: &Settings, run: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    call(s, "GET", &format!("/api/runs/{run}/pictures"), None, 10).await
}

/// "1.png" .. "9.webp", as the app names them.
pub fn check_name(raw: &str) -> bool {
    let b = raw.as_bytes();
    b.len() >= 5 && (b'1'..=b'9').contains(&b[0]) && b[1] == b'.'
        && matches!(&raw[2..], "png" | "jpg" | "webp" | "gif")
}

fn kind(bytes: &[u8]) -> Option<&'static str> {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") { return Some("image/png"); }
    if bytes.starts_with(b"\xff\xd8\xff") { return Some("image/jpeg"); }
    if bytes.len() > 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" { return Some("image/webp"); }
    if bytes.starts_with(b"GIF87a") || bytes.starts_with(b"GIF89a") { return Some("image/gif"); }
    None
}

/// One of a run's pictures as a data: URL.
pub async fn picture(s: &Settings, run: &str, name: &str) -> Result<String, String> {
    let run = check_run_id(run)?;
    if !check_name(name) {
        return Err("That isn't one of this chat's pictures.".into());
    }
    let base = app_base(s)?;
    let token = read_token(&s.token_file)?;
    let r = client(Some(Duration::from_secs(15))).get(format!("{base}/api/runs/{run}/pictures/{name}"))
        .header("x-bubs-token", &token).send().await.map_err(|e| describe(&e))?;
    if !r.status().is_success() {
        return Err("Bubs couldn't find that picture.".into());
    }
    let bytes = r.bytes().await.map_err(|e| describe(&e))?;
    match kind(&bytes) {
        Some(k) if bytes.len() <= MAX_PICTURE => Ok(format!("data:{k};base64,{}", b64(&bytes))),
        _ => Err("That file isn't a picture.".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pictures_are_checked_before_they_go_anywhere() {
        assert_eq!(check_pictures(&Value::Null).unwrap(), json!([]));
        let ok = check_pictures(&json!([{"data": "data:image/png;base64,iVBORw0KGgo=", "name": "Screen\u{7}shot",
                                        "pointed": {"tag": "a"}}])).unwrap();
        assert_eq!(ok[0]["data"], "iVBORw0KGgo=");
        assert_eq!(ok[0]["name"], "Screenshot");
        assert_eq!(ok[0]["pointed"]["tag"], "a");
        assert!(check_pictures(&json!([{"data": "a"}, {"data": "a"}, {"data": "a"}, {"data": "a"}, {"data": "a"}])).is_err());
        assert!(check_pictures(&json!([{"data": "<script>"}])).is_err());
        assert!(check_pictures(&json!([{"data": ""}])).is_err());
        assert!(check_pictures(&json!({"data": "a"})).is_err());
        let long = "x".repeat(5000);
        assert!(check_pictures(&json!([{"data": "QUJD", "pointed": {"text": long}}])).is_err());
    }

    #[test]
    fn only_the_teams_pages_can_be_pointed_at() {
        assert_eq!(check_address("files:/index.html").unwrap(), "files:/index.html");
        assert_eq!(check_address("files:menu/a.html").unwrap(), "files:/menu/a.html");
        assert_eq!(check_address("localhost:5173/menu").unwrap(), "http://localhost:5173/menu");
        assert!(check_address("127.0.0.1:3000").is_ok());
        for bad in ["https://example.com", "files:/../etc/passwd", "", "javascript:alert(1)", "http://10.0.0.2:80/"] {
            assert!(check_address(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn picture_names_and_kinds() {
        assert!(check_name("1.png") && check_name("4.jpg") && check_name("2.webp"));
        for bad in ["0.png", "pictures.json", "../1.png", "1.svg", "10.png", "1.png.exe"] {
            assert!(!check_name(bad), "{bad}");
        }
        assert_eq!(kind(b"\x89PNG\r\n\x1a\nxx"), Some("image/png"));
        assert_eq!(kind(b"<svg>"), None);
    }
}
