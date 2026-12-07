mod permissions;

use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut};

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
            let clean = if r.starts_with('/') { r } else { format!("/{}", r) };
            let _ = main_win.eval(&format!("window.location.pathname = '{}';", clean));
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
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            toggle_mini_window,
            open_workspace_window,
            hide_floating_window,
            set_floating_always_on_top,
            launch_allowlisted_app,
            open_approved_url
        ])
        .setup(|app| {
            // System Tray Menu
            let show_floating =
                MenuItem::with_id(app, "show_floating", "Show Floating Companion", true, None::<&str>)?;
            let toggle_mini =
                MenuItem::with_id(app, "toggle_mini", "Open Mini Assistant", true, None::<&str>)?;
            let open_workspace =
                MenuItem::with_id(app, "open_workspace", "Open Full Workspace", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit ECHO", true, None::<&str>)?;

            let menu = Menu::with_items(
                app,
                &[&show_floating, &toggle_mini, &open_workspace, &quit],
            )?;

            let mut tray_builder = TrayIconBuilder::new()
                .menu(&menu)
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
                    "quit" => {
                        app.exit(0);
                    }
                    _ => {}
                });

            if let Some(icon) = app.default_window_icon() {
                tray_builder = tray_builder.icon(icon.clone());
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
