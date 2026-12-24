# گزارش ممیزی مسیر اجرا و ایمنی — 2026-12-24

## دامنه
بازبینی ایستا روی شاخه `feature/memecoin-intelligence-paper-first` انجام شد. فایل‌های اصلی بررسی‌شده: `bitpin/runner.py`، `bitpin/news.py`، `bitpin/news_feeds.py`، `bitpin/news_risk.py`، `bitpin/memecoin_policy.py`، `bitpin/broker.py` و `bitpin/api.py`.

این گزارش جایگزین اجرای محلی، تست integration یا ممیزی نفوذ نیست.

## یافته‌های تأییدشده

1. **Runner خبر را دریافت می‌کند، اما policy تازه را اجرا نمی‌کند.**
   در مسیر brain، Runner متد `_research_news` را فراخوانی می‌کند و brief را به `brain.decide(news=brief)` می‌دهد. در کد بررسی‌شده هیچ فراخوانی از `screen_candidate_with_news` در Runner وجود ندارد. بنابراین موتور ریسک تازه فعلاً یک API مستقل آزمایشگاهی است، نه veto عملیاتی سفارش.

2. **RSS-only رایگان هنوز پیاده‌سازی نشده است.**
   `news.mode` فقط `feeds` و `search` را می‌پذیرد. حالت `feeds` فیدها را می‌خواند، اما سپس برای انتخاب/خلاصه‌سازی یک درخواست مدل می‌زند. در نبود کلید یا بودجه مدل، مسیر fallback تیترها را degraded برمی‌گرداند؛ این با حالت مستقل RSS-only و تضمین‌شده یکسان نیست.

3. **مرز Paper و Live در معماری upstream واقعی است.**
   `PaperBroker` و `LiveBroker` دو پیاده‌سازی مجزا هستند. `Runner` broker تزریق‌شده را استفاده می‌کند و به‌تنهایی تضمین نمی‌کند که اجرای سفارش حتماً Paper باشد. پس اضافه‌کردن یک policy به Runner بدون قفل‌کردن انتخاب broker و mode کافی نیست.

4. **API احراز هویت‌شده دارای allowlist محدود است.**
   `bitpin/api.py` فقط market/ticker/commission/orderbook/matches، خواندن wallet، سفارش‌ها، fills و دو مسیر احراز هویت را مجاز می‌کند. در allowlist بررسی‌شده مسیر برداشت، واریز، انتقال یا آدرس کیف پول وجود ندارد. این یک محدودیت مفید در همین API client است، نه تضمین امنیت کل فرایند یا هر افزونه ثالث.

5. **PaperBroker از order book عمومی برای شبیه‌سازی استفاده می‌کند.**
   مستندات کد، کارمزد taker/maker، پرشدن جزئی و سفارش limit ماندگار را ذکر می‌کند. بااین‌حال کیفیت واقع‌گرایی صف سفارش، تأخیر شبکه و رفتار fill باید جداگانه با تست و مقایسه داده ارزیابی شود؛ وجود PaperBroker به معنی شبیه‌سازی کامل بازار نیست.

6. **NewsBrief عادی در حالت مدل‌محور ممکن است degraded باشد.**
   RSS fallback فقط تیترها را به‌عنوان degraded/headlines-only می‌دهد. آداپتور تازه این brief را برای تأیید خودکار رد می‌کند؛ بنابراین سیاست fail-closed فعلی با این fallback سازگار است، اما در عمل ممکن است بسیاری از چرخه‌ها را متوقف کند تا RSS-only با قرارداد صریح طراحی شود.

## تصمیم‌های ایمنی

- PR شماره 1 نباید merge شود.
- LiveBroker، API سفارش و تنظیمات اجرای زنده در این مرحله تغییر نکنند.
- هیچ API key یا token وارد مخزن نشود.
- Paper باید با broker و state directory مستقل اجرا شود؛ state زنده و Paper هرگز مشترک نباشند.
- خروجی news risk فقط annotation/veto برای پژوهش و Paper است و مجوز سفارش نیست.
- اگر خبر unavailable، stale، undated یا degraded باشد، candidate به‌طور خودکار تأیید نشود.

## مراحل بعدی لازم پیش از integration

1. طراحی و تست حالت مستقل `rss_only` که هیچ فراخوانی مدل/API پولی انجام ندهد؛ خروجی آن صریحاً `degraded/headlines_only` باشد.
2. افزودن fetch policy سخت‌گیرانه برای feedهای اضافی: HTTPS، host allowlist، منع IP literal و localhost/private/link-local، منع redirect، محدودیت پاسخ و timeout. فیدهای داخلی پیش‌فرض نیز با تست regression پوشش داده شوند.
3. توسعه schema خروجی خبر برای ثبت source، published_at، fetched_at، freshness، duplicate cluster، rumor/unverified و token/symbol relevance.
4. افزودن annotation خبرهای moderate به نتیجه غربالگری؛ high/severe و unavailable باید fail-closed بمانند.
5. طراحی integration جداگانه در مسیر Paper که فقط پس از تأیید mode و نوع broker اجرا شود؛ در صورت broker غیر-Paper باید قبل از هر تغییر state/order fail closed شود.
6. تست‌های integration اثبات کنند که هیچ مسیر جدیدی به `LiveBroker` یا endpoint سفارش دسترسی ندارد و هیچ test جدیدی سفارش واقعی ارسال نمی‌کند.

## محدودیت ارزیابی
این بررسی ایستا بوده است؛ نه اتصال به حساب Bitpin انجام شد، نه شبکه/API واقعی فراخوانی شد، نه سفارش ثبت شد. نتایج CI قبلی فقط صحت تست‌های موجود در Python 3.11 و 3.12 را نشان می‌دهد، نه سودآوری یا آمادگی عملیاتی.
