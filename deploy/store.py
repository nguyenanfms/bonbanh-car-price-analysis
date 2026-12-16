import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/bonbanh"
STATE = Path(os.environ.get("STATE_DIR", ROOT / "tmp/analytics"))
COLUMNS = [
    "listing_id", "price_vnd", "brand", "model", "trim", "province", "year",
    "mileage_km", "condition", "listing_status", "body_type", "origin",
    "transmission", "fuel", "drivetrain", "seats", "doors", "engine_l",
    "exterior_color", "interior_color",
]

def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)

def read_snapshot(path):
    data = pd.read_csv(path, usecols=COLUMNS, dtype={"listing_id": "string"})
    if data.empty or not data.listing_id.str.fullmatch(r"[0-9]+", na=False).all():
        raise ValueError("CSV trống hoặc có mã tin không hợp lệ")
    for name in ("price_vnd", "year", "mileage_km", "seats", "doors", "engine_l"):
        values = pd.to_numeric(data[name], errors="coerce")
        data[name] = values.where(values.gt(0) & values.lt(float("inf")))
    data["year"] = data["year"].where(data["year"].mod(1).eq(0)).astype("Int64")
    data["condition"] = data["condition"].replace({"Xe cũ": "Xe đã dùng"})
    if not data.listing_status.isin(["listed", "sold", "unverified"]).all():
        raise ValueError("Trạng thái tin không hợp lệ")
    duplicates = int(data.listing_id.duplicated().sum())
    data = data.drop_duplicates("listing_id", keep="last")
    return data.astype(object).where(data.notna(), None).to_dict("records"), duplicates

def publish(db, rows, job_id=None, full=False, duplicates=0):
    db.execute("CREATE TEMP TABLE incoming (id text PRIMARY KEY, payload jsonb) ON COMMIT DROP")
    with db.cursor().copy("COPY incoming (id, payload) FROM STDIN") as copy:
        for row in rows:
            copy.write_row((row["listing_id"], Jsonb(row)))
    counts = db.execute("""
        SELECT count(*) FILTER (WHERE l.id IS NULL) AS added,
               count(*) FILTER (WHERE l.payload IS DISTINCT FROM i.payload AND l.id IS NOT NULL) AS changed
        FROM incoming i LEFT JOIN listings l USING(id)
    """).fetchone()
    counts["duplicates"] = duplicates
    if job_id:
        db.execute("""
            INSERT INTO listing_history(job_id, listing_id, before, after)
            SELECT %s, i.id, l.payload, i.payload FROM incoming i
            LEFT JOIN listings l USING(id) WHERE l.payload IS DISTINCT FROM i.payload
        """, (job_id,))
    db.execute("""
        INSERT INTO listings(id, payload) SELECT id, payload FROM incoming
        ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
        WHERE listings.payload IS DISTINCT FROM excluded.payload
    """)
    if full:
        db.execute("""
            INSERT INTO listing_history(job_id, listing_id, before)
            SELECT %s, id, payload FROM listings WHERE id NOT IN (SELECT id FROM incoming)
        """, (job_id,))
        db.execute("DELETE FROM listings WHERE id NOT IN (SELECT id FROM incoming)")
    db.execute("""
        INSERT INTO settings(key,value) VALUES ('snapshot', %s)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value
    """, (str(job_id or "2026-12-07"),))
    return counts

def initialize():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(739103)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS listings(id text PRIMARY KEY, payload jsonb NOT NULL);
            CREATE TABLE IF NOT EXISTS jobs(
                id uuid PRIMARY KEY, kind text NOT NULL, mode text NOT NULL,
                state text NOT NULL, stage text NOT NULL, detail jsonb NOT NULL DEFAULT '{}',
                created timestamptz NOT NULL DEFAULT now(), finished timestamptz,
                started timestamptz
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_job ON jobs ((true))
                WHERE state IN ('queued','running');
            CREATE TABLE IF NOT EXISTS listing_history(
                job_id uuid REFERENCES jobs(id), listing_id text, before jsonb, after jsonb,
                PRIMARY KEY(job_id, listing_id)
            );
            CREATE TABLE IF NOT EXISTS settings(key text PRIMARY KEY, value text NOT NULL);
            CREATE TABLE IF NOT EXISTS models(
                version text PRIMARY KEY, metrics jsonb NOT NULL, created timestamptz DEFAULT now()
            );
            INSERT INTO models(version,metrics) VALUES ('baseline','{}') ON CONFLICT DO NOTHING;
            INSERT INTO settings VALUES ('model','baseline') ON CONFLICT DO NOTHING;
        """)
        if not db.execute("SELECT 1 FROM settings WHERE key='snapshot'").fetchone():
            rows, duplicates = read_snapshot(DATA / "bonbanh_eda_clean.csv")
            publish(db, rows, duplicates=duplicates)
