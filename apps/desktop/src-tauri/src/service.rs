// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
//! Supervises the `myai-core` local service.
//!
//! Startup protocol: the service prints one line `MYAI_CORE_READY {json}` to stdout once
//! it is listening. The JSON names its base URL and the *file* holding the API token; the
//! shell reads the token from that file (owner-only permissions) and never from stdout.
//! This keeps the platform data-directory convention in exactly one place (Python).
//!
//! In release builds the service is a bundled sidecar (`binaries/myai-core-<triple>`).
//! In debug builds, when no sidecar has been built, we fall back to `uv run myai-core`
//! from the repository so `pnpm tauri dev` works out of the box.

use std::{
    fs,
    path::PathBuf,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

use serde::{Deserialize, Serialize};
use tauri::AppHandle;
use tauri_plugin_shell::{
    process::{CommandChild, CommandEvent},
    ShellExt,
};

const READY_PREFIX: &str = "MYAI_CORE_READY ";
const READY_TIMEOUT: Duration = Duration::from_secs(45);
const SIDECAR_NAME: &str = "myai-core";

#[derive(Debug, Clone, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum ServiceState {
    Starting,
    Running { base_url: String, pid: Option<u32> },
    Failed { error: String },
}

#[derive(Debug, Clone, Serialize)]
pub struct ServiceCredentials {
    pub base_url: String,
    pub token: String,
}

#[derive(Debug, Deserialize)]
struct ReadyPayload {
    base_url: String,
    token_file: PathBuf,
    pid: Option<u32>,
}

#[derive(Debug, thiserror::Error)]
pub enum ServiceError {
    #[error("the local AI service is still starting")]
    NotReady,
    #[error("the local AI service failed to start: {0}")]
    Failed(String),
    #[error("could not read the local API token: {0}")]
    Token(String),
    #[error("could not launch the local AI service: {0}")]
    Spawn(String),
}

#[derive(Default)]
struct Inner {
    state: Option<ServiceState>,
    child: Option<CommandChild>,
    token_file: Option<PathBuf>,
    generation: u64,
}

pub struct ServiceManager {
    inner: Mutex<Inner>,
}

impl ServiceManager {
    pub fn new() -> Self {
        Self {
            inner: Mutex::new(Inner::default()),
        }
    }

    pub fn state(&self) -> ServiceState {
        self.inner
            .lock()
            .expect("service mutex poisoned")
            .state
            .clone()
            .unwrap_or(ServiceState::Starting)
    }

    pub fn credentials(&self) -> Result<ServiceCredentials, ServiceError> {
        let (state, token_file) = {
            let inner = self.inner.lock().expect("service mutex poisoned");
            (inner.state.clone(), inner.token_file.clone())
        };
        match state {
            Some(ServiceState::Running { base_url, .. }) => {
                let token_file = token_file.ok_or(ServiceError::NotReady)?;
                let token = fs::read_to_string(&token_file)
                    .map_err(|e| ServiceError::Token(e.to_string()))?
                    .trim()
                    .to_owned();
                if token.is_empty() {
                    return Err(ServiceError::Token("token file is empty".into()));
                }
                Ok(ServiceCredentials { base_url, token })
            }
            Some(ServiceState::Failed { error }) => Err(ServiceError::Failed(error)),
            _ => Err(ServiceError::NotReady),
        }
    }

    /// Spawn the service and watch its output for as long as it lives.
    ///
    /// Every spawn gets a generation number, and the watcher below only writes state while
    /// its own generation is still the current one. Without that, `restart` is a race it can
    /// lose: `stop` kills the old child, `start` sets `Starting`, and then the *previous*
    /// child's `Terminated` event arrives and overwrites the new attempt with the old one's
    /// failure. The symptom would be a "Try again" button that reports a fresh failure
    /// having just started a perfectly good service.
    pub fn start(self: &Arc<Self>, app: &AppHandle) {
        let generation = {
            let mut inner = self.inner.lock().expect("service mutex poisoned");
            inner.generation = inner.generation.wrapping_add(1);
            inner.state = Some(ServiceState::Starting);
            inner.generation
        };
        let spawned = spawn_service(app);
        let (mut rx, child) = match spawned {
            Ok(pair) => pair,
            Err(err) => {
                log::error!("{err}");
                self.fail(generation, err.to_string());
                return;
            }
        };
        let pid = child.pid();
        {
            let mut inner = self.inner.lock().expect("service mutex poisoned");
            inner.child = Some(child);
        }

        let manager = Arc::clone(self);
        tauri::async_runtime::spawn(async move {
            let started = Instant::now();
            let mut stderr_tail: Vec<String> = Vec::new();
            loop {
                let remaining = READY_TIMEOUT.saturating_sub(started.elapsed());
                if remaining.is_zero() && !manager.is_running() {
                    manager.fail(
                        generation,
                        format!(
                            "timed out after {}s waiting for the service to report ready.\n{}",
                            READY_TIMEOUT.as_secs(),
                            stderr_tail.join("\n")
                        ),
                    );
                    break;
                }
                // Once the service is up there is no deadline left to enforce, so block
                // until it says something or dies. The deadline arm below kept a 50ms
                // timeout here for the lifetime of the app, which is a wakeup twenty times
                // a second forever to re-check a deadline that had already passed.
                let event = if manager.is_running() {
                    Ok(rx.recv().await)
                } else {
                    tokio::time::timeout(remaining.max(Duration::from_millis(50)), rx.recv()).await
                };
                match event {
                    Ok(Some(CommandEvent::Stdout(bytes))) => {
                        let line = String::from_utf8_lossy(&bytes);
                        if let Some(json) = line.trim().strip_prefix(READY_PREFIX) {
                            match serde_json::from_str::<ReadyPayload>(json) {
                                Ok(ready) => manager.ready(generation, ready, pid),
                                Err(e) => {
                                    manager.fail(generation, format!("malformed ready line: {e}"))
                                }
                            }
                        } else {
                            log::debug!("myai-core: {}", line.trim_end());
                        }
                    }
                    Ok(Some(CommandEvent::Stderr(bytes))) => {
                        let line = String::from_utf8_lossy(&bytes).trim_end().to_owned();
                        log::debug!("myai-core: {line}");
                        stderr_tail.push(line);
                        if stderr_tail.len() > 40 {
                            stderr_tail.remove(0);
                        }
                    }
                    Ok(Some(CommandEvent::Error(err))) => {
                        manager.fail(generation, format!("process error: {err}"));
                        break;
                    }
                    Ok(Some(CommandEvent::Terminated(status))) => {
                        // Any exit reaching a *current* watcher is a failure, including a
                        // clean code 0. This service is not supposed to return; if it has,
                        // the app is now talking to a port that nothing is listening on.
                        // The previous condition let `Some(0)` through silently, so a
                        // service that shut itself down tidily left the UI reporting
                        // "running" for the rest of the session. A deliberate stop or
                        // restart does not arrive here, because `stop` retires the
                        // generation first.
                        manager.fail(
                            generation,
                            format!(
                                "the service exited (code {:?}).\n{}",
                                status.code,
                                stderr_tail.join("\n")
                            ),
                        );
                        break;
                    }
                    Ok(Some(_)) => {}
                    Ok(None) => break,
                    Err(_) => {
                        // Timeout tick; loop re-evaluates the deadline.
                    }
                }
            }
        });
    }

    pub fn restart(self: &Arc<Self>, app: &AppHandle) -> Result<(), ServiceError> {
        self.stop();
        self.start(app);
        Ok(())
    }

    /// Kill the service on purpose.
    ///
    /// Retiring the generation is the point: the child is about to emit `Terminated`, and
    /// without this the watcher would faithfully report the shutdown we just asked for as a
    /// failure — over the top of whatever `restart` had started in the meantime.
    pub fn stop(&self) {
        let child = {
            let mut inner = self.inner.lock().expect("service mutex poisoned");
            inner.generation = inner.generation.wrapping_add(1);
            inner.child.take()
        };
        if let Some(child) = child {
            if let Err(e) = child.kill() {
                log::warn!("failed to stop myai-core: {e}");
            }
        }
    }

    fn is_running(&self) -> bool {
        matches!(
            self.inner.lock().expect("service mutex poisoned").state,
            Some(ServiceState::Running { .. })
        )
    }

    fn ready(&self, generation: u64, payload: ReadyPayload, pid: u32) {
        let mut inner = self.inner.lock().expect("service mutex poisoned");
        if inner.generation != generation {
            log::debug!("ignoring ready line from a retired service attempt");
            return;
        }
        log::info!("myai-core ready at {}", payload.base_url);
        inner.token_file = Some(payload.token_file);
        inner.state = Some(ServiceState::Running {
            base_url: payload.base_url,
            pid: payload.pid.or(Some(pid)),
        });
    }

    fn fail(&self, generation: u64, error: String) {
        let mut inner = self.inner.lock().expect("service mutex poisoned");
        if inner.generation != generation {
            // A child we already replaced or deliberately killed. Reporting its death would
            // overwrite the state of the one running now.
            log::debug!("ignoring failure from a retired service attempt: {error}");
            return;
        }
        log::error!("myai-core failed: {error}");
        inner.state = Some(ServiceState::Failed { error });
    }
}

type Spawned = (tauri::async_runtime::Receiver<CommandEvent>, CommandChild);

/// Start the bundled service, or in a debug build the repository's own copy.
///
/// The fallback hangs off the *spawn* failing, not off resolving the sidecar's path. It used
/// to hang off the latter, and `sidecar()` only builds a path — it never looks at the disk,
/// so with no binary bundled it returned `Ok` and the fallback was unreachable. Every
/// `pnpm tauri dev` without a prior `build-sidecar` therefore died with a bare "No such file
/// or directory" where it was supposed to run the service out of the monorepo.
fn spawn_service(app: &AppHandle) -> Result<Spawned, ServiceError> {
    let bundled = match app.shell().sidecar(SIDECAR_NAME) {
        Ok(cmd) => cmd.spawn().map_err(|e| e.to_string()),
        Err(resolve_err) => Err(resolve_err.to_string()),
    };
    match bundled {
        Ok(spawned) => Ok(spawned),
        Err(why) if cfg!(debug_assertions) => {
            log::warn!("bundled sidecar unavailable ({why}); falling back to `uv run myai-core`");
            spawn_dev_service(app)
        }
        Err(why) => Err(ServiceError::Spawn(why)),
    }
}

/// Debug-only: run the service from the monorepo with uv.
fn spawn_dev_service(app: &AppHandle) -> Result<Spawned, ServiceError> {
    let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../..")
        .canonicalize()
        .map_err(|e| ServiceError::Spawn(format!("cannot resolve repository root: {e}")))?;
    app.shell()
        .command("uv")
        .args([
            "run",
            "--project",
            &repo_root.to_string_lossy(),
            "myai-core",
        ])
        .current_dir(repo_root)
        .spawn()
        .map_err(|e| ServiceError::Spawn(format!("{e} (is `uv` installed and on PATH?)")))
}
