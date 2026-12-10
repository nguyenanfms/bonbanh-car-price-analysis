"""Build the raw EDA CSV from a crawl index and its detail checkpoint."""

import argparse
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from collect_descriptions import normalize_description
from standardize import COLUMNS, normalize_brand
from standardize_full import align_listing, read_rows, slug_pair


CLAIM_COLUMNS = (
    'may_so_khai_bao', 'dam_dung_khai_bao', 'son_khai_bao',
    'ngap_nuoc_khai_bao', 'bao_duong_khai_bao',
)
RAW_COLUMNS = COLUMNS + ('condition', 'listing_status', 'mo_ta', 'trang_thai_trich_xuat') + CLAIM_COLUMNS
CONDITIONS = {'Xe cũ': 'Xe đã dùng', 'Xe đã dùng': 'Xe đã dùng', 'Xe mới': 'Xe mới'}
STATUSES = {'complete': 'listed', 'incomplete': 'listed', 'sold': 'sold'}


def export_raw(index_path, checkpoint, output, descriptions_path=None):
    index = read_rows(index_path)
    urls = {listing['ma_tin']: listing['url'] for listing in index}
    if not index or len(urls) != len(index) or not all(ident.isdecimal() for ident in urls):
        raise ValueError('Danh sách phải có mã tin hợp lệ, duy nhất và ít nhất một dòng.')
    if output.exists():
        raise FileExistsError(f'File đầu ra đã có: {output}. Chọn tên mới nếu muốn xuất lại.')

    records = {}
    labels = {}
    with closing(sqlite3.connect(checkpoint.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        for ident, payload in db.execute('SELECT id, payload FROM details'):
            record = json.loads(payload)
            audit = record['audit']
            if ident not in urls or audit['source_url'] != urls[ident]:
                continue
            records[ident] = record
            row = normalize_brand(record['row'])
            pair = slug_pair(urls[ident])
            if pair and row.get('brand') and row.get('model'):
                labels.setdefault(pair, (row['brand'], row['model']))

    archived_descriptions = {}
    if descriptions_path is not None:
        for row in read_rows(descriptions_path):
            ident = row['listing_id']
            if ident in urls and row['source_url'] == urls[ident]:
                if ident in archived_descriptions:
                    raise ValueError(f'Mã tin bị trùng trong tệp mô tả: {ident}')
                archived_descriptions[ident] = row['description'].strip()

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    described = 0
    try:
        with NamedTemporaryFile(dir=output.parent, suffix='.tmp', delete=False,
                                encoding='utf-8-sig', newline='', mode='w') as stream:
            temp_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=RAW_COLUMNS)
            writer.writeheader()
            for listing in index:
                ident = listing['ma_tin']
                record = records.get(ident, {})
                audit = record.get('audit', {})
                detail = record.get('row', {})
                row = align_listing(listing, detail, labels)
                row.update(
                    (column, value) for column, value in detail.items()
                    if column in COLUMNS and value not in ('', None)
                    and (column != 'price_vnd' or int(value) > 0)
                )
                description = normalize_description(record.get('description', ''))
                description = description or archived_descriptions.get(ident, '')
                described += bool(description)
                row.update(
                    condition=CONDITIONS.get(listing['tinh_trang'], audit.get('condition', '')),
                    listing_status=STATUSES.get(audit.get('status'), 'unverified'),
                    mo_ta=description,
                    trang_thai_trich_xuat='Chưa đọc' if description else 'Thiếu mô tả',
                )
                if row['condition'] == 'Xe đã dùng' and not 0 < int(row['mileage_km'] or 0) <= 1_000_000:
                    row['mileage_km'] = ''
                writer.writerow(row)
        output.touch(exist_ok=False)
        try:
            temp_path.replace(output)
        except BaseException:
            output.unlink(missing_ok=True)
            raise
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    print(f'{output}: {len(index):,} tin, {len(RAW_COLUMNS)} cột, {described:,} tin có mô tả.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--descriptions', type=Path, help='Tệp mô tả đã lưu của cùng đợt crawl')
    args = parser.parse_args()
    export_raw(args.index, args.checkpoint, args.output, args.descriptions)


if __name__ == '__main__':
    main()
