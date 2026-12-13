"""Container entrypoint helpers: wait for the database, migrate, bootstrap the admin."""
import logging
import sys
import time

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db import SessionLocal, get_engine
from app.services.bootstrap import ensure_initial_admin

log = logging.getLogger("startup")


def wait_for_db(timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("select 1"))
            return
        except Exception as exc:  # noqa: BLE001
            if time.monotonic() > deadline:
                log.error("Database not reachable: %s", exc)
                sys.exit(1)
            log.info("Waiting for database...")
            time.sleep(2)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    wait_for_db()
    log.info("Running migrations")
    command.upgrade(Config("alembic.ini"), "head")
    with SessionLocal() as db:
        ensure_initial_admin(db)
    # Book documents that were finalized before the journal engine existed (idempotent).
    import app.main  # noqa: F401  (registers the booking hooks)
    from app.services.journal_hooks import backfill
    with SessionLocal() as db:
        n = backfill(db)
        db.commit()
        if n:
            log.info("Booked %d existing documents in the journal", n)
    from app.services.periods import ensure_years
    with SessionLocal() as db:
        made = ensure_years(db)
        db.commit()
        if made:
            log.info("Created book years: %s", ", ".join(y.name for y in made))


if __name__ == "__main__":
    main()
