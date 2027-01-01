//! Setting up the Bubs app from Bubs Desktop, so nobody needs a terminal: start and stop it, start it at
//! login, choose the AI provider, model and spending limit, and save an AI key.
//!
//! The key is the one secret here. The page sends it once, when you press Save; Rust writes it to the app's
//! keys file (service.env in the Bubs home folder, readable only by you) and never sends it back, logs it
//! or puts it in an event. The page only ever learns *where* a key comes from ("environment variable
//! ANTHROPIC_API_KEY", "missing"), as the app reports it. The app reads the file again on
//! POST /api/keys/reload (app 2.0.0b17), so a new key works without a restart.

use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::atomic::Ordering;
use std::time::Duration;

use crate::backend::{self, app_base, base_url, clip, client, get_json, post_json, read_token, Shared};
use crate::settings::Settings;

/// Providers that need a key, with the variable the app reads it from (bubs_core/keys.py ENV_NAMES).
pub const KEY_NAMES: &[(&str, &str)] = &[
    ("anthropic", "ANTHROPIC_API_KEY"),
    ("openai", "OPENAI_API_KEY"),
    ("gemini", "GEMINI_API_KEY"),
    ("openai-compatible", "BUBS_COMPAT_API_KEY"),
    ("mistral", "MISTRAL_API_KEY"),
    ("deepseek", "DEEPSEEK_API_KEY"),
    ("xai", "XAI_API_KEY"),
    ("groq", "GROQ_API_KEY"),
    ("qwen", "DASHSCOPE_API_KEY"),
    ("openrouter", "OPENROUTER_API_KEY"),
    ("together", "TOGETHER_API_KEY"),
    ("fireworks", "FIREWORKS_API_KEY"),
    ("cerebras", "CEREBRAS_API_KEY"),
    ("moonshot", "MOONSHOT_API_KEY"),
    ("zai", "ZAI_API_KEY"),
    ("nvidia", "NVIDIA_API_KEY"),
    ("huggingface", "HF_TOKEN"),
    ("deepinfra", "DEEPINFRA_API_KEY"),
];

/// Free stock photo services whose key, the person's own, gives the apps Bubs builds real photos
/// (app 2.0.0b51, bubs_core/photos.py PHOTO_KEYS). Saved in the same keys file; never an AI provider.
pub const PHOTO_KEY_NAMES: &[(&str, &str)] = &[("pexels", "PEXELS_API_KEY"), ("unsplash", "UNSPLASH_ACCESS_KEY")];

pub fn key_name(provider: &str) -> Option<&'static str> {
    KEY_NAMES.iter().chain(PHOTO_KEY_NAMES.iter()).find(|(p, _)| *p == provider).map(|(_, n)| *n)
}

pub fn is_photo_key(provider: &str) -> bool {
    PHOTO_KEY_NAMES.iter().any(|(p, _)| *p == provider)
}

/// Which photo keys are set (in the environment or the keys file): names and true/false, never a value.
pub fn photo_keys() -> Value {
    let file = std::fs::read_to_string(env_file()).unwrap_or_default();
    let mut out = serde_json::Map::new();
    for (p, name) in PHOTO_KEY_NAMES {
        let in_env = std::env::var(name).map(|v| !v.trim().is_empty()).unwrap_or(false);
        let in_file = file.lines().any(|l| {
            let l = l.trim().trim_start_matches("export ").trim();
            l.split_once('=').is_some_and(|(k, v)| k.trim() == *name && !v.trim().trim_matches(['"', '\'']).is_empty())
        });
        out.insert((*p).to_string(), json!(in_env || in_file));
    }
    json!({"keys": out, "file": env_file().display().to_string()})
}

/// The Bubs app's home folder: BUBS_HOME, else ~/.bubs (where the app keeps its token and keys file).
pub fn bubs_home() -> PathBuf {
    if let Some(h) = std::env::var_os("BUBS_HOME").filter(|v| !v.is_empty()) {
        return PathBuf::from(h);
    }
    let home = std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")).unwrap_or_default();
    PathBuf::from(home).join(".bubs")
}

pub fn env_file() -> PathBuf {
    bubs_home().join("service.env")
}

/// A key as pasted: trimmed, one line of visible characters, a sensible length. The reason never repeats it.
pub fn check_key(raw: &str) -> Result<String, String> {
    let k = raw.trim();
    if k.is_empty() {
        return Err("Paste the key first.".into());
    }
    if k.len() < 8 || k.len() > 500 {
        return Err("That doesn't look like an API key: it's too short or too long.".into());
    }
    if !k.chars().all(|c| c.is_ascii_graphic()) {
        return Err("That doesn't look like an API key: it has spaces, line breaks or other unusual characters.".into());
    }
    Ok(k.to_string())
}

/// The keys file with `name` set to `value`: other lines are kept as they were, an old line for the same
/// name is replaced (also an `export NAME=` one), and a new line goes at the end.
pub fn merge_env(old: &str, name: &str, value: &str) -> String {
    let mut out = Vec::new();
    let mut done = false;
    for line in old.lines() {
        let t = line.trim_start();
        let t = t.strip_prefix("export ").unwrap_or(t);
        let is_it = t.split_once('=').map(|(n, _)| n.trim() == name).unwrap_or(false);
        if is_it {
            if !done {
                out.push(format!("{name}={value}"));
                done = true;
            }
        } else {
            out.push(line.to_string());
        }
    }
    if !done {
        out.push(format!("{name}={value}"));
    }
    out.join("\n") + "\n"
}

/// Write the keys file so that only you can read it: a new file made with mode 600, then renamed over the
/// old one, so the key is never readable by others even for a moment.
fn write_private(path: &std::path::Path, text: &str) -> Result<(), String> {
    use std::io::Write;
    let dir = path.parent().ok_or("No folder for the keys file.")?;
    std::fs::create_dir_all(dir).map_err(|_| format!("Couldn't make the folder {}.", dir.display()))?;
    let tmp = dir.join(format!(".service.env.{}.part", std::process::id()));
    let _ = std::fs::remove_file(&tmp);
    let mut o = std::fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    let res = (|| {
        let mut f = o.open(&tmp)?;
        f.write_all(text.as_bytes())?;
        f.sync_all()?;
        std::fs::rename(&tmp, path)
    })();
    if res.is_err() {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("Couldn't save the keys file at {}.", path.display()));
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

/// Save an AI key for `provider` in the app's keys file, and have a running app read it. Says what
/// happened, never what the key is.
pub async fn save_key(sh: &Shared, s: &Settings, provider: &str, key: &str) -> Result<String, String> {
    let name = key_name(provider).ok_or("That provider doesn't take a key.")?;
    let key = check_key(key)?;
    let path = env_file();
    let old = std::fs::read_to_string(&path).unwrap_or_default();
    write_private(&path, &merge_env(&old, name, &key))?;
    drop(key);
    if is_photo_key(provider) {
        if sh.app_online.load(Ordering::SeqCst) {
            if let (Ok(base), Ok(token)) = (app_base(&s), read_token(&s.token_file)) {
                let _ = post_json(&base, "/api/keys/reload", &token, json!({}), Duration::from_secs(15)).await;
            }
        }
        return Ok("Saved. Only you can read it. The next build that needs photos uses it.".into());
    }
    if !sh.app_online.load(Ordering::SeqCst) {
        return Ok(format!("Saved. Only you can read it ({}). The Bubs app reads it when it starts.", path.display()));
    }
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    match post_json(&base, "/api/keys/reload", &token, json!({}), Duration::from_secs(15)).await? {
        (200, Some(v)) => {
            let at = v.get("key").and_then(Value::as_str).unwrap_or("");
            refresh_setup(sh, s).await;
            Ok(if at == "missing" { "Saved, but the Bubs app still has no key for its provider. Check the provider below.".into() }
               else { "Saved. The Bubs app is using it now.".into() })
        }
        (404, _) => Ok("Saved. Restart the Bubs app to use it: this version reads keys only when it starts.".into()),
        (code, _) => Err(format!("Saved, but the Bubs app couldn't read it again (error {code}). Restart the app to use it.")),
    }
}

async fn put_json(base: &str, path: &str, token: &str, body: Value) -> Result<(u16, Option<Value>), String> {
    let r = client(Some(Duration::from_secs(20))).put(format!("{base}{path}")).header("accept", "application/json")
        .header("x-bubs-token", token).header("x-bubs-person", backend::person()).json(&body).send().await
        .map_err(|e| backend::describe(&e))?;
    let code = r.status().as_u16();
    Ok((code, r.json::<Value>().await.ok()))
}

/// The app's AI setup as the Settings page shows it: providers (with where each key comes from, never the
/// key), the provider and model in use, and the spending limit per run.
pub fn slim_config(providers: &Value, settings: &Value) -> Value {
    let list: Vec<Value> = providers.as_array().cloned().unwrap_or_default().iter().filter_map(|p| {
        let name = p.get("name")?.as_str()?;
        Some(json!({
            "name": clip(name, 40),
            "needs_key": p.get("needs_key").and_then(Value::as_bool).unwrap_or(false),
            "key": clip(p.get("key").and_then(Value::as_str).unwrap_or(""), 80),
            "default_model": p.get("default_model").and_then(Value::as_str).map(|m| clip(m, 80)),
            "active": p.get("active").and_then(Value::as_bool).unwrap_or(false),
            // Where to get a key, shown as text on the first-start screen (https only).
            "key_page": p.get("key_page").and_then(Value::as_str).filter(|u| u.starts_with("https://")).map(|u| clip(u, 200)),
        }))
    }).take(30).collect();
    json!({
        "providers": list,
        "provider": settings.get("provider").and_then(Value::as_str).unwrap_or(""),
        "model": settings.get("model").and_then(Value::as_str).unwrap_or(""),
        "base_url": settings.get("base_url").and_then(Value::as_str).map(|u| clip(u, 300)),
        "run_cost_limit": settings.get("run_cost_limit").and_then(Value::as_f64).unwrap_or(0.0),
        "max_tokens": settings.get("max_tokens").and_then(Value::as_u64).unwrap_or(0),
        "max_tokens_ceiling": settings.get("max_tokens_ceiling").and_then(Value::as_u64).unwrap_or(0),
        "model_tiers": settings.get("model_tiers").filter(|v| v.is_object()).cloned().unwrap_or(json!({})),
        "fallbacks": settings.get("fallbacks").and_then(Value::as_array).map(|l| l.iter().take(3).map(|f| json!({
            "provider": f.get("provider").and_then(Value::as_str).unwrap_or(""),
            "model": f.get("model").and_then(Value::as_str).unwrap_or(""),
        })).collect::<Vec<_>>()).unwrap_or_default(),
        "team_ai": settings.get("team_ai").and_then(Value::as_object).map(|m| m.iter()
            .filter(|(g, _)| TEAM_GROUPS.contains(&g.as_str()))
            .map(|(g, e)| (g.clone(), json!({
                "provider": clip(e.get("provider").and_then(Value::as_str).unwrap_or(""), 40),
                "model": clip(e.get("model").and_then(Value::as_str).unwrap_or(""), 80),
            }))).collect::<serde_json::Map<_, _>>()).map(Value::Object).unwrap_or(json!({})),
        // Older apps (before 2.0.0b19) don't know team_ai: Desktop then hides it.
        "team_ai_supported": settings.get("team_ai").is_some(),
        // An AI for one helper, and the "one AI / different AIs" switch (app 2.0.0b47). split_ai unset means
        // on when team_ai or role_ai has a pick (as the app reads it).
        "role_ai": settings.get("role_ai").and_then(Value::as_object).map(|m| m.iter()
            .filter(|(r, _)| ok_role(r))
            .take(60)
            .map(|(r, e)| (r.clone(), json!({
                "provider": clip(e.get("provider").and_then(Value::as_str).unwrap_or(""), 40),
                "model": clip(e.get("model").and_then(Value::as_str).unwrap_or(""), 80),
            }))).collect::<serde_json::Map<_, _>>()).map(Value::Object).unwrap_or(json!({})),
        "role_ai_supported": settings.get("role_ai").is_some(),
        "split_ai": match settings.get("split_ai").and_then(Value::as_bool) {
            Some(b) => b,
            None => ["team_ai", "role_ai"].iter().any(|k| settings.get(*k).and_then(Value::as_object).map_or(false, |m| !m.is_empty())),
        },
        // Running the code it builds (app 2.0.0b29): older apps don't know run_check_ask, so Desktop hides it.
        "run_check": settings.get("run_check").and_then(Value::as_bool).unwrap_or(false),
        "run_check_ask": match settings.get("run_check_ask").and_then(Value::as_str) { Some(x @ ("never" | "run" | "each")) => x, _ => "never" },
        "run_check_supported": settings.get("run_check_ask").is_some(),
        // Two AIs race (app 2.0.0b59): older apps don't know it, so Desktop hides it.
        "race": settings.get("race").and_then(Value::as_bool).unwrap_or(false),
        "race_ai": json!({
            "provider": clip(settings.get("race_ai").and_then(|e| e.get("provider")).and_then(Value::as_str).unwrap_or(""), 40),
            "model": clip(settings.get("race_ai").and_then(|e| e.get("model")).and_then(Value::as_str).unwrap_or(""), 80),
        }),
        "race_supported": settings.get("race").is_some(),
    })
}

/// The helpers (role cards) Desktop can give an AI of their own, and the models Bubs has a price for, so the
/// page can warn about a spending limit it can't keep. Both are only names: no prompts, no prices' sources.
pub fn with_extras(mut v: Value, catalog: Option<&Value>, prices: Option<&Value>) -> Value {
    let roles: Vec<Value> = catalog.and_then(|c| c.get("roles")).and_then(Value::as_array).map(|l| l.iter().filter_map(|r| {
        let id = r.get("id")?.as_str().filter(|i| ok_role(i))?;
        Some(json!({"id": id, "name": clip(r.get("name").and_then(Value::as_str).unwrap_or(id), 40),
                    "team": clip(r.get("team").and_then(Value::as_str).unwrap_or(""), 30),
                    "does": clip(r.get("does").and_then(Value::as_str).unwrap_or(""), 120)}))
    }).take(200).collect()).unwrap_or_default();
    let priced: Vec<Value> = prices.and_then(|p| p.get("prices")).and_then(Value::as_array).map(|l| l.iter()
        .filter_map(|r| r.get("model").and_then(Value::as_str)).filter(|m| ok_name(m)).take(400).map(|m| json!(m)).collect())
        .unwrap_or_default();
    let yours = prices.and_then(|p| p.get("yours")).and_then(Value::as_object).map(|m| m.iter()
        .filter(|(k, _)| ok_name(k)).take(100)
        .map(|(k, e)| (k.clone(), json!({"input": e.get("input").and_then(Value::as_f64), "output": e.get("output").and_then(Value::as_f64)})))
        .collect::<serde_json::Map<_, _>>()).map(Value::Object).unwrap_or(json!({}));
    if let Some(o) = v.as_object_mut() {
        o.insert("roles".into(), Value::Array(roles));
        o.insert("prices_known".into(), json!(prices.is_some()));
        o.insert("priced".into(), Value::Array(priced));
        o.insert("prices_yours".into(), yours);
    }
    v
}

pub async fn app_config(s: &Settings) -> Result<Value, String> {
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    let c = client(Some(Duration::from_secs(6)));
    let (pc, pv) = get_json(&c, &format!("{base}/api/providers"), Some(&token)).await?;
    let (sc, sv) = get_json(&c, &format!("{base}/api/settings"), Some(&token)).await?;
    if pc == 401 || sc == 401 {
        return Err("The Bubs app refused the API token. Check the token file in Settings.".into());
    }
    match (pv, sv) {
        (Some(p), Some(v)) => {
            // Best effort: an older app or a slow answer only hides the per-helper picks and the price warning.
            let cat = get_json(&c, &format!("{base}/api/catalog"), Some(&token)).await.ok().and_then(|(_, v)| v);
            let pr = get_json(&c, &format!("{base}/api/prices"), Some(&token)).await.ok().and_then(|(_, v)| v);
            Ok(with_extras(slim_config(&p, &v), cat.as_ref(), pr.as_ref()))
        }
        _ => Err("The Bubs app didn't say how it's set up.".into()),
    }
}

/// The models a provider's key can use, as the provider lists them (the app's POST /api/providers/health,
/// which spends no tokens). `ok` false with a plain reason when the key is missing or wrong, or the
/// provider can't be reached; the page then lets you type a name instead.
pub async fn provider_models(s: &Settings, provider: &str) -> Result<Value, String> {
    if !ok_name(provider) || provider.is_empty() {
        return Err("That isn't a provider Bubs knows.".into());
    }
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    let (code, v) = crate::backend::post_json(&base, "/api/providers/health", &token, json!({"name": provider}),
        std::time::Duration::from_secs(20)).await?;
    if code == 401 {
        return Err("The Bubs app refused the API token. Check the token file in Settings.".into());
    }
    Ok(slim_models(code, &v))
}

pub fn slim_models(code: u16, v: &Option<Value>) -> Value {
    let Some(v) = v.as_ref().filter(|_| code == 200) else {
        return json!({"ok": false, "models": [], "detail": format!("Bubs couldn't ask for the list (error {code}).")});
    };
    let mut models: Vec<String> = v.get("models").and_then(Value::as_array).map(|l| l.iter()
        .filter_map(Value::as_str).filter(|m| ok_name(m)).map(str::to_string).collect()).unwrap_or_default();
    models.dedup();
    models.truncate(400);
    json!({
        "ok": v.get("ok").and_then(Value::as_bool).unwrap_or(false) && !models.is_empty(),
        "models": models,
        "detail": clip(v.get("detail").and_then(Value::as_str).unwrap_or(""), 300),
    })
}

/// The settings Bubs Desktop may change, each checked for shape here and fully by the app (config.validate).
pub const CONFIG_KEYS: &[&str] = &["provider", "model", "base_url", "run_cost_limit", "max_tokens", "max_tokens_ceiling", "model_tiers", "fallbacks", "team_ai", "role_ai", "split_ai", "prices", "voice", "voice_provider", "run_check", "run_check_ask", "race", "race_ai"];

/// The kinds of task that may each have an AI of their own (the app's team_ai, 2.0.0b19).
pub const TEAM_GROUPS: &[&str] = &["checking", "engineering", "product", "strategy", "growth", "operations", "core"];

/// A role id as the app writes them: lower case letters, digits, - and _ (config.validate checks it again).
fn ok_role(x: &str) -> bool {
    !x.is_empty() && x.len() <= 64 && x != "captain" && x.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || "-_".contains(c))
}

fn ok_name(x: &str) -> bool {
    x.len() <= 120 && x.chars().all(|c| c.is_ascii_alphanumeric() || "-_.:/@".contains(c))
}

/// An API key typed into a model box (31 Dec: a Groq key was saved as a model name). Known key prefixes, or a
/// long run of letters and digits with no separator, which no model name has (Mistral keys have no prefix).
/// The app checks again (security.looks_like_key); the key itself is never put in a message.
pub fn key_like(x: &str) -> bool {
    const PREFIXES: &[&str] = &["sk-", "pk-", "rk-", "gsk_", "xai-", "hf_", "r8_", "pplx-", "fw_", "csk-", "tgp_v1_", "nvapi-", "AIza", "ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_", "AKIA"];
    let x = x.trim();
    let tail = |p: &str| x.len() >= p.len() + 16 && x[p.len()..].chars().all(|c| c.is_ascii_alphanumeric() || "-_".contains(c));
    if PREFIXES.iter().any(|p| x.starts_with(p) && tail(p)) {
        return true;
    }
    x.len() >= 32 && x.chars().all(|c| c.is_ascii_alphanumeric())
        && x.chars().any(|c| c.is_ascii_digit()) && x.chars().any(|c| c.is_ascii_alphabetic())
}

const KEY_IN_MODEL: &str = "That looks like an API key, not a model name. Paste keys under Key for, just above, and pick a model here.";

/// Every model name in a settings change: model, sizes, backups, AIs per kind or helper, and price rows.
fn model_names(k: &str, v: &Value) -> Vec<String> {
    let mut out = Vec::new();
    match k {
        "model" => if let Some(m) = v.as_str() { out.push(m.to_string()) },
        "model_tiers" => if let Some(t) = v.as_object() { out.extend(t.values().filter_map(Value::as_str).map(str::to_string)) },
        "fallbacks" => if let Some(l) = v.as_array() { out.extend(l.iter().filter_map(|e| e.get("model")).filter_map(Value::as_str).map(str::to_string)) },
        "team_ai" | "role_ai" => if let Some(t) = v.as_object() { out.extend(t.values().filter_map(|e| e.get("model")).filter_map(Value::as_str).map(str::to_string)) },
        "race_ai" => if let Some(m) = v.get("model").and_then(Value::as_str) { out.push(m.to_string()) },
        "prices" => if let Some(t) = v.as_object() { out.extend(t.keys().cloned()) },
        _ => {}
    }
    out
}

/// Keep only the keys above, in the shapes the app takes. A reason names what's wrong.
pub fn check_config(patch: &Value) -> Result<Value, String> {
    let m = patch.as_object().ok_or("Nothing to save.")?;
    let mut out = serde_json::Map::new();
    for (k, v) in m {
        if !CONFIG_KEYS.contains(&k.as_str()) {
            return Err(format!("Bubs Desktop doesn't change the app's {k} setting."));
        }
        if model_names(k, v).iter().any(|m| key_like(m)) {
            return Err(KEY_IN_MODEL.into());
        }
        let v = match k.as_str() {
            "provider" => match v.as_str() { Some(p) if !p.is_empty() && ok_name(p) => json!(p), _ => return Err("Pick a provider.".into()) },
            "model" => match v.as_str().map(str::trim) {
                None | Some("") => Value::Null,
                Some(m) if ok_name(m) => json!(m),
                _ => return Err("That model name has characters model names don't have.".into()),
            },
            // Any other OpenAI-compatible server's address. The app checks it again (config.validate).
            "base_url" => match v.as_str().map(str::trim) {
                None | Some("") => Value::Null,
                Some(u) if (u.starts_with("https://") || u.starts_with("http://")) && u.len() <= 300
                    && !u.chars().any(|c| c.is_whitespace() || c.is_control()) => json!(u),
                _ => return Err("The server address must start with https:// (or http:// for one on this computer).".into()),
            },
            "run_cost_limit" => match v.as_f64() {
                Some(x) if x.is_finite() && (0.0..=1000.0).contains(&x) => json!(x),
                _ => return Err("Set the spending limit between $0 (no limit) and $1000 per request.".into()),
            },
            "max_tokens" | "max_tokens_ceiling" => match v.as_u64() {
                Some(x) if (256..=200_000).contains(&x) => json!(x),
                _ => return Err("Set the reply length between 256 and 200000 tokens.".into()),
            },
            "model_tiers" => {
                let t = v.as_object().ok_or("Models by task size must be small, medium and large.")?;
                let mut o = serde_json::Map::new();
                for (size, m) in t {
                    if !["small", "medium", "large"].contains(&size.as_str()) {
                        return Err("Models by task size must be small, medium and large.".into());
                    }
                    let m = m.as_str().unwrap_or("").trim();
                    if !m.is_empty() {
                        if !ok_name(m) { return Err(format!("The {size} model name has characters model names don't have.")); }
                        o.insert(size.clone(), json!(m));
                    }
                }
                Value::Object(o)
            }
            "fallbacks" => {
                let list = v.as_array().ok_or("The backup model must be a provider and a model.")?;
                let mut o = Vec::new();
                for f in list.iter().take(3) {
                    let p = f.get("provider").and_then(Value::as_str).unwrap_or("");
                    let mo = f.get("model").and_then(Value::as_str).unwrap_or("").trim();
                    if p.is_empty() { continue; }
                    if !ok_name(p) || !ok_name(mo) { return Err("The backup model's name has characters model names don't have.".into()); }
                    o.push(if mo.is_empty() { json!({"provider": p}) } else { json!({"provider": p, "model": mo}) });
                }
                Value::Array(o)
            }
            "team_ai" => {
                let t = v.as_object().ok_or("An AI per kind of task must be a provider and a model for each kind.")?;
                let mut o = serde_json::Map::new();
                for (g, e) in t {
                    if !TEAM_GROUPS.contains(&g.as_str()) {
                        return Err(format!("Bubs has no kind of task called {}.", clip(g, 30)));
                    }
                    let p = e.get("provider").and_then(Value::as_str).unwrap_or("");
                    let mo = e.get("model").and_then(Value::as_str).unwrap_or("").trim();
                    if p.is_empty() { continue; }      // the main AI
                    if !ok_name(p) || !ok_name(mo) { return Err(format!("The AI for {g} has characters model names don't have.")); }
                    o.insert(g.clone(), if mo.is_empty() { json!({"provider": p}) } else { json!({"provider": p, "model": mo}) });
                }
                Value::Object(o)
            }
            "role_ai" => {
                let t = v.as_object().ok_or("An AI for one helper must be a provider and a model for each helper.")?;
                if t.len() > 60 { return Err("Give at most 60 helpers an AI of their own.".into()); }
                let mut o = serde_json::Map::new();
                for (r, e) in t {
                    if !ok_role(r) { return Err(format!("Bubs has no helper called {}.", clip(r, 30))); }
                    let p = e.get("provider").and_then(Value::as_str).unwrap_or("");
                    let mo = e.get("model").and_then(Value::as_str).unwrap_or("").trim();
                    if p.is_empty() { continue; }      // its kind's AI, or the main AI
                    if !ok_name(p) || !ok_name(mo) { return Err(format!("The AI for {r} has characters model names don't have.")); }
                    o.insert(r.clone(), if mo.is_empty() { json!({"provider": p}) } else { json!({"provider": p, "model": mo}) });
                }
                Value::Object(o)
            }
            "split_ai" => match v.as_bool() { Some(b) => json!(b), None => return Err("Pick one AI for everything, or different AIs.".into()) },
            "prices" => {
                // Your own price per model, dollars per million tokens. The whole table is sent, as the app keeps it.
                let t = v.as_object().ok_or("Prices must be a model with an input and an output price.")?;
                if t.len() > 100 { return Err("Keep at most 100 prices of your own.".into()); }
                let mut o = serde_json::Map::new();
                for (m, e) in t {
                    if m.trim().is_empty() || !ok_name(m.trim()) { return Err("That model name has characters model names don't have.".into()); }
                    let num = |k: &str| e.get(k).and_then(Value::as_f64).filter(|x| x.is_finite() && (0.0..=10_000.0).contains(x));
                    match (num("input"), num("output")) {
                        (Some(i), Some(out)) => { o.insert(m.trim().to_string(), json!({"input": i, "output": out})); }
                        _ => return Err(format!("Give {} an input and an output price from $0 to $10000 per million tokens.", clip(m, 60))),
                    }
                }
                Value::Object(o)
            }
            "voice" => match v.as_str() { Some(x @ ("local" | "provider")) => json!(x), _ => return Err("Pick how voice is turned into words.".into()) },
            "voice_provider" => match v.as_str() { Some(x @ ("openai" | "gemini")) => json!(x), _ => return Err("Voice can go through OpenAI or Gemini.".into()) },
            "run_check" => match v.as_bool() { Some(b) => json!(b), None => return Err("Running code is on or off.".into()) },
            "run_check_ask" => match v.as_str() { Some(x @ ("never" | "run" | "each")) => json!(x), _ => return Err("Pick how often Bubs asks before running code.".into()) },
            // Two AIs race (app 2.0.0b59): the offer on new requests, and racer B's AI (empty = the main AI again).
            "race" => match v.as_bool() { Some(b) => json!(b), None => return Err("Racing is on or off.".into()) },
            "race_ai" => {
                let p = v.get("provider").and_then(Value::as_str).unwrap_or("");
                let mo = v.get("model").and_then(Value::as_str).unwrap_or("").trim();
                if v.is_null() || p.is_empty() { json!({}) }
                else if !ok_name(p) || !ok_name(mo) { return Err("The second racer's AI has characters model names don't have.".into()) }
                else if mo.is_empty() { json!({"provider": p}) } else { json!({"provider": p, "model": mo}) }
            }
            _ => unreachable!(),
        };
        out.insert(k.clone(), v);
    }
    Ok(Value::Object(out))
}

/// Change the AI settings above. The app checks them again and saves them for every later request.
pub async fn set_app_config(sh: &Shared, s: &Settings, patch: &Value) -> Result<Value, String> {
    let body = check_config(patch)?;
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    match put_json(&base, "/api/settings", &token, body).await? {
        (200, _) => {
            refresh_setup(sh, s).await;
            app_config(s).await
        }
        (401, _) => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        (_, v) => Err(v.as_ref().and_then(|v| v.get("detail")).and_then(Value::as_str)
            .map(|d| format!("The Bubs app didn't take that: {}", clip(d, 300)))
            .unwrap_or_else(|| "The Bubs app didn't take that setting.".into())),
    }
}

/// Ask the app again what it runs on, for the message box's note.
async fn refresh_setup(sh: &Shared, s: &Settings) {
    if let (Ok(b), Ok(t)) = (app_base(&s), read_token(&s.token_file)) {
        if let Ok((200, Some(v))) = get_json(&client(Some(Duration::from_secs(15))), &format!("{b}/api/status"), Some(&t)).await {
            *sh.app_setup.lock().unwrap() = backend::slim_setup(&v);
            sh.kick.notify_one();
        }
    }
}

// ------------------------------------------------------------------ starting and stopping the app

/// Where `bubs-app` is: on PATH, or where its installer puts it (~/.local/bin, or the venv in ~/.bubs).
/// Apps started from a desktop menu often don't have ~/.local/bin on PATH.
pub fn find_app_command() -> Option<PathBuf> {
    let exe = if cfg!(windows) { "bubs-app.exe" } else { "bubs-app" };
    let mut dirs: Vec<PathBuf> = std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    if let Some(h) = std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")) {
        let h = PathBuf::from(h);
        dirs.push(h.join(".local").join("bin"));
    }
    dirs.push(bubs_home().join("app").join("venv").join(if cfg!(windows) { "Scripts" } else { "bin" }));
    dirs.into_iter().map(|d| d.join(exe)).find(|p| p.is_file())
}

fn port_of(s: &Settings) -> Result<u16, String> {
    let base = base_url(&s.backend_url)?;
    Ok(url::Url::parse(&base).ok().and_then(|u| u.port_or_known_default()).unwrap_or(8765))
}

const NOT_INSTALLED: &str = "Bubs Desktop couldn't find the Bubs app on this computer. Install it first (the Bubs README has a one-line installer), then try again.";

/// Start `bubs-app serve` on the port of the address in Settings, in the background.
pub fn start_app(sh: &Shared, s: &Settings) -> Result<String, String> {
    if sh.app_online.load(Ordering::SeqCst) {
        return Ok("The Bubs app is already running.".into());
    }
    let port = port_of(s)?;
    let cmd = find_app_command().ok_or(NOT_INSTALLED)?;
    let log = bubs_home().join("desktop-started-app.log");
    let _ = std::fs::create_dir_all(bubs_home());
    let mut c = std::process::Command::new(&cmd);
    c.arg("serve").arg("--port").arg(port.to_string()).stdin(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no console window for bubs-app.exe
    }
    match std::fs::OpenOptions::new().create(true).append(true).open(&log).and_then(|f| Ok((f.try_clone()?, f))) {
        Ok((f, g)) => { c.stdout(f).stderr(g); }
        Err(_) => { c.stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()); }
    }
    let child = c.spawn().map_err(|e| format!("Couldn't start the Bubs app ({e})."))?;
    *sh.child.lock().unwrap() = Some(child);
    sh.restart_now();
    Ok(format!("Starting the Bubs app on port {port}. It shows up here in a few seconds. If it doesn't, {} says why.", log.display()))
}

/// Stop the Bubs app: ask it to stop (app 2.0.0b17), else end the one Bubs Desktop started.
pub async fn stop_app(sh: &Shared, s: &Settings) -> Result<String, String> {
    let mut asked = false;
    if let (Ok(base), Ok(token)) = (app_base(&s), read_token(&s.token_file)) {
        match post_json(&base, "/api/shutdown", &token, json!({}), Duration::from_secs(5)).await {
            Ok((200, _)) => asked = true,
            Ok((409, _)) => return Err("The team is on a run. Stop the run first, or wait for it to end.".into()),
            _ => {}
        }
    }
    let own = sh.child.lock().unwrap().take();
    if let Some(mut c) = own {
        if !asked {
            let _ = c.kill();
        }
        // Reap it once it has gone, so no zombie is left behind.
        std::thread::spawn(move || { let _ = c.wait(); });
        asked = true;
    }
    sh.restart_now();
    if asked {
        Ok("Stopping the Bubs app.".into())
    } else {
        Err("This Bubs app can't be stopped from here (it's older than 2.0.0b17, or it was started elsewhere). Stop it where it runs.".into())
    }
}

/// Whether the app starts by itself at login (`bubs-app service status`), as on/off/unknown.
pub fn autostart_state() -> Value {
    let Some(cmd) = find_app_command() else { return json!({"installed": false, "state": "no-app"}) };
    match std::process::Command::new(cmd).args(["service", "status"]).output() {
        Ok(o) => {
            let text = String::from_utf8_lossy(&o.stdout);
            let line = text.lines().find(|l| l.starts_with("Service on")).unwrap_or("");
            let on = line.contains(": installed");
            json!({"installed": true, "state": if line.is_empty() { "unknown" } else if on { "on" } else { "off" }})
        }
        Err(_) => json!({"installed": true, "state": "unknown"}),
    }
}

/// Turn starting at login on (install the app's own service, `bubs-app service install`) or off.
/// The service reads keys from the same keys file, so a key saved here works there too.
pub async fn set_autostart(sh: &Shared, s: &Settings, on: bool) -> Result<String, String> {
    let cmd = find_app_command().ok_or(NOT_INSTALLED)?;
    let port = port_of(s)?;
    if on {
        // The service takes the port; one Bubs Desktop started would hold it.
        let own = sh.child.lock().unwrap().take();
        if let Some(mut c) = own {
            if let Ok(token) = read_token(&s.token_file) {
                let _ = post_json(&app_base(&s)?, "/api/shutdown", &token, json!({}), Duration::from_secs(5)).await;
            }
            tokio::time::sleep(Duration::from_millis(800)).await;
            let _ = c.kill();
            let _ = c.wait();
        }
    }
    let mut c = std::process::Command::new(cmd);
    if on { c.args(["service", "install", "--port", &port.to_string()]); } else { c.args(["service", "uninstall"]); }
    let o = c.output().map_err(|e| format!("Couldn't run the Bubs app ({e})."))?;
    sh.restart_now();
    if o.status.success() {
        Ok(if on { "The Bubs app now starts by itself when you log in, and it's starting now.".into() }
           else { "The Bubs app won't start by itself any more.".into() })
    } else {
        let err = String::from_utf8_lossy(&o.stderr);
        Err(format!("That didn't work: {}", clip(err.lines().last().unwrap_or("no reason given").trim(), 240)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_model_list_keeps_only_names() {
        let v = Some(json!({"ok": true, "detail": "3 models", "models": ["claude-opus-5-5", "bad name<script>", "claude-sonnet-5-6"]}));
        let out = slim_models(200, &v);
        assert_eq!(out["ok"], true);
        assert_eq!(out["models"], json!(["claude-opus-5-5", "claude-sonnet-5-6"]));
        let no_key = slim_models(200, &Some(json!({"ok": false, "detail": "no API key", "models": []})));
        assert_eq!(no_key["ok"], false);
        assert_eq!(no_key["detail"], "no API key");
        assert_eq!(slim_models(500, &None)["ok"], false);
    }

    #[test]
    fn keys_file_keeps_other_lines_and_replaces_the_old_key() {
        let old = "# my keys\nOPENAI_API_KEY=o1\nexport ANTHROPIC_API_KEY=old\nANTHROPIC_API_KEY=older\n";
        let new = merge_env(old, "ANTHROPIC_API_KEY", "fresh");
        assert_eq!(new, "# my keys\nOPENAI_API_KEY=o1\nANTHROPIC_API_KEY=fresh\n");
        assert_eq!(merge_env("", "GROQ_API_KEY", "g"), "GROQ_API_KEY=g\n");
        assert_eq!(merge_env("A=1", "B", "2"), "A=1\nB=2\n");
    }

    #[test]
    fn a_pasted_key_is_checked_without_repeating_it() {
        assert_eq!(check_key("  sk-ant-abcdef123  \n").unwrap(), "sk-ant-abcdef123");
        for bad in ["", "abc12", "has space inside it", "two\nlines-of-key"] {
            let e = check_key(bad).unwrap_err();
            assert!(bad.is_empty() || !e.contains(bad), "{e}");
        }
        assert_eq!(key_name("anthropic"), Some("ANTHROPIC_API_KEY"));
        assert_eq!(key_name("mock"), None);
        assert_eq!(key_name("ollama"), None);
        assert_eq!(key_name("pexels"), Some("PEXELS_API_KEY"));
        assert!(is_photo_key("unsplash") && !is_photo_key("openai"));
    }

    #[test]
    fn only_the_ai_settings_can_be_changed_from_desktop() {
        let ok = check_config(&json!({"provider": "anthropic", "model": " claude-haiku-5-5 ", "run_cost_limit": 0.25,
            "max_tokens": 8192, "model_tiers": {"small": "claude-haiku-5-5", "large": ""},
            "fallbacks": [{"provider": "openai", "model": "gpt-6.2-sol"}, {"provider": ""}]})).unwrap();
        assert_eq!(ok["model"], "claude-haiku-5-5");
        assert_eq!(ok["model_tiers"], json!({"small": "claude-haiku-5-5"}));
        assert_eq!(ok["fallbacks"], json!([{"provider": "openai", "model": "gpt-6.2-sol"}]));
        let t = check_config(&json!({"team_ai": {"engineering": {"provider": "openai", "model": " gpt-x "}, "growth": {"provider": ""}}})).unwrap();
        assert_eq!(t["team_ai"], json!({"engineering": {"provider": "openai", "model": "gpt-x"}}));
        assert!(check_config(&json!({"team_ai": {"captain": {"provider": "openai"}}})).is_err());
        assert!(check_config(&json!({"team_ai": {"checking": {"provider": "open ai"}}})).is_err());
        assert!(check_config(&json!({"team_ai": "openai"})).is_err());
        assert_eq!(check_config(&json!({"model": ""})).unwrap()["model"], Value::Null);
        let r = check_config(&json!({"race": true, "race_ai": {"provider": "groq", "model": " openai/gpt-oss-120b "}})).unwrap();
        assert_eq!(r, json!({"race": true, "race_ai": {"provider": "groq", "model": "openai/gpt-oss-120b"}}));
        assert_eq!(check_config(&json!({"race_ai": {"provider": ""}})).unwrap()["race_ai"], json!({}));
        assert!(check_config(&json!({"race": "yes"})).is_err());
        assert!(check_config(&json!({"race_ai": {"provider": "groq", "model": "gsk_0123456789abcdefghij0123"}})).is_err());
        let r = check_config(&json!({"split_ai": true, "role_ai": {"security": {"provider": "qwen", "model": " qwen4-max "}, "critic": {"provider": ""}},
            "prices": {"my-model": {"input": 0.5, "output": 1.5}}})).unwrap();
        assert_eq!(r["role_ai"], json!({"security": {"provider": "qwen", "model": "qwen4-max"}}));
        assert_eq!(r["split_ai"], json!(true));
        assert_eq!(r["prices"], json!({"my-model": {"input": 0.5, "output": 1.5}}));
        for bad in [json!({"role_ai": {"captain": {"provider": "openai"}}}), json!({"role_ai": {"Bad Id": {"provider": "openai"}}}),
                    json!({"split_ai": "yes"}), json!({"prices": {"m": {"input": -1, "output": 1}}}), json!({"prices": {"m": {"input": 1}}})] {
            assert!(check_config(&bad).is_err(), "{bad}");
        }
        for bad in [json!({"tool_mode": "full"}), json!({"mcp_servers": {}}), json!({"max_tokens": 10}),
                    json!({"run_cost_limit": -1}), json!({"model_tiers": {"huge": "x"}}), json!({"provider": "a b"})] {
            assert!(check_config(&bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn keys_file_is_private() {
        let dir = std::env::temp_dir().join(format!("bubs-keys-{}", std::process::id()));
        let p = dir.join("service.env");
        write_private(&p, "A=1\n").unwrap();
        write_private(&p, "A=2\n").unwrap();
        assert_eq!(std::fs::read_to_string(&p).unwrap(), "A=2\n");
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(std::fs::metadata(&p).unwrap().permissions().mode() & 0o777, 0o600);
        }
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn config_carries_where_keys_come_from_never_keys() {
        let p = json!([{"name": "anthropic", "needs_key": true, "key": "environment variable ANTHROPIC_API_KEY",
                        "key_env": "ANTHROPIC_API_KEY", "default_model": "claude-opus-5-5", "active": true, "secret": "sk-x"}]);
        let v = slim_config(&p, &json!({"provider": "anthropic", "model": "claude-haiku-5-5", "run_cost_limit": 0.25, "base_url": null}));
        assert_eq!(v["provider"], "anthropic");
        assert_eq!(v["run_cost_limit"], 0.25);
        assert!(!v.to_string().contains("sk-x"));
        assert_eq!(v["split_ai"], json!(false));                 // the default: one AI for everything
        let old = slim_config(&p, &json!({"provider": "anthropic", "team_ai": {"growth": {"provider": "groq"}}}));
        assert_eq!(old["split_ai"], json!(true));                // a setup saved before b47 keeps its picks on
        let cat = json!({"roles": [{"id": "security", "name": "Shield", "team": "engineering", "text": "the whole card"},
                                   {"id": "captain", "name": "Pip"}, {"id": "Bad Id"}]});
        let pr = json!({"prices": [{"model": "qwen4-max", "input": 1.5}], "yours": {"m1": {"input": 1.0, "output": 2.0}}});
        let x = with_extras(v, Some(&cat), Some(&pr));
        assert_eq!(x["roles"].as_array().unwrap().len(), 1);
        assert!(!x.to_string().contains("the whole card"));
        assert_eq!(x["priced"], json!(["qwen4-max"]));
        assert_eq!(x["prices_yours"]["m1"]["output"], json!(2.0));
    }

    #[test]
    fn a_key_in_a_model_box_is_refused_without_repeating_it() {
        // Made-up keys in each provider's shape (31 Dec: a Groq key was saved as the product AI's model).
        let groq = format!("gsk_{}", "Ab3".repeat(18));
        let mistral = "Zx9".repeat(11);
        for key in [groq.clone(), format!("xai-{}", "Q7".repeat(20)), format!("sk-ant-api03-{}", "x1".repeat(20)),
                    format!("AIza{}", "B2".repeat(18)), mistral.clone()] {
            for patch in [json!({"model": key}), json!({"team_ai": {"product": {"provider": "groq", "model": key}}}),
                          json!({"role_ai": {"critic": {"provider": "groq", "model": key}}}),
                          json!({"model_tiers": {"small": key}}), json!({"fallbacks": [{"provider": "groq", "model": key}]}),
                          json!({"prices": {key.clone(): {"input": 1.0, "output": 2.0}}})] {
                let e = check_config(&patch).unwrap_err();
                assert!(e.contains("Key for") && !e.contains(&key[..8]), "{e}");
            }
        }
        for name in ["openai/gpt-oss-20b", "claude-haiku-5-5", "qwen3.8-max", "llama-3.3-70b-versatile", "deepseek-v4-pro",
                     "mistral-large-latest", "meta-llama/Llama-3.3-70B-Instruct-Turbo", "skill-model", "gemini-3.5-flash"] {
            assert!(!key_like(name), "{name}");
        }
    }

    #[test]
    fn any_openai_compatible_server_address_is_taken() {
        let ok = check_config(&json!({"provider": "openai-compatible", "base_url": " https://my-server.example/v1 "})).unwrap();
        assert_eq!(ok["base_url"], json!("https://my-server.example/v1"));
        assert_eq!(check_config(&json!({"base_url": ""})).unwrap()["base_url"], Value::Null);
        assert!(check_config(&json!({"base_url": "ftp://x"})).is_err());
        assert!(check_config(&json!({"base_url": "https://a b"})).is_err());
        let c = slim_config(&json!([]), &json!({"provider": "openai-compatible", "base_url": "http://localhost:8000/v1"}));
        assert_eq!(c["base_url"], json!("http://localhost:8000/v1"));
    }
}
