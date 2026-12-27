# مرز اجرای اجباری Paper-First

## هدف
این مرز، نقطه ورود امن برای چرخه‌های تحقیقاتی میم‌کوین است. از 2026-12-27 مسیرهای اجرای سفارش زنده در CLI و Bitpin API این build به‌صورت fail-closed مسدود شده‌اند؛ چرخه‌های Paper همچنان از PaperBroker مستقل استفاده می‌کنند.

## تضمین‌های این لایه
- فقط نمونه واقعی `bitpin.broker.PaperBroker` پذیرفته می‌شود؛ brokerهای شبیه‌سازی‌شده با duck typing، broker پایه و LiveBroker رد می‌شوند.
- هم `runner.mode` و هم `broker.mode` باید دقیقاً `paper` باشند.
- اعتبارسنجی درست پیش از هر فراخوانی `run_once()` دوباره انجام می‌شود؛ تعویض broker بعد از ساخت Runner باعث عبور از guard نمی‌شود.
- در صورت شکست هر شرط، قبل از اجرای چرخه خطا داده می‌شود و هیچ چرخه‌ای آغاز نمی‌شود.
- این لایه سفارش واقعی ارسال نمی‌کند و کلید یا اعتبارنامه‌ای نمی‌خواند.

## محدودیت مهم
guard مربوط به Runner به‌تنهایی خاموش‌کننده سراسری نیست. قفل تکمیلی در `scripts/run_bot.py` فرمان‌های `live`، `confirm-live` و `cancel-resting --mode live` را پیش از ساخت client/خواندن credentials متوقف می‌کند. در `bitpin/api.py` نیز `LIVE_ORDER_EXECUTION_ENABLED = False` و کنترل transport، POST/DELETE سفارش را پیش از ارسال مسدود می‌کند. این تضمین محدود به entrypointها و BitpinClient همین مخزن است؛ برنامه خارجی یا دسترسی مستقیم به حساب Bitpin را کنترل نمی‌کند.

## تست
`python -m unittest tests.test_paper_first -v`


تست API: `python -m unittest tests.test_api -v`؛ تست مرز Runner: `python -m unittest tests.test_paper_first -v`.
