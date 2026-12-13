// Project Bridge — OpenCode V2 hook plugin.
//
// On setup it registers an adapter receipt ("plugin" component) through
// .agents/project-bridge/adapter.py; on session idle it records a git-only
// coordination snapshot through the same adapter ("idle" component), so
// other agents (Codex, AGY/Antigravity, Claude Code, Gemini CLI) can see
// where OpenCode left the working tree. It never invents decisions or tests.
//
// Why no `import { Plugin } from "@opencode/plugin"`:
// OpenCode 2.x loads a repo-local plugin only if it default-exports a
// definition with an `id` and a `setup`/`effect`. The published
// `@opencode/plugin` helper is not resolvable from a plain
// `.opencode/plugins/*.ts` file in this build, and Project Bridge must stay
// dependency-free, offline and portable (no node_modules). The runtime
// contract is declared locally below and the definition is exported directly
// — the exact shape the loader validates.
//
// Integrity: the plugin snapshots the SHA-256 of its own source at module
// load and passes it to the adapter (PROJECT_BRIDGE_PLUGIN_HASH). If the
// file changed on disk after load, the adapter refuses to credit the stale
// in-memory copy — setup fails loudly instead of certifying old code.
//
// Portability: the repository root comes from OpenCode's own location
// (`ctx.location.project.canonical` / `ctx.location.directory`), re-resolved
// with git so a session started in a subdirectory still finds the root. No
// absolute path and no project name is hardcoded in versioned files.
// Resolution order in package mode: PROJECT_BRIDGE_ADAPTER override, then
// the kit adapter file when present, then PROJECT_BRIDGE_PYTHON, then the
// per-machine `.agents/config/local.json` written by `bridge init` (the
// interpreter and package path of the Bridge installation chosen there —
// this is what makes uv/pipx-isolated installs work when OpenCode's PATH
// differs from the terminal's), then `python3 -m project_bridge.adapter`.

import { execFile } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import { createHash } from "node:crypto"
import { isAbsolute } from "node:path"
import { fileURLToPath } from "node:url"

const AGENT = "opencode"
const REL_ADAPTER = ".agents/project-bridge/adapter.py"
const IDLE_EVENTS = new Set(["session.idle", "session.execution.succeeded"])
const SOURCE_HASH = (() => {
  try {
    const bytes = readFileSync(fileURLToPath(import.meta.url))
    return createHash("sha256").update(bytes).digest("hex")
  } catch {
    return ""
  }
})()

type BridgeEvent = { type: string; sessionID?: string }

type PluginContext = {
  location?: {
    directory?: string
    project?: { id?: string; canonical?: string }
  }
  event: {
    subscribe(options?: { signal?: AbortSignal }): AsyncIterable<BridgeEvent>
  }
}

type PluginDefinition = {
  id: string
  setup(ctx: PluginContext): void | (() => void) | Promise<void | (() => void)>
}

type ExecResult = { code: number; stdout: string; stderr: string }

function exec(
  cmd: string,
  args: string[],
  opts: { cwd?: string; env?: Record<string, string | undefined>; input?: string } = {},
): Promise<ExecResult> {
  return new Promise((resolve) => {
    const child = execFile(
      cmd,
      args,
      { cwd: opts.cwd, env: opts.env, timeout: 10_000, maxBuffer: 1024 * 1024 },
      (err, stdout, stderr) => {
        const raw = (err as { code?: unknown } | null)?.code
        const code = typeof raw === "number" ? raw : err ? 1 : 0
        resolve({ code, stdout: String(stdout ?? ""), stderr: String(stderr ?? "") })
      },
    )
    // The adapter may exit before reading stdin (e.g. refusing stale plugin
    // source); an unhandled EPIPE would crash the host session.
    child.stdin?.on("error", () => {})
    child.stdin?.end(opts.input ?? "")
  })
}

async function resolveRoot(base: string): Promise<string> {
  const git = await exec("git", ["-C", base, "rev-parse", "--show-toplevel"])
  if (git.code === 0 && git.stdout.trim()) return git.stdout.trim()
  return base
}

// Per-machine Bridge installation recorded by `bridge init` in package mode
// (gitignored; refreshed by re-running init/integrate). Absent or invalid
// config falls through to the PATH-based defaults below.
function localBridgeConfig(root: string): { python: string; pythonpath: string } | null {
  try {
    const parsed = JSON.parse(readFileSync(`${root}/.agents/config/local.json`, "utf8"))
    const python = String(parsed?.python_executable ?? "")
    const pythonpath = String(parsed?.pythonpath ?? "")
    // Only the absolute interpreter recorded by `bridge init` is trusted
    // here; relative names fall through to the environment/PATH defaults.
    if (python && isAbsolute(python) && existsSync(python)) return { python, pythonpath }
  } catch {
    // No local config on this machine: use the environment/PATH defaults.
  }
  return null
}

function adapterArgs(
  root: string,
  component: string,
): { cmd: string; args: string[]; env?: Record<string, string> } {
  const py = process.env.PROJECT_BRIDGE_PYTHON || "python3"
  const override = process.env.PROJECT_BRIDGE_ADAPTER
  if (override) return { cmd: py, args: override.split(" ").filter(Boolean).concat([AGENT, component]) }
  const script = `${root}/${REL_ADAPTER}`
  if (existsSync(script)) return { cmd: py, args: [script, AGENT, component] }
  if (!process.env.PROJECT_BRIDGE_PYTHON) {
    const local = localBridgeConfig(root)
    if (local) {
      const env: Record<string, string> = {}
      if (local.pythonpath) {
        const sep = process.platform === "win32" ? ";" : ":"
        const existing = process.env.PYTHONPATH
        env.PYTHONPATH = existing ? `${local.pythonpath}${sep}${existing}` : local.pythonpath
      }
      return { cmd: local.python, args: ["-m", "project_bridge.adapter", AGENT, component], env }
    }
  }
  return { cmd: py, args: ["-m", "project_bridge.adapter", AGENT, component] }
}

const projectBridge: PluginDefinition = {
  id: "project-bridge",

  async setup(ctx) {
    const base = ctx.location?.project?.canonical || ctx.location?.directory
    if (!base) return

    // Git root is authoritative: works even when the session opens in a subdir.
    const root = await resolveRoot(base)
    if (!existsSync(`${root}/${REL_ADAPTER}`) && !process.env.PROJECT_BRIDGE_ADAPTER) {
      // Package mode without kit files: still useful via module entry point.
    }

    const env = {
      ...process.env,
      PROJECT_BRIDGE_ROOT: root,
      PROJECT_BRIDGE_AGENT: AGENT,
      PROJECT_BRIDGE_PLUGIN_HASH: SOURCE_HASH,
    }

    // Register the "plugin loaded" receipt. If the source changed on disk
    // since this module was loaded, the adapter refuses (non-zero exit) and
    // setup throws — stale code must not certify itself.
    const boot = adapterArgs(root, "plugin")
    const bootResult = await exec(boot.cmd, boot.args, {
      cwd: root,
      env: { ...env, ...(boot.env ?? {}) },
      input: "{}",
    })
    if (bootResult.code !== 0) {
      throw new Error(`project-bridge adapter refused loaded plugin: ${bootResult.stderr.slice(0, 200)}`)
    }
    let loadedConfigHash = ""
    let loadedVersion = ""
    try {
      const parsed = JSON.parse(bootResult.stdout.trim())
      loadedConfigHash = String(parsed.config_hash ?? "")
      loadedVersion = String(parsed.bridge_version ?? "")
    } catch {
      // Adapter output contract changed; idle receipts fall back to disk state.
    }

    const controller = new AbortController()
    // Minimal dedup: one auto-record per idle event, never two concurrently
    // for the same session (guards against duplicated event delivery).
    const inFlight = new Set<string>()

    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
          if (!IDLE_EVENTS.has(event.type)) continue
          const sessionID = String(event.sessionID ?? "unknown")
          if (inFlight.has(sessionID)) continue
          inFlight.add(sessionID)
          try {
            const idle = adapterArgs(root, "idle")
            const r = await exec(idle.cmd, idle.args, {
              cwd: root,
              env: {
                ...env,
                ...(idle.env ?? {}),
                PROJECT_BRIDGE_SESSION_ID: sessionID,
                ...(loadedConfigHash ? { PROJECT_BRIDGE_LOADED_CONFIG_HASH: loadedConfigHash } : {}),
                ...(loadedVersion ? { PROJECT_BRIDGE_LOADED_VERSION: loadedVersion } : {}),
              },
              input: JSON.stringify({ session_id: sessionID }),
            })
            if (r.code !== 0) {
              console.warn("[project-bridge] idle adapter failed:", r.stderr.slice(0, 200))
            }
          } catch (err) {
            // Coordination must never break the session.
            console.warn("[project-bridge] idle adapter error:", String(err).slice(0, 200))
          } finally {
            inFlight.delete(sessionID)
          }
        }
      } catch {
        // Aborted on unload/reload — expected.
      }
    })()

    return () => controller.abort()
  },
}

export default projectBridge
