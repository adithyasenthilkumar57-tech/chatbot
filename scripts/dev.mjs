import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const webDir = path.join(rootDir, "apps", "web");

const isWin = process.platform === "win32";
const venvPython = isWin
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");

const pythonCmd = fs.existsSync(venvPython) ? venvPython : "python";
const nextBin = path.join(webDir, "node_modules", "next", "dist", "bin", "next");

console.log(
  "\x1b[35m[ECHO]\x1b[0m Starting FastAPI Backend (http://127.0.0.1:8000) & Next.js Workspace (http://localhost:3000)...\n"
);

const backend = spawn(
  pythonCmd,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"],
  { cwd: backendDir, stdio: "inherit", shell: false }
);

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

web.on("exit", (code) => {
  if (code !== null && code !== 0) {
    console.error(`\x1b[31m[ECHO Web]\x1b[0m exited with code ${code}`);
  }
});
