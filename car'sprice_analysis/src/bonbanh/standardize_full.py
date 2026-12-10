"""Align the nationwide sales index with the project's 18-column schema."""

import argparse
import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

from collect import save
from standardize import COLUMNS, normalize_brand


INDEX_COLUMNS = {
    'listing_id': 'ma_tin', 'price_vnd': 'gia_rao_vnd', 'province': 'tinh',
    'year': 'nam_sx', 'mileage_km': 'km', 'origin': 'xuat_xu',
    'transmission': 'hop_so', 'fuel': 'nhien_lieu', 'engine_l': 'dung_tich_l',
    'seats': 'so_cho',
}


def read_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return [normalize_brand(row) for row in csv.DictReader(stream)]


def folded(text):
    decomposed = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ''.join(char for char in decomposed if not unicodedata.combining(char))


def tokens(text):
    return re.findall(r'[a-z0-9]+', folded(text))


def slug_pair(url):
    segments = unquote(urlsplit(url).path).lstrip('/').split('-')
    return tuple(segments[1:3]) if segments[0] == 'xe' and len(segments) > 4 else ()


def title_parts(title, pair, canonical):
    title = re.sub(r'\s+-\s+\d{4}\s*$', '', title.strip())
    if not pair:
        return '', '', ''
    brand_tokens, model_tokens = map(tokens, pair)
    if not brand_tokens or not model_tokens:
        return '', '', ''
    runs = list(re.finditer(r'[^\W_]+', title))
    prefix = brand_tokens + model_tokens
    displayed = [folded(run[0]) for run in runs[:len(prefix)]]
    if displayed != prefix:
        return '', '', ''
    brand_end = runs[len(brand_tokens) - 1].end()
    model_end = runs[len(prefix) - 1].end()
    brand, model = canonical.get(pair, (title[:brand_end], title[brand_end:model_end].strip(' -')))
    return brand, model, title[model_end:].strip(' -')


def coverage(rows):
    return {
        column: {
            'observed': sum(bool(row[column]) for row in rows),
            'distinct': len({row[column] for row in rows if row[column]}),
        }
        for column in COLUMNS if column != 'listing_id'
    }


def align_listing(listing, detail, labels):
    row = dict.fromkeys(COLUMNS, '')
    row.update({column: listing[source] for column, source in INDEX_COLUMNS.items()})
    row['origin'] = row['origin'].capitalize()
    row['transmission'] = {'số tự động': 'Số tự động', 'số tay': 'Số tay',
                           'số sàn': 'Số tay'}.get(row['transmission'], row['transmission'])
    row['brand'], row['model'], row['trim'] = title_parts(
        listing['ten_tin'], slug_pair(listing['url']), labels,
    )
    if detail:
        for column in COLUMNS:
            if column not in INDEX_COLUMNS or not row[column]:
                row[column] = detail[column]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('baseline_details', type=Path)
    parser.add_argument('same_day_details', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()

    index = read_rows(args.index)
    ids = {listing['ma_tin'] for listing in index}
    if len(ids) != len(index):
        parser.error('The listing index contains repeated IDs')
    baseline = read_rows(args.baseline_details)
    observed_date = index[0]['thoi_diem_thu_thap'][:10]
    if any(row['thoi_diem_thu_thap'][:10] != observed_date for row in index):
        parser.error('Expected one observation date in the index')
    details = {
        row['listing_id']: row for row in read_rows(args.same_day_details)
        if row['collected_at'][:10] == observed_date
    }
    labels = {}
    for detail in (*baseline, *details.values()):
        pair = slug_pair(detail['source_url'])
        if pair and detail['brand'] and detail['model']:
            labels.setdefault(pair, (detail['brand'], detail['model']))

    aligned = []
    used = []
    detail_matches = 0
    for listing in index:
        detail = details.get(listing['ma_tin'])
        if detail and detail['year'] == listing['nam_sx'] and detail['source_url'] == listing['url']:
            detail_matches += 1
        else:
            detail = None
        row = align_listing(listing, detail, labels)
        aligned.append(row)
        if listing['tinh_trang'] == 'Xe cũ':
            used.append(row)

    with args.output.open('x', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(aligned)
    save(args.output.with_suffix('.json'), {
        'observation_date': observed_date, 'rows': len(aligned), 'used_rows': len(used),
        'schema_columns': len(COLUMNS), 'same_day_detail_matches': detail_matches,
        'target': 'price_vnd', 'identifier': 'listing_id',
        'row_sources': {name: str(getattr(args, name)) for name in ('index', 'baseline_details', 'same_day_details')},
        'coverage_all': coverage(aligned), 'coverage_used': coverage(used),
    })
    print(f'{len(aligned)} listings, {len(COLUMNS)} columns, {detail_matches} same-day detail matches')


if __name__ == '__main__':
    main()
