// Tauri host: spawns the Python sidecar at startup, kills it on window close.
// In dev the sidecar is launched from the project's `.venv/bin/python`. The
// host watches stdout for the `LAA_READY <port>` line before showing the window.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::env;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use tauri::{Manager, RunEvent};

struct SidecarHandle(Mutex<Option<Child>>);

fn project_root() -> PathBuf {
    // `src-tauri/` sits one level below the project root.
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("CARGO_MANIFEST_DIR has a parent")
        .to_path_buf()
}

fn python_path() -> PathBuf {
    if let Ok(p) = env::var("LAA_PYTHON") {
        return PathBuf::from(p);
    }
    project_root().join(".venv/bin/python")
}

fn spawn_sidecar() -> anyhow::Result<Child> {
    let py = python_path();
    let main_py = project_root().join("sidecar").join("main.py");
    // Sidecar stderr is dropped when the app launches via `open -W` (macOS
    // Launch Services severs the stderr chain). Redirect to a known logfile
    // so `tail -f /tmp/laa-sidecar.log` works during dev.
    let stderr_log = std::env::temp_dir().join("laa-sidecar.log");
    log::info!("spawning sidecar: {} {}", py.display(), main_py.display());
    log::info!("sidecar stderr → {}", stderr_log.display());

    let stderr_file = File::create(&stderr_log)?;
    let mut child = Command::new(&py)
        .arg(&main_py)
        .env("LAA_PORT", "17872")
        .stdout(Stdio::piped())
        .stderr(Stdio::from(stderr_file))
        .spawn()?;

    let stdout = child.stdout.take().expect("stdout piped");
    let mut reader = BufReader::new(stdout);

    // Wait for the ready handshake — bounded by a generous line cap.
    let mut got_ready = false;
    for _ in 0..128 {
        let mut line = String::new();
        match reader.read_line(&mut line) {
            Ok(0) => break,
            Ok(_) => {
                log::info!("sidecar: {}", line.trim_end());
                if line.starts_with("LAA_READY") {
                    got_ready = true;
                    break;
                }
            }
            Err(err) => {
                log::error!("sidecar stdout read error: {err}");
                break;
            }
        }
    }
    if !got_ready {
        let _ = child.kill();
        return Err(anyhow::anyhow!("sidecar did not signal LAA_READY"));
    }

    // Drain the remaining stdout in a background thread so the pipe never fills.
    std::thread::spawn(move || {
        let mut buf = String::new();
        loop {
            buf.clear();
            match reader.read_line(&mut buf) {
                Ok(0) => break,
                Ok(_) => log::info!("sidecar: {}", buf.trim_end()),
                Err(_) => break,
            }
        }
    });

    Ok(child)
}

fn main() {
    env_logger::Builder::from_env(env_logger::Env::default().default_filter_or("info")).init();

    let sidecar = match spawn_sidecar() {
        Ok(child) => Some(child),
        Err(err) => {
            log::error!("sidecar failed to launch: {err:#}");
            None
        }
    };

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(SidecarHandle(Mutex::new(sidecar)))
        .setup(|_app| Ok(()))
        .build(tauri::generate_context!())
        .expect("failed to build tauri app");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            if let Some(handle) = app.try_state::<SidecarHandle>() {
                if let Ok(mut guard) = handle.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        }
    });
}
