import os
from sqlalchemy import create_engine, Column, Integer, String, JSON, select
from sqlalchemy.orm import declarative_base, Session
from datetime import datetime, timezone

engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///fresh.db"), pool_pre_ping=True
)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(254), unique=True, nullable=False)
    password = Column(String, nullable=False)
    state = Column(JSON, nullable=False)
    token = Column(String)


class Quote(Base):
    __tablename__ = "quotes"
    id = Column(Integer, primary_key=True)
    data = Column(JSON, nullable=False)


def now():
    return int(datetime.now(timezone.utc).timestamp())


import json
from pathlib import Path

catalog = json.loads(Path(__file__).with_name("catalog.json").read_text())
snapshot = json.loads(Path(__file__).with_name("reference.json").read_text())
estimates = json.loads(Path(__file__).with_name("estimated_prices.json").read_text())


class PriceMap(dict):
    def __init__(self, offers):
        self.offers = offers
        super().__init__(
            {
                int(p): v["price"]
                for p, v in offers.items()
                if "price" in v and not v.get("error")
            }
        )


def raw(key=1):
    with Session(engine) as db:
        q = db.get(Quote, key)
        return q.data if q else {}


def market():
    data = raw()
    offers = {
        k: dict(price=v, source="estimate", date=estimates["date"])
        for k, v in estimates["prices"].items()
    }
    offers.update({
        str(k): dict(price=v, source="snapshot", date=snapshot["date"])
        for k, v in snapshot["prices"].items()
    })
    offers.update(
        {
            k: dict(**v, source="snapshot", date=catalog["date"])
            for k, v in catalog["offers"].items()
        }
    )
    for k, item in data.get("prices", {}).items():
        if item.get("source") == "shop":
            from zoneinfo import ZoneInfo
            from datetime import date

            if (
                0
                <= (
                    datetime.now(ZoneInfo("Europe/Moscow")).date()
                    - date.fromisoformat(item["date"])
                ).days
                < 7
            ):
                offers[k] = item
        elif item.get("error"):
            if k not in offers:
                offers[k] = item
            else:
                offers[k]["warning"] = item["error"]
        elif now() - item.get("ts", 0) < 21600 and item.get("source") in [
            "public",
            "local",
        ]:
            offers[k] = item
        elif (
            item.get("source") in ["public", "local"]
            and "price" in item
            and now() - item.get("ts", 0) < 7 * 86400
        ):
            offers[k] = {**item, "source": "cache", "origin": item["source"]}
    return dict(
        updated=data.get("updated"),
        status=data.get("status", "Нет связи со сборщиком. Проверьте запуск worker."),
        attempt=data.get("attempt"),
        prices=offers,
        active=PriceMap(offers),
        running=data.get("running", False) and now() - data.get("heartbeat", 0) < 180,
    )


def publish(data):
    with Session(engine) as db:
        db.merge(Quote(id=1, data=data))
        db.commit()


class Device(Base):
    __tablename__ = "devices"
    uid = Column(Integer, primary_key=True)
    code = Column(String, unique=True)
    until = Column(Integer)
    token = Column(String, unique=True)
    linked = Column(Integer)
