import csv
import json
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/bonbanh"
STATE = Path(os.environ.get("STATE_DIR", ROOT / "tmp/analytics"))
BASELINE_OBSERVED_AT = "2026-12-07T00:00:00+07:00"
BASELINE_CRAWL_CHECKPOINT = "2026-12-07T23:59:59+07:00"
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

def checkpoint_audits(paths):
    for path in paths:
        if not path.is_file():
            continue
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro")) as checkpoint:
            if not checkpoint.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='details'").fetchone():
                continue
            for listing_id, payload in checkpoint.execute("SELECT id, payload FROM details"):
                yield listing_id, json.loads(payload).get("audit", {})

def checkpoint_posted_dates(paths):
    dates = {}
    for listing_id, audit in checkpoint_audits(paths):
        value = audit.get("posted_date")
        if value:
            dates[listing_id] = date.fromisoformat(value)
    return dates

def backfill_posted_dates(db):
    with (DATA / "bonbanh_posted_dates.csv").open(encoding="utf-8", newline="") as source:
        dates = {row["listing_id"]: date.fromisoformat(row["posted_date"]) for row in csv.DictReader(source)}
    checkpoints = sorted((STATE / "runs").glob("*/details/checkpoint.sqlite"), key=lambda path:path.stat().st_mtime_ns)
    dates.update(checkpoint_posted_dates(checkpoints))
    db.execute("CREATE TEMP TABLE known_posted_dates (id text PRIMARY KEY, posted_date date) ON COMMIT DROP")
    with db.cursor().copy("COPY known_posted_dates (id, posted_date) FROM STDIN") as copy:
        for item in dates.items():
            copy.write_row(item)
    db.execute("""
        UPDATE listings l SET posted_date=k.posted_date FROM known_posted_dates k
        WHERE l.id=k.id AND l.posted_date IS NULL
    """)

def publish(db, rows, job_id=None, full=False, duplicates=0, posted_dates=None, revision=None):
    posted_dates = posted_dates or {}
    db.execute("CREATE TEMP TABLE incoming (id text PRIMARY KEY, payload jsonb, posted_date date) ON COMMIT DROP")
    with db.cursor().copy("COPY incoming (id, payload, posted_date) FROM STDIN") as copy:
        for row in rows:
            copy.write_row((row["listing_id"], Jsonb(row), posted_dates.get(row["listing_id"])))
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
        INSERT INTO listings(id, payload, first_seen_at, posted_date)
        SELECT id, payload, CASE WHEN %s::uuid IS NULL THEN %s::timestamptz ELSE now() END, posted_date
        FROM incoming
        ON CONFLICT(id) DO UPDATE SET payload = excluded.payload,
            posted_date = COALESCE(excluded.posted_date, listings.posted_date)
        WHERE listings.payload IS DISTINCT FROM excluded.payload
           OR (excluded.posted_date IS NOT NULL AND listings.posted_date IS DISTINCT FROM excluded.posted_date)
    """, (job_id, BASELINE_OBSERVED_AT))
    if full:
        db.execute("""
            INSERT INTO listing_history(job_id, listing_id, before)
            SELECT %s, id, payload FROM listings WHERE id NOT IN (SELECT id FROM incoming)
        """, (job_id,))
        db.execute("DELETE FROM listings WHERE id NOT IN (SELECT id FROM incoming)")
    db.execute("""
        INSERT INTO settings(key,value) VALUES ('snapshot', %s)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value
    """, (revision or str(job_id or "2026-12-07"),))
    return counts

def initialize():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(739103)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS listings(
                id text PRIMARY KEY, payload jsonb NOT NULL, first_seen_at timestamptz NOT NULL, posted_date date
            );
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
        db.execute("INSERT INTO settings VALUES ('crawl_checkpoint', %s) ON CONFLICT DO NOTHING",
                   (BASELINE_CRAWL_CHECKPOINT,))
        has_recorded_at = db.execute("""
            SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema()
              AND table_name='listings' AND column_name='first_seen_at'
        """).fetchone()
        if not has_recorded_at:
            db.execute("ALTER TABLE listings ADD COLUMN first_seen_at timestamptz")
            db.execute("""
                UPDATE listings l SET first_seen_at=seen.first_seen_at FROM (
                    SELECT h.listing_id, min(COALESCE(j.finished, j.created)) AS first_seen_at
                    FROM listing_history h JOIN jobs j ON j.id=h.job_id
                    WHERE h.before IS NULL AND h.after IS NOT NULL
                    GROUP BY h.listing_id
                ) seen WHERE l.id=seen.listing_id
            """)
            db.execute("UPDATE listings SET first_seen_at=%s WHERE first_seen_at IS NULL",
                       (BASELINE_OBSERVED_AT,))
            db.execute("ALTER TABLE listings ALTER COLUMN first_seen_at SET NOT NULL")
        has_posted_date = db.execute("""
            SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema()
              AND table_name='listings' AND column_name='posted_date'
        """).fetchone()
        if not has_posted_date:
            db.execute("ALTER TABLE listings ADD COLUMN posted_date date")
        db.execute("ALTER TABLE listings ADD COLUMN IF NOT EXISTS status_checked_at timestamptz")
        seeding = not db.execute("SELECT 1 FROM settings WHERE key='snapshot'").fetchone()
        if seeding:
            rows, duplicates = read_snapshot(DATA / "bonbanh_eda_clean.csv")
            publish(db, rows, duplicates=duplicates)
        if seeding or not has_posted_date:
            backfill_posted_dates(db)
