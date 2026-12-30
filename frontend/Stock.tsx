import React, { useState } from "react";
import {
  Plus,
  Minus,
  Pencil,
  Trash2,
  Check,
  ShoppingBasket,
} from "lucide-react";
const norm = (s: string) => s.toLowerCase().replaceAll("ё", "е").trim();
const matches = (item, q) => norm(item.name).includes(norm(q));
const groups = (p) => Array.from(new Set<string>(p.map((x) => x.category)));
const fmt = (x, n) =>
  n >= 1000 && x.unit !== "шт"
    ? (n / 1000).toLocaleString("ru-RU") + (x.unit === "г" ? " кг" : " л")
    : n + " " + x.unit;
export function Pic({ x }) {
  return <img className="food" src={x.image} alt="" loading="lazy" />;
}
function Categories({ options, select, category }) {
  return (
    <div className="categoryBar">
      <select
        aria-label="Категория"
        value={category}
        onChange={(e) => select(e.target.value)}
      >
        <option value="Все">Все категории</option>
        {options.map((g) => (
          <option key={g} value={g}>
            {g}
          </option>
        ))}
      </select>
      <div className="categories">
        {["Все", ...options].map((g) => (
          <button
            type="button"
            className={category === g ? "" : "light"}
            key={g}
            onClick={() => select(g)}
          >
            {g}
          </button>
        ))}
      </div>
    </div>
  );
}
export function Amount({ item, x, change }) {
  const [big, B] = useState(x.unit !== "шт" && item.qty >= 1000);
  const scale = big ? 1000 : 1;
  return (
    <div className="quantity">
      <input
        aria-label={"Количество " + x.name}
        required
        type="number"
        step={1 / scale}
        min={1 / scale}
        max={1000000 / scale}
        value={item.qty / scale || ""}
        onChange={(e) =>
          change({ ...item, qty: Math.round(Number(e.target.value) * scale) })
        }
      />
      {x.unit === "шт" ? (
        <span>шт.</span>
      ) : (
        <select
          aria-label={"Единицы " + x.name}
          value={scale}
          onChange={(e) => B(+e.target.value === 1000)}
        >
          <option value={1}>{x.unit}</option>
          <option value={1000}>{x.unit === "г" ? "кг" : "л"}</option>
        </select>
      )}
    </div>
  );
}
export function Picker({ p, inv, save, busy }) {
  const [cat, C] = useState("Все"),
    [q, Q] = useState(""),
    [basket, S] = useState<any[]>([]),
    [review, R] = useState(false);
  const list = p
    .map((x, i) => ({ ...x, i }))
    .filter((x) => matches(x, q) && (cat === "Все" || cat === x.category));
  function add(x, n) {
    let b = basket.slice(),
      j = b.findIndex((v) => v.p === x.i);
    if (j < 0) b.push({ p: x.i, qty: x.default, until: null });
    else b[j] = { ...b[j], qty: b[j].qty + n * x.default };
    S(b.filter((t) => t.qty > 0));
  }
  const upd = (j, v) => S(basket.map((x, i) => (j === i ? v : x)));
  return (
    <form
      className="picker"
      onSubmit={(e) => {
        e.preventDefault();
        if (!review) {
          R(true);
          return;
        }
        save([...inv, ...basket]);
      }}
    >
      <h2>{review ? "Проверьте количество" : "Что есть дома?"}</h2>
      {!review ? (
        <>
          <input
            className="lookup"
            type="search"
            placeholder="Найти продукт"
            value={q}
            onChange={(e) => {
              Q(e.target.value);
              C("Все");
            }}
          />
          <Categories
            options={groups(p)}
            category={cat}
            select={(g) => {
              C(g);
              Q("");
            }}
          />
          <section className="shelf" key={cat + q}>
            {!list.length && <p>Продукт не найден</p>}
            {groups(list).map((g) => (
              <div key={g}>
                <h3>{g}</h3>
                <div className="tiles">
                  {list
                    .filter((x) => x.category === g)
                    .map((x) => {
                      const item = basket.find((y) => y.p === x.i);
                      return (
                        <div
                          className={"tile " + (item ? "picked" : "")}
                          key={x.i}
                        >
                          <button
                            className="pick"
                            type="button"
                            aria-label={"Добавить " + x.name}
                            onClick={() => add(x, 1)}
                          >
                            <Pic x={x} />
                            <b>{x.name}</b>
                            <small>
                              {x.kcal} ккал /{" "}
                              {x.unit === "шт" ? "1 шт" : "100 " + x.unit}
                            </small>
                          </button>
                          <div className="step">
                            {item && (
                              <button
                                type="button"
                                aria-label={"Убавить " + x.name}
                                onClick={() => add(x, -1)}
                              >
                                <Minus />
                              </button>
                            )}
                            <span>{fmt(x, item?.qty ?? x.default)}</span>
                            <button
                              aria-label={"Ещё " + x.name}
                              type="button"
                              onClick={() => add(x, 1)}
                            >
                              <Plus />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>
            ))}
          </section>
        </>
      ) : (
        <>
          <small>
            Количество можно изменить. Срок годности укажите по упаковке или
            оставьте поле пустым.
          </small>
          <section className="shelf">
            {basket.map((v, j) => (
              <div className="review" key={v.p}>
                <Pic x={p[v.p]} />
                <b>{p[v.p].name}</b>
                <Amount item={v} x={p[v.p]} change={(a) => upd(j, a)} />
                <input
                  aria-label="Годен до"
                  type="date"
                  value={v.until || ""}
                  onChange={(e) =>
                    upd(j, { ...v, until: e.target.value || null })
                  }
                />
                <button
                  type="button"
                  className="light"
                  title="Убрать"
                  onClick={() => S(basket.filter((y) => y.p !== v.p))}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
          </section>
        </>
      )}
      <footer>
        {review ? (
          <button type="button" className="light" onClick={() => R(false)}>
            Добавить ещё
          </button>
        ) : (
          <b>Выбрано · {basket.length}</b>
        )}
        <button type="submit" disabled={!basket.length || busy}>
          {review ? (
            <>
              <Check />
              Сохранить
            </>
          ) : (
            <>
              <ShoppingBasket />
              Проверить список
            </>
          )}
        </button>
      </footer>
    </form>
  );
}
export function Stock({ inv, p, q, today, edit, save, busy, open }) {
  const [cat, C] = useState("Все");
  const list = inv
    .map((x, i) => ({ ...x, i, ...p[x.p] }))
    .filter((x) => matches(x, q))
    .sort((a, b) => (a.until || "z").localeCompare(b.until || "z"));
  if (!inv.length)
    return (
      <section className="empty">
        <div>
          {[0, 14, 1].map((i) => (
            <Pic key={i} x={p[i]} />
          ))}
        </div>
        <h2>Пока здесь пусто</h2>
        <p>
          Выберите несколько продуктов сразу и проверьте количество перед
          сохранением.
        </p>
        <button onClick={open}>Выбрать продукты</button>
      </section>
    );
  const opts = groups(list),
    current = opts.includes(cat) ? cat : "Все";
  return (
    <>
      <Categories options={opts} category={current} select={C} />
      {!list.length && <p>Ничего не найдено</p>}
      {opts
        .filter((g) => current === "Все" || current === g)
        .map((g) => (
          <section key={g}>
            <h3>{g}</h3>
            <div className="stocks">
              {list
                .filter((x) => x.category === g)
                .map((x) => {
                  const d =
                    (Date.parse(x.until) - Date.parse(today)) / 86400000;
                  return (
                    <div className="stock" key={x.i}>
                      <Pic x={x} />
                      <div className="grow">
                        <b>{x.name}</b>
                        <small>
                          {x.kcal} ккал /{" "}
                          {x.unit === "шт" ? "1 шт" : "100 " + x.unit}
                        </small>
                        <strong>{fmt(x, x.qty)}</strong>
                        <small
                          className={d < 0 ? "red" : d <= 3 ? "amber" : ""}
                        >
                          {!x.until
                            ? "Срок не указан"
                            : (d < 0
                                ? "Просрочено · "
                                : d === 0
                                  ? "Сегодня · "
                                  : "До ") +
                              x.until.split("-").reverse().join(".")}
                        </small>
                      </div>
                      <div className="stocktools">
                        <button
                          className="light"
                          title={"Изменить " + x.name}
                          onClick={() => edit(x.i)}
                        >
                          <Pencil />
                        </button>
                        <button
                          disabled={busy}
                          className="ghost"
                          title={"Удалить " + x.name}
                          onClick={() => {
                            if (
                              confirm(
                                "Убрать «" + x.name + "» из холодильника?",
                              )
                            )
                              save(inv.filter((_, i) => i !== x.i));
                          }}
                        >
                          <Trash2 />
                        </button>
                      </div>
                    </div>
                  );
                })}
            </div>
          </section>
        ))}
    </>
  );
}
export function Exclude({ cfg, p, update }) {
  const [q, Q] = useState("");
  return (
    <details>
      <summary>Что не использовать · {cfg.exclude.length}</summary>
      <input
        placeholder="Найти ингредиент"
        value={q}
        onChange={(e) => Q(e.target.value)}
      />
      <div className="chips exclusions">
        {p
          .map((x, i) => ({ ...x, i }))
          .filter((x) => matches(x, q))
          .sort(
            (a, b) => +cfg.exclude.includes(b.i) - +cfg.exclude.includes(a.i),
          )
          .map(({ i, name }) => (
            <button
              key={i}
              type="button"
              className={cfg.exclude.includes(i) ? "" : "light"}
              onClick={() =>
                update({
                  exclude: cfg.exclude.includes(i)
                    ? cfg.exclude.filter((k) => k !== i)
                    : [...cfg.exclude, i],
                })
              }
            >
              {name}
            </button>
          ))}
      </div>
    </details>
  );
}
