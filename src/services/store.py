"""Almacén acumulado de ofertas (SQLite). Cada búsqueda suma ofertas nuevas sin duplicar."""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DB_PATH = Path(os.environ.get("TRENDS_DB", "data/trends.db"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (
    id           TEXT PRIMARY KEY,
    site         TEXT,
    title        TEXT,
    company      TEXT,
    description  TEXT,
    job_url      TEXT,
    date_posted  TEXT,
    search_term  TEXT,
    location     TEXT,
    first_seen   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_offers_location ON offers(location);
CREATE TABLE IF NOT EXISTS ignored_terms (
    term         TEXT PRIMARY KEY  -- en minúscula
);
CREATE TABLE IF NOT EXISTS searches (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    search_term  TEXT NOT NULL,
    location     TEXT NOT NULL,
    run_at       TEXT NOT NULL,
    found        INTEGER NOT NULL,
    new          INTEGER NOT NULL
);
"""


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(_SCHEMA)
    return conn


def save_offers(
    offers: pd.DataFrame, search_term: str, location: str, db_path: Path | None = None
) -> int:
    """Guarda las ofertas que aún no existan. Devuelve cuántas eran nuevas."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = [
        (
            str(r.id), r.site, r.title, r.company, r.description, r.job_url,
            None if pd.isna(r.date_posted) else str(r.date_posted),
            search_term, location, now,
        )
        for r in offers.astype(object).where(offers.notna(), None).itertuples(index=False)
    ]
    with closing(_connect(db_path)) as conn, conn:
        before = conn.total_changes
        conn.executemany(
            "INSERT OR IGNORE INTO offers (id, site, title, company, description, job_url,"
            " date_posted, search_term, location, first_seen) VALUES (?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        new = conn.total_changes - before
        conn.execute(
            "INSERT INTO searches (search_term, location, run_at, found, new) VALUES (?,?,?,?,?)",
            (search_term, location, now, len(rows), new),
        )
    return new


def load_offers(location: str | None = None, db_path: Path | None = None) -> pd.DataFrame:
    """Todas las ofertas acumuladas (opcionalmente solo las de una ubicación buscada)."""
    query = "SELECT id, title, company, description, search_term, location FROM offers"
    params: tuple = ()
    if location:
        query += " WHERE location = ? COLLATE NOCASE"
        params = (location,)
    with closing(_connect(db_path)) as conn:
        return pd.read_sql_query(query, conn, params=params)


def add_ignored(terms: list[str], db_path: Path | None = None) -> None:
    """Marca términos como ruido: no volverán a salir como tecnología ni como frase."""
    with closing(_connect(db_path)) as conn, conn:
        conn.executemany(
            "INSERT OR IGNORE INTO ignored_terms (term) VALUES (?)",
            [(t.strip().lower(),) for t in terms if t.strip()],
        )


def remove_ignored(terms: list[str], db_path: Path | None = None) -> None:
    with closing(_connect(db_path)) as conn, conn:
        conn.executemany(
            "DELETE FROM ignored_terms WHERE term = ?", [(t.strip().lower(),) for t in terms]
        )


def load_ignored(db_path: Path | None = None) -> set[str]:
    with closing(_connect(db_path)) as conn:
        return {row[0] for row in conn.execute("SELECT term FROM ignored_terms")}
