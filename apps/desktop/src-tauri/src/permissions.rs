//! Native allowlist validator for computer-assistance commands in ECHO Desktop.
//! Never allows unrestricted shell commands or arbitrary binary execution.

use std::process::Command;
use url::Url;

pub fn validate_and_launch_app(app_id: &str) -> Result<String, String> {
    let normalized = app_id.trim().to_lowercase();

    #[cfg(target_os = "windows")]
    let target = match normalized.as_str() {
        "notepad" => "notepad.exe",
        "calculator" => "calc.exe",
        "explorer" => "explorer.exe",
        "vscode" => "code",
        _ => {
            return Err(format!(
                "Application '{}' is not in ECHO's allowlisted desktop apps.",
                app_id
            ))
        }
    };

    #[cfg(not(target_os = "windows"))]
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

    Ok(format!("Launched allowlisted app '{}'", normalized))
}

pub fn validate_and_open_url(raw_url: &str) -> Result<String, String> {
    let parsed = Url::parse(raw_url.trim()).map_err(|e| format!("Invalid URL: {}", e))?;
    match parsed.scheme() {
        "https" | "http" => {}
        other => {
            return Err(format!(
                "Blocked URL scheme '{}': only http/https URLs are permitted.",
                other
            ))
        }
    }

    #[cfg(target_os = "windows")]
    Command::new("cmd")
        .args(["/C", "start", "", parsed.as_str()])
        .spawn()
        .map_err(|e| format!("Failed to open browser URL: {}", e))?;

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
        assert!(err.contains("not in ECHO's allowlisted"));
    }

    #[test]
    fn rejects_non_http_url() {
        let err = validate_and_open_url("file:///etc/passwd").unwrap_err();
        assert!(err.contains("Blocked URL scheme"));
    }
}
