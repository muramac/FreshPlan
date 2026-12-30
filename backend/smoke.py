"""Run from backend/ with the built client in dist/ and Playwright installed."""

import os, tempfile, uuid, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
import uvicorn

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + tmp.name + "/demo.db"
from main import app
from worker import choose, matches, read_card
import re


def run():
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8117, log_level="warning")
    )
    threading.Thread(target=server.run, daemon=True).start()
    for i in range(60):
        if server.started:
            break
        time.sleep(0.1)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None)
        p = b.new_page(viewport={"width": 1250, "height": 820})
        p.set_default_timeout(4000)
        p.on("pageerror", lambda e: print("JS error:", e))
        p.goto("http://127.0.0.1:8117/")

        def click(t):
            p.get_by_text(t, exact=True).first.click()

        click("Создать аккаунт")
        p.fill("[name=email]", uuid.uuid4().hex + "@example.com")
        p.fill("[name=password]", "password")
        click("Зарегистрироваться")
        click("Плита")
        click("Сохранить выбор")
        p.locator(".overlay").wait_for(state="hidden")
        p.reload()
        p.get_by_text("Составить меню", exact=True).first.wait_for()
        assert p.locator(".overlay").count() == 0
        click("Холодильник")
        click("Добавить")
        click("Молоко")
        click("Яйца")
        p.wait_for_timeout(300)
        p.screenshot(path=tmp.name + "/picker.png")
        p.locator('[placeholder="Найти продукт"]').fill("лук")
        click("Лук")
        click("Проверить список")
        assert p.locator('[aria-label="Количество Молоко"]').input_value() == "750"
        assert p.locator('[aria-label="Единицы Лук"]').input_value() == "1000"
        p.fill('[aria-label="Количество Лук"]', "1.5")
        click("Сохранить")
        p.get_by_text("750 мл").first.wait_for()
        p.get_by_text("1,5 кг").first.wait_for()
        p.reload()
        click("Холодильник")
        p.locator('[title="Изменить Молоко"]').click()
        p.fill('[aria-label="Количество Молоко"]', "500")
        click("Сохранить")
        p.get_by_text("500 мл").first.wait_for()
        click("Меню")
        click("Составить меню")
        click("Веганское меню")
        click("Меню для похудения")
        click("2000")
        click("Сформировать меню")
        p.get_by_text("Расписание").wait_for()
        p.screenshot(path=tmp.name + "/wide.png")
        p.locator(".energy.met").wait_for()
        assert "Цель 2000" in p.locator(".energy").inner_text()
        p.screenshot(path="/tmp/menu.png", full_page=True)
        p.locator(".row .link").first.click()
        p.locator(".cover").wait_for()
        assert p.locator(".cover").evaluate("e=>e.naturalWidth>0")
        p.get_by_role("heading", name="Ингредиенты").wait_for()
        assert p.locator(".steps li").count() >= 3
        click("+")
        p.get_by_text("Списать продукты × 2").wait_for()
        p.locator(".close").click()
        p.locator('[title="Заменить блюдо"]').first.click()
        p.wait_for_timeout(500)
        for width in (1250, 390):
            p.set_viewport_size(dict(width=width, height=820))
            for name in ["Покупки", "Рецепты", "Цены", "Холодильник", "Меню"]:
                click(name)
                assert p.evaluate("document.body.scrollWidth <= innerWidth"), name
        click("Холодильник")
        click("Добавить")
        p.locator('[aria-label="Добавить Молоко"]').wait_for()
        assert p.locator(".wide").evaluate("e=>e.scrollWidth<=e.clientWidth")
        p.locator('[aria-label="Добавить Молоко"]').click()
        click("Проверить список")
        click("Добавить ещё")
        p.locator(".wide .close").click()
        click("Цены")
        p.get_by_text("Резервная оценка", exact=True).wait_for()
        click("Обновить цены")
        p.get_by_text("Запрос отправлен", exact=False).first.wait_for()
        print("UI OK")
        pattern = re.compile("Тестовая улица, 9", re.I)
        p.route(
            "https://5ka.ru/**",
            lambda route: route.fulfill(
                content_type="text/html; charset=utf-8",
                body="""<button onclick="this.remove()">Адрес доставки</button><input placeholder="Введите адрес"><div onclick="document.body.innerText=this.innerText">Тестовая улица, 9</div>""",
            ),
        )
        p.goto("https://5ka.ru/")
        choose(p, "Тестовая улица, 9", pattern)
        assert matches(p, pattern)
        print("Mock shop address OK")
        p.set_content(
            "<h1>Товар</h1><div>Старая цена <s>104<sup>99</sup> ₽</s><span>Цена 84<sup>90</sup> ₽</span></div><button>В корзину</button>"
        )
        assert read_card(p, False) == 8490
        print("Mock shop price OK")
        from worker import read_category, catalog

        p.set_content(
            '<a href="https://5ka.ru/product/avokado--1/">4,85 Авокадо <span>Цена за 1 кг</span><span>Старая цена 489<sup>99</sup> ₽</span>Цена 299<sup>99</sup> ₽</a><button>В корзину</button>'
        )
        price = dict(read_category(p, {"116": catalog["offers"]["116"]}))["116"]
        assert price["price"] == 29999 and price["pack"] == 1000
        print("Mock category OK")
        b.close()
    server.should_exit = True


if __name__ == "__main__":
    run()
