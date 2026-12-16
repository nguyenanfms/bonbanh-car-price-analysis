"""Read Bonbanh vehicle detail pages and keep the same analytical schema as the notebook."""

import argparse
import csv
import json
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from collect import BASE, TZ, USER_AGENT, fetch, number, price, save, txt
from standardize import COLUMNS, normalize_brand


TECHNICAL_FIELDS = {
    'Năm sản xuất': 'year', 'Số Km đã đi': 'mileage_km',
    'Xuất xứ': 'origin', 'Kiểu dáng': 'body_type', 'Hộp số': 'transmission',
    'Màu ngoại thất': 'exterior_color', 'Màu nội thất': 'interior_color',
    'Số chỗ ngồi': 'seats', 'Số cửa': 'doors', 'Dẫn động': 'drivetrain',
}
AUDIT_COLUMNS = (
    'listing_id', 'condition', 'posted_date', 'source_url', 'collected_at',
    'catalogue_url', 'status', 'missing', 'error',
)
LINK_COLUMNS = (
    'listing_id', 'source_url', 'index_observed_at', 'detail_status',
    'detail_observed_at', 'catalogue_url', 'catalogue_observed_at',
)
ID_NOT_VERIFIED = 'Trang chi tiết không khớp mã tin'


def read_robots():
    request = urllib.request.Request(BASE + 'robots.txt', headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=25) as response:
        rules = response.read().decode('utf-8-sig').splitlines()
    robots = RobotFileParser(BASE + 'robots.txt')
    robots.parse(rules)
    return robots


def listing_description(soup):
    node = soup.select_one('#car_detail .des_txt')
    return node.get_text('\n', strip=True) if node else ''


def verified_detail(soup, listing_id):
    actual_id = soup.select_one('input#car_id')
    if not actual_id or actual_id.get('value') != listing_id:
        notice = txt(soup.body).casefold()
        if 'quá nhiều truy cập' in notice:
            raise RuntimeError('Bonbanh yêu cầu xác minh vì có quá nhiều lượt truy cập')
        raise ValueError(ID_NOT_VERIFIED)
    detail = soup.select_one('#car_detail')
    if not detail or not detail.select_one('h1'):
        raise ValueError('Trang thiếu nội dung chi tiết')
    return detail


def is_sold(detail):
    return bool(re.search(r'Xe đã bán\s*!', txt(detail), re.I))


def parse_vehicle(soup, seed):
    listing_id = seed['ma_tin']
    detail = verified_detail(soup, listing_id)

    names = [txt(node) for node in soup.select('.breadcrum [itemprop="name"]')]
    attrs = {}
    for spec in detail.select('#sgg .label'):
        attrs[txt(spec).rstrip(':')] = txt(spec.parent.select_one('.inp'))
    heading = txt(detail.select_one('h1'))
    title, _, amount = heading.rpartition(' - ')
    row = dict.fromkeys(COLUMNS, '')
    row.update(listing_id=listing_id, province=seed['tinh'], price_vnd=price(amount))
    row.update({column: attrs.get(field, '') for field, column in TECHNICAL_FIELDS.items()})
    for field in ('year', 'mileage_km', 'seats', 'doors'):
        row[field] = number(row[field])
    for field in COLUMNS:
        if row[field] in ('-', '--', 'N/A', 'Không rõ'):
            row[field] = ''
    if len(names) >= 4:
        row['brand'], row['model'] = names[2:4]
        vehicle = re.sub(r'^Xe\s+', '', title, flags=re.I)
        vehicle = re.sub(rf'\s+{row["year"]}$', '', vehicle)
        prefix = f'{row["brand"]} {row["model"]}'
        if vehicle.casefold().startswith((prefix + ' ').casefold()):
            row['trim'] = vehicle[len(prefix):].strip()

    engine = attrs.get('Động cơ', '')
    fuel = re.search(r'hybrid|diesel|xăng|điện|dầu', engine, re.I)
    liters = re.search(r'(\d+(?:[.,]\d+)?)\s*L\b', engine, re.I)
    row['fuel'] = fuel[0].lower().replace('dầu', 'diesel') if fuel else ''
    row['engine_l'] = liters[1].replace(',', '.') if liters and row['fuel'] != 'điện' else ''
    condition = attrs.get('Tình trạng', '')
    if condition == 'Xe cũ':
        condition = 'Xe đã dùng'
    date = re.search(r'\b\d{1,2}/\d{1,2}/\d{4}\b', txt(detail.select_one('.notes')))
    date = datetime.strptime(date[0], '%d/%m/%Y').date().isoformat() if date else ''
    exempt = set()
    if condition == 'Xe mới':
        exempt.add('mileage_km')
    if row['fuel'] == 'điện':
        exempt.add('engine_l')
    missing = [field for field in COLUMNS if row[field] in ('', None) and field not in exempt]
    if condition == 'Xe đã dùng' and not 0 < (row['mileage_km'] or 0) <= 1_000_000 and 'mileage_km' not in missing:
        missing.append('mileage_km')
    if condition not in ('Xe đã dùng', 'Xe mới'):
        missing.append('condition')
    status = 'sold' if is_sold(detail) else 'incomplete' if missing else 'complete'
    catalogues = {
        link for anchor in detail.select('a[href]')
        if (link := urljoin(BASE, anchor['href'])) and is_catalogue_url(link)
    }
    return row, {
        'condition': condition, 'posted_date': date, 'status': status, 'missing': ','.join(missing),
        'catalogue_url': catalogues.pop() if len(catalogues) == 1 else '',
    }


def is_catalogue_url(link):
    parsed = urlsplit(link)
    return (
        parsed.scheme == 'https' and parsed.netloc == 'bonbanh.com'
        and parsed.path.startswith('/chi-tiet-thong-so-ky-thuat-xe-')
    )


def archived_catalogue_links(path):
    if path is None:
        return {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return {
            (row['ma_tin'], row['url'], row['nam_sx']): (row['url_thong_so'], row['ngay_cao'])
            for row in csv.DictReader(stream) if is_catalogue_url(row['url_thong_so'])
        }


def export(db, output, listings, archived_links):
    stats = Counter()
    conditions = Counter()
    details = {}
    catalogues_found = 0
    complete_path = output / 'bonbanh_chi_tiet_du_truong.csv'
    audit_path = output / 'doi_chieu_chi_tiet.csv'
    with complete_path.with_suffix('.tmp').open('w', encoding='utf-8-sig', newline='') as complete, \
         audit_path.with_suffix('.tmp').open('w', encoding='utf-8-sig', newline='') as audit:
        writer = csv.DictWriter(complete, COLUMNS)
        checker = csv.DictWriter(audit, AUDIT_COLUMNS, extrasaction='ignore')
        writer.writeheader()
        checker.writeheader()
        for (payload,) in db.execute('SELECT payload FROM details ORDER BY rowid'):
            record = json.loads(payload)
            metadata = record['audit']
            if metadata.get('error') == ID_NOT_VERIFIED:
                metadata['status'] = 'unverified'
            details[metadata['listing_id']] = metadata
            stats[metadata['status']] += 1
            metadata['missing'] = ','.join(
                'brand' if field == 'make' else field for field in metadata.get('missing', '').split(',')
            )
            checker.writerow(metadata)
            if metadata['status'] == 'complete':
                writer.writerow(normalize_brand(record['row']))
                conditions[metadata['condition']] += 1
    complete_path.with_suffix('.tmp').replace(complete_path)
    audit_path.with_suffix('.tmp').replace(audit_path)
    link_path = output / 'lien_ket_tin_bonbanh.csv'
    with link_path.with_suffix('.tmp').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, LINK_COLUMNS)
        writer.writeheader()
        for seed in listings:
            metadata = details.get(seed['ma_tin'], {})
            catalogue = metadata.get('catalogue_url', '')
            if catalogue:
                observed = metadata['collected_at']
            else:
                key = (seed['ma_tin'], seed['url'], seed['nam_sx'])
                catalogue, observed = archived_links.get(key, ('', ''))
            catalogues_found += bool(catalogue)
            writer.writerow({
                'listing_id': seed['ma_tin'], 'source_url': seed['url'],
                'index_observed_at': seed['thoi_diem_thu_thap'],
                'detail_status': metadata.get('status', 'not_attempted'),
                'detail_observed_at': metadata.get('collected_at', ''),
                'catalogue_url': catalogue, 'catalogue_observed_at': observed,
            })
    link_path.with_suffix('.tmp').replace(link_path)
    save(output / 'quality.json', {
        'index_listings': len(listings),
        'processed': sum(stats.values()),
        'complete': stats['complete'],
        'not_attempted': len(listings) - sum(stats.values()),
        'status': dict(stats),
        'complete_by_condition': dict(conditions),
        'index_urls_saved': len(listings),
        'catalogue_urls_saved': catalogues_found,
        'updated_at': datetime.now(TZ).isoformat(timespec='seconds'),
    })
    print(f"DETAILS {sum(stats.values())}/{len(listings)} | COMPLETE {stats['complete']} | "
          f"ERRORS {stats['unavailable']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--interval', type=float, default=.25, help='Seconds between request starts')
    parser.add_argument('--retry-unavailable', action='store_true', help='Retry unresolved detail pages')
    parser.add_argument('--status-only', action='store_true', help='Verify listing status without exporting vehicle details')
    parser.add_argument('--export-only', action='store_true', help='Export an existing checkpoint without contacting Bonbanh')
    parser.add_argument('--archived-catalogue-links', type=Path, help='Previous detail export with verified catalogue links')
    args = parser.parse_args()
    if args.workers <= 0 or args.interval <= 0:
        parser.error('workers and interval must be positive')
    with args.index.open(encoding='utf-8-sig', newline='') as stream:
        listings = list(csv.DictReader(stream))
    archived_links = archived_catalogue_links(args.archived_catalogue_links)
    if len({row['ma_tin'] for row in listings}) != len(listings):
        parser.error('Danh sách đầu vào có mã trùng')
    for listing in listings:
        url = urlsplit(listing['url'])
        if url.scheme != 'https' or url.netloc != 'bonbanh.com' or not url.path.startswith('/xe-'):
            parser.error(f"URL chi tiết không hợp lệ: {listing['url']}")

    checkpoint = args.output / 'checkpoint.sqlite'
    if args.export_only:
        if not checkpoint.is_file():
            parser.error('Không tìm thấy checkpoint')
        with closing(sqlite3.connect(checkpoint)) as db:
            export(db, args.output, listings, archived_links)
        return

    robots = read_robots()
    interval = max(args.interval, robots.crawl_delay(USER_AGENT) or 0)
    rate = robots.request_rate(USER_AGENT)
    if rate:
        interval = max(interval, rate.seconds / rate.requests)
    stop = threading.Event()

    def process(seed):
        if stop.is_set():
            return None
        url = seed['url']
        audit = {'listing_id': seed['ma_tin'], 'source_url': url}
        row = {}
        description = ''
        try:
            if not robots.can_fetch(USER_AGENT, url):
                raise ValueError('robots.txt hạn chế trang này')
            soup = fetch(url, stop_on_throttle=True, interval=interval)
            if args.status_only:
                detail = verified_detail(soup, seed['ma_tin'])
                audit['status'] = 'sold' if is_sold(detail) else 'complete'
            else:
                row, fields = parse_vehicle(soup, seed)
                audit.update(fields)
                description = listing_description(soup)
        except RuntimeError:
            stop.set()
            raise
        except urllib.error.HTTPError as error:
            if error.code not in (404, 410):
                stop.set()
                raise
            audit.update(status='unavailable', error=f'HTTP {error.code}')
        except ValueError as error:
            audit.update(status='unavailable', error=str(error))
        audit['collected_at'] = datetime.now(TZ).isoformat(timespec='seconds')
        return seed['ma_tin'], json.dumps({'row': row, 'audit': audit, 'description': description},
                                         ensure_ascii=False)

    args.output.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(checkpoint)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS details (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        audits = {ident: json.loads(payload)['audit']
                  for ident, payload in db.execute('SELECT id, payload FROM details')}
        existing = {ident for ident, audit in audits.items() if audit.get('error') != ID_NOT_VERIFIED}
        if args.retry_unavailable:
            existing = {ident for ident in existing if audits[ident].get('status') != 'unavailable'
                        or audits[ident].get('error') in ('HTTP 404', 'HTTP 410')}
        statuses = {seed['ma_tin']: audits[seed['ma_tin']].get('status') for seed in listings
                    if seed['ma_tin'] in audits}
        complete = sum(status == 'complete' for status in statuses.values())
        unavailable = sum(status == 'unavailable' for status in statuses.values())
        pending = [seed for seed in listings if seed['ma_tin'] not in existing]

        def progress():
            print(f"DETAILS {len(statuses)}/{len(listings)} | COMPLETE {complete} | "
                  f"ERRORS {unavailable}", flush=True)

        progress()
        try:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                for start in range(0, len(pending), 64):
                    for number, record in enumerate(pool.map(process, pending[start:start + 64]), 1):
                        if record:
                            db.execute('INSERT OR REPLACE INTO details VALUES (?, ?)', record)
                            ident, payload = record
                            status = json.loads(payload)['audit'].get('status')
                            complete += int(status == 'complete') - int(statuses.get(ident) == 'complete')
                            unavailable += int(status == 'unavailable') - int(statuses.get(ident) == 'unavailable')
                            statuses[ident] = status
                        if number % 8 == 0:
                            db.commit()
                            progress()
                    db.commit()
                    if not args.status_only and start % 256 == 0:
                        export(db, args.output, listings, archived_links)
        finally:
            db.commit()
            if args.status_only:
                progress()
            else:
                export(db, args.output, listings, archived_links)


if __name__ == '__main__':
    main()
