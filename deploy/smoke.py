"""Smoke-test a clean Docker deployment, optionally exercising import and retry on a test volume."""
import csv
import io
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.environ.get("BONBANH_URL", "http://127.0.0.1:8766")
PASSWORD = os.environ.get("BONBANH_TEST_PASSWORD")

def call(path, body=None, admin=False, expected=200):
    headers = {"Authorization": "Bearer " + PASSWORD} if admin and PASSWORD else {}
    if isinstance(body, dict):
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    request = urllib.request.Request(BASE + "/api" + path, data=body, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=20)
    except urllib.error.HTTPError as error:
        assert error.code == expected, (path, error.code, error.read())
        return {}
    with response:
        assert response.status == expected, (path, response.status, response.read())
        return json.load(response)

def wait(job):
    for _ in range(80):
        rows = call("/admin/jobs", admin=True)
        current = next(row for row in rows if row["id"] == job)
        if current["state"] in ("done", "failed"):
            assert current["state"] == "done", current
            return current["detail"]
        time.sleep(1)
    raise AssertionError("Job did not finish")

def fixture():
    source = Path(__file__).resolve().parents[1] / "data/bonbanh/bonbanh_eda_clean.csv"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        row = next(reader)
        output = io.StringIO()
        writer = csv.DictWriter(output, reader.fieldnames)
        writer.writeheader()
        writer.writerow({**row, "price_vnd": int(row["price_vnd"]) + 1_000_000})
        writer.writerow({**row, "listing_id": "999999999999999"})
        return output.getvalue().encode()

def main():
    assert call("/health")["ok"]
    with urllib.request.urlopen(BASE + "/dashboard", timeout=5) as response:
        assert "Bonbanh Analytics" in response.read().decode()
    market = call("/market")
    assert [market["metrics"][key] for key in ("total", "verified", "used")] == [27899, 27883, 22305]
    source = Path(__file__).resolve().parents[1] / "data/bonbanh/bonbanh_eda_clean.csv"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        sold_value = sum(int(row["price_vnd"] or 0) for row in csv.DictReader(stream)
                         if row["listing_status"] == "sold")
    assert market["metrics"]["sold_value_vnd"] == sold_value
    assert call("/market?listing_status=listed")["metrics"]["sold_value_vnd"] == 0
    with (source.parent / "bonbanh_posted_dates.csv").open(encoding="utf-8", newline="") as stream:
        dates = {row["listing_id"]: row["posted_date"] for row in csv.DictReader(stream)}
    posted_date = min(dates.values())
    posted_count = sum(value == posted_date for value in dates.values())
    by_date = call(f"/listings?date_basis=posted_date&date_from={posted_date}&date_to={posted_date}")
    assert by_date["total"] == posted_count
    listing = by_date["rows"][0]
    assert listing["posted_date"] == call(f"/listings/{listing['listing_id']}")["posted_date"] == posted_date
    assert call("/market?brand=Toyota")["metrics"]["total"] < market["metrics"]["total"]
    assert len(call("/listings?page=2")["rows"]) == 25
    assert call("/compare", {"values": {}})["count"] == 0
    similar = call("/compare", {"values": {"brand": "Mercedes Benz", "model": "GLC",
                    "trim": "300 4MATIC", "year": "2023", "mileage_km": "30000"}, "asking": 1000})
    assert similar["count"] == 50 and similar["q1"] <= similar["median"] <= similar["q3"]
    assert similar["difference"] == 1000 - similar["median"]
    result = call("/predict", {"values": {"brand": "Toyota", "year": "2020", "mileage_km": "60000"}})
    assert result["price"] > 0 and len(result["shap"]) == 19
    assert abs(max(0, result["base"] + sum(value for _, value in result["shap"])) - result["price"]) < 0.05
    call("/admin/jobs", expected=401)
    if PASSWORD:
        call("/admin/import", b"bad,header\n1,2\n", admin=True, expected=422)
        assert call("/market")["meta"]["snapshot"] == "2026-12-07"
        body = fixture()
        first = call("/admin/import", body, admin=True, expected=202)["id"]
        assert wait(first)["added"] == 1
        assert call("/market")["metrics"]["total"] == 27900
        assert call(f"/admin/jobs/{first}/changes", admin=True)["total"] == 2
        repeat = call("/admin/import", body, admin=True, expected=202)["id"]
        detail = wait(repeat)
        assert detail["added"] == detail["changed"] == 0
        assert call("/market")["metrics"]["total"] == 27900
    print("Bonbanh smoke test passed")

if __name__ == "__main__":
    main()
