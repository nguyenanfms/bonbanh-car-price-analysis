import asyncio
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from queue import Empty, SimpleQueue
from threading import Thread
from time import monotonic
from pathlib import Path

import joblib
import pandas as pd
from celery import Celery
from celery.signals import worker_ready
from psycopg.types.json import Jsonb
from sklearn.base import clone
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from price_app import bundle
from status_http import SourcePaused, open_status_client
from store import ROOT, STATE, DATA, checkpoint_audits, checkpoint_posted_dates, connect, initialize, publish, read_snapshot

queue = Celery("bonbanh", broker=os.environ.get("REDIS_URL", "redis://redis:6379/0"))
queue.conf.update(task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
                  broker_transport_options={"visibility_timeout": 86400})
SOURCE_TZ = timezone(timedelta(hours=7))

@worker_ready.connect
def recover_pending_job(**_):
    initialize()
    with connect() as db:
        if not db.execute("SELECT pg_try_advisory_xact_lock(739104) AS free").fetchone()["free"]:
            return
        pending = db.execute("SELECT id FROM jobs WHERE state IN ('queued','running')").fetchone()
    if pending:
        execute.delay(str(pending["id"]))

def collection_window(db, job):
    if "scan_to" in job["detail"]:
        return job["detail"]["scan_from"], job["detail"]["scan_to"]
    checkpoint = db.execute("SELECT value FROM settings WHERE key='crawl_checkpoint'").fetchone()["value"]
    return checkpoint, job["started"].astimezone(SOURCE_TZ).isoformat()

def finish_collection(db, job_id, window, counts):
    if window:
        lower, upper = window
        first_day = datetime.fromisoformat(lower).date()
        last_day = datetime.fromisoformat(upper).date()
        # Store sparse counts; the UI can show zero-count days from the window.
        days = db.execute("""
            SELECT l.posted_date::text AS day, count(*) AS added
            FROM listing_history h JOIN listings l ON l.id=h.listing_id
            WHERE h.job_id=%s AND h.before IS NULL AND h.after IS NOT NULL
            GROUP BY l.posted_date ORDER BY l.posted_date
        """, (job_id,)).fetchall()
        counts.update(added_by_day={row["day"]: row["added"] for row in days if row["day"]},
                      added_without_date=sum(row["added"] for row in days if not row["day"]),
                      window_start=first_day.isoformat(), window_end=last_day.isoformat())
        db.execute("""
            UPDATE settings SET value=%s WHERE key='crawl_checkpoint'
              AND value::timestamptz < %s::timestamptz
        """, (upper, upper))
    finish(db, job_id, counts)

def evaluate(target, predictions):
    return {
        "mae": float(mean_absolute_error(target, predictions)),
        "rmse": math.sqrt(mean_squared_error(target, predictions)),
        "r2": float(r2_score(target, predictions)),
        "test_count": len(target),
    }

def update(job_id, stage, **detail):
    with connect() as db:
        db.execute("UPDATE jobs SET stage=%s, detail=detail || %s WHERE id=%s",
                   (stage, Jsonb(detail), job_id))

class CollectionCancelled(Exception):
    pass

def check_cancellation(db, job_id, lock=False):
    query = "SELECT detail FROM jobs WHERE id=%s"
    job = db.execute(query + (" FOR UPDATE" if lock else ""), (job_id,)).fetchone()
    if job["detail"].get("cancel_requested"):
        raise CollectionCancelled

def run_script(job_id, stage, script, *args):
    update(job_id, stage)
    command = [sys.executable, "-X", "utf8", "-u", str(ROOT / "src/bonbanh" / script), *map(str, args)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as process:
        lines = SimpleQueue()

        def read_output():
            try:
                for line in process.stdout:
                    lines.put(line)
            finally:
                lines.put(None)

        reader = Thread(target=read_output, daemon=True)
        reader.start()
        try:
            next_check = 0
            while True:
                if monotonic() >= next_check:
                    with connect() as db:
                        check_cancellation(db, job_id)
                    next_check = monotonic() + 1
                try:
                    line = lines.get(timeout=1)
                except Empty:
                    continue
                if line is None:
                    break
                match = re.match(r"(PAGES|DETAILS) (\d+)/(\d+) \| (UNIQUE|COMPLETE) (\d+)(?: \| ERRORS (\d+))?", line)
                if match:
                    update(job_id, stage, **{match[1].lower(): {
                        "done": int(match[2]), "total": int(match[3]), "success": int(match[5]),
                        "errors": int(match[6] or 0)
                    }})
        except BaseException:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            raise
        if process.wait():
            raise ValueError(f"Bước {stage} thất bại. Kiểm tra checkpoint và chạy lại.")

def collect(job_id, folder, mode):
    index_dir = folder / "index"
    detail_dir = folder / "details"
    index = index_dir / "bonbanh_toan_bo_tin_ban_xe.csv"
    new_only = mode != "full"
    selected = folder / "new_listings.csv"
    raw = folder / "snapshot.csv"
    if not (new_only and selected.is_file()):
        scope = ["--max-pages", 12] if mode == "incremental" else []
        run_script(job_id, "listings", "collect_all.py", index_dir, "--recheck", *scope)
        index_quality = json.loads((index_dir / "quality.json").read_text(encoding="utf-8"))
        if not index_quality["finished"] or index_quality["missing_pages"]:
            raise ValueError("Danh sách thu thập chưa đầy đủ. Tiếp tục từ checkpoint trước khi công bố.")
    if new_only:
        candidates, skipped = select_new_listings(index, selected)
        update(job_id, "listings", skipped_existing=skipped, new_candidates=len(candidates))
        if not candidates:
            return None
        index = selected
        selection_key = hashlib.sha256("\n".join(candidates).encode()).hexdigest()[:16]
        raw = folder / f"new_snapshot_{selection_key}.csv"
        if raw.is_file() and mode != "continuous":
            return raw, set()
    run_script(job_id, "details", "collect_details.py", index, detail_dir,
               "--workers", 2, "--interval", 0.5,
               *(["--retry-unavailable"] if mode == "continuous" else []))
    quality = json.loads((detail_dir / "quality.json").read_text(encoding="utf-8"))
    removed = set()
    if mode == "continuous":
        audits = dict(checkpoint_audits([detail_dir / "checkpoint.sqlite"]))
        removed = {candidate for candidate in candidates
                   if audits.get(candidate, {}).get("error") in ("HTTP 404", "HTTP 410")}
        failed = {candidate for candidate in candidates if candidate not in removed
                  and audits.get(candidate, {}).get("status") not in ("complete", "incomplete", "sold")}
        update(job_id, "details", detail_errors=len(failed), removed_from_source=len(removed))
        if failed:
            raise ValueError(f"Còn {len(failed)} tin chưa tải được. Chọn Tiếp tục để thử lại.")
    update(job_id, "preprocess", detail_status=quality["status"],
           incomplete=quality["processed"] - quality["complete"])
    if not raw.is_file():
        run_script(job_id, "preprocess", "export_eda_raw.py", index, detail_dir / "checkpoint.sqlite", raw)
    return raw, removed

def select_new_listings(index, selected):
    with index.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        if not fields or "ma_tin" not in fields:
            raise ValueError("Danh sách thu thập thiếu cột mã tin.")
        rows = list(reader)
    if not rows:
        raise ValueError("Danh sách thu thập trống.")

    existing_selection = selected.is_file()
    if existing_selection:
        with selected.open(encoding="utf-8-sig", newline="") as source:
            candidates = list(csv.DictReader(source))
    else:
        candidates = rows
    with connect() as db:
        known_ids = {record["id"] for record in db.execute(
            "SELECT id FROM listings WHERE id = ANY(%s)", ([row["ma_tin"] for row in candidates],)
        )}
    new_rows = [row for row in candidates if row["ma_tin"] not in known_ids]
    if not existing_selection or known_ids:
        pending = selected.with_suffix(".tmp")
        with pending.open("w", encoding="utf-8-sig", newline="") as destination:
            writer = csv.DictWriter(destination, fieldnames=fields)
            writer.writeheader()
            writer.writerows(new_rows)
        pending.replace(selected)

    return [row["ma_tin"] for row in new_rows], len(rows) - len(new_rows)

def write_status_list(path, rows):
    pending = path.with_suffix(".tmp")
    with pending.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=["ma_tin", "url"])
        writer.writeheader()
        writer.writerows(rows)
    pending.replace(path)


async def verify_status_batch(job_id, client, batch, details, started, prior_attempts):
    details.mkdir(exist_ok=True)
    path = details / "checkpoint.sqlite"
    ids = {row["ma_tin"] for row in batch}
    audits = {ident: audit for ident, audit in checkpoint_audits([path]) if ident in ids}
    pending = [row for row in batch if row["ma_tin"] not in audits]
    attempts = 0
    semaphore = asyncio.Semaphore(client.concurrency)

    async def verify(row):
        async with semaphore:
            return await client.verify(row)

    tasks = {asyncio.create_task(verify(row)): row["ma_tin"] for row in pending}
    remaining = set(tasks)
    next_update = 0.0
    blocked = None
    with closing(sqlite3.connect(path)) as checkpoint:
        checkpoint.execute("CREATE TABLE IF NOT EXISTS details (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        try:
            while remaining:
                finished, remaining = await asyncio.wait(remaining, timeout=1, return_when=asyncio.FIRST_COMPLETED)
                for task in finished:
                    try:
                        result = task.result()
                    except SourcePaused as error:
                        blocked = error
                        continue
                    ident = tasks[task]
                    checkpoint.execute("INSERT OR REPLACE INTO details VALUES (?, ?)",
                                       (ident, json.dumps({"audit": result})))
                    audits[ident] = {**result, "new_attempt": True}
                    attempts += 1
                if blocked or not remaining or monotonic() >= next_update:
                    checkpoint.commit()
                    with connect() as db:
                        check_cancellation(db, job_id)
                    update(job_id, "details",
                           rate=round((prior_attempts + attempts) / max(1, monotonic() - started), 2),
                           details={"done": len(audits), "total": len(batch),
                                    "errors": sum(a["status"] == "unavailable" for a in audits.values())})
                    next_update = monotonic() + 1
                if blocked:
                    raise blocked
        finally:
            checkpoint.commit()
            for task in remaining:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    return audits


async def check_sold(job_id, folder, job_detail):
    selected = folder / "status_listings.csv"
    missing_urls = job_detail.get("missing_urls", 0)
    if not selected.is_file():
        with (DATA / "bonbanh_source_urls.csv").open(encoding="utf-8", newline="") as source:
            urls = {row["ma_tin"]: row["url"] for row in csv.DictReader(source)}
        for ident, audit in checkpoint_audits((STATE / "runs").glob("*/details/checkpoint.sqlite")):
            if audit.get("source_url"):
                urls[ident] = audit["source_url"]
        with connect() as db:
            candidates = db.execute("""
                SELECT id FROM listings WHERE payload->>'listing_status' IN ('listed', 'unverified')
                ORDER BY status_checked_at NULLS FIRST, first_seen_at, posted_date DESC NULLS LAST, id
            """).fetchall()
        rows = [{"ma_tin": row["id"], "url": urls[row["id"]]} for row in candidates if row["id"] in urls]
        missing_urls = len(candidates) - len(rows)
        write_status_list(selected, rows[:job_detail.get("limit")])
    with selected.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))

    checked = job_detail.get("checked", 0)
    sold_confirmed = job_detail.get("sold_confirmed", 0)
    unverifiable = job_detail.get("unverifiable", 0)
    update(job_id, "details", status_total=len(rows), missing_urls=missing_urls, rate=0, details=None)
    started = monotonic()
    attempts = 0
    if checked < len(rows):
        async with open_status_client() as client:
            for offset in range(checked, len(rows), 300):
                with connect() as db:
                    check_cancellation(db, job_id)
                batch = rows[offset:offset + 300]
                # Reuse the original detail checkpoint for jobs started before batch verification.
                details = folder / ("status_details" if offset == 0 else f"status_details_{offset}")
                audits = await verify_status_batch(job_id, client, batch, details, started, attempts)
                attempts += sum(audit.get("new_attempt", False) for audit in audits.values())
                ids = set(audits)
                sold = [ident for ident, audit in audits.items() if audit.get("status") == "sold"]
                unverifiable += sum(audit.get("status") == "unavailable" for audit in audits.values())
                checked += len(ids)
                with connect() as db:
                    check_cancellation(db, job_id, lock=True)
                    verified_ids = [ident for ident in ids if audits[ident].get("status") in ("sold", "complete")]
                    db.execute("UPDATE listings SET status_checked_at=now() WHERE id=ANY(%s)", (verified_ids,))
                    changed = [{**row["payload"], "listing_status": "sold"} for row in db.execute("""
                        SELECT payload FROM listings
                        WHERE id=ANY(%s) AND payload->>'listing_status' IN ('listed', 'unverified')
                    """, (sold,))]
                    sold_confirmed += len(changed)
                    detail = {"checked": checked, "sold_confirmed": sold_confirmed,
                              "unverifiable": unverifiable, "details": None,
                              "rate": round(attempts / max(1, monotonic() - started), 2)}
                    if changed:
                        publish(db, changed, job_id, revision=f"{job_id}:{checked}")
                        detail["published_at"] = datetime.now(SOURCE_TZ).isoformat()
                    db.execute("UPDATE jobs SET detail=detail || %s WHERE id=%s", (Jsonb(detail), job_id))
    with connect() as db:
        check_cancellation(db, job_id, lock=True)
        elapsed = db.execute("SELECT extract(epoch FROM clock_timestamp()-created) AS seconds FROM jobs WHERE id=%s",
                             (job_id,)).fetchone()["seconds"]
        finish(db, job_id, {"checked": checked, "sold_confirmed": sold_confirmed,
                            "unverifiable": unverifiable, "added": 0, "changed": sold_confirmed,
                            "elapsed_seconds": float(elapsed),
                            "target_met": job_detail.get("limit") is None and missing_urls == 0
                            and unverifiable == 0 and elapsed < 1200})


def train(job_id):
    update(job_id, "training")
    with connect() as db:
        rows = [r["payload"] for r in db.execute("SELECT payload FROM listings")]
    vehicles = pd.DataFrame(rows)
    schema = dict(bundle["schema"])
    features = bundle["features"]
    cars = vehicles.loc[
        vehicles.condition.eq("Xe đã dùng") & vehicles.listing_status.isin(["listed", "sold"])
        & vehicles.price_vnd.gt(0)
    ].copy()
    cars["vehicle_age"] = schema["snapshot_year"] - cars.year.where(cars.year.between(1886, schema["snapshot_year"]))
    cars["mileage_km"] = cars.mileage_km.where(cars.mileage_km.between(1, 1_000_000))
    electric = cars.fuel.fillna("").str.casefold().eq("điện")
    cars["mileage_km_is_missing"] = cars.mileage_km.isna().astype(int)
    cars["engine_l_is_electric"] = electric.astype(int)
    cars["engine_l_is_missing"] = (~electric & cars.engine_l.isna()).astype(int)
    cars.loc[electric, "engine_l"] = 0
    previous = pd.read_csv(DATA / "bonbanh_modeling.csv", usecols=["listing_id", "split"], dtype=str)
    buckets = cars.listing_id.map(lambda key: "test" if hashlib.sha256(key.encode()).digest()[0] < 51 else "train")
    splits = cars.listing_id.map(previous.set_index("listing_id").split).fillna(buckets)
    training, test = splits.eq("train"), splits.eq("test")
    if training.sum() < 20 or test.sum() < 2:
        raise ValueError("Chưa đủ dữ liệu cho tập huấn luyện và kiểm thử.")
    categories = set(schema["categorical_features"]) & set(features)
    for key in categories:
        cars[key] = cars[key].fillna("missing").replace("", "missing")
    medians = dict(schema["train_medians"])
    for key in medians:
        median = cars.loc[training, key].median()
        if pd.notna(median):
            medians[key] = float(median)
        cars[key] = cars[key].fillna(medians[key])
    schema["train_medians"] = medians
    target = cars.price_vnd / 1_000_000
    model = clone(bundle["model"]).fit(cars.loc[training, features], target[training])
    update(job_id, "evaluation")
    predictions = model.predict(cars.loc[test, features]).clip(min=0)
    metrics = evaluate(target[test], predictions)
    output = STATE / "models" / f"{job_id}.joblib"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    joblib.dump({"model": model, "features": features, "schema": schema}, temporary)
    temporary.replace(output)
    return metrics

@queue.task(name="bonbanh.execute")
def execute(job_id):
    initialize()
    with connect() as lock:
        if not lock.execute("SELECT pg_try_advisory_lock(739104) AS acquired").fetchone()["acquired"]:
            return
        job = lock.execute("""
            UPDATE jobs SET state='running', started=coalesce(started,now())
            WHERE id=%s AND state IN ('queued','running') RETURNING *
        """, (job_id,)).fetchone()
        lock.commit()
        if job is None:
            return
        folder = STATE / "runs" / job_id
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if job["kind"] == "train":
                metrics = train(job_id)
                with connect() as db:
                    db.execute("INSERT INTO models(version, metrics) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                               (job_id, Jsonb(metrics)))
                    finish(db, job_id, {"version": job_id, **metrics})
            elif job["kind"] == "status":
                asyncio.run(check_sold(job_id, folder, job["detail"]))
            else:
                source = folder / "input.csv"
                window = None
                removed = set()
                if job["kind"] == "crawl":
                    with connect() as db:
                        check_cancellation(db, job_id)
                        if job["mode"] == "continuous":
                            window = collection_window(db, job)
                    if window:
                        update(job_id, "listings", scan_from=window[0], scan_to=window[1])
                    collection = collect(job_id, folder, job["mode"])
                    source, removed = collection if collection else (None, set())
                if source is None:
                    with connect() as db:
                        check_cancellation(db, job_id, lock=True)
                        finish_collection(db, job_id, window, {"validated": 0, "added": 0, "changed": 0, "duplicates": 0})
                    return
                update(job_id, "validation")
                rows, duplicates = read_snapshot(source)
                rows = [row for row in rows if row["listing_id"] not in removed]
                if window and len(rows) + len(removed) != job_candidates(folder):
                    raise ValueError("Số tin sau tiền xử lý không khớp danh sách cần thu thập.")
                posted_dates = checkpoint_posted_dates([folder / "details/checkpoint.sqlite"]) if job["kind"] == "crawl" else None
                update(job_id, "publish", validated=len(rows))
                with connect() as db:
                    check_cancellation(db, job_id, lock=True)
                    counts = (publish(db, rows, job_id, job["mode"] == "full", duplicates, posted_dates)
                              if rows else {"added": 0, "changed": 0, "duplicates": duplicates})
                    finish_collection(db, job_id, window, {"validated": len(rows), **counts})
        except CollectionCancelled:
            with connect() as db:
                db.execute("""
                    UPDATE jobs SET state='cancelled', finished=now(), detail=detail-'cancel_requested'
                    WHERE id=%s
                """, (job_id,))
        except Exception as error:
            message = str(error) if isinstance(error, ValueError) else "Tác vụ thất bại. Kiểm tra log của worker."
            failure = {"error": message[:360]}
            if isinstance(error, SourcePaused) and error.retry_at:
                failure["source_retry_at"] = error.retry_at.isoformat()
            with connect() as db:
                db.execute("UPDATE jobs SET state='failed', finished=now(), detail=detail || %s WHERE id=%s",
                           (Jsonb(failure), job_id))
            raise

def job_candidates(folder):
    with (folder / "new_listings.csv").open(encoding="utf-8-sig", newline="") as source:
        return sum(1 for _ in csv.DictReader(source))

def finish(db, job_id, detail):
    db.execute("""
        UPDATE jobs SET state='done', stage='finished', finished=now(), detail=detail || %s WHERE id=%s
    """, (Jsonb(detail), job_id))
