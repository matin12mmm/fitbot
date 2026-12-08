# فیت‌پلن — مربی هوشمند بدنسازی و تغذیه (Telegram Mini App)

## ساختار
| فایل | وظیفه |
|---|---|
| `main.py` | FastAPI، ربات aiogram، احراز هویت `initData`، ریت‌لیمیت، همه APIها |
| `coach.py` | اتصال به Gemini، پرامپت‌ها، Structured Output، اعتبارسنجی، retry |
| `calc.py` | کالری و ماکروها (Mifflin-St Jeor)، قوانین ایمنی، Progressive Overload |
| `foods.py` | جدول تقریبی ارزش غذایی غذاهای رایج ایرانی (در ۱۰۰ گرم) |
| `db.py` | دیتابیس SQLite و همه کوئری‌ها (پارامتری) |
| `static/index.html` | ویزارد ساخت برنامه |
| `static/app.js` / `app.css` | داشبورد، برنامه، تغذیه، مربی، پیشرفت، پنل مدیریت |
| `tests/test_core.py` | تست منطق، دیتابیس و جداسازی کاربران |

## متغیرهای محیطی (`.env`)
- `BOT_TOKEN`: توکن BotFather
- `GEMINI_API_KEY`: کلید Google AI Studio (فقط روی سرور)
- `GEMINI_MODEL` / `GEMINI_CHAT_MODEL`: مدل ساخت برنامه / مدل چت و گزارش (اگر خالی باشد همان مدل اول)
- `WEBAPP_URL`: آدرس https عمومی سرور
- `ADMIN_ID`: آیدی عددی تلگرام شما (دسترسی پنل مدیریت و `/grant`)
- `ADMIN_USERNAME`، `CARD_NUMBER`، `CARD_HOLDER`، `PRICE_TEXT`: اطلاعات صفحه پرداخت کارت‌به‌کارت
- `FREE_PLANS`: تعداد برنامه رایگان (پیش‌فرض ۱)، `DB_PATH`: مسیر دیتابیس

## اجرا
```
pip install -r requirements.txt
cp .env.example .env   # و پر کنید
uvicorn main:app --host 0.0.0.0 --port 8000
python tests/test_core.py
```
برای تست محلی: `ngrok http 8000` و گذاشتن آدرس https در `WEBAPP_URL`. سرور باید خارج از ایران باشد.

## اتصال Gemini
فقط سمت سرور با REST (`generateContent`) و هدر `x-goog-api-key`. خروجی با `responseSchema` ساختاریافته می‌شود و قبل از ذخیره اعتبارسنجی می‌شود (تعداد روز، تعداد حرکت، ست، نزدیک بودن کالری وعده‌ها به هدف). در خطا یک بار تلاش مجدد می‌شود و داده خراب هرگز نمایش داده نمی‌شود. کالری و ماکرو را سرور حساب می‌کند، نه Gemini.

## اشتراک (کارت‌به‌کارت)
1. کاربر به سقف رایگان می‌رسد و صفحه پرداخت با شماره کارت و دکمه «ارسال رسید به ادمین» می‌آید (پیام به `ADMIN_USERNAME`).
2. کاربر رسید و آیدی عددی‌اش را می‌فرستد.
3. شما در تب «مدیریت» کاربر را جستجو و «+۳۰ روز» می‌زنید (یا با آیدی فعال می‌کنید). کاربر در ربات پیام فعال‌سازی می‌گیرد. دستور `/grant user_id days` هم کار می‌کند.
4. رایگان: ۱ برنامه، ۵ پیام مربی/جایگزینی در روز. ویژه: ۱۰۰ در روز، اصلاح برنامه و تحلیل هفتگی.

## دیتابیس
`users` (سهمیه و پایان اشتراک)، `profiles`، `plans` (نسخه‌ها)، `weight_logs`، `workout_logs`، `meal_logs`، `chat`، `usage` (درخواست و توکن)، `errors`، `tiers`، `subscriptions`، `payments` (برای درگاه آینده).

## امنیت
اعتبارسنجی HMAC برای `initData` در هر درخواست، هویت فقط از سرور، همه کوئری‌ها بر اساس `user_id` تاییدشده، ریت‌لیمیت ۳۰ درخواست در دقیقه، قفل درخواست هم‌زمان، اعتبارسنجی ورودی با Pydantic، SQL پارامتری، پنل فقط برای `ADMIN_ID`.

## دیپلوی
`docker build -t fitbot . && docker run -d -p 8000:8000 --env-file .env -v fitbot-data:/data fitbot` پشت یک reverse proxy با HTTPS (Caddy یا Nginx). مینی‌اپ را در BotFather روی `WEBAPP_URL` تنظیم کنید.

## هنوز نیست
درگاه پرداخت خودکار، ثبت غذای دلخواه در UI (API آماده است)، گزارش هفتگی خودکار (فعلاً دستی)، اجرای تست‌ها روی سرور واقعی.
# fitbot
