"""Moscow price comparisons for catalogue products matched by item and pack."""

import json
import re
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import median
from urllib.error import HTTPError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from planner import products


site = "https://shopoclick.ru"
refs = json.loads(Path(__file__).with_name("shop.json").read_text(encoding="utf-8"))
zone = ZoneInfo("Europe/Moscow")
size_pattern = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(кг|мл|шт|г|л)(?![а-яё])")


def sizes(text):
    return {
        ({"кг": "г", "л": "мл"}.get(unit, unit),
         Decimal(number.replace(",", ".")) * (1000 if unit in ("кг", "л") else 1))
        for number, unit in size_pattern.findall(text.lower())
    }


def parse_product(html, key):
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    _, href, pack = refs[key]
    prod = products[int(key)]
    expected = (prod["unit"], pack)
    if not heading:
        return None
    title = heading.get_text(" ", strip=True)
    if "в москве" not in title.lower() or expected not in sizes(title):
        return None

    footer = soup.find("footer") or soup
    stamp = re.search(r"Цены обновлены\s+(\d\d\.\d\d\.\d{4})",
                      footer.get_text(" ", strip=True))
    if not stamp:
        return None
    day = datetime.strptime(stamp[1], "%d.%m.%Y").date()
    if not 0 <= (datetime.now(zone).date() - day).days < 7:
        return None

    by_shop = {}
    for row in soup.select("#productList tr.instock"):
        shop = row.select_one("a.mag-lnk[href]")
        label = row.select_one(".vartable_item_link")
        amount = row.select_one(".pricecol .amount")
        if not (shop and label and amount):
            continue
        slug = re.fullmatch(r"/magazin/([a-z0-9-]+)(?:/[a-z0-9-]+)?/?", shop["href"])
        if not slug or expected not in sizes(label.get_text(" ", strip=True)):
            continue
        name = " ".join(shop.get_text(" ", strip=True).split())
        if not name or len(name) > 60:
            continue
        price = re.fullmatch(r"(\d{1,5}(?:[.,]\d{1,2})?)\s*₽",
                             amount.get_text("", strip=True))
        if not price:
            continue
        cents = int(Decimal(price[1].replace(",", ".")) * 100)
        if not 100 <= cents <= 1500000:
            continue
        old = by_shop.get(slug[1])
        if old is None or cents < old["price"]:
            by_shop[slug[1]] = dict(name=name, price=cents, url=site + shop["href"])
    quotes = sorted(by_shop.values(), key=lambda quote: quote["price"])
    if not quotes:
        return None
    return dict(
        price=round(median([quote["price"] for quote in quotes])),
        pack=pack,
        weight=False,
        title=prod["name"] + " · " + title.removeprefix("Сравнение цен на ").split(" в Москве")[0],
        url=site + href,
        source="shop",
        date=day.isoformat(),
        ts=int(time.time()),
        stores=quotes,
    )


def collect_tables(data, report):
    count = failures = 0
    stores = set()
    for i, (key, (_, href, _)) in enumerate(refs.items()):
        if i % 4 == 0:
            report(f"Шопоклик · Москва · товар {i + 1}/{len(refs)} · найдено {count}")
        url = site + href
        try:
            with urlopen(url, timeout=10) as response:
                offer = (
                    parse_product(response.read(3000000).decode("utf-8"), key)
                    if response.geturl().rstrip("/") == url
                    else None
                )
            failures = 0
            if offer:
                stores.update(quote["name"] for quote in offer["stores"])
                old = data["prices"].get(key, {})
                fresh_direct = (
                    old.get("source") in ("local", "public")
                    and time.time() - old.get("ts", 0) < 21600
                )
                newer_comparison = (
                    old.get("source") == "shop" and old.get("date", "") > offer["date"]
                )
                if not (fresh_direct or newer_comparison):
                    data["prices"][key] = offer
                    count += 1
        except HTTPError as exc:
            if exc.code in (403, 429):
                break
            if exc.code != 404:
                failures += 1
        except (OSError, ValueError):
            failures += 1
        if failures >= 4:
            break
        time.sleep(1)
    return count, len(stores)
