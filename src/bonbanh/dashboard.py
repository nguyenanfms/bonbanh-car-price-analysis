"""Server-rendered market dashboard for the Bonbanh price app."""

from datetime import datetime
from html import escape
from os import fstat
from zoneinfo import ZoneInfo

import pandas as pd

from publish_dashboard import BASELINE_CSV, PUBLISHED_CSV, read_listings


FILTERS = {"brand": "Hãng xe", "province": "Tỉnh/thành", "condition": "Tình trạng xe",
           "listing_status": "Trạng thái tin"}
STATUS = {"listed": "Đang rao", "sold": "Đã bán", "unverified": "Chưa xác minh"}
PRICE_BANDS = ["Dưới 300", "300–<500", "500–<800", "800–<1.200", "1.200 trở lên"]


def snapshot_path():
    return PUBLISHED_CSV if PUBLISHED_CSV.is_file() else BASELINE_CSV


def version(path, stat):
    return f"{path.name}-{stat.st_mtime_ns}-{stat.st_size}"


def dashboard_version():
    path = snapshot_path()
    return version(path, path.stat())


def number(value, decimals=0):
    return f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def bar_chart(title, rows, color):
    maximum = max(rows, default=0)
    bars = "".join(
        f'<li><span>{escape(str(label))}</span><div class="track" aria-hidden="true">'
        f'<div class="bar" style="width:{100 * count / maximum if maximum else 0:.2f}%"></div>'
        f'</div><strong>{number(count)}</strong></li>'
        for label, count in rows.items()
    )
    contents = f'<ul>{bars}</ul>' if maximum else '<p>Không có tin phù hợp.</p>'
    return f'<section class="panel {color}"><h2>{title}</h2>{contents}</section>'


def dashboard_page(query):
    path = snapshot_path()
    with path.open("rb") as source:
        stat = fstat(source.fileno())
        data = read_listings(source)

    selected = data
    controls = []
    for key, title in FILTERS.items():
        value = query.get(key, [""])[0]
        choices = sorted(set(data[key]) - {""})
        if value:
            selected = selected.loc[selected[key].eq(value)]
            if value not in choices:
                choices.append(value)
        options = '<option value="">Tất cả</option>' + "".join(
            f'<option value="{escape(choice)}"{" selected" if choice == value else ""}>'
            f'{escape(STATUS.get(choice, choice) if key == "listing_status" else choice)}</option>'
            for choice in choices
        )
        controls.append(f'<label>{title}<select name="{key}">{options}</select></label>')

    prices = selected["price_vnd"].dropna().div(1_000_000)
    bands = pd.cut(prices, [0, 300, 500, 800, 1200, float("inf")],
                   labels=PRICE_BANDS, right=False).value_counts(sort=False)
    updated = datetime.fromtimestamp(stat.st_mtime, ZoneInfo("Asia/Ho_Chi_Minh"))
    metrics = [
        ("Tin trong bộ lọc", number(len(selected))),
        ("Tin đang rao", number(selected["listing_status"].eq("listed").sum())),
        ("Giá rao trung vị", "—" if prices.empty else f"{number(prices.median(), 1)} triệu ₫"),
    ]
    cards = "".join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in metrics)
    charts = "".join([
        bar_chart("Hãng có nhiều tin nhất", selected["brand"].replace("", "Chưa rõ").value_counts().head(8), "blue"),
        bar_chart("Phân bố giá rao (triệu đồng)", bands, "teal"),
        bar_chart("Tỉnh/thành có nhiều tin nhất",
                  selected["province"].replace("", "Chưa rõ").value_counts().head(8), "teal"),
        bar_chart("Tình trạng xe", selected["condition"].replace("", "Chưa rõ").value_counts(), "blue"),
    ])

    return f"""<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tổng quan tin rao | Bonbanh</title>
<style>
  * {{box-sizing:border-box}}
  body {{margin:0;background:#f2f5fa;color:#172a46;font:16px/1.5 "Segoe UI",sans-serif}}
  .wrap {{width:min(1120px,calc(100% - 36px));margin-inline:auto}}
  header {{background:#132d50;color:white}}
  header .wrap {{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:12px 0}}
  header a {{color:#dae9fd;padding:5px 8px;display:inline-block}}
  a[aria-current] {{color:white;text-decoration-thickness:2px;text-underline-offset:5px}}
  main {{padding-block:28px 40px}}
  h1 {{margin:0;font-size:clamp(1.8rem,4vw,2.75rem);line-height:1.16;letter-spacing:-.035em}}
  .source {{color:#475c76;margin:8px 0 20px;font-size:.9rem}}
  form, .metrics > div, .panel {{background:white;border:1px solid #dce5f1;border-radius:12px}}
  form {{display:grid;grid-template-columns:repeat(4,minmax(0,1fr)) auto auto;align-items:end;gap:12px;padding:16px}}
  label {{display:grid;gap:5px;font-size:.875rem;font-weight:600}}
  select, button, .reset {{min-height:40px;border-radius:7px;padding:6px 10px;font:inherit}}
  select {{min-width:0;width:100%;border:1px solid #b8c9df;background:white;color:#172a46}}
  button {{border:1px solid #245dd2;background:#245dd2;color:white;cursor:pointer}}
  button:hover {{background:#174ba9}}
  .reset {{color:#164db5;display:grid;place-items:center}}
  :focus-visible {{outline:2px solid #2a71d8;outline-offset:3px}}
  .metrics {{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:16px 0}}
  .metrics > div, .panel {{padding:17px 20px}}
  dt {{color:#475c76}}
  dd {{margin:0;font-size:clamp(1.35rem,3vw,2rem);font-weight:650;font-variant-numeric:tabular-nums}}
  .charts {{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}
  h2 {{font-size:1.05rem;margin:0 0 13px}}
  ul {{list-style:none;padding:0;margin:0;display:grid;gap:8px}}
  li {{display:grid;grid-template-columns:minmax(0, 8rem) minmax(0,1fr) 4.2rem;gap:8px;align-items:center;font-size:.875rem}}
  li span {{overflow-wrap:anywhere}}
  li strong {{text-align:right;font-variant-numeric:tabular-nums}}
  .track {{background:#eef3f9;border-radius:4px;overflow:hidden}}
  .bar {{background:#316bd2;height:9px;border-radius:4px}}
  .teal .bar {{background:#188176}}
  @media(max-width:820px) {{form {{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
  @media(max-width:620px) {{
    .charts,.metrics {{grid-template-columns:1fr}}
    .metrics > div {{display:flex;justify-content:space-between;gap:10px;align-items:center}}
    li {{grid-template-columns:minmax(0,6.7rem) minmax(0,1fr) 3.5rem}}
  }}
</style>
<header><div class="wrap">
  <strong>Bonbanh</strong>
  <nav aria-label="Trang"><a href="/dashboard" aria-current="page">Tổng quan</a><a href="/">Dự đoán giá</a></nav>
</div></header>
<main class="wrap" data-version="{version(path, stat)}">
  <h1>Tổng quan tin rao ô tô</h1>
  <p class="source">Cập nhật tệp {updated:%d/%m/%Y %H:%M} ICT · {number(len(data))} tin trong đợt</p>
  <form action="/dashboard" aria-label="Lọc tin rao">
    {''.join(controls)}
    <button>Lọc dữ liệu</button><a class="reset" href="/dashboard">Bỏ lọc</a>
  </form>
  <dl class="metrics">{cards}</dl>
  <div class="charts">{charts}</div>
  <p class="source">{number(len(prices))} / {number(len(selected))} tin trong bộ lọc có giá rao hợp lệ.</p>
</main>
<script>
  const shown = document.querySelector('main').dataset.version;
  let editing = false;
  document.querySelector('form').addEventListener('change', () => {{ editing = true; }});
  setInterval(async () => {{
    if (editing || document.hidden) return;
    try {{
      const response = await fetch('/dashboard/version', {{cache: 'no-store'}});
      if (response.ok && (await response.text()) !== shown && !editing) location.reload();
    }} catch {{
      // Retry while the page remains open.
    }}
  }}, 30000);
</script>
</html>"""
