"""Tiện ích đọc cấu hình kết nối PostgreSQL từ biến môi trường hoặc tệp .env cục bộ."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import quote_plus

BENCH_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BENCH_DIR / "results"
DEFAULT_ENV_FILE = BENCH_DIR / ".env"

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def load_dotenv(env_path: Path = DEFAULT_ENV_FILE) -> dict[str, str]:
    """Đọc các cặp KEY=VALUE từ tệp .env cục bộ (bỏ qua dòng trống và comment)."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def get_dsn() -> str:
    """Trả về PostgreSQL DSN theo thứ tự ưu tiên: PGDSN -> .env -> PG* env -> mặc định."""
    dotenv = load_dotenv()

    def _get(name: str, default: str = "") -> str:
        return os.environ.get(name) or dotenv.get(name) or default

    pgdsn = _get("PGDSN")
    if pgdsn:
        return pgdsn

    user = quote_plus(_get("PGUSER", "postgres"))
    password = quote_plus(_get("PGPASSWORD", "postgres"))
    host = _get("PGHOST", "localhost")
    port = _get("PGPORT", "5432")
    database = quote_plus(_get("PGDATABASE", "postgres"))
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def validate_identifier(name: str) -> str:
    """Kiểm tra tên bảng hợp lệ để tránh SQL injection khi nội suy định danh."""
    if not _IDENT_RE.match(name):
        raise ValueError(f"Tên bảng không hợp lệ: {name!r}")
    return name
