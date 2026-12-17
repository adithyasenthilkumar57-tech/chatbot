//! Native allowlist validator for computer-assistance commands in ECHO Desktop.
//! Never allows unrestricted shell commands, unsafe JS route injection, or arbitrary URL schemes.

use std::net::IpAddr;
use std::path::PathBuf;
use std::process::Command;
use url::{Host, Url};

pub fn sanitize_workspace_route(raw: &str) -> Result<&'static str, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed == "/" {
        return Ok("/");
    }
    if trimmed.contains("://")
        || trimmed.contains('\\')
        || trimmed.contains("..")
        || trimmed.contains("//")
        || trimmed
            .chars()
            .any(|c| c.is_control() || c.is_whitespace() || matches!(c, '\'' | '"' | '`' | ';' | '?' | '#'))
    {
        return Err("Rejected unsafe workspace route.".to_string());
    }

    let normalized = if trimmed.starts_with('/') {
        trimmed.to_string()
    } else {
        format!("/{}", trimmed)
    };

    match normalized.as_str() {
        "/" => Ok("/"),
        "/chat" => Ok("/chat"),
        "/voice" => Ok("/voice"),
        "/companion" => Ok("/companion"),
        "/computer" => Ok("/computer"),
        "/tasks" => Ok("/tasks"),
        "/projects" => Ok("/projects"),
        "/files" => Ok("/files"),
        "/knowledge" => Ok("/knowledge"),
        "/memory" => Ok("/memory"),
        "/studio" => Ok("/studio"),
        "/integrations" => Ok("/integrations"),
        "/settings" => Ok("/settings"),
        "/login" => Ok("/login"),
        "/register" => Ok("/register"),
        _ => Err(format!("Unsupported workspace route '{}'.", trimmed)),
    }
}

#[cfg(target_os = "windows")]
fn resolve_windows_executable(normalized: &str) -> Result<PathBuf, String> {
    let sys_root = std::env::var_os("SystemRoot").unwrap_or_else(|| "C:\\Windows".into());
    let sys32 = PathBuf::from(&sys_root).join("System32");

    match normalized {
        "notepad" => {
            let candidate = sys32.join("notepad.exe");
            Ok(if candidate.is_file() {
                candidate
            } else {
                PathBuf::from("notepad.exe")
            })
        }
        "calculator" => {
            let candidate = sys32.join("calc.exe");
            Ok(if candidate.is_file() {
                candidate
            } else {
                PathBuf::from("calc.exe")
            })
        }
        "explorer" => {
            let candidate = PathBuf::from(&sys_root).join("explorer.exe");
            Ok(if candidate.is_file() {
                candidate
            } else {
                PathBuf::from("explorer.exe")
            })
        }
        "vscode" => {
            let mut candidates: Vec<PathBuf> = Vec::new();
            if let Some(local) = std::env::var_os("LOCALAPPDATA") {
                candidates.push(PathBuf::from(local).join("Programs\\Microsoft VS Code\\Code.exe"));
            }
            if let Some(pf) = std::env::var_os("ProgramFiles") {
                candidates.push(PathBuf::from(pf).join("Microsoft VS Code\\Code.exe"));
            }
            if let Some(pf86) = std::env::var_os("ProgramFiles(x86)") {
                candidates.push(PathBuf::from(pf86).join("Microsoft VS Code\\Code.exe"));
            }
            candidates
                .into_iter()
                .find(|p| p.is_file())
                .ok_or_else(|| "VS Code (Code.exe) executable was not found in standard install directories.".to_string())
        }
        _ => Err(format!(
            "Application '{}' is not in ECHO's allowlisted desktop apps.",
            normalized
        )),
    }
}

pub fn validate_and_launch_app(app_id: &str) -> Result<String, String> {
    let normalized = app_id.trim().to_lowercase();
    if normalized.is_empty()
        || !normalized
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-' || c == '_')
    {
        return Err(format!("Invalid application identifier '{}'.", app_id));
    }

    #[cfg(target_os = "windows")]
    {
        let exe_path = resolve_windows_executable(&normalized)?;
        Command::new(&exe_path)
            .spawn()
            .map_err(|e| format!("Failed to launch '{}': {}", exe_path.display(), e))?;
    }

    #[cfg(not(target_os = "windows"))]
    {
        let target = match normalized.as_str() {
            "vscode" => "code",
            _ => {
                return Err(format!(
                    "Application '{}' is not mapped for this OS.",
                    app_id
                ))
            }
        };
        Command::new(target)
            .spawn()
            .map_err(|e| format!("Failed to launch '{}': {}", target, e))?;
    }

    Ok(format!("Launched allowlisted app '{}'", normalized))
}

fn is_disallowed_ip(ip: IpAddr) -> bool {
    if ip.is_loopback() || ip.is_unspecified() || ip.is_multicast() {
        return true;
    }
    match ip {
        IpAddr::V4(v4) => v4.is_private() || v4.is_link_local() || v4.is_broadcast() || v4.is_documentation(),
        IpAddr::V6(v6) => {
            let seg0 = v6.segments()[0];
            // Reject ULA fc00::/7 and link-local fe80::/10
            (seg0 & 0xfe00) == 0xfc00 || (seg0 & 0xffc0) == 0xfe80
        }
    }
}

pub fn validate_approved_url(raw_url: &str) -> Result<Url, String> {
    let trimmed = raw_url.trim();
    if trimmed.is_empty()
        || trimmed
            .chars()
            .any(|c| c.is_control() || c.is_whitespace() || matches!(c, '\'' | '"' | '`' | '\\'))
    {
        return Err("URL contains invalid whitespace or unsafe characters.".to_string());
    }

    let parsed = Url::parse(trimmed).map_err(|e| format!("Invalid URL: {}", e))?;
    if parsed.scheme() != "https" {
        return Err(format!(
            "Blocked URL scheme '{}': only https:// URLs are permitted.",
            parsed.scheme()
        ));
    }
    if !parsed.username().is_empty() || parsed.password().is_some() {
        return Err("Blocked URL containing embedded credentials.".to_string());
    }

    match parsed.host() {
        None => return Err("URL must include a valid hostname.".to_string()),
        Some(Host::Domain(domain)) => {
            let low = domain.trim_end_matches('.').to_ascii_lowercase();
            if low.is_empty()
                || low == "localhost"
                || low == "metadata.google.internal"
                || low.ends_with(".localhost")
                || low.ends_with(".local")
                || low.ends_with(".internal")
            {
                return Err(format!("Blocked local or internal host '{}'.", domain));
            }
            if let Ok(ip) = low.parse::<IpAddr>() {
                if is_disallowed_ip(ip) {
                    return Err(format!("Blocked private or loopback IP '{}'.", ip));
                }
            }
        }
        Some(Host::Ipv4(v4)) => {
            if is_disallowed_ip(IpAddr::V4(v4)) {
                return Err(format!("Blocked private or loopback IP '{}'.", v4));
            }
        }
        Some(Host::Ipv6(v6)) => {
            if is_disallowed_ip(IpAddr::V6(v6)) {
                return Err(format!("Blocked private or loopback IP '{}'.", v6));
            }
        }
    }

    Ok(parsed)
}

pub fn validate_and_open_url(raw_url: &str) -> Result<String, String> {
    let parsed = validate_approved_url(raw_url)?;

    #[cfg(target_os = "windows")]
    {
        use std::ffi::OsStr;
        use std::os::windows::ffi::OsStrExt;
        use std::ptr;

        #[link(name = "shell32")]
        extern "system" {
            fn ShellExecuteW(
                hwnd: *mut core::ffi::c_void,
                lp_operation: *const u16,
                lp_file: *const u16,
                lp_parameters: *const u16,
                lp_directory: *const u16,
                n_show_cmd: i32,
            ) -> isize;
        }

        let op: Vec<u16> = OsStr::new("open").encode_wide().chain(Some(0)).collect();
        let target: Vec<u16> = OsStr::new(parsed.as_str())
            .encode_wide()
            .chain(Some(0))
            .collect();
        // SAFETY: Both UTF-16 pointers refer to valid null-terminated stack buffers for the duration of the call.
        let rc = unsafe {
            ShellExecuteW(
                ptr::null_mut(),
                op.as_ptr(),
                target.as_ptr(),
                ptr::null(),
                ptr::null(),
                1,
            )
        };
        if rc <= 32 {
            return Err(format!(
                "Failed to open approved HTTPS URL via ShellExecuteW (code {}).",
                rc
            ));
        }
    }

    #[cfg(target_os = "macos")]
    Command::new("open")
        .arg(parsed.as_str())
        .spawn()
        .map_err(|e| format!("Failed to open browser URL: {}", e))?;

    #[cfg(all(unix, not(target_os = "macos")))]
    Command::new("xdg-open")
        .arg(parsed.as_str())
        .spawn()
        .map_err(|e| format!("Failed to open browser URL: {}", e))?;

    Ok(format!("Opened {}", parsed.as_str()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_unlisted_app() {
        let err = validate_and_launch_app("powershell").unwrap_err();
        assert!(err.contains("not in ECHO's allowlisted") || err.contains("not mapped"));
    }

    #[test]
    fn rejects_unsafe_app_characters() {
        let err = validate_and_launch_app("notepad && calc").unwrap_err();
        assert!(err.contains("Invalid application identifier"));
    }

    #[test]
    fn rejects_non_https_and_dangerous_urls() {
        for bad in [
            "file:///etc/passwd",
            "javascript:alert(1)",
            "http://example.com",
            "https://user:pass@example.com",
            "https://127.0.0.1:8000/admin",
            "https://169.254.169.254/latest/meta-data",
            "https://localhost/internal",
            "https://example.com/a\"b",
        ] {
            assert!(
                validate_approved_url(bad).is_err(),
                "Expected URL '{}' to be rejected",
                bad
            );
        }
    }

    #[test]
    fn accepts_valid_https_url() {
        let parsed = validate_approved_url("https://docs.python.org/3/").unwrap();
        assert_eq!(parsed.as_str(), "https://docs.python.org/3/");
    }

    #[test]
    fn rejects_unsafe_workspace_routes() {
        for bad in [
            "'; alert(1); //",
            "//attacker.com",
            "/../../etc/passwd",
            "javascript:alert(1)",
            "/settings?token=abc",
            "/unknown-route",
        ] {
            assert!(
                sanitize_workspace_route(bad).is_err(),
                "Expected route '{}' to be rejected",
                bad
            );
        }
    }

    #[test]
    fn accepts_valid_workspace_routes() {
        assert_eq!(sanitize_workspace_route("/").unwrap(), "/");
        assert_eq!(sanitize_workspace_route("settings").unwrap(), "/settings");
        assert_eq!(sanitize_workspace_route("/computer").unwrap(), "/computer");
    }
}
