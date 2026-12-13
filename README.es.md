<p align="center"><img src="assets/logo.svg" alt="Logo de Project Bridge" width="110"></p>

# Project Bridge

**Coordinación local-first para agentes de programación con IA.**

**Cambia de agente. Conserva el contexto. Sigue trabajando.**

[![Licencia: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Estado: 0.1.0 alpha](https://img.shields.io/badge/status-0.1.0a3%20alpha-orange.svg)](CHANGELOG.md)

> **Un proyecto. Varios agentes. Contexto compartido.**

Project Bridge permite que distintos agentes de programación con IA — Codex,
OpenCode, Claude Code, Gemini CLI / Antigravity y otros — trabajen sobre el
**mismo** repositorio sin perder contexto, duplicar trabajo ni pisarse los
archivos. Es una capa de coordinación pequeña y local-first: estado compartido
compacto, reservas de tareas atómicas con caducidad, entregas estructuradas
entre agentes y un registro de cambios/decisiones, todo en un único fichero
SQLite local dentro de tu repo.

**Git sigue siendo la autoridad sobre el código.** Bridge guarda solo
metadatos de coordinación — nunca contenidos de archivos, prompts ni
transcripciones. Sin daemon, sin nube, sin claves API, sin telemetría y con
**cero dependencias en tiempo de ejecución** (solo biblioteca estándar de
Python ≥ 3.11).

[English](README.md) · [Documentación](docs/getting-started.md) · [Integraciones](docs/integrations.md) · [Seguridad](SECURITY.md)

## Por qué

Los ficheros de instrucciones estáticos (`AGENTS.md`, `CLAUDE.md`, …) ya están
resueltos: todos los agentes los leen. Los subagentes dentro de cada producto
también. Lo que no está resuelto es la coordinación **entre proveedores**
sobre el mismo repo: al cambiar de Codex a OpenCode (o pasar una revisión a
Claude Code), cada agente empieza de cero, relee el repo y puede reclamar los
mismos archivos. Project Bridge cubre ese hueco con una capa neutral y
determinista (sin llamadas a modelos):

- **Contexto compartido del proyecto** — un estado compacto y con presupuesto
  de bytes (rama, HEAD, árbol de trabajo, tareas activas, cambios recientes,
  decisiones, entregas pendientes) que cualquier agente carga al empezar en
  ~2 KB en vez de rederivarlos.
- **Coordinación de tareas** — reservas advisory con TTL y detección de
  conflictos por alcance, para que dos agentes no editen los mismos archivos
  a la vez. Las reservas caducadas se recuperan, no quedan bloqueos eternos.
- **Entregas entre agentes (handoffs)** — ítems de trabajo estructurados y
  acotados (agente origen→destino, objetivo, alcance, rama/commit, pruebas,
  riesgos, instrucciones de continuación) que permiten seguir trabajando
  entre proveedores sin reproducir una conversación.
- **Registro de cambios** — quién cambió qué y qué decisiones se tomaron, con
  IDs de deduplicación y referencias git; exportable a JSON.
- **Diagnóstico** — `bridge doctor` separa «la configuración parece bien» de
  «el cliente real operó con éxito» y te dice qué comprobó y qué no.

## Inicio rápido

Desde el código fuente (pre-release):

```bash
uv tool install --pre project-bridge-oss
# o: pipx install project-bridge-oss --pip-args="--pre"
# o desde el código: uv tool install .
```
(Las 0.1.x son prereleases: `--pre` es necesario hasta la estable 0.1.0.)

En tu proyecto:

```bash
cd tu-repo            # debe ser un repo git
bridge init --agents codex,opencode,claude-code,gemini-cli
bridge status           # contexto compartido compacto
bridge doctor           # qué está configurado vs verificado de verdad
```

Después arranca tus agentes: cada uno lee el estado compartido vía MCP/hooks
y se coordina a través de Bridge. Recorrido completo:
[`docs/getting-started.md`](docs/getting-started.md); demo ejecutable:
[`examples/two_agent_handoff.py`](examples/two_agent_handoff.py).

## Cómo funciona

```
┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐
│   Codex    │  │  OpenCode  │  │Claude Code │  │ Gemini/AGY │
└─────┬──────┘  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘
      │ herramientas MCP / hooks / CLI │               │
      └──────────────┬───────────────┴───────────────┘
                     ▼
          ┌─────────────────────┐        ┌──────────────────┐
          │  Project Bridge      │        │  Git (autoridad) │
          │  .agents/state/*.    │        │  código, ramas,  │
          │  sqlite (solo local) │        │  commits, merges │
          └─────────────────────┘        └──────────────────┘
```

- Motor: Python stdlib + SQLite (WAL, migraciones versionadas con backup
  previo). Funciona totalmente offline.
- Transporte: servidor MCP stdio JSON-RPC propio (16 herramientas
  deterministas; negociación legacy 2024-11-05 → 2025-11-25 y
  `server/discover` moderno para clientes 2026-07-28).
- Distribución: paquete pip (CLI `bridge`) **o** modo kit (`bridge init
  --kit`) que copia el motor en `.agents/` para uso offline sin PyPI. Ambos
  usan el mismo formato de BD (esquema v4; v1–v3 se migran automáticamente).

Comandos clave: `init`, `integrate`, `uninstall`, `status`, `context`,
`doctor`, `tasks`, `claim`, `release`, `agents`, `handoffs`, `handoff`,
`export`, `mcp`, `call`. Salida `--json` donde tiene sentido; códigos de
salida 0 (ok), 1 (fallo de dominio), 2 (uso incorrecto).

## Integraciones

| Agente | Integración | Estado |
| --- | --- | --- |
| Codex | MCP + hooks SessionStart/Stop | **VERIFIED** (descubrimiento con proyecto trusted; probe de backend) |
| OpenCode | MCP (forma V2) + plugin V2 | **VERIFIED** (tool-call real con `opencode run` + receipt, 2026-12-13; checks de daemon pendientes) |
| Claude Code | MCP en `.mcp.json` de proyecto | EXPERIMENTAL (la CLI lo lista; la aprobación es interactiva la primera vez) |
| Gemini CLI | MCP en `.gemini/settings.json` | EXPERIMENTAL (gated por trust de carpeta; producto en transición a Antigravity) |
| Antigravity (AGY) | MCP de workspace + hooks + plugin | EXPERIMENTAL (verificado en modo kit; ver docs) |
| Cualquier cliente MCP | servidor stdio `bridge mcp` | VERIFIED (tests de protocolo + probes con clientes reales) |
| Agentes personalizados | handoffs/reclamaciones por slug | Disponible sin tocar código |

Detalle, salvedades y configuración por cliente:
[`docs/integrations.md`](docs/integrations.md) y [`integrations/`](integrations/README.md).

## Comparativa

| Capacidad | Project Bridge | Solo AGENTS.md | Claude Agent Teams | Beads | Cline Memory Bank |
| --- | --- | --- | --- | --- | --- |
| Coordinación entre proveedores, mismo repo | ✅ | ❌ | ❌ (solo Claude) | ✅ | ❌ (archivos por convención) |
| Reclamación atómica + TTL/detección de conflictos | ✅ | ❌ | ✅ (interno) | ✅ | ❌ |
| Handoffs estructurados entre agentes | ✅ | ❌ | buzón (interno) | issues | ❌ |
| Local-first, offline, sin cuenta | ✅ | ✅ | ✅ | parcial (modelo Dolt) | ✅ |
| Dependencias en tiempo de ejecución | ninguna | n/a | n/a | stack Go/Dolt | n/a |

Fuentes y salvedades:
[`docs/research/competitive-analysis.md`](docs/research/competitive-analysis.md).

## Seguridad y privacidad

Local-first y solo-metadatos por diseño. Las entradas se sanitizan (valores
con forma de secreto redactados, límites de tamaño), las rutas se validan
contra traversal y escapes por symlink, el contenido generado por otros
agentes se trata como datos no confiables, y el servidor MCP no expone shell
ni acceso arbitrario al sistema de archivos. Sin telemetría, nunca. Modelo:
[`docs/security/threat-model.md`](docs/security/threat-model.md) ·
[`docs/security/privacy.md`](docs/security/privacy.md) ·
[`SECURITY.md`](SECURITY.md).

## Limitaciones (honestas)

- Las reservas son **advisory**: Bridge avisa de conflictos; Git resuelve los
  conflictos reales. Nada impide físicamente que un agente ignore una reserva.
- Alcance monomáquina y monorepo. Sin sincronización distribuida (por diseño).
- El registro crece con el uso; la retención/compactación hoy es manual
  (`bridge export` + limpieza de `.agents/state/`); compactación avanzada en
  el roadmap.
- El estado de integración varía por cliente (ver tabla): `bridge doctor` te
  dice exactamente qué se verificó y qué no.
- Windows: las rutas MCP/CLI son nativas; los snippets de hooks con `sh -c`
  necesitan WSL o Git Bash. La validación en Windows está en CI (no bloqueante).

## Rendimiento (números locales, reproducibles)

Ejecuta `python benchmarks/bench.py` en tu máquina. En la máquina del
mantenedor (2026-12-13, repo temporal aislado): status ≈ 5,6 ms (mediana),
record_change ≈ 4,4 ms, claim+release ≈ 3,7 ms, ciclo completo de handoff
≈ 12,3 ms; contexto compacto de 481 bytes sobre un presupuesto de 2048;
SQLite ≈ 156 KB tras 100 cambios registrados.

## Contribuir

Ver [`CONTRIBUTING.md`](CONTRIBUTING.md). Los cambios pequeños,
deterministas y solo-stdlib con tests son los más rápidos de fusionar.

## Licencia

MIT — ver [`LICENSE`](LICENSE).
