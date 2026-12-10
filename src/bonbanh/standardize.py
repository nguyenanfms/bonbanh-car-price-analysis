"""Export the common 18-column Bonbanh schema from one or more crawl files."""

import argparse
import csv
from pathlib import Path


COLUMNS = (
    "listing_id", "price_vnd", "brand", "model", "trim", "province", "year",
    "mileage_km", "origin", "body_type", "transmission", "fuel", "engine_l",
    "drivetrain", "seats", "doors", "exterior_color", "interior_color",
)


def normalize_brand(row):
    if "make" in row:
        row.setdefault("brand", row.pop("make"))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args()

    combined = {}
    for source in args.sources:
        with source.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = set(reader.fieldnames or [])
            if "make" in columns:
                columns.add("brand")
            if not set(COLUMNS).issubset(columns):
                parser.error(f"{source}: missing columns from the common schema")
            source_ids = set()
            for row in reader:
                normalize_brand(row)
                entry = {column: row[column].strip() for column in COLUMNS}
                listing_id = entry["listing_id"]
                if not listing_id.isdecimal() or listing_id in source_ids:
                    parser.error(f"{source}:{reader.line_num}: invalid or repeated listing ID")
                source_ids.add(listing_id)
                entry["price_vnd"] = int(entry["price_vnd"].replace(",", ""))
                if entry["price_vnd"] <= 0:
                    parser.error(f"{source}:{reader.line_num}: nonpositive price")
                combined.setdefault(listing_id, entry)
        print(f"{source}: {len(source_ids)} listings")

    with args.output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(combined.values())
    print(f"{args.output}: {len(combined)} unique listings")


if __name__ == "__main__":
    main()
