"""Small single-user workspace, atomic writes and cascade delete."""

import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / "data" / "workspace.sqlite3"


def new_id():
    return uuid.uuid4().hex


@contextmanager
def connect():
    path = Path(os.getenv("CONTEXTAI_DB", str(DEFAULT)))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, body TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS turns(id TEXT PRIMARY KEY, doc TEXT REFERENCES documents(id) ON DELETE CASCADE,
                             session TEXT, body TEXT, created REAL);
        CREATE INDEX IF NOT EXISTS sessions ON turns(doc,session,created);
        """)
        with db:
            yield db
    finally:
        db.close()


def put(doc):
    with connect() as db:
        db.execute(
            "INSERT INTO documents VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            (doc["id"], json.dumps(doc, ensure_ascii=False), time.time()),
        )


def get(key):
    with connect() as db:
        row = db.execute("SELECT body FROM documents WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None


def documents():
    with connect() as db:
        return [
            json.loads(r[0]) for r in db.execute("SELECT body FROM documents ORDER BY created DESC")
        ]


def delete(key):
    with connect() as db:
        # Other documents' conversations can cite a personal reference.
        db.execute("DELETE FROM turns WHERE instr(body,?)>0", (key,))
        return db.execute("DELETE FROM documents WHERE id=?", (key,)).rowcount


def save_turn(doc, session, data):
    with connect() as db:
        db.execute(
            "INSERT INTO turns VALUES (?,?,?,?,?)",
            (new_id(), doc, session, json.dumps(data, ensure_ascii=False), time.time()),
        )


def history(doc, session=None):
    with connect() as db:
        if session:
            rows = db.execute(
                "SELECT body FROM turns WHERE doc=? AND session=? ORDER BY created", (doc, session)
            )
        else:
            rows = db.execute("SELECT body FROM turns WHERE doc=? ORDER BY created", (doc,))
        return [json.loads(r[0]) for r in rows]


def clear(doc, session=None):
    with connect() as db:
        if session:
            db.execute("DELETE FROM turns WHERE doc=? AND session=?", (doc, session))
        else:
            db.execute("DELETE FROM turns WHERE doc=?", (doc,))


def metrics():
    with connect() as db:
        return dict(
            db.execute("""SELECT count(*) AS total_queries,
        round(avg(json_extract(body,'$.latency_ms')),1) AS avg_latency_ms,
        count(CASE WHEN json_extract(body,'$.status')='insufficient' THEN 1 END) AS insufficient
        FROM turns""").fetchone()
        )


def clear_related(key):
    with connect() as db:
        db.execute("DELETE FROM turns WHERE doc = ? or instr(body,?)>0", (key, key))
