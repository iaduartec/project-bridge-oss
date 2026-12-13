# Project Bridge

**Switch agents. Keep context. Continue working.**

[English](README.md) · [PyPI](https://pypi.org/project/project-bridge-oss/) · [Documentación](docs/index.md) · [MIT](LICENSE)

**Cambia de agente de programación en la misma copia de Git sin copiar el historial del chat.** Project Bridge es una CLI local y un servidor del protocolo MCP (Model Context Protocol). Los agentes pueden consultar el trabajo en curso, las decisiones y las solicitudes de revisión. **Alpha** · Python 3.11+ · Git · sin dependencias de ejecución externas a Python.

Por ejemplo, Codex anuncia que va a trabajar en `app.py` y añade una función. Quien revisa con Claude Code puede consultar el encargo pendiente, leer el diff de Git y registrar su decisión. Al volver, Codex puede recuperar el resultado. Ambos agentes deben participar. La reserva de tarea (*claim*) caduca y puede avisar de solapamientos, pero **no bloquea archivos ni evita conflictos de Git**.

## Prueba un traspaso sin cuenta

Desde un directorio nuevo con Git y Python 3.11+ (en Windows puedes usar `py -3`), ejecuta el ejemplo desde el código fuente. Simula ambos agentes, edita un archivo en un repositorio temporal y lo elimina al salir. No requiere clientes, claves ni instalar el paquete.

```bash
git clone https://github.com/iaduartec/project-bridge-oss.git
cd project-bridge-oss
python3 examples/two_agent_handoff.py
```

Extracto de la salida del ejemplo

```text
codex -> claude-code: review requested
claude-code sees 1 pending handoff
claude-code completed review: approved
codex released claim
```

[Ver la demo de terminal](assets/handoff.gif) (19 segundos, agentes simulados y salida seleccionada) · [Revisión real de Codex → OpenCode → Codex](docs/live-handoff.md)

En la prueba real, OpenCode detectó un fallo al recibir un nombre vacío después de cerrar la primera sesión de Codex. Una nueva sesión recuperó la revisión y liberó la tarea. La [comparativa](docs/benchmarks.md) también muestra cuándo conviene leer un archivo de traspaso corto.

## Instala la CLI

Elige un comando. La [alpha publicada](https://pypi.org/project/project-bridge-oss/) puede ir por detrás del código del repositorio.

```bash
uv tool install --prerelease allow project-bridge-oss
# Alternativa con pipx
pipx install project-bridge-oss --pip-args="--pre"
# Desde el directorio clonado project-bridge-oss
uv tool install .
```

Con la versión del código fuente en PATH, ejecuta `bash examples/demo.sh` para probar el flujo por terminal. La [guía del kit sin conexión](docs/getting-started.md) explica cómo usarlo sin PyPI.

## Conecta un cliente

En un repositorio Git de confianza, elige solo los clientes que uses. Puedes sustituir `codex` por `opencode`, `claude-code`, `gemini-cli` o `agy`. Si omites `--agents` se seleccionan Codex y OpenCode. Revisa la vista previa antes de escribir instrucciones del proyecto, reglas de exclusión y configuración del cliente.

```bash
bridge init --agents codex --dry-run
bridge init --agents codex
bridge status
bridge doctor --offline
```

Revisa los comandos configurados antes de ejecutar `bridge doctor` en vivo. Puede iniciar clientes y servidores MCP. La configuración, la detección por el cliente, la carga y la ejecución son comprobaciones distintas. Pide al cliente que invoque `project_status` y repite `bridge doctor`. Una prueba directa del servidor deja sin verificar la operación del cliente. Los clientes deshabilitados se omiten.

| Cliente | Evidencia registrada en la [matriz de compatibilidad](docs/research/compatibility-matrix.md) |
| --- | --- |
| OpenCode V2 | Revisión real; carga de MCP y plugin y cierre `idle` verificados en modo paquete y kit (instalaciones aisladas incluidas). |
| Codex | Llamadas MCP en dos sesiones con ejecutable explícito. Hooks pendientes. |
| Claude Code, Gemini CLI, Antigravity | Experimentales. Pueden requerir aprobación, confianza o vinculación del proyecto. |
| Otros clientes MCP | Pruebas de protocolo por stdio. Comprueba tu cliente por separado. |

[Integraciones](docs/integrations.md) · [Solución de problemas](docs/troubleshooting.md)

## Datos y límites

- Git es la fuente de verdad del código. Bridge guarda la coordinación en `.agents/state/project-bridge.sqlite`. Los clones independientes no comparten esa base automáticamente.
- El motor funciona sin servicios en la nube ni telemetría. Las rutas y los textos pueden contener datos sensibles. Evita incluir secretos en los resúmenes y revisa qué envía cada cliente a su proveedor. SQLite no está cifrado.
- El historial crece localmente. `bridge export` genera una instantánea limitada. `bridge uninstall` conserva los datos por defecto. Consulta la [guía de privacidad](docs/security/privacy.md) antes de compartirlos o eliminarlos.
- En Windows nativo, prioriza el paquete. Los lanzadores del kit y algunos hooks requieren un shell POSIX. Consulta la [arquitectura](docs/architecture.md) y las [pruebas locales de rendimiento](docs/benchmarks.md).

[Seguridad](SECURITY.md) · [Soporte](SUPPORT.md) · [Contribuir](CONTRIBUTING.md) · [Hoja de ruta](ROADMAP.md) · [Cambios](CHANGELOG.md)
