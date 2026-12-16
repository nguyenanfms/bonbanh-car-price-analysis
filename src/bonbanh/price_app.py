"""Local interactive price estimation using the trained XGBoost model."""
import argparse
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import joblib
import pandas as pd

from dashboard import dashboard_page, dashboard_version

PROJECT = Path(__file__).resolve().parents[2]
bundle = joblib.load(PROJECT / "models" / "xgboost_price.joblib")
schema = bundle["schema"]
data = pd.read_csv(PROJECT / "data/bonbanh/bonbanh_modeling.csv")
labels = {
    "brand": "Hãng xe", "model": "Dòng xe", "trim": "Phiên bản",
    "province": "Tỉnh/thành", "origin": "Xuất xứ", "body_type": "Kiểu thân xe",
    "transmission": "Hộp số", "fuel": "Nhiên liệu", "drivetrain": "Dẫn động",
    "exterior_color": "Màu ngoại thất", "interior_color": "Màu nội thất",
}


def page(message="", previous=None):
    previous = previous or {}
    fields = []
    for key, label in labels.items():
        options = sorted(str(value) for value in data[key].dropna().unique() if value != "missing")
        choices = "".join(f'<option value="{html.escape(value, quote=True)}">' for value in options)
        value = html.escape(previous.get(key, ""), quote=True)
        fields.append(f'<label>{label}<input name="{key}" list="list_{key}" value="{value}"><datalist id="list_{key}">{choices}</datalist></label>')
    for key, label, step in [
        ("year", "Năm sản xuất", "1"), ("mileage_km", "Số km đã đi", "1"),
        ("seats", "Số chỗ", "1"), ("doors", "Số cửa", "1"),
        ("engine_l", "Dung tích động cơ (lít)", "0.1"),
    ]:
        value = html.escape(previous.get(key, ""), quote=True)
        fields.append(f'<label>{label}<input type="number" min="0" step="{step}" name="{key}" value="{value}"></label>')
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Dự đoán giá xe</title>
<style>body{{font:16px Segoe UI,sans-serif;background:#edf4ff;color:#102950;margin:0}}
main{{max-width:1050px;margin:32px auto;padding:28px;background:white;border-radius:18px}}
h1{{color:#164db5}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}}
label{{display:grid;gap:6px}}input{{padding:10px;border:1px solid #cad6e9;border-radius:7px;font:inherit;min-width:0}}
button{{margin-top:24px;background:#245dd2;color:white;border:0;border-radius:8px;padding:12px 28px;font:inherit;cursor:pointer}}
.result{{padding:16px;background:#eaf2ff;border-radius:10px;margin:16px 0;font-size:20px}}
</style><main><nav aria-label="Trang"><a href="/dashboard">Tổng quan tin rao</a></nav>
<h1>Dự đoán giá rao xe cũ</h1><p>Nhập thông số xe. Các trường trống được xử lý theo dữ liệu huấn luyện.</p>
{f'<div class="result">{html.escape(message)}</div>' if message else ''}
<form method="post"><div class="grid">{''.join(fields)}</div><button>Dự đoán giá</button>
<button type="submit" formmethod="get" formaction="/random">Chọn xe ngẫu nhiên</button></form></main></html>"""


def predict(values):
    frame = prediction_input(values, bundle)
    return max(float(bundle["model"].predict(frame)[0]), 0)


def prediction_input(values, artifact):
    schema = artifact["schema"]
    row = {name: values.get(name, "").strip() or "missing" for name in labels}
    medians = schema["train_medians"]
    year_text = values.get("year", "").strip()
    year = float(year_text) if year_text else None
    if year is not None and not 1886 <= year <= schema["snapshot_year"]:
        raise ValueError(f"Năm sản xuất phải từ 1886 đến {schema['snapshot_year']}.")
    row["vehicle_age"] = schema["snapshot_year"] - year if year else medians["vehicle_age"]
    for key in ("mileage_km", "seats", "doors"):
        value = values.get(key, "").strip()
        number = float(value) if value else None
        if number is not None and number <= 0:
            raise ValueError(f"{key} phải lớn hơn 0.")
        if key == "mileage_km" and number is not None and number > 1_000_000:
            raise ValueError("Số km tối đa là 1.000.000.")
        row[key] = number if number is not None else medians[key]
        if key == "mileage_km":
            row["mileage_km_is_missing"] = int(number is None)
    engine = values.get("engine_l", "").strip()
    electric = row["fuel"].casefold() == "điện"
    if engine and float(engine) <= 0:
        raise ValueError("Dung tích phải lớn hơn 0.")
    row["engine_l_is_electric"] = int(electric)
    row["engine_l_is_missing"] = int(not electric and not engine)
    row["engine_l"] = 0 if electric else float(engine) if engine else medians["engine_l"]
    return pd.DataFrame([row])[artifact["features"]]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        if request.path in ("/dashboard", "/dashboard/version"):
            try:
                if request.path == "/dashboard":
                    self.respond(dashboard_page(parse_qs(request.query)))
                else:
                    self.respond(dashboard_version(), content_type="text/plain; charset=utf-8")
            except (OSError, ValueError) as error:
                self.log_error("Không đọc được dữ liệu dashboard: %s", error)
                self.respond("Dữ liệu tổng quan tạm thời chưa sẵn sàng.", status=503,
                             content_type="text/plain; charset=utf-8")
            return

        if request.path == "/random":
            sample = data.sample(n=1).iloc[0]
            values = {
                key: str(sample[key])
                for key in labels
                if pd.notna(sample[key]) and sample[key] != "missing"
            }
            values["year"] = str(int(schema["snapshot_year"] - sample["vehicle_age"]))
            for key in ("mileage_km", "seats", "doors", "engine_l"):
                if key == "mileage_km" and sample["mileage_km_is_missing"]:
                    continue
                if key == "engine_l" and (sample["engine_l_is_missing"] or sample["engine_l_is_electric"]):
                    continue
                values[key] = str(sample[key])
            self.respond(page("Đã chọn xe ngẫu nhiên. Nhấn Dự đoán giá để xem kết quả.", values))
        else:
            self.respond(page())

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        values = {key: item[0] for key, item in parse_qs(self.rfile.read(size).decode("utf-8"), keep_blank_values=True).items()}
        try:
            result = predict(values)
            message = f"Giá rao dự đoán: {result:,.1f} triệu đồng"
        except ValueError as error:
            message = str(error)
        self.respond(page(message, values))

    def respond(self, body, status=200, content_type="text/html; charset=utf-8"):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        print(f"Mở http://127.0.0.1:{server.server_port}/dashboard", flush=True)
        server.serve_forever()
