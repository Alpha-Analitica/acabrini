"""Where the database connection comes from.

Order of precedence:
1. ANALITICA_CONN_STR - a full ODBC connection string (environment or this folder's .env).
2. DB_HOST, DB_NAME, DB_USER, DB_PASS - environment or this folder's .env.
3. AA_Backend's own connection: the `<APP_ENV>_srvc_conn` string in
   AA_Backend/FastAPI/classes/cConnection.py (APP_ENV from AA_Backend/.env, default aws_dev).
   AA_Backend's CLAUDE.md names that file as the place where the real connection strings live.
4. DB_HOST, DB_NAME, DB_USER, DB_PASS from AA_Backend/.env.
5. Nothing found -> demo mode with sample data.

AA_Backend is looked up next to this app and next to each of its parent folders
(for example Conformity360/AA_Backend); set AA_BACKEND_DIR to point elsewhere.
Credentials are only read at run time and are never copied into this project.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_KEYS = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASS")


def _parse_env(path: Path, only: tuple[str, ...] | None = None) -> dict[str, str]:
    values = {}
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if only is None or key in only:
            values[key] = value.strip().strip('"').strip("'")
    return values


def _build_from_parts(env: dict[str, str]) -> str | None:
    host, name, user, pwd = (env.get(k) for k in DB_KEYS)
    if not (host and name and user and pwd):
        return None
    driver = env.get("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    safe_pwd = pwd.replace("}", "}}")  # braces let the password contain ; or =
    # Same options AA_Backend uses in FastAPI/db.py
    return (f"DRIVER={{{driver}}};SERVER={host};DATABASE={name};UID={user};PWD={{{safe_pwd}}};"
            "Encrypt=yes;TrustServerCertificate=yes;")


def _from_cconnection(aa_dir: Path, app_env: str) -> str | None:
    path = aa_dir / "FastAPI" / "classes" / "cConnection.py"
    if not path.exists():
        return None
    # Read the string literal; the file is not imported or executed.
    m = re.search(rf'{re.escape(app_env)}_srvc_conn\s*=\s*r?"([^"]+)"', path.read_text(encoding="utf-8"))
    return m.group(1) if m and "Server=" in m.group(1) else None


def _find_aa_backend() -> Path | None:
    override = os.environ.get("AA_BACKEND_DIR")
    if override:
        return Path(override)
    for folder in (PROJECT_DIR, *PROJECT_DIR.parents):
        candidate = folder / "AA_Backend"
        if candidate.is_dir():
            return candidate
    return None


def load_environment() -> str | None:
    """Put a connection string in ANALITICA_CONN_STR if one can be found.
    Returns a short description of where it came from, or None (demo mode)."""
    own = PROJECT_DIR / ".env"
    own_env = _parse_env(own) if own.exists() else {}
    for k, v in own_env.items():
        os.environ.setdefault(k, v)

    if os.environ.get("ANALITICA_CONN_STR"):
        return "ANALITICA_CONN_STR"
    conn = _build_from_parts(dict(os.environ))
    if conn:
        os.environ["ANALITICA_CONN_STR"] = conn
        return "DB_* settings"

    aa_dir = _find_aa_backend()
    if aa_dir is None:
        return None
    aa_env_file = aa_dir / ".env"
    aa_env = _parse_env(aa_env_file) if aa_env_file.exists() else {}
    app_env = aa_env.get("APP_ENV", "aws_dev")

    conn = _from_cconnection(aa_dir, app_env)
    if conn:
        os.environ["ANALITICA_CONN_STR"] = conn
        return f"AA_Backend cConnection.py ({app_env})"
    conn = _build_from_parts(aa_env)
    if conn:
        os.environ["ANALITICA_CONN_STR"] = conn
        return "AA_Backend .env"
    return None


def connection_string() -> str | None:
    return os.environ.get("ANALITICA_CONN_STR")


def describe_target() -> str:
    """Server and database for display, never the password."""
    conn = connection_string() or ""
    server = re.search(r"(?i)\bserver=([^;]+)", conn)
    database = re.search(r"(?i)\bdatabase=([^;]+)", conn)
    host = server.group(1).split(".")[0] if server else "SQL Server"
    return f"{database.group(1) if database else '?'} on {host}"
