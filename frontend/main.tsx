import { Stock, Amount, Pic, Picker, Exclude } from "./Stock";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Sprout,
  CalendarDays,
  Refrigerator,
  BookOpen,
  ShoppingBasket,
  Store,
  LogOut,
  SlidersHorizontal,
  Heart,
  Clock3,
  LockKeyhole,
  LockKeyholeOpen,
  Shuffle,
  Trash2,
  Pencil,
  X,
  Plus,
  ChevronRight,
  RefreshCw,
  Check,
} from "lucide-react";
import "./style.css";

const tabs = ["Меню", "Холодильник", "Рецепты", "Покупки", "Цены"];
const icons = [CalendarDays, Refrigerator, BookOpen, ShoppingBasket, Store];
const names = { з: "Завтрак", о: "Обед", у: "Ужин" };
const modes = {
  balance: "Баланс",
  home: "Только из запасов",
  quick: "Меньше времени",
  save: "Меньше расходов",
  expiry: "Успеть до срока",
  vary: "Разные блюда",
};
const hints = {
  balance: "Учитываем запасы, расходы, время и разнообразие.",
  home: "Выбираем блюда, для которых уже всё есть.",
  quick: "Сначала предлагаем то, что быстрее приготовить.",
  save: "Предпочитаем блюда, для которых дешевле докупить продукты.",
  expiry:
    "В первую очередь используем продукты, срок которых истекает в ближайшие 3 дня.",
  vary: "Стараемся реже повторять блюда.",
};
const money = (n) =>
  n == null
    ? "нет цены"
    : (n / 100).toLocaleString("ru-RU", { maximumFractionDigits: 2 }) + " ₽";
const day = (d, i = 0) =>
  new Date(Date.parse(d) + 86400000 * i).toLocaleDateString("ru-RU", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
const phone = (window as any).FreshPhone;
let serial = 0;
const waiting = new Map<number, any>();
(window as any).freshResult = (id, ok, payload) => {
  const entry = waiting.get(id);
  if (!entry) return;
  waiting.delete(id);
  if (!ok) {
    entry.reject(new Error(payload));
    return;
  }
  try {
    entry.resolve(JSON.parse(payload));
  } catch {
    entry.reject(new Error("Не удалось прочитать ответ"));
  }
};
async function api(url, data?, method = data ? "POST" : "GET") {
  if (phone)
    return new Promise<any>((resolve, reject) => {
      waiting.set(++serial, { resolve, reject });
      phone.call(serial, url, method, JSON.stringify(data ?? {}));
    });
  const r = await fetch("/api/" + url, {
    method,
    headers: { "Content-Type": "application/json", "X-Fresh": "1" },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!r.ok) throw Error((await r.json()).detail || "Ошибка сервера");
  return r.status === 204 ? null : r.json();
}
function Brand() {
  return (
    <strong className="brand">
      <Sprout size={28} />
      FreshPlan
    </strong>
  );
}
function Art() {
  return (
    <svg className="art" viewBox="0 0 300 225" aria-hidden="true">
      <circle cx="158" cy="111" r="105" fill="#326b52" />
      <circle cx="152" cy="105" r="104" fill="#fffdf3" />
      <circle cx="152" cy="105" r="88" fill="#e9ebd9" />
      {Array.from({ length: 14 }, (_, i) => (
        <g key={i} transform={"rotate(" + i * 26 + " 152 105)"}>
          <ellipse
            cx="149"
            cy="50"
            rx="19"
            ry="33"
            fill={["#70ac4a", "#a7c855", "#438d50"][i % 3]}
          />
          <path d="M149 32v53" stroke="#d3e887" strokeWidth="2" />
        </g>
      ))}
      {[95, 142, 188, 234, 273].map((a) => (
        <g key={a} transform={"rotate(" + a + " 152 105)"}>
          <circle cx="150" cy="45" r="21" fill="#f35f39" />
          <path
            d="M137 44q13 -24 26 0M137 49q13 20 26 0"
            fill="#cc3c2a"
            stroke="#ffb05f"
            strokeWidth="3"
          />
        </g>
      ))}
      <path
        d="M128 65 q22 -27 50 -7t29 48q8 42 -27 52t-63 -16q-26 -45 11 -77"
        fill="#fffbee"
      />
      <circle cx="155" cy="103" r="27" fill="#ffb431" />
      <ellipse cx="147" cy="94" rx="9" ry="5" fill="#ffdb6c" />
      {[0, 1, 2].map((n) => (
        <path
          key={n}
          d={"M" + (75 + 12 * n) + " 63 q-21 62 34 100"}
          stroke={["#538537", "#96be4b", "#cad962"][n]}
          strokeWidth="14"
          strokeLinecap="round"
          fill="none"
        />
      ))}
    </svg>
  );
}
const appliances = { stove: "Плита", oven: "Духовка", air: "Аэрогриль" };
function method(r, kitchen: string[] = []) {
  const oven = kitchen.includes("oven")
    ? "Духовка"
    : kitchen.includes("air")
      ? "Аэрогриль"
      : "Духовка или аэрогриль";
  return {
    cold: "Без нагрева",
    stove: "Плита",
    bake: oven,
    both: "Плита + " + oven.toLowerCase(),
  }[r.method];
}
function App() {
  const [qr, QR] = useState(""),
    [pair, Pair] = useState<any>(),
    [scan, Scan] = useState<any>(),
    [pending, Pending] = useState(""),
    [host, Host] = useState("");
  const [planned, Planned] = useState<any>(null);
  const [plants, Plants] = useState(false);
  const [hidden, Hidden] = useState(false);
  const [tech, Tech] = useState<string[]>([]),
    [servings, Servings] = useState(1),
    [available, Available] = useState(true);

  const [s, set] = useState<any>(),
    [tab, T] = useState(0),
    [register, R] = useState(false),
    [err, E] = useState(""),
    [busy, B] = useState(false);
  const [cfg, C] = useState<any>(),
    [modal, M] = useState(""),
    [rid, I] = useState(0),
    [lot, L] = useState<any>(),
    [q, Q] = useState(""),
    [fav, F] = useState(false),
    [ix, J] = useState(0);
  const [note, N] = useState("");
  useEffect(() => {
    if (modal !== "scan") Scan(null);
  }, [modal]);
  useEffect(() => {
    if (tab !== 4) return;
    let alive = true;
    const refresh = () =>
      api("state")
        .then((next) => {
          if (alive)
            set((current) => ({
              ...current,
              market: next.market,
              products: next.products,
            }));
        })
        .catch(() => {});
    refresh();
    const timer = setInterval(refresh, 8000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [tab]);
  const go = (t) => {
    N("");

    if (tab === 4 && t !== 4) load().catch(() => {});
    T(t);
    M("");
    E("");
    Q("");
    window.scrollTo(0, 0);
  };
  async function load() {
    const v = await api("state");
    set(v);
    if (!v.kitchen) {
      Tech([]);
      M("kitchen");
    }
    C(
      (old) =>
        old ||
        v.plan?.settings || {
          start: v.today,
          people: 1,
          days: 7,
          minutes: [45, 45, 45, 45, 45, 75, 75],
          slots: ["з", "о", "у"],
          budget: null,
          mode: "balance",
          repeat: 2,
          clock: "active",
          exclude: [],
          ahead: false,
          skip: [],
        },
    );
  }
  useEffect(() => {
    load().catch((e) => {
      if (phone && phone.linked()) E(e.message);
      set(null);
    });
  }, []);
  useEffect(() => {
    if (!s || busy || modal || tab === 4) return;
    const sync = () => {
      if (!document.hidden) load().catch(() => {});
    };
    window.addEventListener("focus", sync);
    const timer = setInterval(sync, 20000);
    return () => {
      window.removeEventListener("focus", sync);
      clearInterval(timer);
    };
  }, [!!s, busy, modal, tab]);
  async function run(fn) {
    if (busy) return;
    B(true);
    E("");
    try {
      await fn();
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  const msg = err && (
    <div role="alert" onClick={() => E("")}>
      {err} ×
    </div>
  );
  if (s === undefined) return <main>Загружаем меню…</main>;
  if (!s && phone?.linked())
    return (
      <main>
        <Brand />
        <h2>Подключение к ноутбуку</h2>
        {msg}
        <div className="chips">
          <button onClick={() => location.reload()}>Повторить</button>
          <button
            className="light"
            onClick={() => {
              phone.reset();
              location.reload();
            }}
          >
            Забыть подключение
          </button>
        </div>
        <p>
          Если адрес ноутбука изменился, отвяжите телефон в веб-версии и
          создайте новый QR-код.
        </p>
      </main>
    );
  if (!s)
    return (
      <div className="auth">
        <section className="hero">
          <Brand />
          <h1>
            Что готовим
            <br />
            на неделе?
          </h1>
          <p>Планируйте меню по запасам, бюджету и свободному времени.</p>
          <Art />
        </section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const body = Object.fromEntries(new FormData(e.currentTarget));
            run(async () => {
              await api("auth/" + (register ? "register" : "login"), body);
              await load();
            });
          }}
        >
          <h2>{register ? "Создать аккаунт" : "Вход в FreshPlan"}</h2>
          {phone && (
            <>
              <small>
                На ноутбуке откройте «Телефон» и создайте QR-код.
                Сфотографируйте его и войдите в тот же аккаунт.
              </small>
              <div className="chips">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => run(async () => QR(await api("qrCamera")))}
                >
                  {qr ? "Сканировать ещё раз" : "Снять QR-код"}
                </button>
                <button
                  type="button"
                  className="light"
                  onClick={() => run(async () => QR(await api("qrGallery")))}
                >
                  Из галереи
                </button>
              </div>
              <label>
                {qr ? "Код получен" : "Или вставьте код подключения"}
                <input
                  name="qr"
                  type="password"
                  autoComplete="off"
                  required
                  value={qr}
                  onChange={(e) => QR(e.target.value)}
                />
              </label>
            </>
          )}
          <label>
            Электронная почта
            <input
              type="email"
              name="email"
              placeholder="name@example.com"
              required
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              name="password"
              placeholder="Минимум 8 символов"
              minLength={8}
              required
            />
          </label>
          {msg}
          <button disabled={busy}>
            {register ? "Зарегистрироваться" : "Войти"}
            <ChevronRight />
          </button>
          <button
            type="button"
            hidden={!!phone}
            style={{ display: phone ? "none" : undefined }}
            className="ghost"
            onClick={() => {
              R(!register);
              E("");
            }}
          >
            {register ? "Уже есть аккаунт" : "Создать аккаунт"}
          </button>
        </form>
      </div>
    );
  const {
    products: p,
    recipes: r,
    disliked = [],
    inventory: inv,
    favorites,
    market,
    plan,
    today,
  } = s;
  const active = market.active,
    bill = plan?.cart;
  const amount = (i) =>
    inv.reduce(
      (a, x) => a + (x.p === i && (!x.until || x.until >= today) ? x.qty : 0),
      0,
    );
  const items = (r): [number, number][] =>
    Object.entries(r.items).map(([k, v]) => [Number(k), Number(v)]);
  const match = (r) =>
    Math.round(
      (items(r).reduce((a, [k, n]) => a + Math.min(1, amount(k) / n), 0) *
        100) /
        items(r).length,
    );
  const save = (inventory, favs = favorites) =>
    run(async () => {
      await api("state", { inventory, favorites: favs, before: inv }, "PUT");
      await load();
      if (["lot", "picker"].includes(modal)) {
        M("");
        Q("");
      }
    });
  const edit = (index = -1) => {
    L({ ...(inv[index] || { p: 0, qty: 1, until: null }), index });
    M("lot");
  };
  const update = (o) => C({ ...cfg, ...o });
  const generate = (settings, fixed = {}, avoid = {}) =>
    run(async () => {
      await api("plan", { settings, fixed, avoid });
      await load();
      C(settings);
      if (settings !== plan?.settings) J(0);
      go(0);
    });
  const kitchen = () => {
    Tech(s.kitchen ?? []);
    M("kitchen");
  };

  const dish = planned
    ? {
        ...r[rid],
        items: planned.items ?? r[rid].items,
        kcal: planned.kcal ?? r[rid].kcal,
      }
    : r[rid];
  const recipe = (i, n = 1, row = null) => {
    Planned(row);
    Servings(n);
    I(i);
    M("recipe");
  };
  const newplan = () => {
    if (cfg.start < today) update({ start: today });
    M("config");
  };
  const title = (i) => p[i].name;
  const unit = (i, n) => n + " " + p[i].unit;
  const find = (t) => t.toLowerCase().includes(q.toLowerCase());
  const time = (t) =>
    new Date(t * 1000).toLocaleString("ru-RU", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  const status = (
    <button className="light" onClick={() => go(4)}>
      <Store />
      Цены · {Object.keys(active).length}/{p.length}
    </button>
  );
  const summary = bill && (
    <div className="summary">
      <div>
        <small>Время готовки</small>
        <b>{plan.times.reduce((a, b) => a + b, 0)} мин</b>
      </div>
      <div>
        <small>Приёмы пищи</small>
        <b>
          {plan.rows.filter((x) => x.id != null).length} из {plan.rows.length}
        </b>
      </div>
      <div>
        <small>{bill.unknown ? "Известная часть" : "К покупке"}</small>
        <b>
          {bill.unknown ? "от " : ""}
          {bill.estimated ? "≈ " : ""}
          {money(bill.known)}
        </b>
      </div>
    </div>
  );
  const warnings = plan && (
    <>
      {s.dirty && (
        <aside>
          Запасы изменились. Пересоберите меню, чтобы обновить список покупок.
        </aside>
      )}
      {bill.estimated && (
        <aside>
          Сумма ориентировочная. Для части продуктов взяты цены общего каталога
          или сохранённые цены. Проверьте даты в разделе «Цены».
        </aside>
      )}
      {!!bill.unknown && (
        <aside>
          Нет цены для {bill.unknown} поз. Полная стоимость неизвестна.
        </aside>
      )}
      {plan.settings.budget != null &&
        bill.known > plan.settings.budget * 100 && (
          <aside>
            После обновления цен превышен бюджет. Пересоберите меню.
          </aside>
        )}
    </>
  );
  return (
    <>
      <header>
        <Brand />
        <nav>
          {tabs.map((x, i) => {
            const Icon = icons[i];
            return (
              <button
                key={i}
                className={tab === i ? "on" : "ghost"}
                onClick={() => go(i)}
              >
                <Icon />
                {x}
              </button>
            );
          })}
        </nav>
        {!phone && (
          <button
            className="light"
            onClick={() => {
              E("");
              Host(s.lan || "");
              Pair(null);
              M("pair");
            }}
          >
            Телефон
          </button>
        )}
        <button
          title={s.email + " · Выйти"}
          className="ghost"
          onClick={() =>
            run(async () => {
              await api("logout", {});
              location.reload();
            })
          }
        >
          <LogOut />
        </button>
      </header>
      <main>
        {!modal && msg}
        {tab === 0 ? (
          <>
            <section className="hero">
              <small>МОЙ ПЛАН &nbsp; / &nbsp; {cfg.days} ДН.</small>
              <h1>
                {plan
                  ? "Меню на " +
                    (plan.settings.days === 7
                      ? "неделю"
                      : plan.settings.days + " дн.")
                  : "Что будем готовить?"}
              </h1>
              <p>
                {plan
                  ? day(plan.settings.start) +
                    " — " +
                    day(plan.settings.start, plan.settings.days - 1) +
                    " · " +
                    modes[plan.settings.mode]
                  : "Добавьте продукты или сразу составьте первое меню."}
              </p>
              <button onClick={newplan}>
                <SlidersHorizontal />
                {plan ? "Настроить меню" : "Составить меню"}
              </button>
              <button className="light kitchen" onClick={kitchen}>
                Моя кухня
              </button>
              <Art />
            </section>
            {!plan ? (
              <div className="grid">
                {[1, 2, 4].map((i) => {
                  let Icon = icons[i];
                  return (
                    <button key={i} className="card" onClick={() => go(i)}>
                      <Icon />
                      <b>{tabs[i]}</b>
                      <span>
                        {
                          [
                            null,
                            inv.length + " позиций дома",
                            r.length + " блюд",
                            null,
                            Object.keys(active).length + " цен доступно",
                          ][i]
                        }
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : (
              <>
                {summary}
                {warnings}
                <div className="top">
                  <h2>Расписание</h2>
                  <button className="light" onClick={() => go(3)}>
                    К покупкам
                    <ChevronRight />
                  </button>
                </div>
                <div className="days">
                  {plan.times.slice(0, plan.settings.days).map((t, i) => (
                    <button
                      key={i}
                      className={ix === i ? "" : "light"}
                      onClick={() => J(i)}
                    >
                      {day(plan.settings.start, i)}
                      <small>
                        {t} / {plan.settings.minutes[i]} мин
                        <br />
                        {plan.days[i].kcal} ккал
                      </small>
                    </button>
                  ))}
                </div>
                <section
                  className={"energy " + (plan.days[ix].met ? "met" : "")}
                >
                  <div>
                    <small>За день на человека</small>
                    <strong>≈ {plan.days[ix].kcal} ккал</strong>
                  </div>
                  <div className="grow">
                    <div className="meter">
                      <i
                        style={{
                          width:
                            Math.min(
                              100,
                              (plan.days[ix].kcal * 100) /
                                (plan.settings.target || 3000),
                            ) + "%",
                        }}
                      />
                    </div>
                    {plan.settings.target
                      ? (plan.days[ix].complete ? "" : "Неполный день · ") +
                        "Цель " +
                        plan.settings.target +
                        " ккал · " +
                        (plan.days[ix].kcal >= plan.settings.target
                          ? "+"
                          : "") +
                        (plan.days[ix].kcal - plan.settings.target) +
                        " ккал"
                      : plan.days[ix].met
                        ? "В пределах цели · 2 500–3 000 ккал"
                        : "Неполный день · до 2 500 ккал не хватает " +
                          Math.max(0, 2500 - plan.days[ix].kcal) +
                          " ккал"}
                    {plan.settings.vegan && " · Веганское меню"}
                    {plan.settings.slimming && " · Для похудения"}
                  </div>
                </section>
                {plan.rows
                  .filter((x) => x.day === ix)
                  .map((x) => (
                    <div className="row" key={x.key}>
                      <small className="slot">{names[x.slot]}</small>
                      {x.id == null ? (
                        <span>
                          {x.skipped
                            ? "Пропущено"
                            : "Нет подходящего блюда. Проверьте запас, цены и лимиты."}
                        </span>
                      ) : (
                        <>
                          <img className="thumb" src={r[x.id].image} alt="" />
                          <div className="grow">
                            <button
                              className="link"
                              onClick={() =>
                                recipe(
                                  x.id,
                                  plan.settings.people * (x.double ? 2 : 1),
                                  x,
                                )
                              }
                            >
                              {r[x.id].name}
                            </button>
                            <small>
                              {r[x.id].side && (
                                <>
                                  {r[x.id].side}
                                  <br />
                                </>
                              )}
                              <b>{x.kcal ?? r[x.id].kcal} ккал</b> ·{" "}
                              {method(r[x.id], s.kitchen)} ·{" "}
                              {x.double
                                ? "Готовьте двойную порцию · "
                                : x.batch
                                  ? "Со вчера · "
                                  : ""}
                              {x.minutes} мин · {x.match}% из запасов{" "}
                              {x.soon.length
                                ? " · скоро истекает срок: " +
                                  x.soon.map(title).join(", ")
                                : ""}
                            </small>
                          </div>
                          <button
                            className="light"
                            title="Закрепить или открепить"
                            disabled={busy}
                            onClick={() => {
                              let f = { ...plan.fixed };
                              if (f[x.key] != null) delete f[x.key];
                              else f[x.key] = x.id;
                              generate(plan.settings, f);
                            }}
                          >
                            {plan.fixed[x.key] != null ? (
                              <LockKeyhole />
                            ) : (
                              <LockKeyholeOpen />
                            )}
                          </button>
                          <button
                            title="Заменить блюдо"
                            disabled={busy || plan.fixed[x.key] != null}
                            className="light"
                            onClick={() =>
                              generate(plan.settings, plan.fixed, {
                                [x.key]: x.id,
                              })
                            }
                          >
                            <Shuffle />
                          </button>
                        </>
                      )}
                      <button
                        className="light"
                        disabled={busy || plan.fixed[x.key] != null}
                        title={
                          x.skipped ? "Вернуть" : "Пропустить и пересчитать"
                        }
                        onClick={() =>
                          generate(
                            {
                              ...plan.settings,
                              skip: x.skipped
                                ? plan.settings.skip.filter((k) => k !== x.key)
                                : [...plan.settings.skip, x.key],
                            },
                            plan.fixed,
                          )
                        }
                      >
                        {x.skipped ? "Вернуть" : <X />}
                      </button>
                    </div>
                  ))}
                <p>
                  Замок сохраняет блюдо при пересборке. При замене остальные
                  блюда остаются на своих местах.
                </p>
              </>
            )}
          </>
        ) : (
          <>
            <div className="top">
              <h1>{tabs[tab]}</h1>
              {tab === 1 ? (
                <button onClick={() => M("picker")}>
                  <Plus />
                  Добавить
                </button>
              ) : tab === 4 ? (
                <button
                  className="light"
                  disabled={busy || market.running}
                  onClick={() =>
                    run(async () => {
                      N((await api("refresh", {})).message);
                      await load();
                    })
                  }
                >
                  <RefreshCw />
                  {market.running ? "Обновляем…" : "Обновить цены"}
                </button>
              ) : (
                status
              )}
            </div>
            {tab !== 3 && (
              <input
                className="search"
                placeholder="Поиск по названию"
                value={q}
                onChange={(e) => Q(e.target.value)}
              />
            )}
            {tab === 1 && phone && (
              <section className="scanner">
                <small>ЛОКАЛЬНЫЙ ИИ</small>
                <h2>Что в холодильнике?</h2>
                <p>
                  Снимите одну полку при хорошем освещении. Фото анализируется
                  на ноутбуке.
                </p>
                <div className="chips">
                  {[
                    ["photoCamera", "Сфотографировать"],
                    ["photoGallery", "Из галереи"],
                  ].map(([path, label]) => (
                    <button
                      key={path}
                      className={path === "photoGallery" ? "light" : ""}
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          const image = await api(path);
                          Pending(
                            "Идёт анализ на ноутбуке. Первый запуск модели может занять несколько минут.",
                          );
                          try {
                            const before = inv;
                            const found = await api("scan", { image });
                            Scan({
                              before,
                              image,
                              rows: found.map((x) => ({
                                ...x,
                                checked: !before.some((l) => l.p === x.p),
                              })),
                            });
                            M("scan");
                          } finally {
                            Pending("");
                          }
                        })
                      }
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {pending && <aside>{pending}</aside>}
              </section>
            )}
            {tab === 1 && (
              <Stock
                inv={inv}
                p={p}
                q={q}
                today={today}
                edit={edit}
                save={save}
                busy={busy}
                open={() => M("picker")}
              />
            )}
            {tab === 2 && (
              <>
                <div className="chips">
                  <button
                    className={available ? "" : "light"}
                    onClick={() => Available(!available)}
                    aria-pressed={available}
                  >
                    {available && <Check />}На моей кухне
                  </button>
                  <button
                    className={plants ? "" : "light"}
                    onClick={() => Plants(!plants)}
                    aria-pressed={plants}
                  >
                    Веганские рецепты
                  </button>
                  <button
                    className={fav ? "" : "light"}
                    onClick={() => F(!fav)}
                  >
                    <Heart />
                    Избранное · {favorites.length}
                  </button>
                  <button
                    className={hidden ? "" : "light"}
                    onClick={() => {
                      Hidden(!hidden);
                      F(false);
                      Available(false);
                    }}
                  >
                    Скрытые · {disliked.length}
                  </button>
                  <button className="ghost" onClick={kitchen}>
                    Изменить технику
                  </button>
                </div>
                {hidden && (
                  <aside>
                    Эти блюда не попадут в новое меню. Чтобы вернуть блюдо,
                    откройте его карточку.
                  </aside>
                )}
                <div className="grid">
                  {r
                    .map((v, i) => ({ ...v, i, match: match(v) }))
                    .filter(
                      (v) =>
                        (!plants || v.vegan) &&
                        (hidden ? disliked.includes(v.i) : true) &&
                        (!available || v.available) &&
                        find(v.name + " " + v.side) &&
                        (!fav || favorites.includes(v.i)),
                    )
                    .sort((a, b) => b.match - a.match)
                    .map((v) => (
                      <button
                        className="card dish"
                        key={v.i}
                        onClick={() => recipe(v.i)}
                      >
                        <img src={v.image} alt="" loading="lazy" />
                        <small>
                          {v.slots
                            .split("")
                            .map((k) => names[k])
                            .join(" · ")}
                        </small>
                        <b>{v.name}</b>
                        {v.vegan && <small>Растительное блюдо</small>}
                        {disliked.includes(v.i) && (
                          <small>Скрыто из меню</small>
                        )}
                        {v.side && <small>+ {v.side}</small>}
                        <strong>
                          {v.kcal} ккал · {method(v, s.kitchen)}
                        </strong>
                        <span>
                          <Clock3 /> {v.total} мин · {v.match}% дома
                        </span>
                      </button>
                    ))}
                </div>
              </>
            )}
            {tab === 3 &&
              (!plan ? (
                <button onClick={newplan}>Составить меню</button>
              ) : (
                <>
                  {summary}
                  {warnings}
                  <p>
                    Учитываем полные упаковки и весовые товары. Доставка и
                    минимальная сумма заказа не включены.
                  </p>
                  {!bill.items.length && (
                    <aside>
                      Для запланированных блюд ничего докупать не нужно.
                    </aside>
                  )}
                  {bill.items.map((x) => (
                    <div className="row" key={x.p}>
                      <Pic x={p[x.p]} />
                      <div className="grow">
                        <a target="_blank" rel="noreferrer" href={p[x.p].url}>
                          {title(x.p)}
                        </a>
                        <small>
                          Не хватает {unit(x.p, x.need)} · купить{" "}
                          {unit(x.p, x.buy)}
                        </small>
                      </div>
                      <b>
                        {x.estimate ? "≈ " : ""}
                        {money(x.cost)}
                      </b>
                      <button
                        title="Добавить покупку в холодильник"
                        className="light"
                        onClick={() => {
                          L({ index: -1, p: x.p, qty: x.buy, until: null });
                          M("lot");
                        }}
                      >
                        <Plus />
                      </button>
                    </div>
                  ))}
                </>
              ))}
            {tab === 4 && (
              <>
                {note && <aside>{note}</aside>}
                <div className="summary marketSummary">
                  {Object.entries({
                    local: "По адресу",
                    public: "Общий каталог",
                    cache: "Недавние",
                    shop: "Шопоклик · Москва",
                    snapshot: "Из архива",
                    estimate: "Резервная оценка",
                  }).map(([k, v]) => (
                    <div key={k}>
                      <small>{v}</small>
                      <b>
                        {
                          Object.values<any>(market.prices).filter(
                            (x) => x.source === k,
                          ).length
                        }
                      </b>
                    </div>
                  ))}
                </div>
                <aside>
                  {market.status}{" "}
                  {market.attempt && " · " + time(market.attempt)}
                  <br />
                  {!market.running && market.updated != null && (
                    <>
                      Получено за обход · {market.updated} из {p.length}.{" "}
                    </>
                  )}
                  Цены со знаком ≈ ориентировочные. Обновление каждые 3 часа.
                  Для московских сетей используем срединную цену по данным
                  <a href="https://shopoclick.ru/items/produkty" target="_blank" rel="noreferrer"> Шопоклика</a>.
                  Если свежих данных нет, используем недавнюю цену, архив или
                  резервную оценку для типовой упаковки.
                </aside>
                {p
                  .map((x, i) => ({ ...x, i }))
                  .filter((x) => find(x.title + " " + x.name))
                  .sort((a, b) => {
                    const rank = (x) =>
                      ({ local: 5, public: 4, shop: 3, cache: 2, snapshot: 1 })[
                        market.prices[x.i]?.source
                      ] || 0;
                    return rank(b) - rank(a);
                  })
                  .map((x) => {
                    const offer = market.prices[x.i] || {};
                    return (
                      <div className="row" key={x.i}>
                        <Pic x={x} />
                        <div className="grow">
                          {x.url ? (
                            <a href={x.url} target="_blank" rel="noreferrer">
                              {x.title} ↗
                            </a>
                          ) : (
                            <b>{x.title}</b>
                          )}
                          <small>
                            {offer.source ? unit(x.i, x.pack) + " · " : ""}
                            {{
                              local: "По адресу",
                              public: "Общий каталог",
                              cache: "Последняя известная цена",
                              shop: "Шопоклик · Москва",
                              snapshot: "Снимок каталога",
                              estimate: "Оценка для типовой упаковки",
                            }[offer.source] ||
                              offer.error ||
                              "Нет данных"}{" "}
                            {offer.date || (offer.ts ? time(offer.ts) : "")}
                          </small>
                          {offer.stores?.length > 0 && (
                            <details>
                              <summary>Магазинов · {offer.stores.length}</summary>
                              {offer.stores.map((store) => (
                                <small key={store.url}>
                                  <a href={store.url} target="_blank" rel="noreferrer">{store.name}</a>
                                  {" · "}{money(store.price)}
                                </small>
                              ))}
                            </details>
                          )}
                        </div>
                        <b>
                          {offer.source && offer.source !== "local" ? "≈ " : ""}
                          {money(active[x.i])}
                        </b>
                      </div>
                    );
                  })}
              </>
            )}
          </>
        )}
      </main>
      {modal && (
        <div
          className="overlay"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget && modal !== "picker" && s.kitchen)
              M("");
          }}
        >
          <section
            role="dialog"
            className={"dialog " + (modal === "picker" ? "wide" : "")}
          >
            {s.kitchen && (
              <button className="close light" onClick={() => M("")}>
                <X />
              </button>
            )}
            {modal === "pair" && (
              <>
                <h2>Подключить Android</h2>
                {s.linked ? (
                  <>
                    <p>
                      К аккаунту привязан один смартфон. После отвязки доступ с
                      него прекратится.
                    </p>
                    <button
                      onClick={() =>
                        run(async () => {
                          await api("unpair", {});
                          await load();
                          Pair(null);
                        })
                      }
                    >
                      Отвязать телефон
                    </button>
                  </>
                ) : (
                  <>
                    <label>
                      IPv4 ноутбука в домашней сети
                      <input
                        placeholder="192.168.1.25"
                        value={host}
                        onChange={(e) => {
                          Host(e.target.value);
                          Pair(null);
                        }}
                      />
                    </label>
                    <p>
                      Телефон и ноутбук должны находиться в одной сети Wi-Fi.
                    </p>
                    <button
                      disabled={busy}
                      onClick={() =>
                        run(async () => Pair(await api("pair", { host })))
                      }
                    >
                      Создать QR-код
                    </button>
                    {pair && (
                      <>
                        <img
                          style={{
                            display: "block",
                            width: "min(100%,340px)",
                            margin: "10px auto",
                          }}
                          src={"data:image/png;base64," + pair.png}
                        />
                        <small>
                          Код действует 5 минут и подходит для одного входа.
                          Никому его не отправляйте.
                        </small>
                        <details>
                          <summary>Код для ручного ввода</summary>
                          <input
                            readOnly
                            value={pair.code}
                            onFocus={(e) => e.target.select()}
                          />
                        </details>
                      </>
                    )}
                  </>
                )}
              </>
            )}
            {modal === "scan" && scan && (
              <>
                <h2>Проверьте продукты</h2>
                <img
                  className="cover"
                  src={"data:image/jpeg;base64," + scan.image}
                />
                <p>
                  Количество приблизительное. Уже имеющиеся продукты сняты с
                  выбора. Отметьте их, только если хотите добавить ещё одну
                  партию.
                </p>
                {!scan.rows.length && (
                  <aside>
                    Продукты не распознаны. Снимите полку крупнее или добавьте
                    продукты вручную.
                  </aside>
                )}
                {scan.rows.map((v, j) => {
                  const x = p[v.p],
                    patch = (o) =>
                      Scan({
                        ...scan,
                        rows: scan.rows.map((y, i) =>
                          i === j ? { ...y, ...o } : y,
                        ),
                      });
                  const old = scan.before
                    .filter((l) => l.p === v.p)
                    .reduce((a, l) => a + l.qty, 0);
                  return (
                    <div key={j} className="scanRow">
                      <input
                        aria-label={"Выбрать " + x.name}
                        type="checkbox"
                        checked={v.checked}
                        onChange={(e) => patch({ checked: e.target.checked })}
                      />
                      <Pic x={x} />
                      <div className="grow">
                        <select
                          aria-label="Продукт"
                          value={v.p}
                          onChange={(e) => {
                            const k = +e.target.value;
                            patch({
                              p: k,
                              qty: p[k].default,
                              estimate: true,
                              checked: !scan.before.some((l) => l.p === k),
                            });
                          }}
                        >
                          {p.map((item, k) => (
                            <option value={k} key={k}>
                              {item.name}
                            </option>
                          ))}
                        </select>
                        <small>
                          {old
                            ? "Уже есть " + old + " " + x.unit
                            : v.estimate
                              ? "Стандартная порция"
                              : "Оценка по фото"}
                        </small>
                      </div>
                      <label>
                        {x.unit}
                        <input
                          type="number"
                          min="1"
                          value={v.qty || ""}
                          onChange={(e) => patch({ qty: +e.target.value })}
                        />
                      </label>
                    </div>
                  );
                })}
                <div className="chips">
                  <button
                    disabled={
                      busy ||
                      !scan.rows.some((v) => v.checked) ||
                      scan.rows.some(
                        (v) =>
                          v.checked && (!Number.isInteger(v.qty) || v.qty <= 0),
                      )
                    }
                    onClick={() =>
                      run(async () => {
                        const added = scan.rows
                          .filter((v) => v.checked)
                          .map(({ p, qty }) => ({ p, qty }));
                        if (
                          new Set(added.map((v) => v.p)).size !== added.length
                        )
                          throw Error(
                            "Оставьте по одной строке для каждого продукта",
                          );
                        await api("accept", { before: scan.before, added });
                        M("");
                        Scan(null);
                        await load();
                      })
                    }
                  >
                    Добавить выбранные
                  </button>
                  <button
                    className="light"
                    onClick={() => {
                      M("");
                      Scan(null);
                    }}
                  >
                    Отменить
                  </button>
                </div>
              </>
            )}
            {modal === "kitchen" && (
              <>
                <small>МОЯ КУХНЯ</small>
                <h2>На чём вы готовите?</h2>
                <p>
                  Выберите всё, чем пользуетесь. Запомним выбор в аккаунте. Его
                  можно изменить на вкладке «Меню».
                </p>
                <div className="equipment">
                  {Object.entries(appliances).map(([k, label]) => (
                    <button
                      key={k}
                      className={tech.includes(k) ? "" : "light"}
                      aria-pressed={tech.includes(k)}
                      onClick={() =>
                        Tech(
                          tech.includes(k)
                            ? tech.filter((x) => x !== k)
                            : [...tech, k],
                        )
                      }
                    >
                      {tech.includes(k) && <Check />}
                      {label}
                    </button>
                  ))}
                  <button
                    className={!tech.length ? "" : "light"}
                    onClick={() => Tech([])}
                    aria-pressed={!tech.length}
                  >
                    {!tech.length && <Check />}Без нагрева
                  </button>
                </div>
                <p>
                  {tech.length
                    ? "В меню также войдут блюда без нагрева."
                    : "Только блюда, которые не нужно варить, жарить или запекать."}
                </p>
                {plan &&
                  JSON.stringify([...tech].sort()) !==
                    JSON.stringify(s.kitchen) && (
                    <aside>
                      После смены техники меню нужно будет составить заново.
                      Запасы и избранное сохранятся.
                    </aside>
                  )}
                <button
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      await api("kitchen", { equipment: tech }, "PUT");
                      await load();
                      M("");
                      J(0);
                    })
                  }
                >
                  Сохранить выбор
                </button>
              </>
            )}
            {modal === "picker" && (
              <Picker p={p} inv={inv} busy={busy} save={save} />
            )}
            {modal === "lot" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const a = inv.slice();
                  a[lot.index < 0 ? a.length : lot.index] = {
                    p: lot.p,
                    qty: lot.qty,
                    until: lot.until,
                  };
                  save(a);
                }}
              >
                <Pic x={p[lot.p]} />
                <h2>{title(lot.p)}</h2>
                <b>Количество</b>
                <Amount x={p[lot.p]} item={lot} change={L} />
                <label>
                  Годен до включительно · необязательно
                  <input
                    type="date"
                    value={lot.until || ""}
                    onChange={(e) =>
                      L({ ...lot, until: e.target.value || null })
                    }
                  />
                </label>
                <button disabled={busy}>Сохранить</button>
              </form>
            )}
            {modal === "recipe" && (
              <>
                <h2>{r[rid].name}</h2>
                <button
                  className="light dislike"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      await api(
                        "disliked/" +
                          rid +
                          "?hidden=" +
                          !disliked.includes(rid),
                        {},
                        "PUT",
                      );
                      await load();
                    })
                  }
                >
                  {disliked.includes(rid)
                    ? "Вернуть в подбор"
                    : "Не предлагать это блюдо"}
                </button>
                {disliked.includes(rid) && (
                  <small>
                    Скрыто для следующих меню. Закреплённые блюда сохранятся.
                  </small>
                )}
                <img className="cover" src={r[rid].image} alt={r[rid].name} />
                {r[rid].side && <h3>В комплекте · {r[rid].side}</h3>}
                <div className="chips">
                  <strong>≈ {dish.kcal} ккал на человека</strong> ·{" "}
                  {method(r[rid], s.kitchen)}
                </div>
                {!r[rid].available && (
                  <aside>Для этого рецепта нужна другая техника.</aside>
                )}
                {["bake", "both"].includes(r[rid].method) &&
                  s.kitchen?.includes("air") && (
                    <aside>
                      Для аэрогриля используйте подходящую по размеру форму.
                      Готовьте небольшими партиями, сверяйте температуру с
                      инструкцией прибора и проверяйте готовность раньше. Время
                      указано для духовки.
                    </aside>
                  )}
                <p>
                  {r[rid].active} мин активно · {r[rid].total} мин всего
                </p>
                <div className="chips">
                  <b>Порции</b>
                  <button
                    className="light"
                    disabled={servings <= 1}
                    onClick={() => Servings(servings - 1)}
                  >
                    −
                  </button>
                  <strong>{servings}</strong>
                  <button
                    className="light"
                    disabled={servings >= 24}
                    onClick={() => Servings(servings + 1)}
                  >
                    +
                  </button>
                  <small>Всего ≈ {servings * dish.kcal} ккал</small>
                </div>
                <h3>Ингредиенты</h3>
                {items(dish).map(([k, base]) => {
                  const n = base * servings;
                  return (
                    <div key={k} className="row">
                      <Pic x={p[k]} />
                      <span className="grow">
                        {title(k)}
                        <small>
                          {p[k].kcal} ккал /{" "}
                          {p[k].unit === "шт" ? "1 шт" : "100 " + p[k].unit}
                        </small>
                      </span>
                      <b>{unit(k, n)}</b>
                      <small>
                        {amount(k) >= n
                          ? "Есть"
                          : "Не хватает " + unit(k, n - amount(k))}
                      </small>
                    </div>
                  );
                })}
                <h3>Как приготовить</h3>
                <ol className="steps">
                  {r[rid].steps.split(/(?<=\.) /).map((text, j) => (
                    <li key={j}>{text}</li>
                  ))}
                </ol>
                <div className="top">
                  <button
                    className="light"
                    onClick={() =>
                      save(
                        inv,
                        favorites.includes(rid)
                          ? favorites.filter((x) => x !== rid)
                          : [...favorites, rid],
                      )
                    }
                  >
                    <Heart
                      fill={favorites.includes(rid) ? "currentColor" : "none"}
                    />
                    Избранное
                  </button>
                  <button
                    disabled={
                      busy ||
                      items(dish).some(([k, n]) => amount(k) < n * servings)
                    }
                    onClick={() =>
                      run(async () => {
                        await api(
                          "cook/" +
                            rid +
                            "?people=" +
                            servings +
                            (planned && plan?.settings.target
                              ? "&target=" + plan.settings.target
                              : ""),
                          {},
                        );
                        await load();
                        M("");
                        go(1);
                      })
                    }
                  >
                    <Check />
                    Списать продукты × {servings}
                  </button>
                </div>
              </>
            )}
            {modal === "config" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  generate(
                    cfg,
                    cfg.start === plan?.settings.start ? plan.fixed : {},
                  );
                }}
              >
                <h2>Параметры меню</h2>
                <label>
                  Ккал в день на человека
                  <input
                    type="number"
                    min={1500}
                    max={4500}
                    placeholder="Авто · 2500–3000"
                    required={!!cfg.slimming}
                    value={cfg.target ?? ""}
                    onChange={(e) =>
                      update({
                        target: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  />
                </label>
                <div className="chips">
                  {[1800, 2000, 2200, 2500, 2800, 3200].map((n) => (
                    <button
                      type="button"
                      className={cfg.target === n ? "" : "light"}
                      key={n}
                      onClick={() => update({ target: n })}
                    >
                      {n}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="ghost"
                    onClick={() => update({ target: null, slimming: false })}
                  >
                    Авто
                  </button>
                </div>
                <div className="chips">
                  {[
                    ["vegan", "Веганское меню"],
                    ["slimming", "Меню для похудения"],
                  ].map(([key, title]) => (
                    <button
                      key={key}
                      type="button"
                      aria-pressed={!!cfg[key]}
                      className={cfg[key] ? "" : "light"}
                      onClick={() => update({ [key]: !cfg[key] })}
                    >
                      {cfg[key] && <Check />}
                      {title}
                    </button>
                  ))}
                </div>
                {cfg.vegan && (
                  <p>
                    Только растительные рецепты. Выбирайте лаваш, питу, макароны
                    и соусы без животных ингредиентов.
                  </p>
                )}
                {cfg.slimming && (
                  <p>
                    Укажите свою цель в ккал. Приоритет получают блюда с овощами
                    и бобовыми. Индивидуальный дефицит приложение не
                    рассчитывает.
                  </p>
                )}
                <small>
                  Цель на три приёма пищи. Пропущенные порции не распределяются
                  заново. Из-за округления граммов возможны небольшие
                  отклонения.
                </small>
                <small>
                  Ваша кухня ·{" "}
                  {s.kitchen?.map((k) => appliances[k]).join(", ") ||
                    "Без нагрева"}
                </small>
                <div className="pair">
                  <label>
                    Начало
                    <input
                      required
                      type="date"
                      min={today}
                      value={cfg.start}
                      onChange={(e) =>
                        update({ start: e.target.value, skip: [] })
                      }
                    />
                  </label>
                  <label>
                    Дней
                    <input
                      type="number"
                      required
                      min="1"
                      max="7"
                      value={cfg.days || ""}
                      onChange={(e) => update({ days: +e.target.value })}
                    />
                  </label>
                  <label>
                    Порций на каждый приём пищи
                    <input
                      type="number"
                      required
                      min="1"
                      max="12"
                      value={cfg.people || ""}
                      onChange={(e) => update({ people: +e.target.value })}
                    />
                  </label>
                  <label>
                    Сколько раз можно есть одно блюдо за весь период
                    <input
                      required
                      type="number"
                      min="1"
                      max="21"
                      value={cfg.repeat || ""}
                      onChange={(e) => update({ repeat: +e.target.value })}
                    />
                  </label>
                  <label>
                    Лимит на все покупки, ₽
                    <input
                      type="number"
                      min="0"
                      placeholder="Без лимита"
                      value={cfg.budget ?? ""}
                      onChange={(e) =>
                        update({
                          budget:
                            e.target.value === "" ? null : +e.target.value,
                        })
                      }
                    />
                  </label>
                </div>
                <h3>Что для вас важнее?</h3>
                <div className="choices">
                  {Object.entries(modes).map(([k, v]) => (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={cfg.mode === k}
                      onClick={() => update({ mode: k })}
                    >
                      <b>{v}</b>
                      <small>{hints[k]}</small>
                    </button>
                  ))}
                </div>
                {(cfg.mode === "save" || cfg.budget != null) && (
                  <aside>
                    Покупки без цены исключены. Ориентировочные цены могут
                    отличаться от суммы заказа.
                  </aside>
                )}
                <h3>Когда вы едите дома?</h3>
                <div className="chips">
                  {Object.entries(names).map(([k, v]) => (
                    <button
                      type="button"
                      key={k}
                      className={cfg.slots.includes(k) ? "" : "light"}
                      onClick={() =>
                        update({
                          slots: cfg.slots.includes(k)
                            ? cfg.slots.filter((x) => x !== k)
                            : [...cfg.slots, k],
                        })
                      }
                    >
                      {v}
                    </button>
                  ))}
                </div>
                <h3>Сколько времени есть на готовку?</h3>
                <div className="choices">
                  {[
                    [
                      "active",
                      "Только моя работа",
                      "Считаем нарезку, смешивание и другие действия. Время в духовке не входит.",
                    ],
                    [
                      "total",
                      "От начала до подачи",
                      "Учитываем и готовку, и ожидание, пока блюдо варится или запекается.",
                    ],
                  ].map(([k, v, h]) => (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={cfg.clock === k}
                      onClick={() => update({ clock: k })}
                    >
                      <b>{v}</b>
                      <small>{h}</small>
                    </button>
                  ))}
                </div>
                <p>
                  Минуты на все блюда за день. Поставьте 0, если не планируете
                  готовить.
                </p>
                <div className="chips">
                  {[15, 30, 45, 60].map((n) => (
                    <button
                      type="button"
                      className="light"
                      key={n}
                      onClick={() => update({ minutes: Array(7).fill(n) })}
                    >
                      {n} мин ежедневно
                    </button>
                  ))}
                </div>
                <div className="mins">
                  {cfg.minutes.slice(0, cfg.days).map((m, i) => (
                    <label key={i}>
                      {cfg.start && day(cfg.start, i)}
                      <input
                        type="number"
                        min="0"
                        max="1440"
                        required
                        value={m}
                        onChange={(e) =>
                          update({
                            minutes: cfg.minutes.map((x, j) =>
                              i === j ? +e.target.value : x,
                            ),
                          })
                        }
                      />
                    </label>
                  ))}
                </div>
                <label style={{ display: "flex", gap: 10 }}>
                  <input
                    style={{ width: 18 }}
                    type="checkbox"
                    checked={cfg.ahead || false}
                    onChange={(e) => update({ ahead: e.target.checked })}
                  />
                  Приготовить вдвое больше и оставить на завтра
                </label>
                <small>
                  Например, сегодня готовите две порции плова, завтра только
                  разогреваете. Время разогрева не считаем. Разрешите одно блюдо
                  хотя бы дважды за период.
                </small>
                {cfg.ahead && cfg.repeat < 2 && (
                  <aside>Сейчас разрешено только одно появление блюда.</aside>
                )}
                <Exclude cfg={cfg} p={p} update={update} />
                <button disabled={busy || !cfg.slots.length}>
                  Сформировать меню
                </button>
              </form>
            )}
            {msg}
          </section>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
