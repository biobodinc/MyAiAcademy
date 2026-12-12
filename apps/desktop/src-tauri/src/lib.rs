// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
//! MyAI Academy desktop shell.
//!
//! The shell is deliberately thin. Its jobs are:
//!
//! 1. Supervise the local Python service (`myai-core`) as a sidecar process.
//! 2. Hand the webview the per-installation API token read from disk (the token is never
//!    embedded in frontend code).
//! 3. Provide native affordances the webview may not have: folder picker, opening https
//!    links in the system browser.
//!
//! Everything else lives in the service or the React UI.

mod service;

use std::sync::Arc;

use tauri::{Manager, RunEvent};

use crate::service::{ServiceCredentials, ServiceManager, ServiceState};

#[tauri::command]
fn service_state(manager: tauri::State<'_, Arc<ServiceManager>>) -> ServiceState {
    manager.state()
}

#[tauri::command]
fn local_api_credentials(
    manager: tauri::State<'_, Arc<ServiceManager>>,
) -> Result<ServiceCredentials, String> {
    manager.credentials().map_err(|e| e.to_string())
}

#[tauri::command]
fn restart_service(
    app: tauri::AppHandle,
    manager: tauri::State<'_, Arc<ServiceManager>>,
) -> Result<(), String> {
    manager.restart(&app).map_err(|e| e.to_string())
}

/// Label of the window defined in `tauri.conf.json`.
const MAIN_WINDOW: &str = "main";

/// Create the main window ourselves instead of letting the config do it.
///
/// `tauri.conf.json` sets `"create": false` for this window. Created from the config, a
/// webview that refuses to start is only written to the log by `tauri-runtime-wry` and
/// there is nothing we can do about it: the process stays alive with no window, no
/// message, and - because `RunEvent::Exit` only ever fires once a window has existed -
/// the service it started keeps running too. On Windows a missing or broken WebView2
/// runtime does exactly that. Creating the window here turns that into an error we can
/// answer.
fn open_main_window(app: &mut tauri::App) -> Result<(), String> {
    let config = app
        .config()
        .app
        .windows
        .first()
        .cloned()
        .ok_or_else(|| "no window is configured".to_string())?;
    tauri::WebviewWindowBuilder::from_config(app.handle(), &config)
        .map_err(|e| e.to_string())?
        .build()
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Tell the person why nothing opened, in the only way left to us.
///
/// `tauri-plugin-dialog` cannot be used here. Its blocking dialogs go through
/// `run_on_main_thread`, and in `setup` the event loop has not started, so the work
/// would be queued and never run - a silent hang in the very place we are trying to
/// stop one. `rfd` talks to the platform directly: `MessageBoxW` on Windows, GTK on
/// Linux (already initialised by this point), AppKit on macOS.
fn no_webview(error: &str) {
    log::error!("the webview would not start: {error}");
    let detail = if cfg!(windows) {
        "MyAI Academy could not open its window because the Microsoft Edge WebView2 \
runtime is missing or will not start.\n\n\
Install the Evergreen WebView2 Runtime from Microsoft's website, then start MyAI \
Academy again. If it is already installed, repairing it from Settings > Apps usually \
fixes this.\n\n\
The local service has been stopped, so nothing is left running in the background."
    } else {
        "MyAI Academy could not open its window because the system webview is missing \
or will not start.\n\n\
On Linux the app needs WebKitGTK (`webkit2gtk-4.1`). Install it with your package \
manager, then start MyAI Academy again.\n\n\
The local service has been stopped, so nothing is left running in the background."
    };
    rfd::MessageDialog::new()
        .set_level(rfd::MessageLevel::Error)
        .set_title("MyAI Academy cannot open its window")
        .set_description(format!("{detail}\n\nTechnical detail: {error}"))
        .set_buttons(rfd::MessageButtons::Ok)
        .show();
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default();

    // Must be registered before every other plugin, per the plugin's own contract. A
    // second launch hands its arguments to the copy already running and exits, rather
    // than starting a second service on the same data folder: that one would share the
    // database and rewrite the discovery file, pointing the app at itself and leaving
    // the first service running with nobody talking to it. The service refuses this on
    // its own account too (`single_instance.py`), because it is also started directly.
    #[cfg(desktop)]
    let builder = builder.plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
        if let Some(window) = app.get_webview_window(MAIN_WINDOW) {
            // Un-minimise first: `set_focus` alone leaves a minimised window where it is,
            // so the second launch would look like nothing happened at all.
            let _ = window.unminimize();
            let _ = window.show();
            let _ = window.set_focus();
        }
    }));

    builder
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(
            tauri_plugin_log::Builder::new()
                .level(if cfg!(debug_assertions) {
                    log::LevelFilter::Debug
                } else {
                    log::LevelFilter::Info
                })
                .build(),
        )
        .setup(|app| {
            let manager = Arc::new(ServiceManager::new());
            app.manage(manager.clone());
            manager.start(app.handle());
            if let Err(error) = open_main_window(app) {
                no_webview(&error);
                manager.stop();
                // Not `app.exit(1)`: that asks the event loop to wind down, and the event
                // loop has not started yet. Leaving it to Tauri is what the person saw as
                // the app "running" forever - and with no window there is never a
                // `RunEvent::Exit`, so the service would outlive it too.
                std::process::exit(1);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            service_state,
            local_api_credentials,
            restart_service
        ])
        .build(tauri::generate_context!())
        .expect("error while building MyAI Academy")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(manager) = app.try_state::<Arc<ServiceManager>>() {
                    manager.stop();
                }
            }
        });
}
