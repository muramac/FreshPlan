import secrets, hashlib, re, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from planner import *
from db import *
from fastapi.exceptions import RequestValidationError
from zoneinfo import ZoneInfo


def today():
    return datetime.now(ZoneInfo("Europe/Moscow")).date()


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="FreshPlan", lifespan=lifespan)
ph = PasswordHasher()


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)


class State(BaseModel):
    before: list[Lot] | None = None
    inventory: list[Lot] = Field(default=[], max_length=500)
    favorites: list[Recipe] = []


class Plan(BaseModel):
    settings: Settings
    fixed: dict[str, Recipe] = {}
    avoid: dict[str, Recipe] = {}


def fail(msg, code=400):
    raise HTTPException(code, msg)


@app.exception_handler(RequestValidationError)
async def validation(req, e):
    return JSONResponse(
        {"detail": "Проверьте заполнение полей, даты и диапазоны значений."}, 422
    )


@app.middleware("http")
async def guard(req: Request, call_next):
    if (
        req.method != "GET"
        and req.headers.get("x-fresh") != "1"
        and req.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return JSONResponse({"detail": "Требуется JSON"}, 403)
    if os.getenv("MOBILE_ONLY") == "1":
        if req.url.path != "/api/link" and (
            not req.headers.get("authorization", "").startswith("Bearer ")
            or req.url.path in ("/api/pair", "/api/unpair")
            or not req.url.path.startswith("/api/")
            or req.url.path.startswith("/api/auth/")
        ):
            return JSONResponse({"detail": "Подключите телефон"}, 403)
    res = await call_next(req)
    if req.url.path.startswith("/api/"):
        res.headers["Cache-Control"] = "no-store"
    return res


def session():
    with Session(engine, expire_on_commit=False) as db:
        yield db


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(req: Request, db=Depends(session)):
    bearer = req.headers.get("authorization", "")
    if bearer.startswith("Bearer "):
        token = digest(bearer[7:])
        uid = db.scalar(select(Device.uid).where(Device.token == token))
        if not uid:
            fail("Телефон отвязан", 401)
        u = db.get(User, uid, with_for_update=True)
        d = db.get(Device, uid)
        if not d or d.token != token:
            fail("Телефон отвязан", 401)
        req.state.phone = True
        return u
    token = req.cookies.get("fresh", "")
    if not token:
        fail("Войдите в аккаунт", 401)
    u = db.scalar(select(User).where(User.token == digest(token)).with_for_update())
    if not u:
        fail("Сессия истекла", 401)
    return u


@app.post("/api/auth/{action}")
def auth(action: str, body: Login, res: Response, db=Depends(session)):
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        fail("Проверьте email")
    if action == "register":
        u = User(
            email=email,
            password=ph.hash(body.password),
            state={"inventory": [], "favorites": [], "plan": None},
        )
        db.add(u)
    elif action == "login":
        u = db.scalar(select(User).where(User.email == email))
        try:
            if not u or not ph.verify(u.password, body.password):
                fail("Неверные данные", 401)
        except VerifyMismatchError:
            fail("Неверные данные", 401)
    else:
        fail("Неверный запрос")
    token = secrets.token_urlsafe(32)
    u.token = digest(token)
    try:
        db.commit()
    except IntegrityError:
        fail("Этот email уже зарегистрирован", 409)
    res.set_cookie(
        "fresh",
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("HTTPS") == "1",
    )
    return True


@app.post("/api/logout")
def logout(req: Request, res: Response, u=Depends(current), db=Depends(session)):
    if getattr(req.state, "phone", False):
        db.delete(db.get(Device, u.id))
        db.commit()
        return True
    u.token = None
    db.commit()
    res.delete_cookie("fresh")


@app.post("/api/refresh")
def refresh(u=Depends(current), db=Depends(session)):
    row = db.get(Quote, 2, with_for_update=True)
    if row and now() - row.data["requested"] < 120:
        return {
            "message": "Обновление уже запрошено. Повторить можно через две минуты."
        }
    db.merge(Quote(id=2, data={"requested": now()}))
    db.commit()
    return {
        "message": "Запрос отправлен фоновому сборщику. Результаты появятся автоматически."
    }


@app.get("/api/state")
def get(u=Depends(current), db=Depends(session)):
    d = db.get(Device, u.id)
    m = market()
    state = {**u.state}
    if "kitchen" not in state:
        state["plan"] = None
    if state.get("plan"):
        plan = state["plan"]
        plan["cart"] = cart(
            {x["p"]: x["need"] for x in plan["cart"]["items"]}, m["active"]
        )
    return dict(
        **state,
        linked=bool(d and d.token),
        lan=os.getenv("LAN_IP", ""),
        email=u.email,
        products=[
            {
                **x,
                **{
                    k: v
                    for k, v in m["prices"].get(str(i), {}).items()
                    if k in ("pack", "title", "url", "weight")
                },
            }
            for i, x in enumerate(products)
        ],
        recipes=[
            dict(**r, available=compatible(r, state.get("kitchen"))) for r in recipes
        ],
        today=today(),
        market=m,
    )


@app.put("/api/state")
def update(body: State, u=Depends(current), db=Depends(session)):
    data = body.model_dump(mode="json")
    before = data.pop("before")
    if before is not None and before != u.state["inventory"]:
        fail("Запасы изменились на другом устройстве. Обновите страницу.", 409)
    changed = data["inventory"] != u.state["inventory"]
    u.state = {**u.state, **data, "dirty": changed or u.state.get("dirty", False)}
    db.commit()


@app.put("/api/disliked/{idx}")
def dislike(idx: Recipe, hidden: bool, u=Depends(current), db=Depends(session)):
    dishes = set(u.state.get("disliked", []))
    if hidden:
        dishes.add(idx)
    else:
        dishes.discard(idx)
    u.state = {**u.state, "disliked": sorted(dishes)}
    db.commit()
    return sorted(dishes)


@app.put("/api/kitchen")
def kitchen(body: Kitchen, u=Depends(current), db=Depends(session)):
    selected = sorted(set(body.equipment))
    if selected != u.state.get("kitchen"):
        u.state = {**u.state, "kitchen": selected, "plan": None, "dirty": False}
        db.commit()
    return selected


@app.post("/api/plan")
def generate(body: Plan, u=Depends(current), db=Depends(session)):
    if "kitchen" not in u.state:
        fail("Выберите технику на кухне")
    if body.settings.start < today():
        fail("Выберите сегодняшнюю или будущую дату")
    if body.settings.start.year > 2100:
        fail("Проверьте год")
    reserved = body.fixed.copy()
    if body.avoid:
        old = u.state.get("plan")
        if not old or old["settings"] != body.settings.model_dump(mode="json"):
            fail("Сначала обновите меню")
        reserved.update(
            {
                x["key"]: x["id"]
                for x in old["rows"]
                if x["id"] is not None and x["key"] not in body.avoid
            }
        )
    try:
        plan = schedule(
            body.settings,
            State(**u.state).inventory,
            market()["active"],
            reserved,
            body.avoid,
            kitchen=u.state["kitchen"],
            disliked=set(u.state.get("disliked", [])) - set(reserved.values()),
        )
    except ValueError as e:
        fail(str(e))
    for key in body.avoid:
        if not any(r["key"] == key and r["id"] is not None for r in plan["rows"]):
            fail("Замены с такими ограничениями нет. Предыдущий план сохранён.")
    plan.update(settings=body.settings.model_dump(mode="json"), fixed=body.fixed)
    u.state = {**u.state, "plan": plan, "dirty": False}
    db.commit()
    return plan


@app.post("/api/cook/{idx}")
def cook(
    idx: int,
    people: int = 1,
    target: int | None = None,
    u=Depends(current),
    db=Depends(session),
):
    if target is not None and not 1500 <= target <= 4500:
        fail("Проверьте калорийность")
    if not 0 <= idx < len(recipes) or not 1 <= people <= 24:
        fail("Проверьте блюдо или порции")
    left, missing, _, _ = allocate(
        lots(State(**u.state).inventory), portion(recipes[idx], target), people, today()
    )
    if missing:
        fail("В холодильнике недостаточно ингредиентов")
    u.state = {
        **u.state,
        "inventory": [
            dict(p=p, until=None if end == date.max else end.isoformat(), qty=n)
            for p, end, n in left
            if n
        ],
        "dirty": True,
    }
    db.commit()


class Pair(BaseModel):
    host: str = Field(max_length=15)


@app.post("/api/pair")
def pairing(body: Pair, u=Depends(current), db=Depends(session)):
    import ipaddress, io, qrcode, base64, ssl

    try:
        ip = ipaddress.IPv4Address(body.host)
        if not any(
            ip in ipaddress.ip_network(n)
            for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            raise ValueError()
    except ValueError:
        fail("Введите локальный IPv4 ноутбука из ipconfig")
    path = Path(os.getenv("PAIR_PATH", "/pair")) / "server.pem"
    if not path.exists():
        fail("Запустите контейнер mobile на ноутбуке")
    pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(path.read_text())).hexdigest()
    d = db.get(Device, u.id) or Device(uid=u.id)
    if d.token:
        fail("Сначала отвяжите текущий телефон")
    key = secrets.token_urlsafe(24)
    d.code = digest(key)
    d.until = now() + 300
    db.add(d)
    db.commit()
    data = f"FP1|{ip}|{pin}|{key}"
    buf = io.BytesIO()
    qrcode.make(data).save(buf, format="PNG")
    return {"png": base64.b64encode(buf.getvalue()).decode(), "code": data}


@app.post("/api/unpair")
def unpair(u=Depends(current), db=Depends(session)):
    d = db.get(Device, u.id)
    if d:
        db.delete(d)
    db.commit()
    return True


class Link(Login):
    code: str = Field(max_length=60)


@app.post("/api/link")
def link(body: Link, db=Depends(session)):
    uid = db.scalar(select(Device.uid).where(Device.code == digest(body.code)))
    if not uid:
        fail("QR-код недействителен. Создайте новый", 401)
    u = db.get(User, uid, with_for_update=True)
    d = db.get(Device, uid, with_for_update=True)
    if not d or d.code != digest(body.code) or d.until <= now() or d.token:
        fail("Создайте новый QR-код", 401)
    try:
        if u.email != body.email.strip().lower() or not ph.verify(
            u.password, body.password
        ):
            fail("Проверьте аккаунт и пароль", 401)
    except VerifyMismatchError:
        fail("Проверьте аккаунт и пароль", 401)
    token = secrets.token_urlsafe(40)
    d.code = None
    d.token = digest(token)
    d.linked = now()
    db.commit()
    return {"token": token}


class Photo(BaseModel):
    image: str = Field(max_length=4200000)


@app.post("/api/scan")
def scan(body: Photo, req: Request, u=Depends(current), db=Depends(session)):
    if not getattr(req.state, "phone", False):
        fail("Нужен подключённый телефон", 403)
    db.commit()
    from vision import analyze

    return analyze(body.image)


class Accept(BaseModel):
    before: list[Lot]
    added: list[Lot] = Field(min_length=1, max_length=35)


@app.post("/api/accept")
def accept(body: Accept, u=Depends(current), db=Depends(session)):
    if body.model_dump(mode="json")["before"] != u.state["inventory"]:
        fail("Запасы изменились. Обновите холодильник и повторите анализ.", 409)
    inventory = u.state["inventory"] + body.model_dump(mode="json")["added"]
    if len(inventory) > 500:
        fail("Достигнут лимит партий")
    u.state = {**u.state, "inventory": inventory, "dirty": True}
    db.commit()
    return True


if (root / "dist").is_dir():
    app.mount("/", StaticFiles(directory=root / "dist", html=True))
