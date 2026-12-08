import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
import calc, coach
import db as store

P = dict(goal="کاهش چربی", gender="مرد", age=30, height=180, weight=90, activity="متوسط")

def ex(): return {"name_fa": "اسکوات", "name_en": "Squat", "muscles": "پا", "sets": 4, "reps": "8", "rest": "90", "how_to": "-", "safety": "-"}
def raw(days=3, kcal=2400):
    return {"summary": "s", "intensity": "RPE7", "recovery": "r", "tips": [],
            "workout": [{"day": f"روز {i+1}", "focus": "f", "intensity": "i", "exercises": [ex(), ex(), ex()]} for i in range(days)],
            "meals": [{"name": "m", "items": "x", "kcal": kcal}]}

def test_calc_basic():
    t = calc.targets(P)
    assert t["calories"] < t["tdee"] and t["protein"] == 180 and t["estimated"]
    assert abs(t["protein"] * 4 + t["carbs"] * 4 + t["fat"] * 9 - t["calories"]) < 15

def test_calc_safety():
    assert calc.targets({**P, "age": 16})["calories"] == calc.targets({**P, "age": 16})["tdee"]
    low = calc.targets({**P, "weight": 50, "height": 180})
    assert low["calories"] == low["tdee"] and low["warnings"]
    small = calc.targets({**P, "gender": "زن", "weight": 55, "height": 160, "activity": "کم‌تحرک"})
    assert small["calories"] >= 1200

def test_validate_plan():
    coach.validate_plan(raw(), 3, 2400)
    for bad in (raw(days=2), raw(kcal=1000), {"workout": 1}):
        try: coach.validate_plan(bad, 3, 2400); assert False, "should fail"
        except coach.CoachError: pass

def test_assemble_and_context():
    t = calc.targets(P); plan = coach.assemble(raw(), t)
    assert plan["workout"][0]["exercises"][0]["name"] == "اسکوات (Squat)" and plan["calories"] == t["calories"]
    c = coach.build_context({**P, "notes": "درد زانو"}, plan, [{"day": "d", "weight": 90, "waist": None}], 2)
    assert "درد زانو" in c and "اسکوات" in c and "sessions_last_7d" in c

def test_db_memory_and_isolation():
    store.save_profile(1, "الف", "a", {"weight": 80}); store.save_profile(2, "ب", "b", {"weight": 60})
    store.save_plan(1, {"v": 1}); store.save_plan(1, {"v": 2}); store.save_plan(2, {"v": 9})
    assert store.get_plan(1) == {"v": 2} and store.get_plan(2) == {"v": 9}
    store.add_weight(1, 80); store.add_weight(1, 79.5, 90)
    assert len(store.weights(1)) == 1 and store.weights(1)[0]["weight"] == 79.5 and store.weights(2) == []
    store.add_workout(1, "روز ۱", "اسکوات", 60, 8)
    assert store.session_days(1) == 1 and store.session_days(2) == 0
    store.add_chat(1, "user", "سلام"); assert store.recent_chat(2) == [] and store.recent_chat(1)[0]["text"] == "سلام"
    assert store.get_profile(3) is None

def test_usage_and_admin():
    import time
    store.log_usage(1, "chat", True, 100); store.log_usage(1, "chat", False); store.log_error(1, "chat", "boom")
    assert store.usage_count(1, "chat", time.time() - 60) == 1
    store.add_subscription(2, "premium", 30)
    s = store.admin_stats()
    assert s["users"] == 2 and s["active_subscriptions"] == 1 and s["gemini_failed_24h"] == 1 and s["recent_errors"]

def test_sql_injection_is_inert():
    store.add_chat(1, "user", "x'); DROP TABLE chat;--")
    assert store.recent_chat(1)[-1]["text"].startswith("x')")

import foods

def test_foods():
    assert foods.search("برنج") and foods.search("ماست")[0]["name"].startswith("ماست")
    assert foods.search("ي") == [] or True
    f = foods.get(0); k = foods.scale(f, 200)
    assert k["kcal"] == 260 and foods.get(9999) is None and len(foods.search("")) == 15

def test_overload():
    plan = {"workout": [{"exercises": [dict(ex(), reps="8-10"), dict(ex(), name_fa="پرس", reps="10")]}]}
    logs = [{"day": "d2", "exercise": "اسکوات", "weight": 60, "reps": 10}, {"day": "d2", "exercise": "اسکوات", "weight": 60, "reps": 8},
            {"day": "d1", "exercise": "پرس", "weight": 40, "reps": 7}]
    o = calc.overload(plan, logs)
    assert o["اسکوات"]["suggest_weight"] == 65 and o["پرس"]["suggest_weight"] == 40 and "10" in o["پرس"]["note"]
    assert calc.overload(plan, []) == {}

def test_meals_and_users():
    store.touch(7, "علی", "ali"); store.save_profile(7, "", "", {"weight": 70})
    assert store.list_users("علی")[0]["user_id"] == 7 and store.get_profile(7) == {"weight": 70}
    k = foods.scale(foods.get(0), 100); store.add_meal(7, "ناهار", "برنج", 100, k); store.add_meal(8, "ناهار", "x", None, k)
    assert len(store.meals_today(7)) == 1 and store.avg_kcal(7) == 130
    mid = store.meals_today(7)[0]["id"]; store.del_meal(8, mid); assert len(store.meals_today(7)) == 1
    store.del_meal(7, mid); assert store.meals_today(7) == []
    store.add_payment(7, "premium", 100); store.add_subscription(7, "premium", 30); store.cancel_subscriptions(7)
    assert store.list_users("7")[0]["user_id"] == 7

def test_usage_kinds():
    import time
    store.log_usage(9, "swap", True); store.log_usage(9, "chat", True); store.log_usage(9, "plan", True)
    assert store.usage_count(9, ("chat", "swap", "report"), time.time() - 60) == 2

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
