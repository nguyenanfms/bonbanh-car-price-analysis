import hashlib
import json
import math
import os
import re
import subprocess
import sys
from queue import Empty, SimpleQueue
from threading import Thread
from time import monotonic
from pathlib import Path

import joblib
import pandas as pd
from celery import Celery
from psycopg.types.json import Jsonb
from sklearn.base import clone
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from price_app import bundle
from store import ROOT, STATE, DATA, connect, initialize, publish, read_snapshot

queue = Celery("bonbanh", broker=os.environ.get("REDIS_URL", "redis://redis:6379/0"))
queue.conf.update(task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
                  broker_transport_options={"visibility_timeout": 86400})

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
                match = re.match(r"(PAGES|DETAILS) (\d+)/(\d+) \| (UNIQUE|COMPLETE) (\d+)", line)
                if match:
                    update(job_id, stage, **{match[1].lower(): {
                        "done": int(match[2]), "total": int(match[3]), "success": int(match[5])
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
    raw = folder / "snapshot.csv"
    scope = ["--max-pages", 12] if mode == "incremental" else []
    run_script(job_id, "listings", "collect_all.py", index_dir, "--recheck", *scope)
    index_quality = json.loads((index_dir / "quality.json").read_text(encoding="utf-8"))
    if not index_quality["finished"] or index_quality["missing_pages"]:
        raise ValueError("Danh sách thu thập chưa đầy đủ. Tiếp tục từ checkpoint trước khi công bố.")
    run_script(job_id, "details", "collect_details.py", index, detail_dir,
               "--workers", 2, "--interval", 0.5)
    quality = json.loads((detail_dir / "quality.json").read_text(encoding="utf-8"))
    update(job_id, "preprocess", detail_status=quality["status"],
           incomplete=quality["processed"] - quality["complete"])
    if raw.is_file():
        return raw
    run_script(job_id, "preprocess", "export_eda_raw.py", index, detail_dir / "checkpoint.sqlite", raw)
    return raw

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
            else:
                source = folder / "input.csv"
                if job["kind"] == "crawl":
                    source = collect(job_id, folder, job["mode"])
                update(job_id, "validation")
                rows, duplicates = read_snapshot(source)
                update(job_id, "publish", validated=len(rows))
                with connect() as db:
                    check_cancellation(db, job_id, lock=True)
                    counts = publish(db, rows, job_id, job["mode"] == "full", duplicates)
                    finish(db, job_id, {"validated": len(rows), **counts})
        except CollectionCancelled:
            with connect() as db:
                db.execute("""
                    UPDATE jobs SET state='cancelled', finished=now(), detail=detail-'cancel_requested'
                    WHERE id=%s
                """, (job_id,))
        except Exception as error:
            message = str(error) if isinstance(error, ValueError) else "Tác vụ thất bại. Kiểm tra log của worker."
            with connect() as db:
                db.execute("UPDATE jobs SET state='failed', finished=now(), detail=detail || %s WHERE id=%s",
                           (Jsonb({"error": message[:360]}), job_id))
            raise

def finish(db, job_id, detail):
    db.execute("""
        UPDATE jobs SET state='done', stage='finished', finished=now(), detail=detail || %s WHERE id=%s
    """, (Jsonb(detail), job_id))
