import asyncio
import json
import math
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date
from typing import Literal
from functools import lru_cache
from uuid import UUID, uuid4

import joblib
import pandas as pd
import xgboost as xgb
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from jobs import evaluate, execute
from price_app import bundle, data as model_data, labels, prediction_input
from store import STATE, connect, initialize, read_snapshot

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app = FastAPI(title="Bonbanh Analytics", lifespan=lifespan, openapi_url="/api/openapi.json",
              docs_url="/api/docs", redoc_url=None)
FILTERS = ("brand", "model", "trim", "province", "year", "condition", "listing_status", "body_type")
MILEAGE = (0, 25_000, 50_000, 75_000, 100_000, 150_000, 250_000, math.inf)

def admin(authorization: str = Header(default="")):
    password = os.environ.get("BONBANH_ADMIN_PASSWORD", "")
    if not password or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + password).encode()
    ):
        raise HTTPException(401, "Cần đăng nhập quản trị")

def settings():
    with connect() as db:
        return {item["key"]: item["value"] for item in db.execute("SELECT key,value FROM settings")}

@lru_cache(maxsize=2)
def snapshot(version):
    with connect() as db:
        data = pd.DataFrame({**row["payload"], "recorded_at": row["first_seen_at"], "posted_date": row["posted_date"]}
                            for row in db.execute("SELECT payload, first_seen_at, posted_date::text AS posted_date FROM listings ORDER BY id"))
    data["year"] = data["year"].astype("Int64")
    return data

def filter_data(data, query, skip=None):
    for key in FILTERS:
        if key != skip and query.get(key):
            data = data.loc[data[key].astype("string").eq(query[key]).fillna(False)]
    return data

def freq(series, limit=12):
    return [{"name": str(key), "value": int(count)} for key, count in series.value_counts().head(limit).items()]

def bands(series, edges, labels):
    values = pd.cut(series, edges, labels=labels, right=False).value_counts(sort=False)
    return [{"name": name, "value": int(count)} for name, count in values.items()]

def median_by(data, column, limit=8):
    groups = data.dropna(subset=[column, "price_vnd"]).groupby(column)["price_vnd"]
    counts = groups.size()
    medians = groups.median().loc[counts[counts >= 10].nlargest(limit).index].sort_values(ascending=False)
    return [{"name": str(name), "value": round(float(price) / 1_000_000, 1)}
            for name, price in medians.items()]

def clean(data):
    return data.astype(object).where(data.notna(), None).to_dict("records")

@app.get("/api/health")
def health():
    return {"ok": bool(settings().get("snapshot"))}

@app.get("/api/market")
def market(request: Request):
    current = settings()
    data = snapshot(current["snapshot"])
    query = request.query_params
    filtered = filter_data(data, query)
    verified = filtered.loc[filtered.listing_status.isin(["listed", "sold"])]
    sold = verified.loc[verified.listing_status.eq("sold")]
    price = verified.price_vnd.dropna() / 1_000_000
    posted_dates = data.posted_date.dropna()
    posting_trend = []
    if not posted_dates.empty:
        days = pd.date_range(end=posted_dates.max(), periods=30).strftime("%Y-%m-%d")
        by_day = filtered.posted_date.value_counts()
        posting_trend = [{"name": day, "value": int(by_day.get(day, 0))} for day in days]
    options = {}
    for key in FILTERS:
        candidates = filter_data(data, query, skip=key)[key].dropna().unique()
        options[key] = sorted(str(value) for value in candidates if str(value))
    with connect() as db:
        job = None if current["snapshot"] == "2026-12-07" else db.execute(
            "SELECT created,finished,detail->>'published_at' AS published_at FROM jobs WHERE id=%s",
            (current["snapshot"].split(":", 1)[0],)).fetchone()
    return {
        "meta": {**current, "collected": job["created"] if job else "2026-12-07",
                 "updated": (job["published_at"] or job["finished"]) if job else "2026-12-07"},
        "options": options,
        "metrics": {
            "total": len(filtered), "verified": len(verified),
            "used": int((filtered.condition.eq("Xe đã dùng") & filtered.listing_status.eq("listed")).sum()),
            "brands": verified.brand.nunique(), "models": len(verified[["brand","model"]].dropna().drop_duplicates()),
            "sold": len(sold),
            "sold_value_vnd": int(sold.price_vnd.sum()),
            "median": float(price.median()) if len(price) else None,
        },
        "charts": {
            "posting_trend": posting_trend,
            "brand": freq(verified.brand), "province": freq(verified.province),
            "body_type": freq(verified.body_type), "condition": freq(verified.condition),
            "year": [{"name": str(year), "value": int(count)} for year, count in
                     verified.year.value_counts().sort_index().tail(16).items()],
            "status": freq(filtered.listing_status),
            "brand_price": median_by(verified, "brand"),
            "province_price": median_by(verified, "province"),
            "body_price": median_by(verified, "body_type"),
            "price": bands(price, [0,300,500,800,1200,math.inf], ["<300","300–499","500–799","800–1.199","≥1.200"]),
            "mileage": bands(verified.mileage_km, MILEAGE,
                             ["<25k","25–50k","50–75k","75–100k","100–150k","150–250k","≥250k"]),
            "quality": [{"name": name, "value": int(verified[column].notna().sum())}
                        for name, column in [("Có giá", "price_vnd"), ("Có dòng xe", "model"),
                                             ("Có số km", "mileage_km"), ("Có kiểu thân", "body_type")]],
        },
    }

@app.get("/api/listings")
def listings(request: Request, search: str = "", sort: str = "recorded_at", desc: bool = True,
             page: int = 1, date_from: date | None = None, date_to: date | None = None,
             date_basis: Literal["recorded_at", "posted_date"] = "recorded_at"):
    if sort not in ("recorded_at", "posted_date", "listing_id", "price_vnd", "year", "mileage_km") or page < 1:
        raise HTTPException(422, "Tham số sắp xếp hoặc trang không hợp lệ")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc")
    data = filter_data(snapshot(settings()["snapshot"]), request.query_params)
    if date_from or date_to:
        days = (data.posted_date if date_basis == "posted_date"
                else data.recorded_at.dt.tz_convert("Asia/Ho_Chi_Minh").dt.strftime("%Y-%m-%d"))
        days = days.astype("string")
        keep = days.notna()
        if date_from:
            keep &= days.ge(date_from.isoformat()).fillna(False)
        if date_to:
            keep &= days.le(date_to.isoformat()).fillna(False)
        data = data.loc[keep]
    if search.strip():
        text = data[["listing_id","brand","model","trim","province"]].fillna("").agg(" ".join, axis=1)
        data = data.loc[text.str.contains(search.strip(), case=False, regex=False)]
    data = (data.sort_values([sort, "listing_id"], ascending=[not desc, False])
            if sort in ("recorded_at", "posted_date") else data.sort_values(sort, ascending=not desc, kind="stable"))
    return {"total": len(data), "rows": clean(data.iloc[(page-1)*25:page*25]), "page": page}

@app.get("/api/listings/sample")
def sample_listing():
    data = snapshot(settings()["snapshot"])
    candidates = data.loc[data.condition.eq("Xe đã dùng") & data.listing_status.eq("listed")
                          & data.price_vnd.gt(0) & data.brand.notna() & data.model.notna()]
    if candidates.empty:
        raise HTTPException(404, "Chưa có tin xe cũ đang rao để lấy mẫu")
    row = clean(candidates.sample(n=1))[0]
    artifact = get_model(settings()["model"])
    if row["year"] and row["year"] > artifact["schema"]["snapshot_year"]:
        row["year"] = None
    if row["mileage_km"] and row["mileage_km"] > 1_000_000:
        row["mileage_km"] = None
    return row

@app.get("/api/listings/{listing_id}")
def listing_detail(listing_id: str):
    with connect() as db:
        row = db.execute("SELECT payload, first_seen_at, posted_date FROM listings WHERE id=%s", (listing_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Không tìm thấy tin rao")
    return {**row["payload"], "recorded_at": row["first_seen_at"], "posted_date": row["posted_date"]}

class Vehicle(BaseModel):
    values: dict[str, str] = {}
    asking: float | None = None

def comparison(values, asking=None):
    data = snapshot(settings()["snapshot"])
    data = data.loc[data.condition.eq("Xe đã dùng") & data.listing_status.eq("listed") & data.price_vnd.notna()]
    fields = ("brand", "model", "trim", "year")
    if not all(values.get(field) for field in (*fields, "mileage_km")):
        return {"count": 0, "reason": "Chọn hãng, dòng, phiên bản, năm và số km để tìm xe tương đồng."}
    mileage = float(values["mileage_km"])
    if not 0 < mileage <= 1_000_000:
        return {"count": 0}
    lower = int(mileage // 20_000) * 20_000
    data = data.loc[data.mileage_km.ge(lower) & data.mileage_km.lt(lower + 20_000)]
    data = filter_data(data, {field: values[field] for field in fields})
    result = {"count": len(data), "rows": clean(data.head(10))}
    if len(data) >= 10:
        q1, median, q3 = (data.price_vnd / 1_000_000).quantile([.25,.5,.75]).tolist()
        result.update(q1=q1, median=median, q3=q3)
        if asking is not None:
            result.update(difference=asking-median, position="Dưới khoảng" if asking<q1 else
                          "Trên khoảng" if asking>q3 else "Trong khoảng")
    return result

@app.post("/api/compare")
def compare(vehicle: Vehicle):
    try:
        return comparison(vehicle.values, vehicle.asking)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

@lru_cache(maxsize=2)
def get_model(version):
    if version == "baseline":
        return bundle
    return joblib.load(STATE / "models" / f"{version}.joblib")

@app.get("/api/features")
def features():
    return {**labels, "year":"Năm sản xuất", "mileage_km":"Số km đã đi", "seats":"Số chỗ",
            "doors":"Số cửa", "engine_l":"Dung tích động cơ (lít)"}

@app.post("/api/predict")
def predict(vehicle: Vehicle):
    version = settings()["model"]
    artifact = get_model(version)
    try:
        frame = prediction_input(vehicle.values, artifact)
        if not all(math.isfinite(value) for value in frame.select_dtypes("number").iloc[0]):
            raise ValueError("Thông số xe phải là số hữu hạn.")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    pipeline = artifact["model"]
    transformed = pipeline[0].transform(frame)
    booster = pipeline[-1].get_booster()
    contributions = booster.predict(xgb.DMatrix(transformed), pred_contribs=True)[0]
    groups = {}
    transformer = pipeline[0]
    _, encoder, categorical = transformer.transformers_[0]
    columns = []
    for name, categories, infrequent in zip(
        categorical, encoder.categories_, encoder.infrequent_categories_, strict=True
    ):
        count = len(categories) if infrequent is None else len(categories) - len(infrequent) + 1
        columns.extend([name] * count)
    columns.extend(field for field in frame.columns if field not in categorical)
    for name, value in zip(columns, contributions[:-1], strict=True):
        groups[name] = groups.get(name, 0.0) + float(value)
    return {
        "price": max(float(pipeline.predict(frame)[0]), 0), "version": version,
        "base": float(contributions[-1]),
        "shap": sorted(groups.items(), key=lambda item: abs(item[1]), reverse=True),
        "market": comparison(vehicle.values),
    }

@app.get("/api/events")
async def events(request: Request):
    async def stream():
        previous = None
        while not await request.is_disconnected():
            current = await asyncio.to_thread(settings)
            if current != previous:
                yield f"data: {json.dumps(current)}\n\n"
                previous = current
            else:
                yield ": heartbeat\n\n"
            await asyncio.sleep(5)
    return StreamingResponse(stream(), media_type="text/event-stream")

@app.get("/api/admin/jobs", dependencies=[Depends(admin)])
def jobs():
    with connect() as db:
        return db.execute("SELECT *, extract(epoch FROM coalesce(finished,now())-created) AS seconds FROM jobs ORDER BY created DESC LIMIT 50").fetchall()

@app.get("/api/admin/crawl-checkpoint", dependencies=[Depends(admin)])
def crawl_checkpoint():
    return {"checkpoint": settings()["crawl_checkpoint"]}

@app.get("/api/admin/jobs/{job_id}/changes", dependencies=[Depends(admin)])
def changes(job_id: UUID, page: int = 1):
    if page < 1:
        raise HTTPException(422, "Số trang không hợp lệ")
    with connect() as db:
        rows = db.execute("""
            SELECT listing_id, before->>'price_vnd' AS old_price, after->>'price_vnd' AS new_price,
                   before->>'listing_status' AS old_status, after->>'listing_status' AS new_status
            FROM listing_history WHERE job_id=%s ORDER BY listing_id LIMIT 25 OFFSET %s
        """, (job_id, (page-1)*25)).fetchall()
        return {"rows": rows, "total": db.execute(
            "SELECT count(*) AS total FROM listing_history WHERE job_id=%s", (job_id,)
        ).fetchone()["total"]}

@app.get("/api/models")
def models():
    with connect() as db:
        records = db.execute("SELECT * FROM models ORDER BY created DESC").fetchall()
    for record in records:
        if record["version"] == "baseline":
            record["metrics"] = baseline_metrics()
    return {"active": settings()["model"], "models": records}

@lru_cache(maxsize=1)
def baseline_metrics():
    test = model_data.loc[model_data.split.eq("test")]
    predicted = bundle["model"].predict(test[bundle["features"]]).clip(min=0)
    return evaluate(test[bundle["schema"]["target"]], predicted)

def dispatch(job_id):
    try:
        execute.delay(str(job_id))
    except Exception as error:
        with connect() as db:
            db.execute("UPDATE jobs SET state='failed', finished=now() WHERE id=%s AND state='queued'", (job_id,))
        raise HTTPException(503, "Hàng đợi tạm thời chưa sẵn sàng") from error
    return {"id": job_id}

def enqueue(kind, mode, job_id, detail=None):
    try:
        with connect() as db:
            if kind == "status":
                check_status_cooldown(db)
            db.execute("INSERT INTO jobs(id,kind,mode,state,stage,detail) VALUES (%s,%s,%s,'queued','waiting',%s)",
                       (job_id, kind, mode, Jsonb(detail or {})))
    except UniqueViolation as error:
        raise HTTPException(409, "Một tác vụ khác đang chạy") from error
    return dispatch(job_id)

@app.get("/api/status-check")
def latest_status_check():
    with connect() as db:
        job = db.execute("""
            SELECT id, state, detail FROM jobs WHERE kind='status'
            ORDER BY (state IN ('queued','running')) DESC, created DESC LIMIT 1
        """).fetchone()
    if job:
        keys = ("checked", "status_total", "details", "sold_confirmed", "unverifiable",
                "missing_urls", "rate", "target_met", "elapsed_seconds", "cancel_requested", "source_retry_at")
        job["detail"] = {key: job["detail"][key] for key in keys if key in job["detail"]}
    return job

@app.post("/api/admin/status-checks", dependencies=[Depends(admin)], status_code=202)
def start_status_check(limit: int | None = Query(default=None, ge=1, le=1000)):
    return enqueue("status", "sold", uuid4(), {"limit": limit})

def check_status_cooldown(db):
    waiting = db.execute("""
        SELECT max((detail->>'source_retry_at')::timestamptz) AS until
        FROM jobs WHERE kind='status' AND (detail->>'source_retry_at')::timestamptz > now()
    """).fetchone()["until"]
    if waiting:
        raise HTTPException(429, f"Bonbanh yêu cầu chờ đến {waiting.isoformat()}.")

@app.post("/api/admin/jobs/{kind}", dependencies=[Depends(admin)], status_code=202)
def start(kind: str, mode: str = "incremental"):
    modes = ("full", "incremental", "backfill") if kind == "crawl" else ("full", "incremental")
    if kind not in ("crawl", "train") or mode not in modes:
        raise HTTPException(422, "Loại tác vụ không hợp lệ")
    if kind == "crawl" and mode in ("incremental", "backfill"):
        mode = "continuous"
    return enqueue(kind, mode, uuid4())

@app.post("/api/admin/import", dependencies=[Depends(admin)], status_code=202)
async def import_csv(request: Request, mode: str = "incremental"):
    if mode not in ("full","incremental"):
        raise HTTPException(422, "Chế độ nhập không hợp lệ")
    job_id = uuid4()
    folder = STATE / "runs" / str(job_id)
    folder.mkdir(parents=True, exist_ok=False)
    source = folder / "input.csv"
    count = 0
    try:
        with source.open("wb") as file:
            async for chunk in request.stream():
                count += len(chunk)
                if count > 30_000_000:
                    raise HTTPException(413, "CSV vượt quá 30 MB")
                file.write(chunk)
        await asyncio.to_thread(read_snapshot, source)
    except (ValueError, HTTPException) as error:
        source.unlink(missing_ok=True)
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(422, "CSV trống hoặc sai cấu trúc dữ liệu Bonbanh") from error
    return enqueue("import", mode, job_id)

@app.post("/api/admin/resume/{job_id}", dependencies=[Depends(admin)], status_code=202)
def resume(job_id: UUID):
    try:
        with connect() as db:
            ownership = db.execute("SELECT pg_try_advisory_xact_lock(739104) AS free").fetchone()
            if not ownership["free"]:
                raise HTTPException(409, "Worker vẫn đang xử lý một tác vụ")
            target = db.execute("SELECT kind FROM jobs WHERE id=%s", (job_id,)).fetchone()
            if target and target["kind"] == "status":
                check_status_cooldown(db)
            record = db.execute("""
                UPDATE jobs SET state='queued', stage='waiting', finished=NULL,
                                detail=detail-'error'-'cancel_requested'-'source_retry_at'
                WHERE id=%s AND state IN ('failed','running','queued','cancelled') RETURNING id
            """, (job_id,)).fetchone()
            if not record:
                raise HTTPException(409, "Tác vụ đã hoàn tất hoặc không tồn tại")
    except UniqueViolation as error:
        raise HTTPException(409, "Một tác vụ khác đang chạy") from error
    return dispatch(job_id)

@app.post("/api/admin/jobs/{job_id}/stop", dependencies=[Depends(admin)], status_code=202)
def stop_collection(job_id: UUID):
    with connect() as db:
        job = db.execute("""
            UPDATE jobs
            SET state=CASE WHEN state='queued' THEN 'cancelled' ELSE state END,
                finished=CASE WHEN state='queued' THEN now() ELSE finished END,
                detail=CASE WHEN state='running' THEN detail || '{"cancel_requested": true}'::jsonb
                            ELSE detail END
            WHERE id=%s AND kind IN ('crawl','status') AND state IN ('queued','running')
            RETURNING id, state
        """, (job_id,)).fetchone()
        if job is None:
            raise HTTPException(409, "Đợt thu thập không còn chạy")
    return job

@app.post("/api/admin/models/{version}/activate", dependencies=[Depends(admin)])
def activate(version: str):
    with connect() as db:
        if not db.execute("SELECT 1 FROM models WHERE version=%s", (version,)).fetchone():
            raise HTTPException(404, "Không tìm thấy phiên bản")
        get_model(version)
        db.execute("UPDATE settings SET value=%s WHERE key='model'", (version,))
    return {"active": version}
