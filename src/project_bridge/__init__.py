"""Project Bridge — shared context and coordination for multiple AI coding agents.

Git remains authoritative for code. Project Bridge stores coordination
metadata only (status, task claims, handoffs, change/decision ledger) in a
local SQLite database inside the target repo.
"""

try:
    from importlib.metadata import version as _version

    __version__ = _version("project-bridge-oss")
except Exception:  # noqa: BLE001 - kit-copy / source-tree use without install
    __version__ = "0.1.0a6"

__all__ = ["__version__"]
