from datetime import date, timedelta
from pathlib import Path
import json
from collections import Counter
from typing import Literal, Annotated
from pydantic import BaseModel, Field, model_validator

root = Path(__file__).parent
products = json.loads((root / "products.json").read_text())
recipes = []
for line in (root / "recipes.txt").read_text().splitlines():
    name, slots, times, items, steps, method, side, group = line.split("|")
    active, total = map(int, times.split())
    amounts = {int(k): int(v) for k, v in (x.split(":") for x in items.split())}
    kcal = round(
        sum(
            products[k]["kcal"] * n / (1 if products[k]["unit"] == "шт" else 100)
            for k, n in amounts.items()
        )
    )
    recipes.append(
        dict(
            name=name,
            vegan=150 <= len(recipes) < 186,
            slots=slots,
            active=active,
            total=total,
            items=amounts,
            kcal=kcal,
            group=group,
            side=side,
            method=method,
            image=f"/photos/dishes{len(recipes)}.webp",
            steps=steps,
        )
    )
Product = Annotated[int, Field(ge=0, lt=len(products))]
Recipe = Annotated[int, Field(ge=0, lt=len(recipes))]


class Lot(BaseModel):
    p: Product
    qty: int = Field(gt=0, le=1000000)
    until: date | None = None


class Settings(BaseModel):
    target: int | None = Field(default=None, ge=1500, le=4500)
    vegan: bool = False
    slimming: bool = False
    start: date
    days: int = Field(7, ge=1, le=7)
    people: int = Field(1, ge=1, le=12)
    slots: list[Literal["з", "о", "у"]] = Field(
        default=["з", "о", "у"], min_length=1, max_length=3
    )
    minutes: list[Annotated[int, Field(ge=0, le=1440)]] = Field(
        default=[45] * 7, min_length=7, max_length=7
    )
    mode: Literal["balance", "quick", "save", "home", "expiry", "vary"] = "balance"
    clock: Literal["active", "total"] = "active"
    repeat: int = Field(2, ge=1, le=21)
    ahead: bool = False
    skip: list[Annotated[str, Field(pattern=r"^[0-6][зоу]$")]] = Field(
        default=[], max_length=21
    )
    exclude: list[Product] = []
    budget: int | None = Field(None, ge=0, le=1000000)

    @model_validator(mode="after")
    def check(self):
        if self.slimming and self.target is None:
            raise ValueError("Укажите свою цель в ккал")
        if len(set(self.slots)) != len(self.slots):
            raise ValueError("Повтор приёма пищи")
        return self


weights = {
    "balance": (0.25, 0.2, 0.2, 0.2, 0.15),
    "quick": (0.15, 0.1, 0.55, 0.1, 0.1),
    "save": (0.25, 0.1, 0.1, 0.5, 0.05),
    "expiry": (0.25, 0.5, 0.1, 0.1, 0.05),
    "vary": (0.15, 0.1, 0.1, 0.1, 0.55),
    "home": (0.35, 0.25, 0.2, 0, 0.2),
}


def allocate(stock, recipe, people, day):
    # Each lot is consumed independently, starting with the closest expiry.
    left = stock.copy()
    need = {}
    soon = []
    coverage = 0
    for p, qty in recipe["items"].items():
        missing = qty * people
        for i, (product, end, available) in enumerate(stock):
            if product != p or end < day or not available:
                continue
            n = min(missing, available)
            if end <= day + timedelta(days=3) and p not in soon:
                soon.append(p)
            left[i] = (p, end, available - n)
            missing -= n
            if not missing:
                break
        coverage += 1 - missing / (qty * people)
        if missing:
            need[p] = missing
    return left, need, soon, coverage / len(recipe["items"])


def lots(inventory):
    return sorted(
        ((x.p, x.until or date.max, x.qty) for x in inventory), key=lambda x: x[1]
    )


def cart(needs, prices):
    items = []
    for p, n in needs.items():
        prod = products[p]
        offer = getattr(prices, "offers", {}).get(str(p), {})
        size = offer.get("pack", prod["pack"])
        bought = (
            n
            if offer.get("weight", prod["weight"])
            else ((n + size - 1) // size) * size
        )
        cost = (prices[p] * bought + size - 1) // size if p in prices else None
        items.append(
            dict(
                p=p,
                need=n,
                buy=bought,
                cost=cost,
                estimate=cost is not None and offer.get("source") != "local",
            )
        )
    return dict(
        items=items,
        known=sum(x["cost"] or 0 for x in items),
        estimated=any(x["estimate"] for x in items),
        unknown=sum(x["cost"] is None for x in items),
    )


class Kitchen(BaseModel):
    equipment: list[Literal["stove", "oven", "air"]] = Field(max_length=3)


def compatible(r, kitchen):
    if kitchen is None:
        return True
    bake = "oven" in kitchen or "air" in kitchen
    stove = "stove" in kitchen
    return {"cold": True, "stove": stove, "bake": bake, "both": stove and bake}[
        r["method"]
    ]


def portion(r, target):
    if target is None:
        return r
    goal = target * (0.28 if r["slots"] == "з" or r["slots"] == "зоу" else 0.36)

    def energy(k, n):
        return products[k]["kcal"] * n / (1 if products[k]["unit"] == "шт" else 100)

    eggs = {
        k: max(1, round(n * goal / r["kcal"]))
        for k, n in r["items"].items()
        if products[k]["unit"] == "шт"
    }
    other = {k: n for k, n in r["items"].items() if k not in eggs}
    ratio = (goal - sum(energy(k, v) for k, v in eggs.items())) / sum(
        energy(k, v) for k, v in other.items()
    )
    amounts = {
        k: eggs[k] if k in eggs else max(1, round(n * ratio))
        for k, n in r["items"].items()
    }
    kcal = round(sum(energy(k, n) for k, n in amounts.items()))
    return dict(r, items=amounts, kcal=kcal)


def schedule(s, inventory, prices, fixed=None, avoid=None, kitchen=None, disliked=()):
    fixed = fixed or {}
    avoid = avoid or {}
    stock = lots(inventory)
    used = Counter()
    needs = Counter()
    times = [0] * 7
    rows = [
        dict(day=d, key=f"{d}{k}", slot=k, id=None, skipped=True)
        for d in range(s.days)
        for k in s.slots
        if f"{d}{k}" in s.skip
    ]
    selected = [portion(r, s.target) for r in recipes]
    if s.target:
        for r in selected:
            if "з" in r["slots"]:
                r["slots"] = "з"
    eligible = [
        (i, r)
        for i, r in enumerate(selected)
        if (not s.vegan or r["vegan"])
        and i not in disliked
        and compatible(r, kitchen)
        and not set(s.exclude).intersection(r["items"])
    ]
    slots = [(d, k, f"{d}{k}") for d in range(s.days) for k in "зоу" if k in s.slots]
    if set(fixed) - {key for _, _, key in slots}:
        raise ValueError("Закреплённое блюдо вне периода")
    slots = [x for x in slots if x[2] not in s.skip]
    if set(fixed).intersection(s.skip):
        raise ValueError("Открепите блюдо перед пропуском")
    # Reserve locked meals first. Earlier expiring lots unusable on the locked day remain free.
    for d, k, key in sorted(slots, key=lambda x: x[2] not in fixed):
        day = s.start + timedelta(days=d)
        best = None
        before = cart(needs, prices)
        # Leave time for the rest of the day when a full menu is possible.
        reserve = 0
        if key not in fixed:
            for later in "зоу"["зоу".index(k) + 1 :]:
                if (
                    later in s.slots
                    and f"{d}{later}" not in fixed
                    and f"{d}{later}" not in s.skip
                ):
                    reserve += min(
                        (
                            r[s.clock]
                            for i, r in eligible
                            if later in r["slots"] and used[i] < s.repeat
                        ),
                        default=0,
                    )
        today_ids = [x["id"] for x in rows if x["day"] == d and x["id"] is not None]
        for i, r in eligible:
            if k not in r["slots"] or used[i] >= s.repeat or i == avoid.get(key):
                continue
            if key in fixed and fixed[key] != i:
                continue
            # Extra portions of an eligible dish may be prepared the previous day.
            batch = (
                s.ahead
                and d > 0
                and i
                in {
                    6,
                    17,
                    18,
                    20,
                    22,
                    23,
                    24,
                    25,
                    26,
                    28,
                    30,
                    31,
                    34,
                    35,
                    36,
                    38,
                    40,
                    41,
                    43,
                    47,
                }
                and any(
                    x["key"] == f"{d - 1}{k}" and x["id"] == i and not x.get("batch")
                    for x in rows
                )
            )
            t = 0 if batch else r[s.clock]
            if times[d] + t > s.minutes[d]:
                continue
            left, missing, soon, a = allocate(
                stock, r, s.people, day - timedelta(days=int(batch))
            )
            if missing and s.mode == "home":
                continue
            required = needs + Counter(missing)
            bill = cart(required, prices)
            if (s.budget is not None or s.mode == "save") and bill["unknown"]:
                continue
            if s.budget is not None and bill["known"] > s.budget * 100:
                continue
            extra = bill["known"] - before["known"]
            scores = (
                a,
                len(soon) / len(r["items"]),
                1 - t / max(1, s.minutes[d]),
                0 if any(p not in prices for p in missing) else 10000 / (10000 + extra),
                1 / (1 + used[i]),
            )
            score = sum(x * y for x, y in zip(scores, weights[s.mode])) + (
                0.32 if batch else 0
            )
            if times[d] + t + reserve > s.minutes[d]:
                score -= 2
            if i in today_ids:
                score -= 1
            if k != "з" and "з" in r["slots"]:
                score -= 0.5
            if r["side"] and any(recipes[j]["side"] == r["side"] for j in today_ids):
                score -= 0.5
            if s.mode not in ["quick", "home"]:
                if k != "з" and r["group"] == "main":
                    score += 0.08
                if k == "о" and r["group"] == "soup":
                    score += 0.075
                if r["method"] == "cold" and k != "з":
                    score -= 0.055
                if any(x["id"] == i and x["day"] == d - 1 for x in rows) and not batch:
                    score -= 0.10
            if s.slimming:
                # Favor vegetables, legumes and lower energy density at the same calorie goal.
                plants = sum(
                    n
                    for p, n in r["items"].items()
                    if p in {13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 26, 292, 232}
                    or 63 <= p <= 137
                    or 198 <= p <= 202
                )
                score += 0.19 * min(1, plants / 250) + 0.09 * min(
                    1, sum(r["items"].values()) / r["kcal"] * 1.6
                )
            if best is None or score > best[0]:
                best = (
                    score,
                    i,
                    left,
                    required,
                    dict(
                        id=i,
                        kcal=r["kcal"],
                        items=r["items"],
                        batch=batch,
                        minutes=t,
                        match=round(a * 100),
                        soon=soon,
                        missing=missing,
                    ),
                )
        row = dict(day=d, key=key, slot=k, id=None)
        if best:
            _, i, stock, needs, info = best
            row.update(info)
            used[i] += 1
            times[d] += info["minutes"]
        elif key in fixed:
            raise ValueError(
                "Закреплённое блюдо не укладывается в ограничения. Снимите закрепление или измените параметры."
            )
        rows.append(row)
    for row in rows:
        if row.get("batch"):
            next(
                prev
                for prev in rows
                if prev["key"] == str(row["day"] - 1) + row["slot"]
            )["double"] = True
    days = []
    for d in range(s.days):
        meals = [x for x in rows if x["day"] == d and x["id"] is not None]
        energy = sum(r["kcal"] for r in meals)
        complete = len(meals) == 3
        days.append(
            dict(
                kcal=energy,
                complete=complete,
                met=complete
                and (
                    abs(energy - s.target) <= s.target * 0.03
                    if s.target
                    else 2500 <= energy <= 3000
                ),
            )
        )
    return dict(
        days=days,
        rows=sorted(rows, key=lambda x: (x["day"], "зоу".index(x["slot"]))),
        times=times,
        cart=cart(needs, prices),
    )
