//! Desktop's own Bubs engine. Desktop starts it, keeps it running and stops it, so nobody has to install
//! or start the Bubs web app. It is the Bubs app's engine run privately on a free loopback port, with the
//! same ~/.bubs folder as the web app: one set of settings, keys and chats for both. Two processes on one
//! folder are safe (SQLite WAL, and run recovery waits for a heartbeat 60 s old).
//!
//! Where the engine comes from, first found wins:
//! 1. BUBS_ENGINE_PYTHON (a python that can import bubs_core), for development;
//! 2. the engine shipped inside Desktop (resources/engine: python/ and lib/, see tools/bundle_engine.sh);
//! 3. a Bubs app installed on this computer (`bubs-app` on PATH, ~/.local/bin or ~/.bubs/app/venv).
//!
//! With the setting engine = "external", none of this runs and Desktop uses `backend_url` as before.

use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager};

use crate::AppState;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Info {
    /// "starting" | "running" | "restarting" | "missing" | "off"
    pub state: String,
    pub url: Option<String>,
    /// bundled | installed | dev
    pub source: String,
    pub note: String,
    pub restarts: u32,
}

static INFO: Mutex<Option<Info>> = Mutex::new(None);
static CHILD: Mutex<Option<Child>> = Mutex::new(None);

pub fn info() -> Info {
    INFO.lock().unwrap().clone().unwrap_or_default()
}

fn set(app: &AppHandle, f: impl FnOnce(&mut Info)) {
    let v = {
        let mut g = INFO.lock().unwrap();
        let i = g.get_or_insert_with(Info::default);
        f(i);
        i.clone()
    };
    let _ = app.emit("bubs://engine", to_json(&v));
}

pub fn to_json(i: &Info) -> Value {
    json!({"state": i.state, "url": i.url, "source": i.source, "note": i.note, "restarts": i.restarts})
}

pub const STARTING: &str = "Bubs is starting its engine. This takes a few seconds.";
pub const MISSING: &str = "This copy of Bubs Desktop has no engine inside, and no Bubs app is installed on this computer. Install the Bubs Desktop package from the Bubs release page, which has the engine inside.";

/// The address app calls go to: the engine's while it runs, or the error to show.
pub fn url() -> Result<String, String> {
    let i = info();
    match (&i.url, i.state.as_str()) {
        (Some(u), "running") => Ok(u.clone()),
        (_, "missing") => Err(MISSING.into()),
        _ if !i.note.is_empty() && i.state == "restarting" => Err(i.note.clone()),
        _ => Err(STARTING.into()),
    }
}

/// How to start the engine: the program and its leading arguments, plus extra environment.
#[derive(Clone, Debug, PartialEq)]
pub struct Launch {
    pub program: PathBuf,
    pub args: Vec<String>,
    pub pythonpath: Option<PathBuf>,
    pub source: &'static str,
}

/// Where the private Python sits inside engine/: python/bin/python3 on Linux and macOS, python\python.exe
/// on Windows (python-build-standalone's own layouts).
pub fn bundled_python(root: &Path) -> PathBuf {
    if cfg!(windows) {
        root.join("python").join("python.exe")
    } else {
        root.join("python").join("bin").join("python3")
    }
}

/// Run by the bundled Python in front of `bubs_core`: the engine stops when Desktop goes away, on every
/// system. Desktop holds the other end of the engine's stdin, so the read below ends the moment Desktop
/// quits or is killed (Linux also has PDEATHSIG; macOS and Windows have nothing like it). The engine then
/// shuts down as on Ctrl+C, and is ended outright 5 s later if a stream keeps it busy. The pipe is moved off
/// stdin first, so commands the engine runs still read an empty stdin, as before.
pub const WATCHDOG: &str = r#"import os, sys, signal, threading, runpy
_bubs_pipe = os.dup(0)
_nul = os.open(os.devnull, os.O_RDONLY)
os.dup2(_nul, 0)
os.close(_nul)
def _bubs_watch():
    try:
        while os.read(_bubs_pipe, 4096):
            pass
    except Exception:
        pass
    t = threading.Timer(5, os._exit, (0,))
    t.daemon = True
    t.start()
    try:
        signal.raise_signal(signal.SIGINT)
    except Exception:
        os._exit(0)
threading.Thread(target=_bubs_watch, daemon=True).start()
sys.argv[0] = "bubs_core"
runpy.run_module("bubs_core", run_name="__main__", alter_sys=True)
"#;

/// The engine shipped inside Desktop, if this build has one.
pub fn bundled(resources: &Path) -> Option<Launch> {
    let root = resources.join("engine");
    let py = bundled_python(&root);
    let lib = root.join("lib");
    if py.is_file() && lib.join("bubs_core").is_dir() {
        Some(Launch { program: py, args: vec!["-s".into(), "-c".into(), WATCHDOG.into()], pythonpath: Some(lib), source: "bundled" })
    } else {
        None
    }
}

pub fn find(resources: Option<&Path>) -> Option<Launch> {
    if let Some(p) = std::env::var_os("BUBS_ENGINE_PYTHON").filter(|v| !v.is_empty()) {
        return Some(Launch { program: PathBuf::from(p), args: vec!["-m".into(), "bubs_core".into()], pythonpath: None, source: "dev" });
    }
    if let Some(l) = resources.and_then(bundled) {
        return Some(l);
    }
    crate::appsetup::find_app_command().map(|p| Launch { program: p, args: vec![], pythonpath: None, source: "installed" })
}

/// A port nothing listens on now. The engine binds it a moment later; a clash only means a retry.
pub fn free_port() -> Option<u16> {
    TcpListener::bind("127.0.0.1:0").ok()?.local_addr().ok().map(|a| a.port())
}

pub fn command(l: &Launch, port: u16, log: Option<std::fs::File>) -> Command {
    let mut c = Command::new(&l.program);
    c.args(&l.args).arg("serve").arg("--port").arg(port.to_string());
    // A pipe nobody writes to: it closes when Desktop goes, which the bundled engine's watchdog notices.
    c.stdin(Stdio::piped());
    // Nothing from the user's own Python setup may change which code runs.
    for k in ["PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONINSPECT", "PYTHONEXECUTABLE"] {
        c.env_remove(k);
    }
    c.env("PYTHONNOUSERSITE", "1").env("PYTHONDONTWRITEBYTECODE", "1").env("PYTHONUNBUFFERED", "1");
    c.env("BUBS_HOME", crate::appsetup::bubs_home());
    if let Some(pp) = &l.pythonpath {
        c.env("PYTHONPATH", pp);
    }
    match log.and_then(|f| Some((f.try_clone().ok()?, f))) {
        Some((a, b)) => { c.stdout(a).stderr(b); }
        None => { c.stdout(Stdio::null()).stderr(Stdio::null()); }
    }
    #[cfg(target_os = "linux")]
    unsafe {
        use std::os::unix::process::CommandExt;
        // The engine stops with Desktop, even if Desktop is killed.
        c.pre_exec(|| {
            libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM);
            Ok(())
        });
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // No console window for the engine, and none for the commands it runs later: they share its
        // hidden console instead of each opening one.
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        c.creation_flags(CREATE_NO_WINDOW);
    }
    c
}

fn listening(port: u16) -> bool {
    let a: SocketAddr = ([127, 0, 0, 1], port).into();
    TcpStream::connect_timeout(&a, Duration::from_millis(300)).is_ok()
}

/// Seconds to wait before starting again after the engine stopped on its own: 1, 2, 4 … 30.
pub fn backoff(restarts: u32) -> u64 {
    (1u64 << restarts.min(5)).min(30)
}

fn wanted(app: &AppHandle) -> bool {
    app.state::<AppState>().settings.lock().unwrap().engine == "builtin"
}

fn log_file() -> Option<std::fs::File> {
    let home = crate::appsetup::bubs_home();
    let _ = std::fs::create_dir_all(&home);
    std::fs::OpenOptions::new().create(true).append(true).open(home.join("desktop-engine.log")).ok()
}

fn tail(n: usize) -> String {
    let p = crate::appsetup::bubs_home().join("desktop-engine.log");
    let s = std::fs::read_to_string(p).unwrap_or_default();
    let lines: Vec<&str> = s.lines().filter(|l| !l.trim().is_empty()).collect();
    lines[lines.len().saturating_sub(n)..].join(" / ")
}

/// Stop the engine now (Desktop is quitting, or the setting changed).
pub fn stop() {
    if let Some(mut c) = CHILD.lock().unwrap().take() {
        // Closing its stdin asks the bundled engine to stop (the only gentle way on Windows).
        drop(c.stdin.take());
        #[cfg(unix)]
        unsafe {
            libc::kill(c.id() as i32, libc::SIGTERM);
        }
        let t = Instant::now();
        while t.elapsed() < Duration::from_secs(3) {
            if let Ok(Some(_)) = c.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = c.kill();
        let _ = c.wait();
    }
}

/// Keeps the engine running for as long as Desktop runs and the setting asks for it.
pub fn spawn(app: AppHandle) {
    std::thread::spawn(move || supervise(app));
}

fn supervise(app: AppHandle) {
    let resources = app.path().resource_dir().ok();
    // One line per change on stderr, so a person (or CI) can see what Desktop did about its engine.
    eprintln!("bubs-desktop: engine setting {:?}, resources at {:?}", app.state::<AppState>().settings.lock().unwrap().engine, resources);
    let mut restarts: u32 = 0;
    loop {
        if !wanted(&app) {
            if CHILD.lock().unwrap().is_some() || info().state != "off" {
                eprintln!("bubs-desktop: the engine is off (setting engine = external)");
                stop();
                set(&app, |i| *i = Info { state: "off".into(), ..Default::default() });
                restart_backend(&app);
            }
            std::thread::sleep(Duration::from_secs(1));
            continue;
        }
        let Some(l) = find(resources.as_deref()) else {
            if info().state != "missing" {
                eprintln!("bubs-desktop: no engine found (looked for {:?})", resources.as_deref().map(|r| bundled_python(&r.join("engine"))));
                set(&app, |i| *i = Info { state: "missing".into(), note: MISSING.into(), ..Default::default() });
                restart_backend(&app);
            }
            std::thread::sleep(Duration::from_secs(5));
            continue;
        };
        let Some(port) = free_port() else {
            std::thread::sleep(Duration::from_secs(2));
            continue;
        };
        let url = format!("http://127.0.0.1:{port}");
        set(&app, |i| {
            i.state = if restarts == 0 { "starting".into() } else { "restarting".into() };
            i.url = Some(url.clone());
            i.source = l.source.into();
        });
        eprintln!("bubs-desktop: starting the {} engine on port {port}: {}", l.source, l.program.display());
        let child = match command(&l, port, log_file()).spawn() {
            Ok(c) => c,
            Err(e) => {
                eprintln!("bubs-desktop: couldn't start the engine: {e}");
                set(&app, |i| { i.state = "restarting".into(); i.note = format!("Couldn't start the engine: {e}"); });
                restarts += 1;
                std::thread::sleep(Duration::from_secs(backoff(restarts)));
                continue;
            }
        };
        *CHILD.lock().unwrap() = Some(child);
        // Up when the port answers (create_app takes about half a second), down if the process ends.
        let t = Instant::now();
        let mut up = false;
        while t.elapsed() < Duration::from_secs(60) {
            if exited() || !wanted(&app) {
                break;
            }
            if listening(port) {
                up = true;
                break;
            }
            std::thread::sleep(Duration::from_millis(150));
        }
        if up {
            set(&app, |i| { i.state = "running".into(); i.note.clear(); });
            restart_backend(&app);
            let since = Instant::now();
            while !exited() && wanted(&app) {
                std::thread::sleep(Duration::from_millis(500));
            }
            if since.elapsed() > Duration::from_secs(120) {
                restarts = 0; // ran fine for a while: start over quickly
            }
        }
        stop();
        if !wanted(&app) {
            continue;
        }
        restarts += 1;
        let why = tail(2);
        let wait = backoff(restarts);
        set(&app, |i| {
            i.state = "restarting".into();
            i.restarts = restarts;
            i.note = if why.is_empty() {
                format!("The engine stopped. Starting it again in {wait} s.")
            } else {
                format!("The engine stopped ({}). Starting it again in {wait} s.", crate::backend::clip(&why, 240))
            };
        });
        restart_backend(&app);
        std::thread::sleep(Duration::from_secs(wait));
    }
}

fn exited() -> bool {
    match CHILD.lock().unwrap().as_mut() {
        Some(c) => !matches!(c.try_wait(), Ok(None)),
        None => true,
    }
}

fn restart_backend(app: &AppHandle) {
    app.state::<AppState>().backend.restart_now();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn backoff_grows_and_stops_at_thirty() {
        assert_eq!(backoff(1), 2);
        assert_eq!(backoff(0), 1);
        assert_eq!(backoff(4), 16);
        assert_eq!(backoff(9), 30);
    }

    #[test]
    fn bundled_engine_needs_python_and_the_app() {
        let d = std::env::temp_dir().join(format!("bubs-engine-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        assert!(bundled(&d).is_none());
        let py = bundled_python(&d.join("engine"));
        std::fs::create_dir_all(py.parent().unwrap()).unwrap();
        std::fs::write(&py, "").unwrap();
        assert!(bundled(&d).is_none(), "no lib/bubs_core yet");
        std::fs::create_dir_all(d.join("engine/lib/bubs_core")).unwrap();
        let l = bundled(&d).unwrap();
        assert_eq!(l.source, "bundled");
        assert_eq!(l.pythonpath.as_deref(), Some(d.join("engine/lib").as_path()));
        let c = command(&l, 4321, None);
        let args: Vec<String> = c.get_args().map(|a| a.to_string_lossy().into_owned()).collect();
        assert_eq!(l.program, py);
        assert_eq!(args, ["-s", "-c", WATCHDOG, "serve", "--port", "4321"]);
        let env: Vec<(String, Option<String>)> = c.get_envs()
            .map(|(k, v)| (k.to_string_lossy().into_owned(), v.map(|v| v.to_string_lossy().into_owned()))).collect();
        assert!(env.contains(&("PYTHONNOUSERSITE".into(), Some("1".into()))));
        assert!(env.contains(&("PYTHONHOME".into(), None)), "the user's PYTHONHOME is removed");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn free_port_is_loopback_and_free() {
        let p = free_port().unwrap();
        assert!(p > 0);
        assert!(TcpListener::bind(("127.0.0.1", p)).is_ok());
    }

    #[test]
    fn url_says_why_while_not_running() {
        *INFO.lock().unwrap() = Some(Info { state: "missing".into(), ..Default::default() });
        assert_eq!(url().unwrap_err(), MISSING);
        *INFO.lock().unwrap() = Some(Info { state: "starting".into(), url: Some("http://127.0.0.1:9".into()), ..Default::default() });
        assert_eq!(url().unwrap_err(), STARTING);
        *INFO.lock().unwrap() = Some(Info { state: "running".into(), url: Some("http://127.0.0.1:9".into()), ..Default::default() });
        assert_eq!(url().unwrap(), "http://127.0.0.1:9");
        *INFO.lock().unwrap() = None;
    }
}
