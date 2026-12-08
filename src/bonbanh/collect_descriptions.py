"""Save public listing descriptions for the IDs in the current EDA CSV."""

import argparse
import csv
import re
import sqlite3
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from collect import OUT, ROOT, TZ, USER_AGENT, fetch, txt
from collect_details import read_robots


ARCHIVE = ROOT / 'archive/bonbanh'
LINKS = ARCHIVE / 'chi_tiet_tin_ban_2026-12-07/lien_ket_tin_bonbanh.csv'
COLUMNS = ('listing_id', 'source_url', 'observed_at', 'source', 'status', 'description')
BULLET_PREFIX = re.compile(
    r'^[ \t\u200b\ufeff]*(?:'
    r'(?:[•‣⁃◦▪▫●○∙·✓✔✅☑✳►▸→➕]\ufe0f?[ \t]*)+'
    r'|(?:=>+|-{1,3}>)[ \t]*(?=[^\W_])'
    r'|[-–—*+][ \t]+'
    r'|[-–—*+](?=[^\W\d_])'
    r')(?=[^\s•‣⁃◦▪▫●○∙·✓✔✅☑✳►▸*+–—-])',
    re.MULTILINE,
)


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def normalize_description(description):
    lines = []
    for line in description.splitlines():
        line = line.lstrip().lstrip('\u200b\ufeff').lstrip()
        if line.startswith('- '):
            content = line[2:].lstrip()
        else:
            normalized = BULLET_PREFIX.sub('- ', line, count=1)
            content = normalized[2:] if normalized != line else line
        lines.append(f'- {content}' if content.strip() else '')
    return '\n'.join(lines).rstrip('\n')


def parse_description(soup, listing_id):
    page_id = soup.select_one('input#car_id')
    node = soup.select_one('#car_detail .des_txt')
    if 'quá nhiều truy cập' in txt(soup.body).casefold():
        raise RuntimeError('Bonbanh yêu cầu xác minh. Đã dừng thu thập.')
    if not page_id or page_id.get('value') != listing_id:
        return 'unverified', ''
    if node and (description := node.get_text('\n', strip=True)):
        return 'saved', description
    return 'no_description', ''


def export(db, path, ids, links):
    records = {(row[0], row[3]): row for row in db.execute('SELECT * FROM descriptions')}
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for listing_id in ids:
            web = records.get((listing_id, 'web'))
            old = records.get((listing_id, 'archive_2026-11-11'))
            if web and web[4] == 'saved':
                record = web
            else:
                record = old or web or (listing_id, links[listing_id], '', '', 'pending', '')
            writer.writerow((*record[:-1], normalize_description(record[-1])))
    temp.replace(path)


def defer(db, error=None):
    now = datetime.now(TZ)
    deadline = now + timedelta(minutes=30)
    http = error if isinstance(error, HTTPError) else getattr(error, '__cause__', None)
    if isinstance(http, HTTPError) and http.headers:
        retry_after = http.headers.get('Retry-After', '').strip()
        try:
            if retry_after.isdecimal():
                deadline = max(deadline, now + timedelta(seconds=int(retry_after)))
            elif retry_after:
                deadline = max(deadline, parsedate_to_datetime(retry_after))
        except (TypeError, ValueError, OverflowError):
            pass
    db.execute('INSERT OR REPLACE INTO schedule VALUES (1, ?)', (deadline.isoformat(),))
    db.commit()
    print(f'WAIT_UNTIL {deadline.isoformat()}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eda', type=Path, default=ROOT / 'data/bonbanh/bonbanh_eda.csv')
    parser.add_argument('--limit', type=int, help='Maximum web requests in this run')
    parser.add_argument('--archive-only', action='store_true')
    parser.add_argument('--start-in-30', action='store_true', help='Export and defer the first web run')
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error('--limit must be positive')

    ids = [row['listing_id'] for row in read_csv(args.eda)]
    links = {row['listing_id']: row['source_url'] for row in read_csv(LINKS)}
    if len(ids) != len(set(ids)) or any(not links.get(i) for i in ids):
        parser.error('EDA có mã trùng hoặc thiếu URL tương ứng')
    for listing_id in ids:
        url = urlsplit(links[listing_id])
        if (url.scheme, url.netloc) != ('https', 'bonbanh.com') or not (
            url.path.startswith('/xe-') and url.path.endswith('-' + listing_id)
        ):
            parser.error(f'URL chi tiết không hợp lệ cho mã {listing_id}')

    output = ARCHIVE / 'mo_ta_bonbanh'
    output.mkdir(exist_ok=True)
    with sqlite3.connect(output / 'checkpoint.sqlite') as db:
        db.execute('''CREATE TABLE IF NOT EXISTS descriptions (
            listing_id TEXT, source_url TEXT, observed_at TEXT, source TEXT,
            status TEXT, description TEXT, PRIMARY KEY (listing_id, source)
        )''')
        db.execute('CREATE TABLE IF NOT EXISTS schedule (id INTEGER PRIMARY KEY, retry_at TEXT)')
        target = set(ids)
        previous = [
            (row['ma_tin'], row['url'], row['ngay_cao'], 'archive_2026-11-11', 'saved', row['mo_ta'])
            for row in read_csv(OUT / 'doi_chieu.csv')
            if row['ma_tin'] in target and row['mo_ta'].strip()
        ]
        db.executemany('INSERT OR IGNORE INTO descriptions VALUES (?, ?, ?, ?, ?, ?)', previous)
        db.commit()
        try:
            if args.start_in_30:
                defer(db)
                return
            if not args.archive_only:
                retry = db.execute('SELECT retry_at FROM schedule WHERE id = 1').fetchone()
                if retry and datetime.now(TZ) < datetime.fromisoformat(retry[0]):
                    print(f'WAIT_UNTIL {retry[0]}')
                    return
                checked = {row[0] for row in db.execute(
                    "SELECT listing_id FROM descriptions WHERE source = 'web'"
                )}
                old_ids = {row[0] for row in previous}
                pending = sorted((i for i in ids if i not in checked), key=old_ids.__contains__)
                if not pending:
                    print('COMPLETE')
                    return
                try:
                    robots = read_robots()
                except HTTPError as error:
                    if error.code in (403, 429):
                        defer(db, error)
                        return
                    raise
                rate = robots.request_rate(USER_AGENT)
                interval = max(0.5, robots.crawl_delay(USER_AGENT) or 0,
                               rate.seconds / rate.requests if rate else 0)
                for n, listing_id in enumerate(pending[:args.limit], start=1):
                    url = links[listing_id]
                    if not robots.can_fetch(USER_AGENT, url):
                        raise RuntimeError('robots.txt không cho phép truy cập URL chi tiết.')
                    try:
                        status, description = parse_description(
                            fetch(url, stop_on_throttle=True, interval=interval), listing_id
                        )
                    except HTTPError as error:
                        if error.code not in (404, 410):
                            raise
                        status, description = 'unavailable', ''
                    except RuntimeError as error:
                        defer(db, error)
                        return
                    db.execute('INSERT OR REPLACE INTO descriptions VALUES (?, ?, ?, ?, ?, ?)', (
                        listing_id, url, datetime.now(TZ).isoformat(timespec='seconds'),
                        'web', status, description,
                    ))
                    db.commit()
                    if n % 100 == 0:
                        export(db, output / 'bonbanh_mo_ta.csv', ids, links)
                        print(f'Checked {n}/{len(pending)} pending URLs.', flush=True)
                print('COMPLETE' if len(pending[:args.limit]) == len(pending) else 'PENDING')
        finally:
            export(db, output / 'bonbanh_mo_ta.csv', ids, links)
            for row in db.execute('SELECT source, status, COUNT(*) FROM descriptions GROUP BY source, status'):
                print(*row)


if __name__ == '__main__':
    main()
