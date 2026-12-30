import os, tempfile, unittest, uuid
from datetime import timedelta
from unittest.mock import patch

folder = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = os.environ.get(
    "FRESH_TEST_URL", "sqlite:///" + folder.name + "/db"
)
from main import app, today
from planner import *
from db import publish, market, now
from worker import parse
from fastapi.testclient import TestClient


class Tests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(recipes), 200)
        for r in recipes:
            self.assertTrue(r["active"] <= r["total"])
            self.assertTrue(
                all(0 <= i < len(products) and n > 0 for i, n in r["items"].items())
            )

    def test_cart(self):
        c = cart({2: 201, 14: 500, 1: 5}, {2: 12500, 14: 3500})
        self.assertEqual(c["known"], 26750)
        self.assertEqual(c["unknown"], 1)

    def test_limits(self):
        for mode in weights:
            s = Settings(
                start=today(),
                mode=mode,
                minutes=[0, 5, 12, 10, 40, 45, 20],
                exclude=[1, 3],
                repeat=1,
                budget=300,
            )
            out = schedule(s, [], {i: 2000 for i in range(30)})
            self.assertLessEqual(out["cart"]["known"], 30000)
            self.assertTrue(all(a <= b for a, b in zip(out["times"], s.minutes)))
            ids = [x["id"] for x in out["rows"] if x["id"] is not None]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertFalse(any(set(recipes[i]["items"]) & {1, 3} for i in ids))

    def test_no_fake_prices(self):
        s = Settings(start=today(), budget=100000)
        self.assertTrue(all(x["id"] is None for x in schedule(s, [], {})["rows"]))

    def test_double(self):
        settings = Settings(
            start=today(), days=2, minutes=[30] + [0] * 6, slots=["о"], ahead=True
        )
        a = schedule(settings, [], {}, fixed={"0о": 17})
        self.assertTrue(a["rows"][1]["batch"])
        self.assertEqual(
            next(x for x in a["cart"]["items"] if x["p"] == 3)["need"], 160
        )
        settings.skip = ["1о"]
        self.assertTrue(schedule(settings, [], {})["rows"][1]["skipped"])

    def test_expiry(self):
        d = today()
        st = [(1, d - timedelta(days=1), 10), (1, d, 1), (1, d + timedelta(days=2), 2)]
        left, miss, soon, a = allocate(st, {"items": {1: 2}}, 1, d)
        self.assertEqual([x[-1] for x in left], [10, 0, 1])
        self.assertEqual(allocate(left, {"items": {1: 2}}, 1, d)[1], {1: 1})

    def test_shop(self):
        self.assertEqual(parse("Цена за 1 кг Цена 34 99 ₽ В корзину", True), 3499)
        self.assertEqual(parse("Старая цена 120 00 ₽ Цена 99,90 ₽ В корзину"), 9990)
        self.assertEqual(
            parse("Цена 59 99 ₽ Цена от 2 шт 64 99 ₽ Обычная цена В корзину"), 6499
        )
        for text in [
            "Нет в наличии",
            "Цена от 2 шт 35 99 ₽ В корзину",
            "Цена за 1 кг 40 00 ₽ В корзину",
        ]:
            with self.assertRaises(ValueError):
                parse(text)

    def test_live(self):
        with TestClient(app) as c:
            publish(
                dict(
                    prices={
                        "1": dict(ts=now(), price=10000, source="local"),
                        "3": dict(ts=now() - 25000, price=10),
                    },
                    status="test",
                )
            )
            self.assertEqual(market()["active"][1], 10000)
            publish({"prices": {"0": {"error": "Нет товара"}}, "status": "test"})

    def test_flow(self):
        with TestClient(app) as c:

            def get():
                return c.get("/api/state").json()

            self.assertEqual(c.get("/api/state").status_code, 401)
            auth = {"email": uuid.uuid4().hex + "@example.com", "password": "password1"}
            self.assertEqual(c.post("/api/auth/register", json=auth).status_code, 200)
            self.assertEqual(
                c.put("/api/kitchen", json={"equipment": ["stove"]}).status_code, 200
            )
            inv = [
                dict(p=p, qty=n, until=str(today()))
                for p, n in recipes[0]["items"].items()
            ]
            c.put("/api/state", json={"inventory": inv})
            settings = {"start": str(today()), "mode": "home"}
            c.post("/api/plan", json={"settings": settings})
            self.assertEqual(get()["inventory"], inv)
            self.assertEqual(sum(r["id"] is not None for r in get()["plan"]["rows"]), 1)
            self.assertEqual(c.post("/api/cook/0", json={}).status_code, 200)
            self.assertEqual(get()["inventory"], [])
            settings["mode"] = "balance"
            plan = c.post("/api/plan", json={"settings": settings}).json()
            rows = plan["rows"]
            self.assertTrue(all(x["id"] is not None for x in rows))
            other = c.post(
                "/api/plan", json={"settings": settings, "avoid": {"0з": rows[0]["id"]}}
            ).json()
            self.assertEqual(other["fixed"], {})
            self.assertNotEqual(other["rows"][0]["id"], rows[0]["id"])
            self.assertEqual(
                [x["id"] for x in rows[1:]], [x["id"] for x in other["rows"][1:]]
            )
            c.post("/api/logout", json={})
            self.assertEqual(c.get("/api/state").status_code, 401)
            c.post(
                "/api/auth/register", json={**auth, "email": "second" + auth["email"]}
            )
            self.assertIsNone(get()["plan"])
            c.post("/api/auth/login", json=auth)
            self.assertTrue(get()["plan"])


class Upgrade(unittest.TestCase):
    def test_product_assets(self):
        self.assertEqual(len(products), 322)
        self.assertEqual(len(set(x["name"] for x in products)), 322)
        self.assertEqual(len(set(x["category"] for x in products)), 16)
        self.assertEqual(products[0]["default"], 750)
        self.assertEqual(len(set(x["name"] for x in recipes)), 200)
        for prod in products:
            self.assertTrue(prod["default"] > 0)
            self.assertTrue(
                (Path(__file__).parent / "dist" / prod["image"].lstrip("/")).exists()
            )

    def test_missing_date(self):
        stock = lots([Lot(p=0, qty=750), Lot(p=0, qty=200, until=today())])
        left, miss, soon, _ = allocate(stock, {"items": {0: 350}}, 1, today())
        self.assertEqual(left[-1][-1], 600)
        self.assertEqual(soon, [0])

    def test_estimates(self):
        with TestClient(app):
            publish(
                {
                    "prices": {
                        "0": {
                            "price": 9100,
                            "pack": 500,
                            "source": "public",
                            "ts": now(),
                        },
                        "1": {"price": 500, "ts": now() - 21601, "source": "local"},
                    }
                }
            )
            m = market()
            self.assertEqual(m["prices"]["1"]["source"], "cache")
            c = cart({0: 750}, m["active"])
            self.assertTrue(c["estimated"])
            self.assertEqual(c["known"], 18200)

    def test_search_item(self):
        from worker import offer

        def result(name):
            return offer(
                products[0], dict(name=name, prices={"regular": "93.99"}, uom="шт")
            )

        self.assertIsNone(result("Шоколад молоко 90г"))
        self.assertIsNone(result("Молоко 900г"))
        self.assertEqual(result("Молоко 3% 0.9 л")["pack"], 900)
        self.assertEqual(result("Молоко 3% 900мл")["price"], 9399)

    def test_fallback_after_address_timeout(self):
        from unittest.mock import patch, MagicMock
        import worker

        with (
            TestClient(app),
            patch.dict(
                os.environ, {"DELIVERY_ADDRESS": "test", "ADDRESS_PATTERN": "test"}
            ),
            patch.object(worker, "sync_playwright"),
            patch.object(worker, "visit"),
            patch.object(worker, "choose", side_effect=TimeoutError),
            patch.object(worker, "store", return_value="TEST"),
            patch.object(worker, "products", [{"url": None}]),
            patch.object(worker, "search", return_value={"price": 9345}),
            patch.object(worker.time, "sleep"),
        ):
            worker.collect()
            self.assertEqual(market()["prices"]["0"]["source"], "public")
            self.assertEqual(market()["active"][0], 9345)
            publish({"prices": {}})


class NutritionTests(unittest.TestCase):
    def test_calories_and_photos(self):
        for r in recipes:
            self.assertTrue((root / "dist" / r["image"].lstrip("/")).exists())
            self.assertGreaterEqual(len(r["items"]), 4)
            self.assertEqual(
                r["kcal"],
                round(
                    sum(
                        q
                        * products[i]["kcal"]
                        / (1 if products[i]["unit"] == "шт" else 100)
                        for i, q in r["items"].items()
                    )
                ),
            )
        ranges = [[r["kcal"] for r in recipes if slot in r["slots"]] for slot in "зоу"]
        self.assertGreaterEqual(sum(map(min, ranges)), 2500)
        self.assertLessEqual(sum(map(max, ranges)), 3000)

    def test_equipment(self):
        for flags in range(8):
            kitchen = [
                k for i, k in enumerate(["stove", "oven", "air"]) if flags & (1 << i)
            ]
            s = Settings(start=today(), people=4, minutes=[45] * 5 + [75] * 2)
            result = schedule(s, [], {}, kitchen=kitchen)
            self.assertTrue(all(d["met"] for d in result["days"]), kitchen)
            for x in result["rows"]:
                self.assertTrue(compatible(recipes[x["id"]], kitchen))
        self.assertFalse(compatible(recipes[149], ["air"]))
        self.assertFalse(compatible(recipes[149], ["stove"]))
        self.assertTrue(compatible(recipes[149], ["stove", "oven"]))
        self.assertFalse(compatible(recipes[0], ["oven"]))
        self.assertTrue(compatible(recipes[2], ["air"]))
        with self.assertRaises(ValueError):
            schedule(s, [], {}, fixed={"0з": 0}, kitchen=["oven"])

    def test_partial_and_servings(self):
        s = Settings(start=today(), days=1, people=3, slots=["з"])
        result = schedule(s, [], {}, fixed={"0з": 0})
        self.assertFalse(result["days"][0]["met"])
        self.assertEqual(result["days"][0]["kcal"], recipes[0]["kcal"])
        self.assertEqual(
            {x["p"]: x["need"] for x in result["cart"]["items"]},
            {p: q * 3 for p, q in recipes[0]["items"].items()},
        )
        self.assertNotEqual(schedule(s, [], {}, disliked=[0])["rows"][0]["id"], 0)

    def test_save_kitchen(self):
        with TestClient(app) as c:
            c.post(
                "/api/auth/register",
                json={"email": uuid.uuid4().hex + "@test.com", "password": "password"},
            )
            self.assertNotIn("kitchen", c.get("/api/state").json())
            self.assertEqual(
                c.put("/api/kitchen", json={"equipment": ["wrong"]}).status_code, 422
            )
            c.put("/api/kitchen", json={"equipment": ["air"]})
            c.put("/api/state", json={"inventory": [{"p": 1, "qty": 3}]})
            plan = c.post(
                "/api/plan", json={"settings": {"start": str(today())}}
            ).json()
            first = plan["rows"][0]["id"]
            self.assertEqual(
                c.put(f"/api/disliked/{first}?hidden=true", json={}).json(), [first]
            )
            state = c.get("/api/state").json()
            self.assertEqual(state["kitchen"], ["air"])
            self.assertEqual(state["disliked"], [first])
            c.put("/api/kitchen", json={"equipment": []})
            state = c.get("/api/state").json()
            self.assertIsNone(state["plan"])
            self.assertEqual(state["inventory"][0]["qty"], 3)

    def test_category(self):
        from worker import listing, catalog

        avocado = catalog["offers"]["116"]
        self.assertEqual(
            listing(
                "-39%4,85 Авокадо Цена за 1 кг Старая цена 489 99 ₽Цена 305 00 ₽",
                avocado,
            ),
            30500,
        )
        for t in [
            "Авокадо Цена за 100 г Цена 39 99 ₽",
            "Авокадо Цена за 1 кг Цена 149 00 ₽ по карте",
            "Масло авокадо Цена за 1 кг Цена 199 00 ₽",
            "Авокадо Цена за 1 кг Старая цена 129 00 ₽",
        ]:
            self.assertIsNone(listing(t, avocado))
        self.assertEqual(
            listing(
                "4,50 Миндаль очищенный Цена за 100 г Цена 123 99 ₽",
                catalog["offers"]["263"],
            ),
            12399,
        )

    def test_old_cache(self):
        with TestClient(app):
            publish(
                {
                    "prices": {
                        "116": {
                            "price": 10200,
                            "ts": now() - 30000,
                            "source": "public",
                            "pack": 1000,
                            "weight": True,
                            "warning": "timeout",
                        }
                    }
                }
            )
            m = market()
            self.assertEqual(m["prices"]["116"]["source"], "cache")
            self.assertEqual(cart({116: 200}, m["active"])["known"], 2040)
            publish(
                {
                    "prices": {
                        "116": {
                            "price": 10200,
                            "ts": now() - 8 * 86400,
                            "source": "public",
                        }
                    }
                }
            )
            self.assertEqual(market()["prices"]["116"]["source"], "snapshot")
            publish({"prices": {}})

    def test_timeout_keeps_first_page_and_last_price_when_blocked(self):
        import worker
        from unittest.mock import patch

        a = worker.catalog["offers"]["116"]
        b = worker.catalog["offers"]["6"]
        with (
            TestClient(app),
            patch.object(worker, "sync_playwright") as pw,
            patch("alternative.collect_tables", return_value=(0, 0)),
            patch.object(worker, "catalog", {"offers": {"116": a, "6": b}}),
            patch.object(
                worker, "visit", side_effect=[None, worker.Restricted("HTTP 403")]
            ) as visit,
            patch.object(
                worker, "read_category", return_value=[("116", dict(a, price=31234))]
            ),
            patch.object(worker, "store", return_value=""),
            patch.object(worker, "choose", side_effect=TimeoutError),
            patch.object(worker.time, "sleep"),
        ):
            worker.collect()
            browser = (
                pw.return_value.__enter__.return_value.chromium.launch.return_value
            )
            self.assertEqual(browser.new_page.call_count, 1)
            self.assertEqual(visit.call_args_list[0].args[1], a["url"])
            self.assertEqual(visit.call_args_list[1].args[1], b["url"])
            got = market()
            self.assertEqual(got["prices"]["116"]["source"], "public")
            self.assertEqual(got["active"][116], 31234)
            self.assertIn("HTTP 403", got["status"])
            self.assertEqual(got["updated"], 1)
            publish({"prices": {}})


class CustomPlan(unittest.TestCase):
    def test_combinations(self):
        for kitchen in ([], ["air"], ["stove"], ["oven"]):
            for target in (1500, 2000, 3100, 4500):
                result = schedule(
                    Settings(start=today(), vegan=True, slimming=True, target=target),
                    [],
                    {},
                    kitchen=kitchen,
                )
                self.assertTrue(all(d["met"] for d in result["days"]))
                for row in result["rows"]:
                    self.assertTrue(recipes[row["id"]]["vegan"])
                    self.assertFalse(
                        set(row["items"])
                        & (
                            {0, 1, 2, 7, 8, 10, 20, 25, 27, 252, 282, 207}
                            | set(range(30, 37))
                            | set(range(41, 63))
                            | set(range(138, 187))
                        )
                    )

    def test_quantities(self):
        for target in (1800, 3250):
            s = Settings(start=today(), target=target, people=3, days=1, slots=["з"])
            result = schedule(s, [], {}, fixed={"0з": 0})
            row = result["rows"][0]
            self.assertLess(abs(row["kcal"] - target * 0.28), 15)
            self.assertEqual(
                {x["p"]: x["need"] for x in result["cart"]["items"]},
                {k: v * 3 for k, v in row["items"].items()},
            )

    def test_comparison(self):
        from alternative import parse_product

        day = today().strftime("%d.%m.%Y")
        rows = "".join(
            f'<tr class="instock"><td class="pricecol"><span class="amount">{price} ₽</span></td>'
            f'<td><a class="mag-lnk" href="/magazin/{slug}/moloko">{name}</a></td>'
            f'<td><a class="vartable_item_link">Простоквашино {size}</a></td></tr>'
            for slug, name, size, price in (
                ("diksi", "Дикси", "930 мл", "99,90"),
                ("diksi", "Дикси", "930 мл", "129"),
                ("lenta", "Лента", "0,93 л", "110,10"),
                ("spar", "Спар", "1 л", "50"),
            )
        )
        doc = (
            f'<h1>Молоко 930 мл в Москве</h1><table><tbody id="productList">{rows}'
            f"</tbody></table><footer>Цены обновлены {day}</footer>"
        )
        offer = parse_product(doc, "0")
        self.assertEqual(offer["price"], 10500)
        self.assertEqual([x["name"] for x in offer["stores"]], ["Дикси", "Лента"])
        for old, new in (("930", "960"), ("Москве", "Казани"), (day, "01.01.2000")):
            self.assertIsNone(parse_product(doc.replace(old, new), "0"))

    def test_complete_price_fallback(self):
        from db import estimates

        with patch("db.raw", return_value={}):
            result = market()
        self.assertEqual(set(estimates["prices"]), {str(i) for i in range(len(products))})
        self.assertEqual(len(result["active"]), len(products))
        self.assertTrue(all(v > 0 for v in result["active"].values()))
        self.assertEqual(result["prices"]["321"]["source"], "estimate")
