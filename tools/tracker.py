import os
import sqlite3
from datetime import datetime

DB_PATH = "data/tracker.db"
STATUSES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _query(sql: str, params: tuple = (), fetch: bool = False):
    """Run one SQL command. Returns rows if fetch=True, else the new row id."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql, params)
        rows = cur.fetchall() if fetch else None
        conn.commit()
        return rows if fetch else cur.lastrowid
    finally:
        conn.close()


def init_db() -> None:
    """Create the database and table if they don't exist yet."""
    os.makedirs("data", exist_ok=True)
    _query(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            title TEXT NOT NULL,
            location TEXT,
            job_url TEXT,
            score INTEGER,
            status TEXT NOT NULL DEFAULT 'saved',
            resume_text TEXT,
            cover_letter TEXT,
            notes TEXT,
            created_at TEXT,
            applied_date TEXT,
            updated_at TEXT
        )
        """
    )


def find_duplicate(company: str, title: str):
    """Return an existing application for the same company and role, if any."""
    rows = _query(
        "SELECT * FROM applications WHERE lower(company)=? AND lower(title)=?",
        (company.strip().lower(), title.strip().lower()),
        fetch=True,
    )
    return rows[0] if rows else None


def add_application(
    company: str,
    title: str,
    score: int,
    resume_text: str = "",
    cover_letter: str = "",
    location: str = "",
    job_url: str = "",
    status: str = "saved",
    notes: str = "",
) -> int:
    """Save a new application and return its id."""
    if status not in STATUSES:
        raise ValueError(f"Status must be one of {STATUSES}")
    now = _now()
    applied = now if status == "applied" else None
    return _query(
        """
        INSERT INTO applications
        (company, title, location, job_url, score, status, resume_text,
         cover_letter, notes, created_at, applied_date, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (company, title, location, job_url, score, status, resume_text,
         cover_letter, notes, now, applied, now),
    )


def list_applications(status: str | None = None):
    """Return all applications (newest first), optionally filtered by status."""
    if status:
        return _query(
            "SELECT * FROM applications WHERE status=? ORDER BY id DESC",
            (status,), fetch=True,
        )
    return _query("SELECT * FROM applications ORDER BY id DESC", fetch=True)


def get_application(app_id: int):
    rows = _query("SELECT * FROM applications WHERE id=?", (app_id,), fetch=True)
    return rows[0] if rows else None


def update_status(app_id: int, status: str, notes: str | None = None) -> bool:
    """Change an application's status. Returns False if the id doesn't exist."""
    if status not in STATUSES:
        raise ValueError(f"Status must be one of {STATUSES}")
    current = get_application(app_id)
    if current is None:
        return False
    now = _now()
    applied = current["applied_date"]
    if status == "applied" and not applied:
        applied = now
    new_notes = notes if notes is not None else current["notes"]
    _query(
        "UPDATE applications SET status=?, notes=?, applied_date=?, updated_at=? WHERE id=?",
        (status, new_notes, applied, now, app_id),
    )
    return True


def delete_application(app_id: int) -> bool:
    if get_application(app_id) is None:
        return False
    _query("DELETE FROM applications WHERE id=?", (app_id,))
    return True


def summary() -> dict:
    """Count applications per status."""
    counts = {s: 0 for s in STATUSES}
    rows = _query(
        "SELECT status, COUNT(*) AS n FROM applications GROUP BY status", fetch=True
    )
    for r in rows:
        counts[r["status"]] = r["n"]
    counts["total"] = sum(counts.values())
    return counts


init_db()