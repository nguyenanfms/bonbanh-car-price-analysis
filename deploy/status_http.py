"""Fetch only the evidence needed to verify a Bonbanh listing."""
import asyncio
import math
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import aiohttp
from lxml import etree, html

from collect import BASE, USER_AGENT


class SourcePaused(ValueError):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_at = None
        if retry_after:
            try:
                self.retry_at = (datetime.now(timezone.utc) + timedelta(seconds=int(retry_after))
                                 if retry_after.isdecimal() else parsedate_to_datetime(retry_after))
            except (TypeError, ValueError, OverflowError):
                pass


def parse_status(raw, ident):
    try:
        doc = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8"))
    except (etree.ParserError, ValueError):
        return {"status": "unavailable", "error": "HTML không hợp lệ"}
    if doc.xpath("//input[@id='car_id']/@value") == [ident]:
        details = doc.xpath("//*[@id='car_detail'][.//h1]")
        if details:
            notice = " ".join(" ".join(details[0].itertext()).split())
            return {"status": "sold" if re.search(r"Xe đã bán\s*!", notice, re.I) else "complete"}
    if "quá nhiều truy cập" in doc.text_content().casefold():
        raise SourcePaused("Bonbanh yêu cầu xác minh truy cập. Đã lưu điểm tiếp tục.")
    return {"status": "unavailable", "error": "Trang chi tiết không khớp mã tin hoặc thiếu nội dung"}


class StatusClient:
    def __init__(self, session, robots, rate, concurrency):
        self.session = session
        self.robots = robots
        self.interval = max(1 / rate, robots.crawl_delay(USER_AGENT) or 0)
        robot_rate = robots.request_rate(USER_AGENT)
        if robot_rate and robot_rate.requests > 0:
            self.interval = max(self.interval, robot_rate.seconds / robot_rate.requests)
        self.concurrency = concurrency
        self.lock = asyncio.Lock()
        self.next_request = 0.0
        self.paused = None

    async def wait_turn(self):
        async with self.lock:
            if self.paused:
                raise self.paused
            loop = asyncio.get_running_loop()
            await asyncio.sleep(max(0, self.next_request - loop.time()))
            if self.paused:
                raise self.paused
            self.next_request = loop.time() + self.interval

    async def verify(self, row):
        url = row["url"]
        parsed = urlsplit(url)
        if (parsed.scheme, parsed.netloc) != ("https", "bonbanh.com") or not self.robots.can_fetch(USER_AGENT, url):
            return {"status": "unavailable", "error": "URL không hợp lệ hoặc robots.txt hạn chế"}
        for attempt in range(3):
            await self.wait_turn()
            try:
                async with self.session.get(url, allow_redirects=False) as response:
                    if response.status in (401, 403, 429):
                        retry_after = response.headers.get("Retry-After")
                        note = f" Retry-After: {retry_after}." if retry_after else ""
                        raise SourcePaused(f"Bonbanh giới hạn truy cập (HTTP {response.status}).{note} Đã lưu điểm tiếp tục.",
                                           retry_after=retry_after)
                    if response.status in (408, 500, 502, 503, 504):
                        await asyncio.sleep(2 ** attempt)
                        continue
                    if response.status != 200:
                        return {"status": "unavailable", "error": f"HTTP {response.status}"}
                    return parse_status(await response.read(), row["ma_tin"])
            except SourcePaused as error:
                self.paused = error
                raise
            except (aiohttp.ClientError, TimeoutError):
                await asyncio.sleep(2 ** attempt)
        return {"status": "unavailable", "error": "Lỗi mạng sau 3 lần thử"}


@asynccontextmanager
async def open_status_client():
    rate = float(os.environ.get("BONBANH_STATUS_RPS", "2"))
    concurrency = int(os.environ.get("BONBANH_STATUS_CONNECTIONS", "8"))
    if not math.isfinite(rate) or rate <= 0 or concurrency < 1:
        raise ValueError("Cấu hình tốc độ kiểm tra trạng thái không hợp lệ.")
    connector = aiohttp.TCPConnector(limit=concurrency, limit_per_host=concurrency)
    timeout = aiohttp.ClientTimeout(total=15, connect=5)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, headers={"User-Agent": USER_AGENT}) as session:
        robots_url = BASE + "robots.txt"
        robots = RobotFileParser(robots_url)
        async with session.get(robots_url, allow_redirects=False) as response:
            if response.status != 200:
                raise SourcePaused(f"Không đọc được robots.txt (HTTP {response.status}). Đã lưu điểm tiếp tục.",
                                   retry_after=response.headers.get("Retry-After"))
            robots.parse((await response.text(encoding="utf-8")).splitlines())
        yield StatusClient(session, robots, rate, concurrency)
