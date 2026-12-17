mod permissions;

use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, PhysicalPosition, WindowEvent,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut};

#[derive(Default)]
struct AgentProcessState(Mutex<Option<Child>>);

#[derive(Default)]
struct AlwaysOnTopState(Mutex<bool>);

#[derive(Debug, Clone, Serialize, Deserialize)]
struct FloatingWindowState {
    x: i32,
    y: i32,
}

fn floating_state_path(app: &AppHandle) -> Option<PathBuf> {
    let dir = app.path().app_config_dir().ok()?;
    let _ = fs::create_dir_all(&dir);
    Some(dir.join("floating_state.json"))
}

fn load_floating_position(app: &AppHandle) -> Option<PhysicalPosition<i32>> {
    let path = floating_state_path(app)?;
    let raw = fs::read_to_string(path).ok()?;
    let state: FloatingWindowState = serde_json::from_str(&raw).ok()?;
    // Guard against offscreen coordinates after multi-monitor disconnects
    if state.x < -100 || state.y < -100 || state.x > 10000 || state.y > 10000 {
        return None;
    }
    Some(PhysicalPosition::new(state.x, state.y))
}

fn save_floating_position(app: &AppHandle, pos: PhysicalPosition<i32>) {
    if let Some(path) = floating_state_path(app) {
        let state = FloatingWindowState { x: pos.x, y: pos.y };
        if let Ok(json) = serde_json::to_string_pretty(&state) {
            let _ = fs::write(path, json);
        }
    }
}

fn resolve_agent_dir() -> Option<PathBuf> {
    let cwd = std::env::current_dir().ok()?;
    let candidates = [
        cwd.join("desktop-agent"),
        cwd.join("../desktop-agent"),
        cwd.join("../../desktop-agent"),
    ];
    candidates
        .into_iter()
        .find(|p| p.join("supervisor.py").is_file())
}

fn spawn_agent_supervisor() -> Option<Child> {
    let agent_dir = resolve_agent_dir()?;
    let supervisor = agent_dir.join("supervisor.py");
    #[cfg(target_os = "windows")]
    let python_exe = {
        let pw = agent_dir.join(".venv").join("Scripts").join("pythonw.exe");
        let py = agent_dir.join(".venv").join("Scripts").join("python.exe");
        if pw.is_file() {
            pw
        } else if py.is_file() {
            py
        } else {
            PathBuf::from("python")
        }
    };
    #[cfg(not(target_os = "windows"))]
    let python_exe = {
        let py = agent_dir.join(".venv").join("bin").join("python");
        if py.is_file() {
            py
        } else {
            PathBuf::from("python3")
        }
    };

    Command::new(python_exe)
        .arg(supervisor)
        .current_dir(&agent_dir)
        .spawn()
        .ok()
}

fn stop_agent_supervisor(app: &AppHandle) {
    if let Some(state) = app.try_state::<AgentProcessState>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

fn restart_agent_supervisor(app: &AppHandle) {
    stop_agent_supervisor(app);
    if let Some(state) = app.try_state::<AgentProcessState>() {
        if let Ok(mut guard) = state.0.lock() {
            *guard = spawn_agent_supervisor();
        }
    }
}

#[tauri::command]
fn toggle_mini_window(app: AppHandle) -> Result<(), String> {
    if let Some(mini) = app.get_webview_window("mini") {
        let visible = mini.is_visible().unwrap_or(false);
        if visible {
            mini.hide().map_err(|e| e.to_string())?;
        } else {
            mini.show().map_err(|e| e.to_string())?;
            mini.set_focus().map_err(|e| e.to_string())?;
        }
    }
    Ok(())
}

#[tauri::command]
fn open_workspace_window(app: AppHandle, route: Option<String>) -> Result<(), String> {
    if let Some(main_win) = app.get_webview_window("main") {
        if let Some(r) = route {
            let safe_route = permissions::sanitize_workspace_route(&r)?;
            let mut target = main_win.url().map_err(|e| e.to_string())?;
            target.set_path(safe_route);
            target.set_query(None);
            target.set_fragment(None);
            main_win.navigate(target).map_err(|e| e.to_string())?;
        }
        main_win.unminimize().map_err(|e| e.to_string())?;
        main_win.show().map_err(|e| e.to_string())?;
        main_win.set_focus().map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn hide_floating_window(app: AppHandle) -> Result<(), String> {
    if let Some(floating) = app.get_webview_window("floating") {
        floating.hide().map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn set_floating_always_on_top(app: AppHandle, enabled: bool) -> Result<(), String> {
    if let Some(state) = app.try_state::<AlwaysOnTopState>() {
        if let Ok(mut guard) = state.0.lock() {
            *guard = enabled;
        }
    }
    if let Some(floating) = app.get_webview_window("floating") {
        floating.set_always_on_top(enabled).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn launch_allowlisted_app(app_id: String) -> Result<String, String> {
    permissions::validate_and_launch_app(&app_id)
}

#[tauri::command]
fn open_approved_url(url: String) -> Result<String, String> {
    permissions::validate_and_open_url(&url)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(AgentProcessState(Mutex::new(None)))
        .manage(AlwaysOnTopState(Mutex::new(true)))
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            toggle_mini_window,
            open_workspace_window,
            hide_floating_window,
            set_floating_always_on_top,
            launch_allowlisted_app,
            open_approved_url
        ])
        .on_window_event(|window, event| match event {
            WindowEvent::CloseRequested { api, .. } => {
                // Keep ECHO alive in the system tray rather than exiting on window close
                api.prevent_close();
                let _ = window.hide();
            }
            WindowEvent::Moved(pos) => {
                if window.label() == "floating" {
                    save_floating_position(window.app_handle(), *pos);
                }
            }
            _ => {}
        })
        .setup(|app| {
            // Start self-healing background Desktop Agent supervisor if repo script is available
            if let Some(child) = spawn_agent_supervisor() {
                if let Some(state) = app.try_state::<AgentProcessState>() {
                    if let Ok(mut guard) = state.0.lock() {
                        *guard = Some(child);
                    }
                }
            }

            // Restore saved floating orb position when still within safe screen bounds
            if let (Some(floating), Some(pos)) = (
                app.get_webview_window("floating"),
                load_floating_position(app.handle()),
            ) {
                let _ = floating.set_position(pos);
            }

            // System Tray Menu
            let show_floating =
                MenuItem::with_id(app, "show_floating", "Show Floating Companion", true, None::<&str>)?;
            let toggle_mini =
                MenuItem::with_id(app, "toggle_mini", "Open Mini Assistant", true, None::<&str>)?;
            let open_workspace =
                MenuItem::with_id(app, "open_workspace", "Open Full Workspace", true, None::<&str>)?;
            let toggle_aot =
                MenuItem::with_id(app, "toggle_always_on_top", "Toggle Always on Top", true, None::<&str>)?;
            let restart_agent =
                MenuItem::with_id(app, "restart_agent", "Restart Desktop Agent", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit ECHO", true, None::<&str>)?;

            let menu = Menu::with_items(
                app,
                &[
                    &show_floating,
                    &toggle_mini,
                    &open_workspace,
                    &toggle_aot,
                    &restart_agent,
                    &quit,
                ],
            )?;

            let mut tray_builder = TrayIconBuilder::new()
                .menu(&menu)
                .tooltip("ECHO — Your Intelligent AI Assistant")
                .show_menu_on_left_click(false)
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let _ = toggle_mini_window(tray.app_handle().clone());
                    }
                })
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "show_floating" => {
                        if let Some(w) = app.get_webview_window("floating") {
                            let _ = w.show();
                            let _ = w.set_focus();
                        }
                    }
                    "toggle_mini" => {
                        let _ = toggle_mini_window(app.clone());
                    }
                    "open_workspace" => {
                        let _ = open_workspace_window(app.clone(), None);
                    }
                    "toggle_always_on_top" => {
                        let next = app
                            .try_state::<AlwaysOnTopState>()
                            .and_then(|s| s.0.lock().ok().map(|g| !*g))
                            .unwrap_or(true);
                        let _ = set_floating_always_on_top(app.clone(), next);
                    }
                    "restart_agent" => {
                        restart_agent_supervisor(app);
                    }
                    "quit" => {
                        stop_agent_supervisor(app);
                        app.exit(0);
                    }
                    _ => {}
                });

            if let Some(icon) = app.default_window_icon() {
                tray_builder = tray_builder.icon(icon.clone());
                for label in ["floating", "mini", "main"] {
                    if let Some(win) = app.get_webview_window(label) {
                        let _ = win.set_icon(icon.clone());
                    }
                }
            }
            let _tray = tray_builder.build(app)?;

            // Global Shortcut: Ctrl+Shift+E toggles Mini Assistant
            let shortcut = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::KeyE);
            let _ = app.global_shortcut().register(shortcut);
            let _ = app.global_shortcut().on_shortcut(shortcut, |app, _sc, _ev| {
                let _ = toggle_mini_window(app.clone());
            });

            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running ECHO desktop companion");
}
