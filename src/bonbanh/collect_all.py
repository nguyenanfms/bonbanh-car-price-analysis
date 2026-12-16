"""Export the nationwide Bonbanh sales listing pages to a separate CSV."""

import argparse
import csv
import json
import re
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.robotparser import RobotFileParser

from collect import BASE, TZ, USER_AGENT, number, read_listing_page, save, txt


FIELDS = (
    'ma_tin', 'ten_tin', 'tinh_trang', 'nam_sx', 'gia_rao_vnd', 'tinh',
    'km', 'so_cho', 'xuat_xu', 'nhien_lieu', 'dung_tich_l', 'hop_so',
    'trang', 'url', 'thoi_diem_thu_thap',
)


def check_robots():
    robots_url = BASE + 'robots.txt'
    request = urllib.request.Request(robots_url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=25) as response:
        rules = response.read().decode('utf-8-sig').splitlines()
    robots = RobotFileParser(robots_url)
    robots.parse(rules)
    if not all(robots.can_fetch(USER_AGENT, BASE + path) for path in ('oto', 'oto/page,2')):
        raise RuntimeError('robots.txt restricts listing pages')


def read_page(page):
    soup, pagination, seeds = read_listing_page(page, stop_on_throttle=True)
    counts = re.search(r'Trang\s+\d+\s*/\s*([\d,.]+).*?Tổng\s*:\s*([\d,.]+)', pagination)
    if not counts:
        raise ValueError(f'Page {page}: cannot verify page and listing counts')

    cards = {}
    for card in soup.select('li.car-item a[itemprop="url"]'):
        ident = re.search(r'-(\d+)$', card.get('href', ''))
        if ident:
            cards[ident[1]] = card

    collected = datetime.now(TZ).isoformat(timespec='seconds')
    rows = []
    for seed in seeds:
        card = cards[seed['ma_tin']]
        condition_year = txt(card.select_one('.cb1'))
        attributes = re.split(r'\.{3}|…', txt(card.select_one('.cb6_02, .cb6')), maxsplit=1)[0]
        mileage = re.search(r'đã đi\s+([\d,.]+)\s*km', attributes, re.I)
        seats = re.search(r'(\d+)\s+chỗ', attributes)
        fuel = re.search(r'\b(?:máy\s+)?(xăng|dầu|điện|hybrid)\b', attributes, re.I)
        engine = re.search(r'\b(\d+(?:[.,]\d+)?)\s*L\b', attributes, re.I)
        origin = re.search(r'nhập khẩu|lắp ráp trong nước', attributes, re.I)
        transmission = re.search(r'số tự động|số tay|số sàn', attributes, re.I)
        rows.append({
            'ma_tin': seed['ma_tin'], 'ten_tin': seed['ten_list'],
            'tinh_trang': re.sub(r'\s+\d{4}$', '', condition_year),
            'nam_sx': number(condition_year), 'gia_rao_vnd': seed['gia_list'],
            'tinh': seed['tinh'], 'km': number(mileage[1]) if mileage else None,
            'so_cho': int(seats[1]) if seats else None,
            'xuat_xu': origin[0] if origin else None,
            'nhien_lieu': fuel[1].lower() if fuel else None,
            'dung_tich_l': engine[1].replace(',', '.') if engine else None,
            'hop_so': transmission[0] if transmission else None,
            'trang': page, 'url': seed['url'], 'thoi_diem_thu_thap': collected,
        })
    return {'page': page, 'total_pages': number(counts[1]), 'site_count': number(counts[2]), 'rows': rows}


def recheck_pages(pages, front_pages):
    """Revisit the front of the index and page boundaries affected by moving ads."""
    candidates = set(range(1, front_pages + 1))
    seen = {}
    previous_count = pages[1]['site_count']
    for page, data in sorted(pages.items()):
        if data['site_count'] != previous_count:
            candidates.update((page - 1, page))
            previous_count = data['site_count']
        for row in data['rows']:
            ident = row['ma_tin']
            if ident in seen:
                candidates.update((seen[ident], page))
            seen[ident] = page
    candidates.add(max(pages))
    return sorted(candidates & pages.keys())


def clean_listing(row):
    condition = re.search(r'\bXe\s+(?:cũ|mới)\b', row['tinh_trang'], re.I)
    title_year = re.search(r'\s-\s(\d{4})$', row['ten_tin'])
    return {
        **row,
        'tinh_trang': condition[0] if condition else '',
        'nam_sx': row['nam_sx'] or (int(title_year[1]) if title_year else None),
    }


def export(output, pages, first, finished, rechecked, current_index, max_pages=None):
    listings = {}
    for page in sorted(pages):
        for row in pages[page]['rows']:
            listings.setdefault(row['ma_tin'], row)
    first_pass_unique = len(listings)
    for data in (*rechecked.values(), current_index):
        for row in data['rows']:
            listings.setdefault(row['ma_tin'], row)
    listings = {ident: clean_listing(row) for ident, row in listings.items()}
    target = output / 'bonbanh_toan_bo_tin_ban_xe.csv'
    temp = target.with_suffix('.csv.tmp')
    with temp.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, FIELDS)
        writer.writeheader()
        writer.writerows(listings.values())
    temp.replace(target)

    counts = [page['site_count'] for page in pages.values()]
    totals = [page['total_pages'] for page in pages.values()]
    raw_rows = sum(len(page['rows']) for page in pages.values())
    target_pages = min(current_index['total_pages'], max_pages or current_index['total_pages'])
    stats = {
        'source': BASE + 'oto', 'scope': 'front_pages' if max_pages else 'current_public_sales_index_new_and_used',
        'pages_at_start': first['total_pages'], 'listings_at_start': first['site_count'],
        'pages_site_range': [min(totals), max(totals)],
        'listings_site_range': [min(counts), max(counts)],
        'pages_collected': len(pages), 'pages_at_index_check': current_index['total_pages'],
        'listings_at_index_check': current_index['site_count'],
        'index_check_at': current_index['rows'][0]['thoi_diem_thu_thap'],
        'missing_pages': sorted(set(range(1, target_pages + 1)) - pages.keys()),
        'raw_rows_first_pass': raw_rows, 'unique_first_pass': first_pass_unique,
        'repeated_rows_first_pass': raw_rows - first_pass_unique,
        'pages_rechecked': sorted(rechecked),
        'new_ids_on_recheck': len(listings) - first_pass_unique,
        'unique_listings': len(listings), 'finished': finished,
        'condition': dict(Counter(row['tinh_trang'] or 'Chưa xác định' for row in listings.values())),
        'missing_by_field': {field: sum(row[field] in ('', None) for row in listings.values()) for field in FIELDS},
        'first_observation_at': min(row['thoi_diem_thu_thap'] for row in listings.values()),
        'last_page_observation_at': max(
            page['rows'][0]['thoi_diem_thu_thap'] for page in (*pages.values(), *rechecked.values())
        ),
    }
    save(output / 'quality.json', stats)
    print(f"PAGES {len(pages)}/{target_pages} | UNIQUE {len(listings)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--recheck', action='store_true', help='Revisit pages with moving listings')
    parser.add_argument('--recheck-front', type=int, default=12, help='Number of front pages to revisit')
    parser.add_argument('--max-pages', type=int, help='Limit collection to the first N pages')
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages < 1:
        parser.error('--max-pages must be positive')
    cache = args.output / 'pages'
    cache.mkdir(parents=True, exist_ok=True)
    pages = {int(file.stem): json.loads(file.read_text(encoding='utf-8')) for file in cache.glob('*.json')}
    followup = args.output / 'pages_rechecked'
    rechecked = {int(file.stem): json.loads(file.read_text(encoding='utf-8')) for file in followup.glob('*.json')}

    check_robots()
    current_index = read_page(1)
    if 1 not in pages:
        pages[1] = current_index
        save(cache / '0001.json', pages[1])
    first = pages[1]
    seen_ids = {row['ma_tin'] for data in pages.values() for row in data['rows']}

    finished = False
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            while True:
                last = min(current_index['total_pages'], args.max_pages or current_index['total_pages'])
                print(f"PAGES {len(pages)}/{last} | UNIQUE {len(seen_ids)}", flush=True)
                missing = [page for page in range(1, last + 1) if page not in pages]
                if not missing:
                    finished = True
                    break
                batch = missing[:32]
                try:
                    for data in pool.map(read_page, batch):
                        page = data['page']
                        save(cache / f'{page:04}.json', data)
                        pages[page] = data
                        seen_ids.update(row['ma_tin'] for row in data['rows'])
                        print(f"PAGES {len(pages)}/{last} | UNIQUE {len(seen_ids)}", flush=True)
                except ValueError:
                    current_index = read_page(1)
                    if min(current_index['total_pages'], args.max_pages or current_index['total_pages']) >= last:
                        raise
                export(args.output, pages, first, finished, rechecked, current_index, args.max_pages)
            if args.recheck:
                if first is not current_index:
                    save(followup / '0001.json', current_index)
                    rechecked[1] = current_index
                current_pages = {page: data for page, data in pages.items() if page <= current_index['total_pages']}
                candidates = [page for page in recheck_pages(current_pages, args.recheck_front) if page not in rechecked]
                for data in pool.map(read_page, candidates):
                    page = data['page']
                    save(followup / f'{page:04}.json', data)
                    rechecked[page] = data
                current_index = read_page(1)
    finally:
        export(args.output, pages, first, finished, rechecked, current_index, args.max_pages)


if __name__ == '__main__':
    main()
