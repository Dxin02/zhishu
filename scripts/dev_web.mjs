import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const port = "5173";

function listPids() {
  try {
    const stdout = execFileSync("lsof", ["-nP", "-t", `-iTCP:${port}`, "-sTCP:LISTEN"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    return stdout
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
  } catch (error) {
    if (error.status === 1) return [];
    throw error;
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function readCommand(pid) {
  try {
    return execFileSync("ps", ["-p", String(pid), "-o", "args="], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    }).trim();
  } catch {
    return "";
  }
}

function readCwd(pid) {
  try {
    return execFileSync("readlink", [`/proc/${pid}/cwd`], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    }).trim();
  } catch {
    return "";
  }
}

function readProcessGroupId(pid) {
  try {
    return execFileSync("ps", ["-p", String(pid), "-o", "pgid="], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    }).trim();
  } catch {
    return "";
  }
}

function isRepoViteProcess(command, cwd) {
  return (
    cwd.startsWith(repoRoot) &&
    (command.includes("vite") || command.includes("node") || command.includes("npm"))
  );
}

async function stopRepoViteListeners() {
  const pids = listPids();
  const processGroups = new Set();

  for (const pid of pids) {
  const command = readCommand(pid);
  const cwd = readCwd(pid);
  if (!isRepoViteProcess(command, cwd)) {
    throw new Error(
      `Port ${port} is occupied by a non-zhishu vite process. Refusing to kill it automatically: ${pid}: ${command || "(unknown)"}`
    );
  }
    const pgid = readProcessGroupId(pid);
    if (pgid) {
      processGroups.add(Number(pgid));
      continue;
    }
    processGroups.add(Number(pid));
  }

  for (const pgid of processGroups) {
    try {
      process.kill(-pgid, "SIGCONT");
    } catch {}
    try {
      process.kill(-pgid, "SIGTERM");
    } catch {}
  }

  for (let attempt = 0; attempt < 30; attempt += 1) {
    if (listPids().length === 0) return;
    await sleep(100);
  }

  for (const pgid of processGroups) {
    try {
      process.kill(-pgid, "SIGKILL");
    } catch {}
  }

  for (let attempt = 0; attempt < 20; attempt += 1) {
    if (listPids().length === 0) return;
    await sleep(100);
  }

  const remaining = listPids();
  if (remaining.length > 0) {
    const details = remaining
      .map((pid) => `${pid}: ${readCommand(pid) || "(unknown)"}`)
      .join("; ");
    throw new Error(`Port ${port} is still occupied after cleanup: ${details}`);
  }
}

await stopRepoViteListeners();

execFileSync("npm", ["--workspace", "apps/web", "run", "dev"], {
  cwd: repoRoot,
  stdio: "inherit",
});
