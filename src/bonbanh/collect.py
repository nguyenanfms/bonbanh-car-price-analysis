"""Collect public Bonbanh listings without filtering brands/models; resumable."""
import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'archive/bonbanh/listings_1000_2026-11-11'
BASE = 'https://bonbanh.com/'
USER_AGENT = 'Mozilla/5.0 (compatible; AcademicDatasetCollector/1.0)'
TZ = timezone(timedelta(hours=7))
LOCK = threading.Lock()
LAST = 0.0

def clean(x):
    return re.sub(r'\s+', ' ', str(x or '')).strip()

def txt(node):
    return clean(node.get_text(' ', strip=True)) if node else ''

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)

def log(kind, **kw):
    entry = {'time': datetime.now(TZ).isoformat(), 'kind': kind, **kw}
    with LOCK:
        with (OUT / 'log.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')

def fetch(url, *, stop_on_throttle=False, interval=.25):
    global LAST
    for attempt in range(3):
        with LOCK:
            pause = interval - (time.monotonic() - LAST)
            if pause > 0:
                time.sleep(pause)
            LAST = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as response:
                body = response.read().decode('utf-8', errors='replace')
                return BeautifulSoup(body, 'html.parser')
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) or (stop_on_throttle and e.code == 429):
                raise RuntimeError(f'Access refused {e.code}: {url}') from e
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(min(60, max(5, int(e.headers.get('Retry-After', '5')))))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 + attempt * 2)

def number(value):
    m = re.search(r'\d[\d,.]*', value or '')
    return int(re.sub(r'[^0-9]', '', m[0])) if m else None

def price(value):
    result = 0
    for v, unit in re.findall(r'(\d+(?:[.,]\d+)?)\s*(Tỷ|Triệu)', value, re.I):
        result += float(v.replace(',', '.')) * (1e9 if unit.lower() == 'tỷ' else 1e6)
    return round(result) if result else None

def read_listing_page(page, *, stop_on_throttle=False):
    url = BASE + ('oto' if page == 1 else f'oto/page,{page}')
    soup = fetch(url, stop_on_throttle=stop_on_throttle)
    page_text = txt(soup.select_one('.cpage'))
    found = re.search(r'Trang\s+(\d+)', page_text)
    if not found or int(found[1]) != page:
        raise ValueError(f'Wrong page: requested {page}, received {page_text}')
    rows = []
    for item in soup.select('li.car-item'):
        a = item.select_one('a[itemprop="url"]')
        if not a:
            continue
        link = urllib.parse.urljoin(BASE, a.get('href', ''))
        ident = re.search(r'-(\d+)$', link)
        if not ident:
            continue
        p = item.select_one('[itemprop="price"]')
        rows.append({'ma_tin': ident[1], 'url': link, 'tinh': txt(item.select_one('.cb4')),
                     'gia_list': number(p.get('content')) if p and p.get('content') else None,
                     'ten_list': txt(item.select_one('h3')), 'trang': page})
    if not rows:
        raise ValueError(f'No listing items on {url}')
    return soup, page_text, rows


def discover(page):
    _, _, rows = read_listing_page(page)
    return rows

def redact(text):
    text = re.sub(r'(?:\+84|0)[\d .-]{8,}\d', '[ẩn liên hệ]', text)
    return '\n'.join(line for line in text.splitlines()
                     if not re.search(r'địa chỉ\s*:|call\s*[/&]?\s*zalo|^\s*(?:hotline|điện thoại|đt)\s*:', line, re.I)).strip()

def detail(seed):
    path = OUT / 'raw/listings' / (seed['ma_tin'] + '.json')
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    soup = fetch(seed['url'])
    root = soup.select_one('#car_detail')
    if not root or not root.select_one('h1'):
        raise ValueError('Missing car detail/title; possible removed listing')
    title = txt(root.select_one('h1'))
    attrs = {}
    for row in root.select('#sgg .row, #sgg .row_last'):
        key, val = row.select_one('.label'), row.select_one('.inp')
        if key and val:
            attrs[txt(key).rstrip(':')] = txt(val)
    if not attrs.get('Năm sản xuất') or not attrs.get('Tình trạng'):
        raise ValueError('Missing required year/condition')
    names = [txt(n) for n in soup.select('.breadcrum [itemprop="name"]')]
    brand = names[2] if len(names) > 2 else ''
    model = names[3] if len(names) > 3 else ''
    year = attrs.get('Năm sản xuất', '')
    left = re.split(r'\s+-\s+', title, maxsplit=1)[0]
    version = re.sub(r'^Xe\s+', '', left)
    prefix = clean(brand + ' ' + model)
    if version.startswith(prefix):
        version = version[len(prefix):].strip()
    version = re.sub(r'\s*' + re.escape(year) + r'\s*$', '', version).strip()
    note = txt(root.select_one('.notes'))
    date = re.search(r'\b(\d{2}/\d{2}/\d{4})\b', note)
    desc_node = root.select_one('.des_txt')
    desc = redact(desc_node.get_text('\n', strip=True)) if desc_node else ''
    specs = [urllib.parse.urljoin(BASE, a['href']) for a in soup.select('a[href]')
             if 'chi-tiet-thong-so-ky-thuat-xe-' in a['href']]
    images = list(dict.fromkeys(a.get('href') for a in root.select('#medium_img a[href]')))
    rec = {**seed, 'title': title, 'hang': brand, 'dong': model, 'ban': version,
           'attrs': attrs, 'ngay_dang': datetime.strptime(date[1], '%d/%m/%Y').date().isoformat() if date else None,
           'ngay_cao': datetime.now(TZ).isoformat(timespec='seconds'), 'mo_ta': desc,
           'spec_url': next(iter(dict.fromkeys(specs)), ''), 'images': images,
           'gia_title': price(title)}
    save(path, rec)
    return rec

def get_spec(url):
    ident = hashlib.sha256(url.encode()).hexdigest()[:20]
    path = OUT / 'raw/specs' / (ident + '.json')
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    soup = fetch(url)
    attrs = {}
    for row in soup.select('.feature_child'):
        k, v = row.select_one('.label_name'), row.select_one('.label_val')
        if k and v:
            attrs[txt(k)] = txt(v)
    if not attrs:
        raise ValueError('No catalogue fields')
    rec = {'url': url, 'title': txt(soup.select_one('h1')), 'attrs': attrs,
           'ngay_cao': datetime.now(TZ).isoformat(timespec='seconds')}
    save(path, rec)
    return rec

PATTERNS = {
    'bao_duong': r'(?:bảo dưỡng|lịch sử|thay dầu)[^.!?\n]{0,60}(?:hãng|định kỳ|đầy đủ)|(?:full|đầy đủ)\s+lịch sử\s+hãng',
    'bao_hanh': r'(?:còn|đang|được)\s+bảo hành[^.!?\n]{0,70}|bảo hành\s+(?:hãng|chính hãng|đến|tới|\d)[^.!?\n]{0,70}',
    'son': r'(?:sơn\s*(?:zin|nguyên bản)|zin\s+(?:sơn|cả xe)|sơn lại)[^.!?\n]{0,60}',
    'may_so': r'(?:động cơ|máy móc|máy số|máy và hộp số|máy,?\s*hộp số)[^.!?\n]{0,75}(?:nguyên bản|nguyên zin|zin|hoạt động tốt|không đại tu)',
    'tai_nan': r'(?:không|ko|không bị)\s*(?:bị\s*)?(?:đâm\s*đụng|tai nạn|tông\s*đụng)[^.!?\n]{0,30}',
    'ngap': r'(?:không|ko|không bị)\s*(?:bị\s*)?(?:ngập nước|thuỷ kích|thủy kích)[^.!?\n]{0,30}',
}

def flatten(rec, spec):
    a, sa = rec['attrs'], (spec or {}).get('attrs', {})
    engine = a.get('Động cơ', '')
    fuel = re.sub(r'\s*\d.*$', '', engine).strip()
    liters = re.search(r'(\d+(?:[.,]\d+)?)\s*L\b', engine, re.I)
    drive = a.get('Dẫn động', '')
    # RFD is a website typo; use the textual meaning rather than an opaque code.
    if 'cầu sau' in drive.lower():
        drive = 'RWD - Dẫn động cầu sau'
    row = {
        'hang': rec['hang'], 'dong': rec['dong'], 'phien_ban': rec['ban'],
        'nam_sx': number(a.get('Năm sản xuất')), 'tinh_trang': a.get('Tình trạng'),
        'km': number(a.get('Số Km đã đi')), 'tinh': rec['tinh'], 'xuat_xu': a.get('Xuất xứ'),
        'kieu_dang': a.get('Kiểu dáng'), 'nhien_lieu': fuel,
        'dung_tich': float(liters[1].replace(',', '.')) if liters else None,
        'hop_so': a.get('Hộp số'), 'cap_so': sa.get('Số lượng cấp số'), 'dan_dong': drive,
        'so_cho': number(a.get('Số chỗ ngồi')), 'mau': a.get('Màu ngoại thất'),
        'tui_khi': number(sa.get('Số túi khí')), 'camera': sa.get('Camera'),
        'gia': rec['gia_title'], 'ngay_dang': rec['ngay_dang'],
        'ngay_cao': rec['ngay_cao'], 'ma_tin': rec['ma_tin'], 'url': rec['url'],
        'url_thong_so': rec['spec_url'], 'ten_xe': re.split(r'\s+-\s+', rec['title'], maxsplit=1)[0],
    }
    for col, pattern in PATTERNS.items():
        m = re.search(pattern, rec['mo_ta'], re.I)
        row[col] = ('Có khai báo' if col not in ('tai_nan', 'ngap') else 'Có cam kết') if m else 'Không rõ'
        row[col + '_dan_chung'] = m[0] if m else ''
        if m and col == 'bao_duong':
            row[col] = 'Tại hãng (khai báo)' if 'hãng' in m[0].lower() else 'Định kỳ/đầy đủ (khai báo)'
        if m and col == 'son':
            percent = re.search(r'(\d+(?:[.,]\d+)?)\s*%', m[0])
            partial = bool(re.search(r'nhiều|gần|phần', m[0], re.I)) or bool(percent and float(percent[1].replace(',', '.')) < 100)
            row[col] = ('Sơn lại (khai báo)' if 'sơn lại' in m[0].lower() else
                        'Zin một phần (khai báo)' if partial else 'Zin (khai báo)')
        if m and col == 'may_so':
            row[col] = 'Nguyên bản (khai báo)' if re.search(r'nguyên|zin', m[0], re.I) else 'Hoạt động tốt (khai báo)'
    row['mo_ta'] = rec['mo_ta']
    row['can_xem'] = '; '.join(filter(None, [
        'Giá danh sách khác giá tiêu đề' if rec.get('gia_list') and rec['gia_title'] and rec['gia_list'] != rec['gia_title'] else '',
        'Thiếu giá' if not rec['gia_title'] else '',
        'Thiếu hãng/dòng' if not rec['hang'] or not rec['dong'] else '',
        'Chưa có bảng thông số' if not spec else '',
        'Ngày đăng trống' if not rec['ngay_dang'] else '',
    ]))
    return row

def export(records, specs):
    rows = [flatten(r, specs.get(r['spec_url'])) for r in records]
    if not rows:
        return
    base = ['hang','dong','phien_ban','nam_sx','tinh_trang','km','tinh','xuat_xu','kieu_dang','nhien_lieu','dung_tich',
            'hop_so','cap_so','dan_dong','so_cho','mau','tui_khi','camera','bao_duong','bao_hanh','son','may_so',
            'tai_nan','ngap','gia','ngay_dang','ngay_cao','ma_tin','url','url_thong_so','ten_xe','can_xem']
    for filename, cols in [('xe.csv', base), ('doi_chieu.csv', list(rows[0]))]:
        path = OUT / filename
        with path.open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
            w.writeheader()
            w.writerows(rows)
    summary = {'rows': len(rows), 'unique_ids': len({r['ma_tin'] for r in rows}),
               'condition': dict(Counter(r['tinh_trang'] for r in rows)),
               'brands': dict(Counter(r['hang'] for r in rows)),
               'provinces': dict(Counter(r['tinh'] for r in rows)),
               'specs_linked': sum(bool(r['spec_url']) for r in records),
               'specs_loaded': sum(r['spec_url'] in specs for r in records),
               'missing': {c: sum(r.get(c) in ('', None, '-', 'Không rõ') for r in rows) for c in base},
               'review': sum(bool(r['can_xem']) for r in rows),
               'updated_at': datetime.now(TZ).isoformat()}
    save(OUT / 'quality.json', summary)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--limit', type=int, default=1000)
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--skip-specs', action='store_true')
    p.add_argument('--rebuild-only', action='store_true')
    args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.rebuild_only:
        ids = json.loads((OUT / 'selected_ids.json').read_text(encoding='utf-8'))
        records = [json.loads((OUT / 'raw/listings' / (ident + '.json')).read_text(encoding='utf-8')) for ident in ids]
        specs = {}
        for path in (OUT / 'raw/specs').glob('*.json'):
            rec = json.loads(path.read_text(encoding='utf-8'))
            specs[rec['url']] = rec
        export(records, specs)
        print((OUT / 'quality.json').read_text(encoding='utf-8'), flush=True)
        return
    seeds_path = OUT / 'seeds.json'
    seeds = json.loads(seeds_path.read_text(encoding='utf-8')) if seeds_path.exists() else []
    seen = {s['ma_tin'] for s in seeds}
    page = max((s['trang'] for s in seeds), default=0) + 1
    while len(seeds) < args.limit + 60:
        try:
            found = discover(page)
        except Exception as e:
            log('discovery_error', page=page, error=str(e))
            raise
        for seed in found:
            if seed['ma_tin'] not in seen:
                seen.add(seed['ma_tin'])
                seeds.append(seed)
        save(seeds_path, seeds)
        print(f'DISCOVERY page={page} unique={len(seeds)}', flush=True)
        page += 1
        if page > 200:
            raise RuntimeError('Discovery bounded at 200 pages')
    records, specs = [], {}
    for start in range(0, len(seeds), 25):
        need = args.limit - len(records)
        if need <= 0:
            break
        batch = seeds[start:start + min(25, need)]
        with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(detail, seed): seed for seed in batch}
            successes = {}
            for future in cf.as_completed(futures):
                seed = futures[future]
                try:
                    successes[seed['ma_tin']] = future.result()
                except Exception as e:
                    log('listing_error', url=seed['url'], error=str(e))
                    if 'Access refused' in str(e):
                        raise
            records.extend(successes[seed['ma_tin']] for seed in batch if seed['ma_tin'] in successes)
        export(records, specs)
        print(f'LISTINGS valid={len(records)} target={args.limit}', flush=True)
    save(OUT / 'selected_ids.json', [r['ma_tin'] for r in records])
    if len(records) != args.limit:
        raise RuntimeError(f'Only {len(records)} valid records; inspect log')
    urls = list(dict.fromkeys(r['spec_url'] for r in records if r['spec_url']))
    if not args.skip_specs:
        for start in range(0, len(urls), 25):
            with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {pool.submit(get_spec, url): url for url in urls[start:start+25]}
                for future in cf.as_completed(futures):
                    url = futures[future]
                    try:
                        specs[url] = future.result()
                    except Exception as e:
                        log('spec_error', url=url, error=str(e))
                        if 'Access refused' in str(e):
                            raise
            export(records, specs)
            print(f'SPECS loaded={len(specs)} total={len(urls)}', flush=True)
    export(records, specs)
    print(json.dumps(json.loads((OUT/'quality.json').read_text(encoding='utf-8')), ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
