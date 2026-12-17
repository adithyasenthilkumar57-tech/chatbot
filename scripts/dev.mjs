import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const agentDir = path.join(rootDir, "desktop-agent");
const webDir = path.join(rootDir, "apps", "web");

const isWin = process.platform === "win32";
const venvPython = isWin
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");

const agentVenvPython = isWin
  ? path.join(agentDir, ".venv", "Scripts", "python.exe")
  : path.join(agentDir, ".venv", "bin", "python");

const pythonCmd = fs.existsSync(venvPython) ? venvPython : "python";
const hasAgentVenv = fs.existsSync(agentVenvPython);
const agentPythonCmd = hasAgentVenv ? agentVenvPython : pythonCmd;
const nextBin = path.join(webDir, "node_modules", "next", "dist", "bin", "next");

console.log(
  `\x1b[35m[ECHO]\x1b[0m Starting Backend (:8000), Local Desktop Agent (:8765 via ${
    hasAgentVenv ? "desktop-agent/.venv" : "fallback python"
  }) & Web Workspace (:3000)...\n`
);
if (!hasAgentVenv) {
  console.warn(
    "\x1b[33m[ECHO Desktop Agent]\x1b[0m desktop-agent/.venv not found; run scripts/setup-windows.ps1 for full GUI/browser automation dependencies."
  );
}

const backend = spawn(
  pythonCmd,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"],
  { cwd: backendDir, stdio: "inherit", shell: false }
);

const desktopAgent = fs.existsSync(path.join(agentDir, "main.py"))
  ? spawn(
      agentPythonCmd,
      ["-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8765"],
      { cwd: agentDir, stdio: "inherit", shell: false }
    )
  : null;

const web = fs.existsSync(nextBin)
  ? spawn(process.execPath, [nextBin, "dev"], {
      cwd: webDir,
      stdio: "inherit",
      shell: false,
    })
  : isWin
  ? spawn("cmd.exe", ["/d", "/s", "/c", "pnpm.cmd dev"], {
      cwd: webDir,
      stdio: "inherit",
      shell: false,
    })
  : spawn("pnpm", ["dev"], {
      cwd: webDir,
      stdio: "inherit",
      shell: false,
    });

function shutdown() {
  if (!backend.killed) backend.kill();
  if (desktopAgent && !desktopAgent.killed) desktopAgent.kill();
  if (!web.killed) web.kill();
  process.exit(0);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

backend.on("exit", (code) => {
  if (code !== null && code !== 0) {
    console.error(`\x1b[31m[ECHO Backend]\x1b[0m exited with code ${code}`);
  }
});

desktopAgent?.on("exit", (code) => {
  if (code !== null && code !== 0) {
    console.error(`\x1b[31m[ECHO Desktop Agent]\x1b[0m exited with code ${code}`);
  }
});

web.on("exit", (code) => {
  if (code !== null && code !== 0) {
    console.error(`\x1b[31m[ECHO Web]\x1b[0m exited with code ${code}`);
  }
});
