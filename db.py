import json, os, sqlite3, time

_ready = set()
SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles(user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, data TEXT, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY, user_id INTEGER, data TEXT, active INTEGER DEFAULT 1, created INTEGER);
CREATE INDEX IF NOT EXISTS i_plans ON plans(user_id, active);
CREATE TABLE IF NOT EXISTS weight_logs(user_id INTEGER, day TEXT, weight REAL, waist REAL, PRIMARY KEY(user_id, day));
CREATE TABLE IF NOT EXISTS workout_logs(id INTEGER PRIMARY KEY, user_id INTEGER, day TEXT, plan_day TEXT, exercise TEXT, weight REAL, reps INTEGER);
CREATE INDEX IF NOT EXISTS i_wl ON workout_logs(user_id, day);
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, user_id INTEGER, role TEXT, text TEXT, ts INTEGER);
CREATE INDEX IF NOT EXISTS i_chat ON chat(user_id, id);
CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, ok INTEGER, tokens INTEGER DEFAULT 0, ts INTEGER);
CREATE INDEX IF NOT EXISTS i_usage ON usage(user_id, kind, ts);
CREATE TABLE IF NOT EXISTS errors(id INTEGER PRIMARY KEY, user_id INTEGER, source TEXT, msg TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS tiers(name TEXT PRIMARY KEY, chat_per_day INTEGER, plans_per_month INTEGER);
INSERT OR IGNORE INTO tiers VALUES('free',5,1),('premium',100,30);
CREATE TABLE IF NOT EXISTS subscriptions(id INTEGER PRIMARY KEY, user_id INTEGER, tier TEXT, start INTEGER, end INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, user_id INTEGER, tier TEXT, amount INTEGER, status TEXT, gateway_ref TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, free_used INTEGER DEFAULT 0, premium_until INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS meal_logs(id INTEGER PRIMARY KEY, user_id INTEGER, day TEXT, meal TEXT, name TEXT, grams REAL, kcal REAL, protein REAL, carbs REAL, fat REAL);
CREATE INDEX IF NOT EXISTS i_meal ON meal_logs(user_id, day);
"""


def conn():
    path = os.getenv("DB_PATH", "fitbot.db")
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    if path not in _ready:
        c.executescript(SCHEMA)
        _ready.add(path)
    return c


def _day(offset=0):
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - offset * 86400))


def save_profile(uid, name, username, data):
    now = int(time.time())
    with conn() as c:
        c.execute(
            "INSERT INTO profiles(user_id,name,username,data,created,updated) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET name=COALESCE(NULLIF(excluded.name,''),profiles.name), username=COALESCE(NULLIF(excluded.username,''),profiles.username), data=excluded.data, updated=excluded.updated",
            (uid, name, username, json.dumps(data, ensure_ascii=False), now, now))


def get_profile(uid):
    with conn() as c:
        r = c.execute("SELECT data FROM profiles WHERE user_id=?", (uid,)).fetchone()
    return json.loads(r["data"]) if r else None


def save_plan(uid, plan):
    with conn() as c:
        c.execute("UPDATE plans SET active=0 WHERE user_id=?", (uid,))
        c.execute("INSERT INTO plans(user_id,data,active,created) VALUES(?,?,1,?)",
                  (uid, json.dumps(plan, ensure_ascii=False), int(time.time())))


def get_plan(uid):
    with conn() as c:
        r = c.execute("SELECT data FROM plans WHERE user_id=? AND active=1 ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    return json.loads(r["data"]) if r else None


def add_weight(uid, weight, waist=None):
    with conn() as c:
        c.execute("INSERT INTO weight_logs VALUES(?,?,?,?) ON CONFLICT(user_id,day) DO UPDATE SET weight=excluded.weight, "
                  "waist=COALESCE(excluded.waist, waist)", (uid, _day(), weight, waist))


def weights(uid, n=60):
    with conn() as c:
        rows = c.execute("SELECT day,weight,waist FROM weight_logs WHERE user_id=? ORDER BY day DESC LIMIT ?", (uid, n)).fetchall()
    return [dict(r) for r in reversed(rows)]


def add_workout(uid, plan_day, exercise, weight, reps):
    with conn() as c:
        c.execute("INSERT INTO workout_logs(user_id,day,plan_day,exercise,weight,reps) VALUES(?,?,?,?,?,?)",
                  (uid, _day(), plan_day, exercise, weight, reps))


def session_days(uid, n=7):
    with conn() as c:
        return c.execute("SELECT COUNT(DISTINCT day) FROM workout_logs WHERE user_id=? AND day>=?", (uid, _day(n - 1))).fetchone()[0]


def add_chat(uid, role, text):
    with conn() as c:
        c.execute("INSERT INTO chat(user_id,role,text,ts) VALUES(?,?,?,?)", (uid, role, text, int(time.time())))


def recent_chat(uid, n=6):
    with conn() as c:
        rows = c.execute("SELECT role,text FROM chat WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, n)).fetchall()
    return [dict(r) for r in reversed(rows)]


def log_usage(uid, kind, ok, tokens=0):
    with conn() as c:
        c.execute("INSERT INTO usage(user_id,kind,ok,tokens,ts) VALUES(?,?,?,?,?)", (uid, kind, int(ok), tokens, int(time.time())))


def usage_count(uid, kinds, since):
    kinds = (kinds,) if isinstance(kinds, str) else tuple(kinds)
    with conn() as c:
        return c.execute(f"SELECT COUNT(*) FROM usage WHERE user_id=? AND ok=1 AND ts>=? AND kind IN ({','.join('?' * len(kinds))})",
                         (uid, int(since), *kinds)).fetchone()[0]


def log_error(uid, source, msg):
    with conn() as c:
        c.execute("INSERT INTO errors(user_id,source,msg,ts) VALUES(?,?,?,?)", (uid, source, msg[:500], int(time.time())))


def add_subscription(uid, tier, days):
    now = int(time.time())
    with conn() as c:
        c.execute("INSERT INTO subscriptions(user_id,tier,start,end,status) VALUES(?,?,?,?,'active')", (uid, tier, now, now + days * 86400))


def admin_stats():
    now, d1, d7 = int(time.time()), int(time.time()) - 86400, int(time.time()) - 7 * 86400
    with conn() as c:
        q = lambda sql, *a: c.execute(sql, a).fetchone()[0]
        return {
            "users": q("SELECT COUNT(*) FROM profiles"),
            "new_7d": q("SELECT COUNT(*) FROM profiles WHERE created>=?", d7),
            "active_7d": q("SELECT COUNT(DISTINCT user_id) FROM usage WHERE ts>=?", d7),
            "gemini_calls_24h": q("SELECT COUNT(*) FROM usage WHERE ts>=?", d1),
            "gemini_failed_24h": q("SELECT COUNT(*) FROM usage WHERE ok=0 AND ts>=?", d1),
            "tokens_7d": q("SELECT COALESCE(SUM(tokens),0) FROM usage WHERE ts>=?", d7),
            "active_subscriptions": q("SELECT COUNT(DISTINCT user_id) FROM subscriptions WHERE status='active' AND end>?", now),
            "recent_errors": [dict(r) for r in c.execute("SELECT source,msg,ts FROM errors ORDER BY id DESC LIMIT 10")],
        }


def touch(uid, name, username):
    now = int(time.time())
    with conn() as c:
        c.execute("INSERT INTO profiles(user_id,name,username,data,created,updated) VALUES(?,?,?,'{}',?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET name=COALESCE(NULLIF(excluded.name,''),profiles.name), "
                  "username=COALESCE(NULLIF(excluded.username,''),profiles.username)", (uid, name, username, now, now))


def add_meal(uid, meal, name, grams, k):
    with conn() as c:
        c.execute("INSERT INTO meal_logs(user_id,day,meal,name,grams,kcal,protein,carbs,fat) VALUES(?,?,?,?,?,?,?,?,?)",
                  (uid, _day(), meal, name, grams, k["kcal"], k["protein"], k["carbs"], k["fat"]))


def meals_today(uid):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT id,meal,name,grams,kcal,protein,carbs,fat FROM meal_logs WHERE user_id=? AND day=? ORDER BY id", (uid, _day()))]


def del_meal(uid, mid):
    with conn() as c:
        c.execute("DELETE FROM meal_logs WHERE id=? AND user_id=?", (mid, uid))


def avg_kcal(uid, n=7):
    with conn() as c:
        r = c.execute("SELECT AVG(s) FROM (SELECT SUM(kcal) s FROM meal_logs WHERE user_id=? AND day>=? GROUP BY day)", (uid, _day(n - 1))).fetchone()[0]
    return round(r) if r else None


def recent_logs(uid, n=200):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT day,exercise,weight,reps FROM workout_logs WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, n))]


def list_users(q=""):
    like = f"%{q}%"
    with conn() as c:
        rows = c.execute(
            "SELECT p.user_id, p.name, p.username, p.created, COALESCE(u.premium_until,0) AS premium_until, "
            "(SELECT MAX(ts) FROM usage WHERE user_id=p.user_id) AS last_active "
            "FROM profiles p LEFT JOIN users u ON u.id=p.user_id "
            "WHERE ?='' OR p.name LIKE ? OR p.username LIKE ? OR CAST(p.user_id AS TEXT)=? ORDER BY p.created DESC LIMIT 50",
            (q, like, like, q)).fetchall()
    return [dict(r) for r in rows]


def add_payment(uid, tier, amount, status="manual", ref="card-to-card"):
    with conn() as c:
        c.execute("INSERT INTO payments(user_id,tier,amount,status,gateway_ref,ts) VALUES(?,?,?,?,?,?)", (uid, tier, amount, status, ref, int(time.time())))


def cancel_subscriptions(uid):
    with conn() as c:
        c.execute("UPDATE subscriptions SET status='canceled' WHERE user_id=? AND status='active'", (uid,))
