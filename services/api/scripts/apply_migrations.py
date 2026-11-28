"""Apply Part A's migrations (supabase/migrations/00xx_*.sql) in order to DATABASE_URL. Idempotent.
Part B applies its own 10xx files. DATABASE_URL comes from the environment or services/api/.env.

Usage (from services/api):  .venv/Scripts/python scripts/apply_migrations.py [--dry-run]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vayunetra_api.core.config import MIGRATIONS_DIR, get_settings  # noqa: E402
from vayunetra_api.core.db import libpq_url  # noqa: E402

A_MIGRATION = re.compile(r"^00\d\d_.+\.sql$")


def a_migrations() -> list[Path]:
    return sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if A_MIGRATION.match(p.name))


def main() -> None:
    files = a_migrations()
    if "--dry-run" in sys.argv:
        print("\n".join(p.name for p in files))
        return
    url = libpq_url(get_settings().database_url)
    if not url.startswith(("postgresql://", "postgres://")):
        sys.exit("DATABASE_URL (postgresql://...) is required, e.g. the Supabase Session pooler URI.")
    import psycopg
    with psycopg.connect(url, autocommit=True) as conn:
        for f in files:
            print("applying", f.name)
            conn.execute(f.read_text(encoding="utf-8"))
    print(f"applied {len(files)} migration(s)")


if __name__ == "__main__":
    main()
