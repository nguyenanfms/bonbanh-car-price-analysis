"""Fill pending Bonbanh description labels using the evaluated few-shot prompt."""

import argparse
import csv
import hashlib
import json
import sqlite3
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from claim_columns import raw_claim_value, resolve_claim_columns
from evaluate_description_api import EDA, OUTPUT, check_key, generate, log, protection, read_keys


STATUS = 'trang_thai_trich_xuat'
PENDING = 'Chưa đọc'
API_DONE = 'Đã trích xuất bằng API'
BATCH_SIZE = 10
KEY_INTERVAL = 60
CSV_INTERVAL = 30
MIN_BACKOFF = 60
MAX_BACKOFF = 15 * 60
CONNECTION_ERROR = 'lỗi kết nối hoặc hết thời gian chờ'


def read_eda():
    with EDA.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        columns = reader.fieldnames
    if not columns or not {'listing_id', 'mo_ta', STATUS}.issubset(columns):
        raise ValueError('CSV thiếu cột cần thiết.')
    claim_columns = resolve_claim_columns(columns)
    if any(row[col] is None for row in rows for col in claim_columns.values()):
        raise ValueError('CSV có dòng thiếu cột nhãn.')
    if len({row['listing_id'] for row in rows}) != len(rows):
        raise ValueError('Mã tin trong CSV bị trùng.')
    return columns, rows


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def save_eda(checkpoint):
    before = EDA.stat()
    columns, rows = read_eda()
    claim_columns = resolve_claim_columns(columns)
    saved = {listing: (digest, json.loads(values)) for listing, digest, values in checkpoint.execute(
        'SELECT listing_id, digest, labels FROM predictions'
    )}
    changed = 0
    for row in rows:
        result = saved.get(row['listing_id'])
        if row[STATUS] != PENDING or not row['mo_ta'] or result is None:
            continue
        digest, values = result
        if digest != fingerprint(row['mo_ta']):
            continue
        row.update({col: raw_claim_value(values[field]) for field, col in claim_columns.items()})
        row[STATUS] = API_DONE
        changed += 1
    if changed:
        temporary = None
        try:
            with NamedTemporaryFile(dir=EDA.parent, suffix='.tmp', delete=False,
                                    encoding='utf-8-sig', newline='', mode='w') as stream:
                temporary = Path(stream.name)
                writer = csv.DictWriter(stream, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
            current = EDA.stat()
            if (current.st_mtime_ns, current.st_size) != (before.st_mtime_ns, before.st_size):
                raise OSError('CSV đã thay đổi khi ghi. Kết quả API còn trong checkpoint.')
            for retry in range(5):
                try:
                    temporary.replace(EDA)
                    break
                except PermissionError:
                    if retry == 4 or EDA.stat().st_mtime_ns != before.st_mtime_ns:
                        raise
                    time.sleep(0.5)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    counts = Counter(row[STATUS] for row in rows)
    log(f'CSV: {counts[API_DONE]} bằng API | {counts["Đã đọc"]} đã đọc | '
        f'{counts[PENDING]} chưa đọc | {counts["Thiếu mô tả"]} thiếu mô tả.')
    return counts


def flush_eda(checkpoint):
    try:
        save_eda(checkpoint)
    except OSError as error:
        log(f'Chưa cập nhật được CSV ({error}). Checkpoint đã lưu, thử ghi lại sau {CSV_INTERVAL} giây.')
        return False
    return True


def quota_wait(error):
    delays = [MIN_BACKOFF]
    header = error.headers.get('Retry-After', '')
    if header.isdigit():
        delays.append(int(header))
    elif header:
        try:
            delays.append((parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
    try:
        details = json.load(error).get('error', {}).get('details', [])
    except (ValueError, OSError):
        details = []
    quota_ids = []
    for detail in details:
        delay = detail.get('retryDelay', '')
        if delay.endswith('s'):
            try:
                delays.append(float(delay[:-1]))
            except ValueError:
                pass
        quota_ids.extend(str(v.get('quotaId') or v.get('quotaMetric') or '') for v in detail.get('violations', []))
    limits = ' '.join(quota_ids).lower()
    if 'perday' in limits or 'per_day' in limits or 'daily' in limits:
        try:
            pacific = ZoneInfo('America/Los_Angeles')
        except ZoneInfoNotFoundError:
            pacific = timezone(timedelta(hours=-8))
        now = datetime.now(pacific)
        reset = (now + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0)
        delays.append(reset.timestamp() - now.timestamp())
        return 'hạn ngạch theo ngày', int(max(delays)) + 1
    kind = 'giới hạn theo phút' if 'perminute' in limits or 'per_minute' in limits else 'Gemini chưa nêu loại giới hạn'
    return kind, int(max(delays)) + 1


def extract_batch(batch, key):
    items = [{'stt': i, 'mo_ta': protection(row['mo_ta'])} for i, row in enumerate(batch, 1)]
    try:
        predicted, _ = generate(key, items)
    except HTTPError as error:
        return [], error.code, quota_wait(error) if error.code == 429 else None
    except OSError:
        return [], CONNECTION_ERROR, None
    except (ValueError, KeyError, IndexError, TypeError):
        return [], 'phản hồi sai cấu trúc', None
    return [(row['listing_id'], fingerprint(row['mo_ta']), json.dumps(predicted[i], ensure_ascii=False))
            for i, row in enumerate(batch, 1)], None, None


def process_batches(checkpoint, pending, keys, working, csv_dirty=False):
    batches = deque((pending[start:start + BATCH_SIZE], 0)
                    for start in range(0, len(pending), BATCH_SIZE))
    available = dict.fromkeys(working, 0)
    normal_interval = KEY_INTERVAL / len(working)
    send_interval = normal_interval
    flights = {}
    next_request = 0
    cooldown_until = 0
    backoff = MIN_BACKOFF
    next_save = time.monotonic() + CSV_INTERVAL if csv_dirty else 0
    dirty = csv_dirty
    paused = False
    with ThreadPoolExecutor(max_workers=len(working)) as pool:
        while flights or (batches and available and not paused):
            now = time.monotonic()
            if dirty and now >= next_save:
                dirty = not flush_eda(checkpoint)
                next_save = time.monotonic() + CSV_INTERVAL

            index = min(available, key=available.get, default=None)
            send_at = max(next_request, cooldown_until, available[index]) if not paused and batches and index is not None else None
            if send_at is not None and now >= send_at and not any(task.done() for task in flights):
                batch, attempt = batches.popleft()
                del available[index]
                log(f'Key #{index}: gửi lô {len(batch)} tin.')
                task = pool.submit(extract_batch, batch, keys[index - 1])
                sent_at = time.monotonic()
                flights[task] = index, batch, attempt, sent_at
                next_request = sent_at + send_interval
                continue

            timeout = max(0, send_at - time.monotonic()) if send_at is not None else None
            if dirty:
                save_in = max(0, next_save - time.monotonic())
                timeout = save_in if timeout is None else min(timeout, save_in)
            if not flights:
                time.sleep(timeout)
                continue

            completed, _ = wait(flights, timeout=timeout, return_when=FIRST_COMPLETED)
            for task in completed:
                index, batch, attempt, sent_at = flights.pop(task)
                records, error, quota = task.result()
                if error not in (401, 403):
                    available[index] = sent_at + KEY_INTERVAL
                if error is None:
                    if sent_at >= cooldown_until:
                        backoff = MIN_BACKOFF
                        if send_interval > normal_interval:
                            send_interval = max(normal_interval, send_interval / 1.25)
                            next_request = min(next_request, sent_at + send_interval)
                    checkpoint.executemany('INSERT OR REPLACE INTO predictions VALUES (?, ?, ?)', records)
                    checkpoint.commit()
                    dirty = True
                    log(f'Key #{index}: đã lưu {len(records)} kết quả vào checkpoint.')
                    continue

                status = f'HTTP {error}' if isinstance(error, int) else error
                log(f'Key #{index}: {status} cho lô {len(batch)} tin.')
                if error in (401, 403):
                    batches.appendleft((batch, attempt))
                elif quota:
                    kind, delay = quota
                    now = time.monotonic()
                    delay = max(delay, backoff) if sent_at >= cooldown_until else delay
                    if sent_at >= cooldown_until:
                        backoff = min(backoff * 2, MAX_BACKOFF)
                        send_interval = min(max(send_interval * 1.5, 10), KEY_INTERVAL)
                    cooldown_until = max(cooldown_until, now + delay)
                    resume_at = datetime.now() + timedelta(seconds=cooldown_until - now)
                    log(f'{kind}. Tạm ngừng gửi mọi key, tự thử lại lúc {resume_at:%H:%M:%S %d/%m/%Y}.')
                    batches.appendleft((batch, attempt))
                elif error == 503 and attempt == 0:
                    log('Gemini báo 503. Thử lại một lần với nguyên lô.')
                    batches.appendleft((batch, 1))
                elif error in (503, 'phản hồi sai cấu trúc') and len(batch) > 1:
                    mid = len(batch) // 2
                    log(f'Thử lại với hai lô nhỏ hơn ({mid} và {len(batch) - mid} tin).')
                    batches.appendleft((batch[mid:], 0))
                    batches.appendleft((batch[:mid], 0))
                elif attempt < 2:
                    batches.appendleft((batch, attempt + 1))
                elif error in (408, 500, 502, 503, 504, CONNECTION_ERROR):
                    cooldown_until = max(cooldown_until, time.monotonic() + MIN_BACKOFF)
                    batches.append((batch, 0))
                    log('Lỗi tạm thời sau 3 lần thử. Chờ rồi tiếp tục, đã đưa lô về cuối hàng.')
                else:
                    log('Lô chưa có kết quả sau 3 lần thử. Dừng gửi lô mới.')
                    paused = True
    while dirty and not flush_eda(checkpoint):
        time.sleep(CSV_INTERVAL)


def run(checkpoint):
    checkpoint.execute('CREATE TABLE IF NOT EXISTS predictions '
                       '(listing_id TEXT PRIMARY KEY, digest TEXT NOT NULL, labels TEXT NOT NULL)')
    csv_current = flush_eda(checkpoint)
    _, rows = read_eda()
    cached = dict(checkpoint.execute('SELECT listing_id, digest FROM predictions'))
    pending = [
        row for row in rows
        if row[STATUS] == PENDING and row['mo_ta']
        and cached.get(row['listing_id']) != fingerprint(row['mo_ta'])
    ]
    if not pending:
        while not csv_current:
            time.sleep(CSV_INTERVAL)
            csv_current = flush_eda(checkpoint)
        return verify()
    keys = read_keys()
    working = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for index, valid, status in pool.map(check_key, enumerate(keys, 1)):
            log(f'Key #{index}: {status}.')
            if valid:
                working.append(index)
    if not working:
        log('Chưa có key được Gemini xác thực. Chưa gửi mô tả nào.')
        return 1

    log(f'Bắt đầu xử lý {len(pending)} tin chưa đọc với prompt few-shot, '
        f'{len(working)} key luân phiên, mỗi key tối đa một lô {BATCH_SIZE} tin mỗi phút.')
    process_batches(checkpoint, pending, keys, working, csv_dirty=not csv_current)
    return verify()


def verify():
    columns, rows = read_eda()
    claim_columns = resolve_claim_columns(columns).values()
    counts = Counter(row[STATUS] for row in rows)
    pending = counts[PENDING]
    invalid = sum(
        (row[STATUS] in ('Đã đọc', API_DONE) and not row['mo_ta'])
        or (row[STATUS] == 'Thiếu mô tả' and (row['mo_ta'] or any(raw_claim_value(row[col]) for col in claim_columns)))
        for row in rows
    )
    unexpected = counts.keys() - {'Đã đọc', API_DONE, PENDING, 'Thiếu mô tả'}
    log(f'Kiểm tra CSV: {len(rows)} dòng, {pending} chưa đọc, {invalid} dòng có trạng thái không khớp với mô tả hoặc nhãn.')
    return int(bool(pending or invalid or unexpected))


def main():
    global EDA
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=EDA, help='CSV raw cần gán nhãn')
    EDA = parser.parse_args().input.resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(OUTPUT / 'bulk_lock.sqlite', timeout=30)) as lock:
        while True:
            try:
                lock.execute('BEGIN EXCLUSIVE')
                break
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
        with closing(sqlite3.connect(OUTPUT / 'bulk_few_shot.sqlite')) as checkpoint:
            try:
                return run(checkpoint)
            except OSError as error:
                log(f'Lỗi hệ thống: {error}. Checkpoint giữ các kết quả đã nhận.')
                return 1


if __name__ == '__main__':
    raise SystemExit(main())
