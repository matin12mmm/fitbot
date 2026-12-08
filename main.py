import asyncio, collections, hashlib, hmac, json, os, sqlite3, time
from contextlib import asynccontextmanager, contextmanager
from urllib.parse import parse_qsl

import httpx
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()
import calc, coach, foods
import db as store
BOT_TOKEN = os.environ["BOT_TOKEN"]
GEMINI_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
WEBAPP_URL = os.environ["WEBAPP_URL"]  # public https URL of this server
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
FREE_PLANS = int(os.getenv("FREE_PLANS", "1"))
PAYMENT_URL = os.getenv("PAYMENT_URL", "")  # payment page / support chat link
DB = os.getenv("DB_PATH", "fitbot.db")


# ---------- database ----------
def db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, free_used INTEGER DEFAULT 0, premium_until INTEGER DEFAULT 0)")
    return con


def user_status(uid: int):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
        used, until = con.execute("SELECT free_used, premium_until FROM users WHERE id=?", (uid,)).fetchone()
    premium = until > time.time()
    return {"premium": premium, "until": until, "free_left": max(0, FREE_PLANS - used), "payment_url": PAYMENT_URL}


def count_free(uid: int):
    with db() as con:
        con.execute("UPDATE users SET free_used=free_used+1 WHERE id=?", (uid,))


def grant(uid: int, days: int):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
        until = con.execute("SELECT premium_until FROM users WHERE id=?", (uid,)).fetchone()[0]
        until = max(until, int(time.time())) + days * 86400
        con.execute("UPDATE users SET premium_until=? WHERE id=?", (until, uid))
    store.add_subscription(uid, "premium", days)


# ---------- telegram initData validation ----------
def verify_init_data(init_data: str) -> int:
    try:
        data = dict(parse_qsl(init_data, strict_parsing=True))
        got = data.pop("hash")
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        ok = hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got)
        if not ok or time.time() - int(data["auth_date"]) > 86400:
            raise ValueError
        return int(json.loads(data["user"])["id"])
    except Exception:
        raise HTTPException(401, "دسترسی نامعتبر؛ برنامه را از داخل ربات باز کنید.")


# ---------- gemini ----------
class Profile(BaseModel):
    goal: str = Field(max_length=40)
    gender: str = Field(max_length=10)
    age: int = Field(ge=14, le=90)
    height: int = Field(ge=120, le=230)
    weight: int = Field(ge=30, le=250)
    level: str = Field(max_length=20)
    days: int = Field(ge=2, le=6)
    place: str = Field(max_length=30)
    meals: int = Field(ge=3, le=6)
    target_weight: int | None = Field(None, ge=30, le=250)
    session_min: int = Field(60, ge=20, le=180)
    equipment: str = Field("", max_length=200)
    history: str = Field("", max_length=200)
    activity: str = Field("متوسط", max_length=30)
    sleep: str = Field("", max_length=30)
    diet: str = Field("معمولی", max_length=30)
    budget: str = Field("", max_length=30)
    likes: str = Field("", max_length=200)
    dislikes: str = Field("", max_length=200)
    allergies: str = Field("", max_length=200)
    notes: str = Field("", max_length=300)


# ---------- api ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(dp.start_polling(bot))
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/api/me")
async def me(x_init_data: str = Header("")):
    uid = verify_init_data(x_init_data)
    u = tg_user(x_init_data)
    store.touch(uid, u.get("first_name", ""), u.get("username", ""))
    pay = {"card": os.getenv("CARD_NUMBER", ""), "holder": os.getenv("CARD_HOLDER", ""), "price": os.getenv("PRICE_TEXT", ""),
           "admin": os.getenv("ADMIN_USERNAME", "").lstrip("@")}
    return {**user_status(uid), "profile": store.get_profile(uid), "plan": store.get_plan(uid),
            "is_admin": bool(ADMIN_ID) and uid == ADMIN_ID, "pay": pay}


# ---------- v2 api: auth, rate limit, memory, coach, progress, admin ----------
_hits = collections.defaultdict(collections.deque)
_busy = set()


def auth(x_init_data: str = Header("")) -> int:
    uid = verify_init_data(x_init_data)
    q, now = _hits[uid], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 30:
        raise HTTPException(429, "درخواست‌ها زیاد است؛ کمی صبر کنید.")
    q.append(now)
    return uid


def tg_user(init_data: str) -> dict:
    try:
        return json.loads(dict(parse_qsl(init_data))["user"])
    except Exception:
        return {}


@app.post("/api/plan")
async def plan(p: Profile, uid: int = Depends(auth), x_init_data: str = Header("")):
    st = user_status(uid)
    if not st["premium"] and st["free_left"] <= 0:
        raise HTTPException(402, "سهمیه رایگان شما تمام شده است.")
    if uid in _busy:
        raise HTTPException(429, "درخواست قبلی هنوز در حال پردازش است.")
    _busy.add(uid)
    try:
        d = p.model_dump()
        d["target_weight"] = d["target_weight"] or d["weight"]
        t = calc.targets(d)
        try:
            raw, tokens = await coach.generate_plan(d, t)
        except coach.CoachError as e:
            store.log_usage(uid, "plan", False)
            store.log_error(uid, "plan", str(e))
            raise HTTPException(502, str(e))
        result = coach.assemble(raw, t)
        u = tg_user(x_init_data)
        store.save_profile(uid, u.get("first_name", ""), u.get("username", ""), d)
        store.save_plan(uid, result)
        store.add_weight(uid, d["weight"])
        store.log_usage(uid, "plan", True, tokens)
        if not st["premium"]:
            count_free(uid)
        return {"plan": result, "status": user_status(uid)}
    finally:
        _busy.discard(uid)


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=600)


@app.post("/api/chat")
async def chat(m: Chat, uid: int = Depends(auth)):
    prof = store.get_profile(uid)
    if not prof:
        raise HTTPException(409, "ابتدا برنامه خودت را بساز.")
    st = user_status(uid)
    if store.usage_count(uid, ("chat", "swap", "report"), time.time() - 86400) >= (100 if st["premium"] else 5):
        raise HTTPException(402, "سهمیه مربی برای امروز تمام شده است.")
    if uid in _busy:
        raise HTTPException(429, "درخواست قبلی هنوز در حال پردازش است.")
    _busy.add(uid)
    try:
        ctx = coach.build_context(prof, store.get_plan(uid), store.weights(uid, 6), store.session_days(uid, 7))
        try:
            reply, nw, tokens = await coach.chat(ctx, store.recent_chat(uid, 6), m.message)
        except coach.CoachError as e:
            store.log_usage(uid, "chat", False)
            store.log_error(uid, "chat", str(e))
            raise HTTPException(502, str(e))
        if nw:
            store.add_weight(uid, nw)
            store.save_profile(uid, "", "", {**prof, "weight": round(nw)})
        store.add_chat(uid, "user", m.message)
        store.add_chat(uid, "coach", reply)
        store.log_usage(uid, "chat", True, tokens)
        return {"reply": reply}
    finally:
        _busy.discard(uid)


class WeightIn(BaseModel):
    weight: float = Field(ge=30, le=250)
    waist: float | None = Field(None, ge=40, le=200)


@app.post("/api/weight")
async def add_weight(w: WeightIn, uid: int = Depends(auth)):
    store.add_weight(uid, w.weight, w.waist)
    prof = store.get_profile(uid)
    if prof and prof.get("age"):
        store.save_profile(uid, "", "", {**prof, "weight": round(w.weight)})
    return {"ok": True}


class WorkoutIn(BaseModel):
    plan_day: str = Field(max_length=40)
    exercise: str = Field(max_length=80)
    weight: float = Field(0, ge=0, le=500)
    reps: int = Field(ge=0, le=200)


@app.post("/api/workout-log")
async def workout_log(w: WorkoutIn, uid: int = Depends(auth)):
    store.add_workout(uid, w.plan_day, w.exercise, w.weight, w.reps)
    return {"ok": True}


@app.get("/api/progress")
async def progress(uid: int = Depends(auth)):
    prof = store.get_profile(uid) or {}
    return {"weights": store.weights(uid, 90), "sessions_7d": store.session_days(uid, 7), "planned_days": prof.get("days")}


@app.get("/api/admin/stats")
async def admin_stats(uid: int = Depends(auth)):
    if not ADMIN_ID or uid != ADMIN_ID:
        raise HTTPException(403, "دسترسی ندارید.")
    return store.admin_stats()


# ---------- v3 api: nutrition, overload, swap, adjust, report, admin ----------
@contextmanager
def busy(uid):
    if uid in _busy:
        raise HTTPException(429, "درخواست قبلی هنوز در حال پردازش است.")
    _busy.add(uid)
    try:
        yield
    finally:
        _busy.discard(uid)


def need_plan(uid):
    prof, plan = store.get_profile(uid), store.get_plan(uid)
    if not prof or not plan:
        raise HTTPException(409, "ابتدا برنامه خودت را بساز.")
    return prof, plan


def quota(uid, st):
    if store.usage_count(uid, ("chat", "swap", "report"), time.time() - 86400) >= (100 if st["premium"] else 5):
        raise HTTPException(402, "سهمیه مربی برای امروز تمام شده است.")


def premium_only(st):
    if not st["premium"]:
        raise HTTPException(402, "این قابلیت مخصوص اشتراک ویژه است.")


def admin_only(uid):
    if not ADMIN_ID or uid != ADMIN_ID:
        raise HTTPException(403, "دسترسی ندارید.")


async def ai(uid, kind, coro):
    try:
        out, tokens = await coro
    except coach.CoachError as e:
        store.log_usage(uid, kind, False)
        store.log_error(uid, kind, str(e))
        raise HTTPException(502, str(e))
    store.log_usage(uid, kind, True, tokens)
    return out


def ctx_for(uid, prof, plan):
    return coach.build_context(prof, plan, store.weights(uid, 6), store.session_days(uid, 7))


@app.get("/api/chat-history")
async def chat_history(uid: int = Depends(auth)):
    return store.recent_chat(uid, 20)


class SwapIn(BaseModel):
    day: int = Field(ge=0, le=6)
    index: int = Field(ge=0, le=15)


@app.post("/api/swap")
async def swap(s: SwapIn, uid: int = Depends(auth)):
    prof, plan = need_plan(uid)
    quota(uid, user_status(uid))
    try:
        day = plan["workout"][s.day]
        old = day["exercises"][s.index]
    except IndexError:
        raise HTTPException(404, "حرکت پیدا نشد.")
    with busy(uid):
        new = await ai(uid, "swap", coach.swap_exercise(ctx_for(uid, prof, plan), day["focus"], old))
    new["name"] = f"{new['name_fa']} ({new['name_en']})"
    day["exercises"][s.index] = new
    store.save_plan(uid, plan)
    return {"plan": plan}


class AdjustIn(BaseModel):
    request: str = Field(min_length=3, max_length=300)


@app.post("/api/adjust")
async def adjust(a: AdjustIn, uid: int = Depends(auth)):
    prof, plan = need_plan(uid)
    premium_only(user_status(uid))
    t = calc.targets(prof)
    with busy(uid):
        raw = await ai(uid, "adjust", coach.adjust_plan(ctx_for(uid, prof, plan), prof, t, a.request))
    result = coach.assemble(raw, t)
    store.save_plan(uid, result)
    return {"plan": result}


@app.get("/api/overload")
async def overload(uid: int = Depends(auth)):
    plan = store.get_plan(uid)
    return calc.overload(plan, store.recent_logs(uid)) if plan else {}


@app.get("/api/foods")
async def foods_search(q: str = "", uid: int = Depends(auth)):
    return foods.search(q[:40])


class MealIn(BaseModel):
    meal: str = Field(max_length=20)
    food_id: int | None = Field(None, ge=0)
    grams: float = Field(100, gt=0, le=2000)
    name: str | None = Field(None, max_length=60)
    kcal: float | None = Field(None, ge=0, le=5000)
    protein: float = Field(0, ge=0, le=500)
    carbs: float = Field(0, ge=0, le=1000)
    fat: float = Field(0, ge=0, le=500)


@app.post("/api/meal")
async def add_meal(m: MealIn, uid: int = Depends(auth)):
    if m.food_id is not None:
        f = foods.get(m.food_id)
        if not f:
            raise HTTPException(404, "غذا پیدا نشد.")
        k, name, grams = foods.scale(f, m.grams), f[0], m.grams
    elif m.name and m.kcal is not None:
        k, name, grams = {"kcal": m.kcal, "protein": m.protein, "carbs": m.carbs, "fat": m.fat}, m.name, None
    else:
        raise HTTPException(422, "غذا یا مقادیر آن را وارد کنید.")
    store.add_meal(uid, m.meal, name, grams, k)
    return {"ok": True}


@app.delete("/api/meal/{mid}")
async def del_meal(mid: int, uid: int = Depends(auth)):
    store.del_meal(uid, mid)
    return {"ok": True}


@app.get("/api/nutrition")
async def nutrition(uid: int = Depends(auth)):
    plan, rows = store.get_plan(uid), store.meals_today(uid)
    eaten = {k: round(sum(r[k] for r in rows), 1) for k in ("kcal", "protein", "carbs", "fat")}
    target = {"kcal": plan["calories"], **plan["macros"]} if plan else None
    return {"target": target, "eaten": eaten, "entries": rows}


def report_stats(uid):
    prof, plan = store.get_profile(uid) or {}, store.get_plan(uid)
    w, planned, s7 = store.weights(uid, 30), (store.get_profile(uid) or {}).get("days"), store.session_days(uid, 7)
    return {"weight_change": round(w[-1]["weight"] - w[0]["weight"], 1) if len(w) > 1 else None,
            "sessions_7d": s7, "planned_days": planned,
            "adherence_pct": round(100 * min(s7, planned) / planned) if planned else None,
            "avg_kcal_7d": store.avg_kcal(uid, 7), "target_kcal": plan["calories"] if plan else None}


@app.get("/api/report")
async def report(uid: int = Depends(auth)):
    return report_stats(uid)


@app.post("/api/report/ai")
async def report_ai(uid: int = Depends(auth)):
    prof, plan = need_plan(uid)
    st = user_status(uid)
    premium_only(st)
    quota(uid, st)
    ctx = ctx_for(uid, prof, plan) + "\n" + json.dumps(report_stats(uid), ensure_ascii=False)
    with busy(uid):
        return await ai(uid, "report", coach.report(ctx))


def revoke(uid):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
        con.execute("UPDATE users SET premium_until=0 WHERE id=?", (uid,))
    store.cancel_subscriptions(uid)


@app.get("/api/admin/users")
async def admin_users(q: str = "", uid: int = Depends(auth)):
    admin_only(uid)
    return store.list_users(q.strip()[:40])


class GrantIn(BaseModel):
    user_id: int = Field(gt=0)
    days: int = Field(ge=0, le=365)  # 0 = revoke
    amount: int = Field(0, ge=0, le=10**10)


@app.post("/api/admin/grant")
async def admin_grant(g: GrantIn, uid: int = Depends(auth)):
    admin_only(uid)
    if g.days:
        grant(g.user_id, g.days)
        store.add_payment(g.user_id, "premium", g.amount)
        try:
            await bot.send_message(g.user_id, f"اشتراک ویژه شما برای {g.days} روز فعال شد ✅")
        except Exception:
            pass
    else:
        revoke(g.user_id)
    return {"ok": True, **user_status(g.user_id)}


# ---------- bot ----------
bot = Bot(BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="ساخت برنامه من 💪", web_app=WebAppInfo(url=WEBAPP_URL))]])
    await m.answer("سلام! با چند سوال کوتاه، برنامه تمرین و تغذیه مخصوص خودت رو می‌سازم.", reply_markup=kb)


@dp.message(Command("grant"))
async def grant_cmd(m: Message):  # /grant <user_id> <days>  (admin only, for manual activation)
    if m.from_user.id != ADMIN_ID:
        return
    try:
        _, uid, days = m.text.split()
        grant(int(uid), int(days))
        await m.answer("اشتراک فعال شد ✅")
    except Exception:
        await m.answer("فرمت: /grant user_id days")
