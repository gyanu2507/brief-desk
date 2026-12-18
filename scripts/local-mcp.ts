/** Start the Python MCP backend locally for scripts that run the real pipeline. */
import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

/** Read .env.local into process.env without overriding what is already set. */
export function loadEnvLocal(): void {
  const file = path.join(ROOT, ".env.local");
  if (!existsSync(file)) return;
  for (const line of readFileSync(file, "utf8").split("\n")) {
    const i = line.indexOf("=");
    if (!line || line.startsWith("#") || i < 0) continue;
    const k = line.slice(0, i);
    if (!process.env[k]) process.env[k] = line.slice(i + 1);
  }
}

/** Start the backend on `port`, point MCP_URL at it, and return the process. */
export async function startLocalMcp(port: number): Promise<ChildProcess> {
  const child = spawn("uv", ["run", "--frozen", "python", "-m", "brief_desk_mcp"], {
    cwd: path.join(ROOT, "backend"),
    env: { ...process.env, MCP_PORT: String(port), PORT: String(port), HOST: "127.0.0.1" },
    stdio: ["ignore", "ignore", "inherit"],
  });
  for (let i = 0; i < 100; i++) {
    await sleep(200);
    try {
      if ((await fetch(`http://127.0.0.1:${port}/health`)).ok) {
        process.env.MCP_URL = `http://127.0.0.1:${port}/mcp`;
        return child;
      }
    } catch {
      // booting
    }
  }
  child.kill("SIGTERM");
  throw new Error("local MCP failed to start");
}
