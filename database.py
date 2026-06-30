"""
database.py
===========
Lapisan basis data PostgreSQL untuk sistem pakar.
"""

import json
import os
import psycopg2
import psycopg2.extras
from datetime import datetime
from typing import Any, Dict, List, Optional

from knowledge_base import (
    GEJALA, STATUS, RULES,
    Gejala, Status, Rule, ParamCondition,
)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/sistem_pakar")

def get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    return conn

SCHEMA = """
CREATE TABLE IF NOT EXISTS gejala (
    id       TEXT PRIMARY KEY,
    nama     TEXT NOT NULL,
    kelompok TEXT
);

CREATE TABLE IF NOT EXISTS status (
    id        TEXT PRIMARY KEY,
    label     TEXT NOT NULL,
    deskripsi TEXT NOT NULL,
    kategori  TEXT NOT NULL,
    prioritas INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS rule (
    id              TEXT PRIMARY KEY,
    deskripsi       TEXT NOT NULL,
    stage           INTEGER NOT NULL,
    consequent_type TEXT NOT NULL,
    consequent      TEXT NOT NULL,
    urutan          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_condition (
    id      SERIAL PRIMARY KEY,
    rule_id TEXT NOT NULL REFERENCES rule(id) ON DELETE CASCADE,
    kind    TEXT NOT NULL,
    fakta   TEXT NOT NULL,
    grup    INTEGER
);

CREATE TABLE IF NOT EXISTS rule_param (
    id         SERIAL PRIMARY KEY,
    rule_id    TEXT NOT NULL REFERENCES rule(id) ON DELETE CASCADE,
    param      TEXT NOT NULL,
    op         TEXT NOT NULL,
    value      TEXT NOT NULL,
    value_type TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS riwayat_konsultasi (
    id          SERIAL PRIMARY KEY,
    waktu       TEXT NOT NULL,
    gejala      TEXT NOT NULL,
    params      TEXT,
    diagnosa    TEXT,
    saran       TEXT,
    fired_rules TEXT
);
"""

def init_db() -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
            # Migration: tambah kolom yang mungkin belum ada di tabel lama
            cur.execute("ALTER TABLE gejala ADD COLUMN IF NOT EXISTS kelompok TEXT;")
        conn.commit()

def is_seeded() -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM rule")
            n = cur.fetchone()[0]
            return n > 0

def seed_db(force: bool = False) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            if force:
                for t in ("rule_param", "rule_condition", "rule", "status", "gejala", "riwayat_konsultasi"):
                    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE;")
                cur.execute(SCHEMA)
            else:
                cur.execute("SELECT COUNT(*) FROM rule")
                if cur.fetchone()[0] > 0:
                    return

            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO gejala (id, nama, kelompok) VALUES %s ON CONFLICT (id) DO UPDATE SET nama=EXCLUDED.nama, kelompok=EXCLUDED.kelompok",
                [(g.id, g.nama, g.kelompok) for g in GEJALA]
            )
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO status (id, label, deskripsi, kategori, prioritas) VALUES %s ON CONFLICT (id) DO UPDATE SET label=EXCLUDED.label, deskripsi=EXCLUDED.deskripsi, kategori=EXCLUDED.kategori, prioritas=EXCLUDED.prioritas",
                [(s.id, s.label, s.deskripsi, s.kategori, s.prioritas) for s in STATUS]
            )
            
            for urutan, r in enumerate(RULES):
                cur.execute(
                    "INSERT INTO rule "
                    "(id, deskripsi, stage, consequent_type, consequent, urutan) "
                    "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET deskripsi=EXCLUDED.deskripsi, stage=EXCLUDED.stage, consequent_type=EXCLUDED.consequent_type, consequent=EXCLUDED.consequent, urutan=EXCLUDED.urutan",
                    (r.id, r.deskripsi, r.stage, r.consequent_type, r.consequent, urutan)
                )
                for f in r.must:
                    cur.execute("INSERT INTO rule_condition (rule_id, kind, fakta, grup) VALUES (%s, 'must', %s, NULL)", (r.id, f))
                for f in r.must_not:
                    cur.execute("INSERT INTO rule_condition (rule_id, kind, fakta, grup) VALUES (%s, 'must_not', %s, NULL)", (r.id, f))
                for gi, grup in enumerate(r.any_of):
                    for f in grup:
                        cur.execute("INSERT INTO rule_condition (rule_id, kind, fakta, grup) VALUES (%s, 'any_of', %s, %s)", (r.id, f, gi))
                for p in r.params:
                    vtype = "num" if isinstance(p.value, (int, float)) else "str"
                    cur.execute("INSERT INTO rule_param (rule_id, param, op, value, value_type) VALUES (%s, %s, %s, %s, %s)", (r.id, p.param, p.op, str(p.value), vtype))
        conn.commit()


# ---- loader DB -> objek ----
def load_gejala() -> List[Gejala]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("SELECT id, nama, kelompok FROM gejala ORDER BY id")
            rows = cur.fetchall()
            return [Gejala(r["id"], r["nama"], r["kelompok"] or "") for r in rows]

def load_status() -> List[Status]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("SELECT id, label, deskripsi, kategori, prioritas FROM status ORDER BY kategori, prioritas")
            rows = cur.fetchall()
            return [Status(r["id"], r["label"], r["deskripsi"], r["kategori"], r["prioritas"]) for r in rows]

def load_rules() -> List[Rule]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("SELECT * FROM rule ORDER BY urutan")
            rule_rows = cur.fetchall()
            rules = []
            for rr in rule_rows:
                rid = rr["id"]
                cur.execute("SELECT kind, fakta, grup FROM rule_condition WHERE rule_id = %s", (rid,))
                conds = cur.fetchall()
                must, must_not = [], []
                any_of_map: Dict[int, List[str]] = {}
                for c in conds:
                    if c["kind"] == "must":
                        must.append(c["fakta"])
                    elif c["kind"] == "must_not":
                        must_not.append(c["fakta"])
                    elif c["kind"] == "any_of":
                        any_of_map.setdefault(c["grup"], []).append(c["fakta"])
                any_of = [any_of_map[k] for k in sorted(any_of_map)]
                
                cur.execute("SELECT param, op, value, value_type FROM rule_param WHERE rule_id = %s", (rid,))
                param_rows = cur.fetchall()
                params = [
                    ParamCondition(p["param"], p["op"],
                                   float(p["value"]) if p["value_type"] == "num" else p["value"])
                    for p in param_rows
                ]
                rules.append(Rule(
                    id=rid, deskripsi=rr["deskripsi"], stage=rr["stage"],
                    consequent_type=rr["consequent_type"], consequent=rr["consequent"],
                    must=must, must_not=must_not, any_of=any_of, params=params,
                ))
            return rules

def load_rules_raw() -> List[Dict[str, Any]]:
    return [
        {
            "id": r.id, "deskripsi": r.deskripsi, "stage": r.stage,
            "consequent_type": r.consequent_type, "consequent": r.consequent,
            "must": r.must, "must_not": r.must_not, "any_of": r.any_of,
            "params": [{"param": p.param, "op": p.op, "value": p.value} for p in r.params],
        }
        for r in load_rules()
    ]


# ---- riwayat ----
def save_riwayat(gejala, params, diagnosa, saran, fired_rules) -> int:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO riwayat_konsultasi "
                "(waktu, gejala, params, diagnosa, saran, fired_rules) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    datetime.now().isoformat(timespec="seconds"),
                    json.dumps(gejala, ensure_ascii=False),
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(diagnosa, ensure_ascii=False),
                    json.dumps(saran, ensure_ascii=False),
                    json.dumps(fired_rules, ensure_ascii=False),
                )
            )
            rid = cur.fetchone()[0]
        conn.commit()
        return rid

def get_riwayat(limit: int = 50) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute("SELECT * FROM riwayat_konsultasi ORDER BY id DESC LIMIT %s", (limit,))
            rows = cur.fetchall()
            return [
                {
                    "id": r["id"], "waktu": r["waktu"],
                    "gejala": json.loads(r["gejala"]),
                    "params": json.loads(r["params"]) if r["params"] else {},
                    "diagnosa": json.loads(r["diagnosa"]) if r["diagnosa"] else [],
                    "saran": json.loads(r["saran"]) if r["saran"] else [],
                    "fired_rules": json.loads(r["fired_rules"]) if r["fired_rules"] else [],
                }
                for r in rows
            ]

def clear_riwayat() -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE riwayat_konsultasi RESTART IDENTITY CASCADE")
        conn.commit()

if __name__ == "__main__":
    init_db()
    seed_db(force=True)
    print("Database PostgreSQL siap")
    print(f"  gejala : {len(load_gejala())}")
    print(f"  status : {len(load_status())}")
    print(f"  rule   : {len(load_rules())}")
