//! Find more skills (Skills page): the free search, the review a person reads before installing, install for
//! one project or for all, removal, suggestions for a request, and the AI search that asks before it costs
//! money. The Bubs app on this computer does the work (bubs_core/skillfind.py); this checks what the window
//! sends and passes the answers on. Nothing here runs a skill.

use serde_json::{json, Value};

use crate::appprojects::call;
use crate::settings::Settings;

fn q(pairs: &[(&str, &str)]) -> String {
    let mut s = url::form_urlencoded::Serializer::new(String::new());
    for (k, v) in pairs {
        s.append_pair(k, v);
    }
    s.finish()
}

/// "owner/name", as GitHub allows it.
pub fn check_repo(raw: &str) -> Result<String, String> {
    let ok_part = |p: &str| !p.is_empty() && p.len() <= 100 && p.chars().all(|c| c.is_ascii_alphanumeric() || "_.-".contains(c));
    let mut it = raw.split('/');
    match (it.next(), it.next(), it.next()) {
        (Some(a), Some(b), None) if ok_part(a) && ok_part(b) && a != ".." && b != ".." => Ok(raw.to_string()),
        _ => Err("That isn't a GitHub repository.".into()),
    }
}

/// A folder inside a repository: relative, no "..", no backslashes.
pub fn check_path(raw: &str) -> Result<String, String> {
    let p = raw.trim_matches('/');
    if p.len() > 300 || p.contains(|c: char| c == '\\' || c == ':' || c.is_control()) || p.split('/').any(|x| x == ".." || (x.is_empty() && !p.is_empty())) {
        return Err("That isn't a folder in the repository.".into());
    }
    Ok(p.to_string())
}

pub fn check_slug(raw: &str) -> Result<String, String> {
    let ok = !raw.is_empty() && raw.len() <= 48 && raw.starts_with(|c: char| c.is_ascii_lowercase() || c.is_ascii_digit())
        && raw.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    if ok { Ok(raw.to_string()) } else { Err("That isn't an installed skill.".into()) }
}

fn check_project(raw: Option<&str>) -> Result<Option<String>, String> {
    match raw {
        None | Some("") => Ok(None),
        Some(p) if p.len() <= 64 && p.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') => Ok(Some(p.to_string())),
        _ => Err("That project isn't there any more.".into()),
    }
}

pub async fn find(s: &Settings, query: &str) -> Result<Value, String> {
    let query = query.trim();
    if query.chars().count() < 2 { return Err("Type at least two letters.".into()); }
    let query: String = query.chars().take(120).collect();
    call(s, "GET", &format!("/api/skills/find?{}", q(&[("q", &query)])), None, 40).await
}

pub async fn ai_cost(s: &Settings) -> Result<Value, String> {
    call(s, "GET", "/api/skills/find/ai-cost", None, 10).await
}

/// The paid search. `yes` is the person's answer to the cost the window showed; without it nothing is sent.
pub async fn find_ai(s: &Settings, query: &str, yes: bool) -> Result<Value, String> {
    if !yes { return Err("Bubs asks before an AI search because it costs money.".into()); }
    let query: String = query.trim().chars().take(120).collect();
    call(s, "POST", "/api/skills/find/ai", Some(json!({"q": query, "yes": true})), 150).await
}

pub async fn review(s: &Settings, repo: &str, path: &str, query: &str) -> Result<Value, String> {
    let repo = check_repo(repo)?;
    let path = check_path(path)?;
    let query: String = query.chars().filter(|c| !c.is_control()).take(200).collect();
    call(s, "GET", &format!("/api/skills/find/review?{}", q(&[("repo", &repo), ("path", &path), ("q", &query)])), None, 60).await
}

pub async fn install(s: &Settings, repo: &str, path: &str, sha: &str, scope: &str, project: Option<&str>) -> Result<Value, String> {
    let repo = check_repo(repo)?;
    let path = check_path(path)?;
    if sha.len() != 40 || !sha.chars().all(|c| c.is_ascii_hexdigit()) { return Err("Read the skill again before installing it.".into()); }
    if scope != "project" && scope != "all" { return Err("Install it for this project or for all projects.".into()); }
    let project = check_project(project)?;
    if scope == "project" && project.is_none() { return Err("Pick a project to install it for, or install it for all projects.".into()); }
    call(s, "POST", "/api/skills/installed",
         Some(json!({"repo": repo, "path": path, "sha": sha, "scope": scope, "project": project})), 30).await
}

pub async fn uninstall(s: &Settings, slug: &str, project: Option<&str>) -> Result<(), String> {
    let slug = check_slug(slug)?;
    let project = check_project(project)?;
    let tail = project.map(|p| format!("?{}", q(&[("project", &p)]))).unwrap_or_default();
    call(s, "DELETE", &format!("/api/skills/installed/{slug}{tail}"), None, 10).await?;
    Ok(())
}

pub async fn suggest(s: &Settings, goal: &str, project: Option<&str>) -> Result<Value, String> {
    let goal: String = goal.chars().take(2000).collect();
    let project = check_project(project)?.unwrap_or_default();
    call(s, "GET", &format!("/api/skills/suggest?{}", q(&[("goal", &goal), ("project", &project)])), None, 10).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repo_names() {
        assert!(check_repo("anthropics/skills").is_ok());
        for bad in ["", "a", "a/b/c", "../x", "a/..", "a b/c", "a/b?x=1", "a/b#"] {
            assert!(check_repo(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn paths_and_slugs() {
        assert_eq!(check_path("/skills/pdf/").unwrap(), "skills/pdf");
        assert_eq!(check_path("").unwrap(), "");
        for bad in ["../x", "a/../b", "a\\b", "a//b"] {
            assert!(check_path(bad).is_err(), "{bad}");
        }
        assert!(check_slug("stripe-payments-2").is_ok());
        for bad in ["", "-x", "A", "a/b", "a.b"] {
            assert!(check_slug(bad).is_err(), "{bad}");
        }
        assert!(check_project(Some("../p")).is_err());
        assert_eq!(check_project(Some("")).unwrap(), None);
    }
}
