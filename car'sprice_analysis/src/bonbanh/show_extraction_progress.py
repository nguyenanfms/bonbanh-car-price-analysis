"""Show Bonbanh description annotation and API progress."""

import argparse
import csv
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, time as clock_time, timedelta
from math import ceil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EDA = ROOT / 'data/bonbanh/bonbanh_eda.csv'
API_LOG = ROOT / 'tmp/bonbanh_api_pilot/progress.log'
RUN_START = ' | Bắt đầu xử lý '
CSV_PROGRESS = re.compile(r'^(\d{2}:\d{2}:\d{2}) \| CSV: (\d+) bằng API')


def key_summary(lines):
    start = next((i for i in range(len(lines) - 1, -1, -1) if RUN_START in lines[i]), 0)
    begin = next((i + 1 for i in range(start - 1, -1, -1) if ' | CSV: ' in lines[i]), 0)
    authenticated = []
    worked = dict()
    status = {}
    for line in lines[begin:]:
        match = re.search(r'\| Key #(\d+): (.*)', line)
        if not match:
            continue
        key, result = match.groups()
        if result.startswith('xác thực được'):
            authenticated.append(key)
        elif result.startswith('gửi lô'):
            status[key] = 'đang chờ API'
        elif result.startswith('đã lưu'):
            worked[key] = None
            status[key] = 'đã trả kết quả'
        elif result.startswith('HTTP '):
            status[key] = ' '.join(result.split()[:2]).rstrip(',')
        elif result.startswith(('lỗi kết nối', 'phản hồi sai')):
            status[key] = result.split(' cho lô ', 1)[0]

    def display(keys):
        return ', '.join(f'#{key}' for key in keys) or 'chưa có'

    other = [key for key in authenticated if key not in worked and key not in status]
    waiting = [key for key, value in status.items() if value == 'đang chờ API']
    issues = ', '.join(f'#{key} {value}' for key, value in status.items()
                       if value not in {'đã trả kết quả', 'đang chờ API'})
    return (f'Đã trả kết quả   {display(worked)}',
            f'Đang chờ API     {display(waiting)}',
            f'Chỉ xác thực     {display(other)}',
            f'Lỗi gần nhất     {issues or "chưa có"}')


def estimate_eta(pending, lines, now):
    if not pending:
        return 'Đã hoàn thành'
    cutoff = now - timedelta(minutes=15)
    previous = now
    latest = oldest = None
    for line in reversed(lines):
        match = CSV_PROGRESS.match(line)
        if not match:
            continue
        stamp, count = match.groups()
        measured = datetime.combine(previous.date(), clock_time.fromisoformat(stamp))
        if measured > previous:
            measured -= timedelta(days=1)
        if measured < cutoff:
            break
        previous = measured
        count = int(count)
        if latest is None:
            latest = measured, count
        elif count > oldest[1]:
            break
        oldest = measured, count

    if latest is None or now - latest[0] > timedelta(minutes=2):
        return 'Đang chờ CSV có kết quả mới để ước lượng'
    minutes = (now - oldest[0]).total_seconds() / 60
    completed = latest[1] - oldest[1]
    if minutes < 3 or completed <= 0:
        return 'Đang đo tốc độ trích xuất'
    rate = completed / minutes
    remaining = ceil(pending / rate)
    finish = now + timedelta(minutes=remaining)
    hours, mins = divmod(remaining, 60)
    return f'{rate:.1f} tin/phút  |  Khoảng {hours} giờ {mins:02} phút  |  Dự kiến {finish:%H:%M %d/%m/%Y}'


def dashboard(counts, lines):
    read = counts['Đã đọc']
    api = counts['Đã trích xuất bằng API']
    pending = counts['Chưa đọc']
    done = read + api
    total = done + pending
    ratio = done / total if total else 0
    width = 32
    filled = int(width * ratio)
    percent = f'{ratio:.1%}'.replace('.', ',')
    total_text = f'{done:,}/{total:,}'.replace(',', '.')
    frame = [
        'TIẾN ĐỘ TRÍCH XUẤT',
        f'[{"█" * filled}{"░" * (width - filled)}] {percent}   {total_text} tin',
        f'CSV đã lưu   Đọc trực tiếp {read}  |  API {api}  |  Còn {pending}',
        estimate_eta(pending, lines, datetime.now()),
        '',
        'TRẠNG THÁI KEY GEMINI',
        *key_summary(lines),
        '',
        'LOG GẦN NHẤT',
        *(lines[-7:] or ['Chưa có log.']),
    ]
    return '\n'.join(frame)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--percent-only', action='store_true', help='Chỉ in phần trăm hoàn thành')
    mode.add_argument('--api-log', action='store_true', help='Hiển thị tiến độ, trạng thái key và log Gemini')
    args = parser.parse_args()
    previous = None
    if not args.percent_only and not args.api_log:
        print('Tiến độ đọc mô tả Bonbanh. Nhấn Ctrl+C để đóng theo dõi.', flush=True)
    try:
        while True:
            try:
                with EDA.open(encoding='utf-8-sig', newline='') as stream:
                    counts = Counter(row['trang_thai_trich_xuat'] for row in csv.DictReader(stream))
                read = counts['Đã đọc']
                api = counts['Đã trích xuất bằng API']
                pending = counts['Chưa đọc']
                missing = counts['Thiếu mô tả']
                complete = read + api
                total = complete + pending
                if total + missing != sum(counts.values()):
                    raise ValueError('CSV có trạng thái đọc chưa nhận diện.')
                percent = f'{100 * complete / total:.1f}'.replace('.', ',') if total else '0,0'
                if args.api_log:
                    lines = API_LOG.read_text(encoding='utf-8').splitlines() if API_LOG.is_file() else []
                    current = dashboard(counts, lines)
                else:
                    current = percent if args.percent_only else counts
                if current != previous:
                    if args.api_log:
                        if not args.once and sys.stdout.isatty():
                            os.system('cls' if os.name == 'nt' else 'clear')
                        print(current, flush=True)
                    elif args.percent_only:
                        print(f'{percent}%', flush=True)
                    else:
                        print(
                            f"{datetime.now():%H:%M:%S} | Đã xử lý {complete}/{total} ({percent}%)"
                            f" | Đọc trực tiếp {read} | API {api}"
                            f" | Chưa đọc {pending} | Thiếu mô tả {missing}",
                            flush=True,
                        )
                    previous = current
                if args.once or not pending:
                    return
            except (OSError, KeyError, ValueError) as error:
                if args.once:
                    raise
                if not args.percent_only:
                    print(f'Chưa đọc được CSV, sẽ kiểm tra lại. {error}', flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
