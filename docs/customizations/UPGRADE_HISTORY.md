# تاریخچهٔ ارتقای کاستوم‌ها

## 2026-12-27 — ممیزی اولیهٔ واقعی مخزن و ثبت شواهد
- مخزن: `sajjadbaqbanbasir-collab/bitpin-ai-trader`.
- شاخهٔ هدف: `feature/memecoin-intelligence-paper-first`.
- HEAD هنگام ممیزی: `82c928faf3795fc6b5abeac0c810c5efaff97075`.
- شاخهٔ پشتیبان `backup/pre-audit-2026-12-27` پیش از هر تغییر محتوایی از همین HEAD ایجاد شد.
- PR شمارهٔ ۱ باز، Draft و ادغام‌نشده مشاهده شد؛ تعداد Commitهای PR برابر 746 و تعداد فایل‌های تغییرکردهٔ PR برابر 119 بود.
- درخت Git شامل 366 entry و 120 فایل تست Python است.
- GitHub Actions روی HEAD ممیزی‌شده: Python Tests، CodeQL و Free Security Scans با نتیجهٔ success.
- لاگ Python Tests: 2,821 تست در هر نسخهٔ Python 3.11 و 3.12؛ در هر اجرا 10 skipped و صفر failed؛ مجموع اجراهای تست 5,642، شامل 5,622 passed و 20 skipped.
- لینک‌ها:
  - https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52018386822
  - https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52018386682
  - https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52018386713
- ممیزی ایستا نشان داد CLI زنده و LiveBroker همچنان وجود دارند؛ Paper-only بودن کل برنامه تأیید نشده است.
- چرخهٔ مستقل memecoin research read-only است و از Runner/Broker/LiveBroker استفاده نمی‌کند؛ اتصال end-to-end آن به Runner تأیید نشده است.
- PaperBroker صف سفارش را کامل مدل نمی‌کند و لمس قیمت ممکن است fill ایجاد کند؛ این محدودیت باید در گزارش نتایج حفظ شود.
- verifier مستقل معتبر قرارداد در وضعیت فعلی تأیید نشده و contract risk باید unknown/fail-closed بماند.
- quote turnover 24h و واحد حجم برخی کندل‌ها در داده‌های بررسی‌شده اثبات نشده‌اند؛ تخمین از روی close × volume مجاز نیست.
- موفقیت CodeQL/Free Security Scans به معنی صفر بودن هشدارها یا اثبات امنیت کامل نیست.
- این ثبت صرفاً مستندات مدیریتی را به‌روزرسانی می‌کند؛ در این مرحله کد اجرایی تغییر نکرده و تست محلی اجرا نشده است. نتایج CI فقط برای SHA فوق معتبرند.

## 2026-12-27 — ایجاد مرکز مدیریت و baseline ردیابی
- سند موجود `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` به‌عنوان ماتریس ۴۰ حوزهٔ فنی استفاده شد؛ فهرست دقیق تاریخی ۴۰ انتخاب اولیه در منابع قابل دسترس بازیابی نشد.
- مرکز مدیریت برای تفکیک فهرست تاریخی از taxonomy فنی، وضعیت، معیارهای پذیرش، نقشهٔ یکپارچه‌سازی و تاریخچه ایجاد شد.
- این اسناد فهرست تاریخی را جعل یا جایگزین نمی‌کنند.


## 2026-12-27 — راستی‌آزمایی مجدد شاخه و CI
- HEAD مشاهده‌شده در ابتدای این راستی‌آزمایی: `74a45326563a79f2fff735f89e2a063eca42b763`؛ این SHA با baseline قبلی `82c928f...` متفاوت است و نباید نتایج دو SHA با هم خلط شوند.
- وضعیت PR شمارهٔ ۱ در زمان بررسی: open=true، draft=true، merged=false؛ شاخهٔ پایه `main` است.
- اجرای Python Tests برای SHA بالا با نتیجهٔ success تکمیل شد: Python 3.11 و 3.12 هر دو موفق.
- لاگ هر job دقیقاً 2,821 تست را نشان می‌دهد؛ در هر نسخه 10 skipped و صفر failed، یعنی 2,811 passed در هر نسخه.
- مجموع دو job نسخه‌ای: 5,642 اجرا، 5,622 passed، 20 skipped، صفر failed؛ تعداد تست‌های یکتا در هر نسخه 2,821 است.
- لینک اجرای زنده: https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52022582871
- CodeQL و Free Security Scans نیز برای همین SHA با نتیجهٔ success تکمیل شدند:
  - https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52022582922
  - https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52022583010
- این بررسی فقط وضعیت همان SHA را تأیید می‌کند؛ با هر commit جدید باید CI مجدداً ارزیابی شود. موفقیت workflowها معادل اثبات امنیت کامل یا آمادگی اجرای زنده نیست.
- هیچ تغییری در `main`، هیچ merge و هیچ سفارش زنده‌ای انجام نشده است.
