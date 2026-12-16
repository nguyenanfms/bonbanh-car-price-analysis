"""Publish the dashboard data from a complete Bonbanh export."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "bonbanh"
PUBLISHED_CSV = DATA_DIR / "bonbanh_dashboard.csv"
BASELINE_CSV = DATA_DIR / "bonbanh_eda_clean.csv"
COLUMNS = ("listing_id", "price_vnd", "brand", "province", "condition", "listing_status")


def read_listings(source):
    data = pd.read_csv(source, usecols=COLUMNS, dtype="string", keep_default_na=False)
    for column in COLUMNS:
        data[column] = data[column].str.strip()
    ids = data["listing_id"]
    if data.empty or not ids.str.fullmatch(r"[0-9]+").all() or ids.duplicated().any():
        raise ValueError("CSV phải có ít nhất một tin, mỗi mã tin phải hợp lệ và duy nhất.")

    price = pd.to_numeric(data["price_vnd"], errors="coerce")
    data["price_vnd"] = price.where(price.gt(0) & price.lt(float("inf")))
    data["condition"] = data["condition"].replace({"Xe cũ": "Xe đã dùng"})
    return data.loc[:, list(COLUMNS)]


def publish(source, output=PUBLISHED_CSV):
    data = read_listings(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=output.parent, suffix=".tmp", mode="w",
                                encoding="utf-8", newline="", delete=False) as stream:
            temporary = Path(stream.name)
            data.to_csv(stream, index=False)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="CSV raw hoặc CSV sạch của toàn bộ đợt")
    args = parser.parse_args()
    count = publish(args.csv)
    print(f"Đã cập nhật dashboard với {count:,} tin: {PUBLISHED_CSV}")
