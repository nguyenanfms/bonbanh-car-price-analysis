"""Show the progress of manual description annotation."""

import argparse
import csv
import time
from collections import Counter
from datetime import datetime
from pathlib import Path


EDA = Path(__file__).resolve().parents[2] / 'data/bonbanh/bonbanh_eda.csv'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    previous = None
    print('Tiến độ đọc mô tả Bonbanh. Nhấn Ctrl+C để đóng theo dõi.', flush=True)
    try:
        while True:
            try:
                with EDA.open(encoding='utf-8-sig', newline='') as stream:
                    counts = Counter(row['trang_thai_trich_xuat'] for row in csv.DictReader(stream))
                read = counts['Đã đọc']
                pending = counts['Chưa đọc']
                missing = counts['Thiếu mô tả']
                total = read + pending
                if read + pending + missing != sum(counts.values()):
                    raise ValueError('CSV có trạng thái đọc chưa nhận diện.')
                if counts != previous:
                    pct = f'{100 * read / total:.1f}'.replace('.', ',') if total else '0,0'
                    print(
                        f"{datetime.now():%H:%M:%S} | Đã đọc {read}/{total} ({pct}%)"
                        f" | Chưa đọc {pending} | Thiếu mô tả {missing}",
                        flush=True,
                    )
                    previous = counts
                if args.once or not pending:
                    return
            except (OSError, KeyError, ValueError) as error:
                if args.once:
                    raise
                print(f'Chưa đọc được CSV, sẽ kiểm tra lại. {error}', flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
