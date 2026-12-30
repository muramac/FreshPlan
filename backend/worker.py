"""One delivery area per deployment. Read the public storefront only."""

import os, re, time, hashlib
from db import Base, engine, now, market, publish
from planner import products
from playwright.sync_api import sync_playwright


def flat(text):
    return " ".join(text.replace("\u200b", "").split())


def parse(text, weighted=False):
    text = flat(text).lower()
    if "в корзину" not in text:
        raise ValueError("Нет доступного предложения")
    block = text.split("в корзину")[0]
    if "нет в наличии" in block or "по карте" in block:
        raise ValueError("Нет безусловной цены")
    if ("за 1 кг" in block) != weighted:
        raise ValueError("Другая единица продажи")
    prices = re.findall(r"(?<![\d.,])(\d{1,4})(?:[,. ](\d{2}))?\s*₽", block)
    if not prices:
        raise ValueError("Цена не найдена")
    if re.search(r"от \d+ (шт|кг)", block) and (
        "обычная цена" not in block or len(prices) < 2
    ):
        raise ValueError("Условная акция")
    if len(prices) > 2:
        raise ValueError("Несколько цен")
    rub, kop = prices[-1]
    if not kop and len(rub) >= 4:
        raise ValueError("Неясный разделитель копеек")
    n = int(rub) * 100 + int(kop or 0)
    if n < 100 or n > 1000000:
        raise ValueError("Проверить цену")
    return n


def visit(page, url):
    r = page.goto(url, wait_until="domcontentloaded", timeout=35000)
    if r and r.status in (403, 429):
        raise Restricted(
            "5ka.ru ограничил доступ · HTTP "
            + str(r.status)
            + " · показываем последние известные цены"
        )
    if not r:
        raise RuntimeError("Нет ответа магазина")
    if not r.ok:
        raise ValueError("HTTP " + str(r.status))
    page.wait_for_timeout(1700)


def matches(page, pattern):
    header = flat(page.locator("body").inner_text())[:550]
    return bool(pattern.search(header)) and not re.search(
        r"уточните адрес доставки", header, re.I
    )


def read_card(page, weighted):
    title = page.locator("h1").first
    title.wait_for(state="visible")
    # Keep adjacent price text nodes separate, including superscript kopecks.
    text = title.evaluate("""h=>{
      const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT)
      let n,parts=[]
      while(n=walk.nextNode()){
        if(!(h.compareDocumentPosition(n)&Node.DOCUMENT_POSITION_FOLLOWING)||h.contains(n))continue
        const e=n.parentElement
        if(!e || e.closest('script,style,noscript,template') || !e.getClientRects().length)continue
        parts.push(n.nodeValue)
        if(/Пищевая ценность|В корзину/i.test(n.nodeValue))break
      }
      return parts.join(' ')
    }""")
    return parse(text, weighted)


from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation
from db import raw


class AddressError(Exception):
    pass


def reason(exc):
    if isinstance(exc, AddressError):
        return str(exc)
    code = re.search(r"net::(ERR_[A-Z_]+)", str(exc))
    return code[1] if code else type(exc).__name__


class Restricted(Exception):
    pass


def store(page):
    state = page.evaluate(
        "()=>JSON.parse(localStorage.getItem('DeliveryPanelStore')||'{}')"
    )
    state = state or {}
    chosen = (
        state.get("selectedStore")
        or (state.get("state") or {}).get("selectedStore")
        or {}
    )
    code = str(chosen.get("sapCode") or "")
    return code if re.fullmatch("[A-Za-z0-9_-]{2,18}", code) else ""


def norm(s):
    return " ".join(re.findall("[а-яa-z0-9]+", s.casefold().replace("ё", "е")))


def offer(prod, obj):
    name = obj.get("name") or ""
    if not name or obj.get("is_available") is False:
        return
    words = norm(name).split()
    target = norm(prod["name"]).split()
    if not words or not set(target).issubset(words) or words[0] not in target:
        return
    if set(words).intersection(
        {
            "чипсы",
            "вкусом",
            "ароматом",
            "начинкой",
            "напиток",
            "соус",
            "шоколад",
            "сушеный",
            "сушеная",
            "сухое",
            "детский",
            "пюре",
            "сок",
            "смесь",
            "суп",
            "печенье",
            "маринованные",
            "замороженные",
            "копченая",
            "соленый",
            "корм",
            "порошок",
        }
    ) - set(target):
        return
    if "без" in words and "без" not in target:
        return
    try:
        regular = obj["prices"]["regular"]
        if isinstance(regular, dict):
            regular = regular.get("value") or regular.get("amount")
        price = int(Decimal(str(regular).replace(",", ".")) * 100)
        if not 100 <= price <= 1500000:
            return
    except (ValueError, TypeError, KeyError, InvalidOperation, OverflowError):
        return
    weight = obj.get("uom") == "кг"
    if weight:
        if prod["unit"] != "г":
            return
        pack = 1000
    else:
        amounts = re.findall(r"(\d+(?:[.,]\d+)?)\s*(кг|г|мл|л|шт)\b", name.lower())
        sizes = [
            round(float(n.replace(",", ".")) * (1000 if u in ("л", "кг") else 1))
            for n, u in amounts
            if {"л": "мл", "кг": "г"}.get(u, u) == prod["unit"]
        ]
        if len(sizes) != 1 or not 1 <= sizes[0] <= 20000:
            return
        pack = sizes[0]
    return dict(
        title=name,
        price=price,
        pack=pack,
        weight=weight,
        url=None,
        plu=str(obj.get("plu", "")),
    )


def search(page, code, prod):
    params = urlencode(
        dict(mode="delivery", q=prod["name"], include_restrict="false", limit=15)
    )
    url = f"https://5d.5ka.ru/api/catalog/v3/stores/{code}/search?{params}"
    r = page.request.get(
        url,
        timeout=12000,
        headers={
            "Accept": "application/json",
            "Origin": "https://5ka.ru",
            "Referer": "https://5ka.ru/",
        },
    )
    if r.status in (403, 429):
        raise Restricted(f"Каталог вернул HTTP {r.status}")
    if not r.ok:
        raise RuntimeError("Поиск HTTP " + str(r.status))
    data = r.json()
    items = (
        data.get("products")
        or data.get("items")
        or (data.get("data") or {}).get("products")
        or []
    )
    return next((v for obj in items if (v := offer(prod, obj))), None)


def choose(page, address, pattern):
    # The address is optional for public reference prices.
    if not address or not pattern:
        return False
    if matches(page, pattern):
        return True
    for expr in [
        r"уточните адрес|адрес доставки|укажите адрес|выберите адрес",
        r"куда доставить|достав[ик].*мин",
    ]:
        buttons = page.get_by_text(re.compile(expr, re.I))
        visible = next((x for x in buttons.all() if x.is_visible()), None)
        if visible:
            visible.click(timeout=5500)
            break
    # Don't type a private address in the catalogue search box.
    field = (
        page.get_by_placeholder(re.compile("адрес|улиц|номер дома|город, дом", re.I))
        .and_(page.locator("input:visible"))
        .first
    )
    try:
        field.wait_for(state="visible", timeout=10000)
        field.fill(address, timeout=5000)
    except Exception as exc:
        raise AddressError("не найдено поле адреса") from exc
    try:
        page.get_by_text(pattern).and_(page.locator(":visible")).first.click(
            timeout=13000
        )
    except Exception as exc:
        raise AddressError("нет точного совпадения в подсказках") from exc
    button = page.get_by_text(
        re.compile(
            "^(Доставить сюда|Выбрать этот адрес|Сюда|Привезти сюда|Сохранить( адрес)?|Подтвердить( адрес)?|Выбрать( адрес)?|Готово|Продолжить)$",
            re.I,
        )
    ).last
    try:
        button.click(timeout=4500)
    except Exception:
        pass
    for _ in range(10):
        page.wait_for_timeout(500)
        if matches(page, pattern) and not field.is_visible():
            return True
    return False


from db import catalog


def compact(t):
    return "".join(norm(t).split())


def listing(text, ref):
    """Match the selected SKU including its unit, independently of badge and rating."""
    text = flat(text).lower()
    if re.search(
        r"по карте|с картой|от\s*\d+\s*(?:шт|кг)|нет в наличии|раскупили|для участников|за баллы",
        text,
    ):
        return None
    target = compact(ref["title"])
    parts = re.split(
        r"(?<!красная )(?:старая\s+)?цена\s*(?=за\s+\d|\d)", text, maxsplit=1
    )
    if len(parts) != 2:
        return None
    head = compact(parts[0])
    pack = ref["pack"]
    weighted = ref["weight"]
    unit = re.search(r"цена\s*за\s*(1\s*кг|100\s*г)", text)
    if bool(unit) != weighted or unit and (100 if "100" in unit[1] else 1000) != pack:
        return None
    if not weighted:
        # Some listings repeat the size below the product name.
        endings = {str(pack) + "г", str(pack) + "мл"}
        for unit_name in ("л", "кг"):
            endings.add(compact(f"{pack / 1000:g}" + unit_name))
        candidates = [target] + [target + s for s in endings]
    else:
        candidates = [target]
    if not any(
        head.endswith(s)
        and (
            len(head) == len(s)
            or head[-len(s) - 1].isdigit()
            or head[: -len(s)].endswith("нетоценок")
        )
        for s in candidates
    ):
        return None
    values = re.findall(r"цена\s*(\d{1,2}\s\d{3}|\d{1,5})[ ,.](\d\d)\s*₽", text)
    if not values or len(values) > 2 or ("старая цена" in text and len(values) != 2):
        return None
    rub, cents = values[-1]
    result = int(rub.replace(" ", "")) * 100 + int(cents)
    return result if 100 <= result <= 1500000 else None


def category_cards(page):
    links = page.locator('a[href*="/product/"]')
    links.first.wait_for(state="attached", timeout=5500)
    return links.evaluate_all("""anchors => anchors.flatMap(a=>{
        if(!a.getClientRects().length) return [];
        const w=document.createTreeWalker(a,NodeFilter.SHOW_TEXT);
        let n,parts=[];
        while(n=w.nextNode()){
           if(n.parentElement.getClientRects().length && !n.parentElement.closest('script,style,noscript')) parts.push(n.nodeValue)
        }
        let text=parts.join(' ');
        if(!text.includes('₽'))return [];
        const box=a.parentElement;
        if(/нет в наличии|раскупили/i.test(box.innerText)) return [];
        return [{text,url:a.href}];
    })""")


def read_category(page, refs):
    cards = category_cards(page)
    for k, ref in refs.items():
        for card in cards:
            price = listing(card["text"], ref)
            if price and card["url"].startswith("https://5ka.ru/product/"):
                yield (
                    k,
                    dict(
                        **{a: ref[a] for a in ("title", "weight", "pack")},
                        url=card["url"],
                        price=price,
                    ),
                )
                break


def collect():
    address = os.getenv("DELIVERY_ADDRESS", "").strip()
    expr = os.getenv("ADDRESS_PATTERN", "").strip()
    scope = hashlib.sha256((address + expr + "v2").encode()).hexdigest()
    old = raw()
    data = dict(
        scope=scope,
        prices=old.get("prices", {}) if scope == old.get("scope") else {},
        attempt=now(),
        running=True,
    )

    def report(msg):
        data.update(status=msg, heartbeat=now())
        print(msg, flush=True)
        publish(data)

    report("Открываем 5ka.ru")
    stage = "Запуск браузера"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True, executable_path=os.getenv("CHROMIUM") or None
            )

            def new():
                page = browser.new_page(locale="ru-RU", timezone_id="Europe/Moscow")
                page.set_default_timeout(10000)
                return page

            page = new()
            groups = {}
            for key, ref in catalog["offers"].items():
                if int(key) < len(products):
                    groups.setdefault(ref["url"], {})[key] = ref
            # Open a useful catalogue page first. Keep its public cards ready in
            # case the address dialog times out. Don't reload or discard cookies.
            start_url = max(
                groups, key=lambda url: len(groups[url]), default="https://5ka.ru/"
            )
            stage = "Открытие каталога"
            local = False
            ready = False
            problem = ""
            initial_cards = []
            try:
                visit(page, start_url)
                ready = True
                if start_url in groups:
                    try:
                        initial_cards = list(read_category(page, groups[start_url]))
                    except Exception:
                        pass
                stage = "Выбор адреса"
                report(stage)
                local = choose(page, address, re.compile(expr, re.I) if expr else None)
            except Restricted:
                raise
            except Exception as e:
                problem = reason(e)
                print(stage, problem, flush=True)
            if not local:
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
                report(
                    "Адрес не подтверждён. Используем открытый каталог в текущей сессии"
                    + (" · " + problem if problem else "")
                )
            stage = "Чтение каталога"
            try:
                code = store(page)
            except Exception:
                code = ""
            source = "local" if local else "public"
            checked = set()
            found = set()

            def remember(k, item, scope):
                data["prices"][k] = {**item, "ts": now(), "source": scope}
                found.add(k)

            def failed(k, reason):
                previous = data["prices"].get(k, {})
                if "price" in previous:
                    previous["warning"] = reason
                else:
                    data["prices"][k] = {"error": reason}

            def address_scope():
                if local and expr and matches(page, re.compile(expr, re.I)):
                    return "local"
                return "public"

            # A category contains many prices and works without a selected store code.
            failures = 0
            stage = "Разделы каталога"
            for pos, (url, refs) in enumerate(
                sorted(groups.items(), key=lambda x: -len(x[1])), 1
            ):
                checked.update(refs)
                try:
                    if url != start_url or not ready:
                        visit(page, url)
                    scope_now = address_scope()
                    results = (
                        initial_cards
                        if url == start_url and initial_cards and not local
                        else read_category(page, refs)
                    )
                    for key, result in results:
                        remember(key, result, scope_now)
                    failures = 0
                except Restricted:
                    raise
                except Exception as e:
                    failures += 1
                    problem = reason(e)
                    print(stage, pos, problem, flush=True)
                if pos % 3 == 1:
                    report(
                        f"Разделы 5ka.ru · {pos}/{len(groups)} · обновлено {len(found)}"
                    )
                if failures >= 4:
                    break
                time.sleep(1.5)
            failures = 0
            stage = "Карточки товаров"
            for i, prod in enumerate(products):
                key = str(i)
                if not prod["url"] or key in found:
                    continue
                checked.add(key)
                try:
                    visit(page, prod["url"])
                    if page.url.split("?")[0].rstrip("/") != prod["url"].rstrip("/"):
                        raise ValueError("Изменилась карточка")
                    price = read_card(page, prod["weight"])
                    remember(key, dict(price=price), address_scope())
                    failures = 0
                except Restricted:
                    raise
                except ValueError as e:
                    failed(key, str(e))
                except Exception as e:
                    problem = reason(e)
                    failed(key, "Карточка · " + problem)
                    failures += 1
                report(f"Карточки · проверено {len(checked)} · обновлено {len(found)}")
                if failures >= 5:
                    break
                time.sleep(1.5)
            stage = "Поиск по магазину"
            if not code:
                try:
                    code = store(page)
                except Exception:
                    pass
            failures = 0
            if code:
                for i, prod in enumerate(products):
                    key = str(i)
                    if key in found:
                        continue
                    checked.add(key)
                    try:
                        result = search(page, code, prod)
                        if result:
                            remember(
                                key, result, source if not local else address_scope()
                            )
                        else:
                            failed(key, "Нет подходящего предложения")
                        failures = 0
                    except Restricted:
                        raise
                    except Exception as e:
                        failures += 1
                        problem = reason(e)
                        failed(key, "Поиск · " + problem)
                    if i % 4 == 0:
                        report(
                            f"Поиск · проверено {len(checked)} · обновлено {len(found)}"
                        )
                    if failures >= 4:
                        break
                    time.sleep(1.5)
            browser.close()
            msg = (
                f"Проверено {len(checked)} из {len(products)} · обновлено {len(found)}"
                + ("" if local else " · адрес не подтверждён")
                + (" · " + problem if problem and not found else "")
                + ("" if code else " · без кода магазина, по разделам и карточкам")
            )
    except (Restricted, RuntimeError) as e:
        msg = stage + " · " + str(e)[:110]
    except Exception as e:
        msg = stage + " · " + reason(e)
    from alternative import collect_tables

    if len(products) > 1:
        primary = msg
        try:
            cnt, stores = collect_tables(data, report)
            msg = f"Шопоклик · Москва · {cnt} цен, сетей: {stores}. 5ka.ru · " + primary
        except Exception as exc:
            msg = "Шопоклик · " + reason(exc) + " · " + primary
    data["running"] = False
    data["updated"] = sum(
        v.get("ts", 0) >= data["attempt"] for v in data["prices"].values()
    )
    report(msg)


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    while True:
        started = now()
        collect()
        while now() - started < 10800 and raw(2).get("requested", 0) <= started:
            time.sleep(4)
