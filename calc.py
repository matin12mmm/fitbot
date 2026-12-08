ACTIVITY = {"کم‌تحرک": 1.2, "متوسط": 1.55, "فعال": 1.725}


def targets(p: dict) -> dict:
    """Estimated daily targets. Mifflin-St Jeor BMR x activity, then goal adjustment with safety floors."""
    w, h, age, male = p["weight"], p["height"], p["age"], p["gender"] == "مرد"
    bmr = 10 * w + 6.25 * h - 5 * age + (5 if male else -161)
    tdee = bmr * ACTIVITY.get(p.get("activity", "متوسط"), 1.55)
    bmi = w / (h / 100) ** 2
    adj = {"کاهش چربی": -0.15, "حجم‌گیری": 0.10}.get(p["goal"], 0.0)
    warnings = []

    if adj < 0 and age < 18:
        adj = 0.0
        warnings.append("برای زیر ۱۸ سال کاهش کالری انجام نمی‌شود؛ با پزشک یا مربی مشورت کنید.")
    if adj < 0 and bmi < 18.5:
        adj = 0.0
        warnings.append("شاخص توده بدنی شما پایین است؛ کاهش وزن توصیه نمی‌شود و بهتر است با متخصص مشورت کنید.")
    if adj > 0 and bmi >= 30:
        adj = 0.0
        warnings.append("با شاخص توده بدنی بالا، مازاد کالری در نظر گرفته نشد.")

    cal = tdee * (1 + adj)
    floor = max(bmr, 1500 if male else 1200)
    if adj < 0 and cal < floor:
        cal = floor
        warnings.append("کالری هدف برای ایمنی روی حداقل مجاز نگه داشته شد.")

    weekly = (cal - tdee) * 7 / 7700
    if abs(weekly) > 0.01 * w:
        warnings.append("نرخ تغییر وزن پیش‌بینی‌شده بیش از ۱٪ وزن بدن در هفته است؛ آهسته‌تر پیش بروید.")

    protein = w * (2.0 if adj < 0 else 1.8 if adj > 0 else 1.6)
    fat = max(0.8 * w, cal * 0.2 / 9)
    carbs = max(0.0, (cal - 4 * protein - 9 * fat) / 4)
    return {
        "bmi": round(bmi, 1), "bmr": round(bmr), "tdee": round(tdee), "calories": round(cal),
        "protein": round(protein), "carbs": round(carbs), "fat": round(fat),
        "weekly_change_kg": round(weekly, 2), "estimated": True,
        "formula": "Mifflin-St Jeor", "warnings": warnings,
    }


def _upper(reps):
    import re
    nums = [int(x) for x in re.findall(r"\d+", str(reps))]
    return max(nums) if nums else 10


def overload(plan: dict, logs: list) -> dict:
    """Progressive overload hints from the latest logged session of each exercise (logs: newest first)."""
    out = {}
    for d in plan.get("workout", []):
        for e in d["exercises"]:
            mine = [l for l in logs if l["exercise"] == e["name_fa"]]
            if not mine:
                continue
            day = mine[0]["day"]
            best = max((l for l in mine if l["day"] == day), key=lambda l: (l["weight"], l["reps"]))
            up = _upper(e["reps"])
            if best["reps"] >= up:
                sug = round((best["weight"] + (2.5 if best["weight"] < 60 else 5)) * 2) / 2 if best["weight"] > 0 else 0
                note = "به سقف تکرار رسیدی؛ وزنه را کمی بالا ببر." if sug else "به سقف تکرار رسیدی؛ تکرار یا سختی حرکت را بیشتر کن."
            else:
                sug, note = best["weight"], f"همین وزنه را نگه دار و به {up} تکرار برس."
            out[e["name_fa"]] = {"last_weight": best["weight"], "last_reps": best["reps"], "suggest_weight": sug, "note": note}
    return out
