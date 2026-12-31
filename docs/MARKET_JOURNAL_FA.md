# ژورنال محلی داده‌های عمومی بازار (JSONL)

## هدف و مرز ایمنی

`bitpin.market_journal.JsonlMarketJournal` یک ثبت‌کننده محلی، append-only و opt-in برای داده‌های عمومی بازار بیت‌پین است. این ماژول هیچ اتصال شبکه‌ای، دسترسی حساب، wallet، broker یا API سفارش ندارد و به‌تنهایی معامله‌ای اجرا نمی‌کند.

ساخت شیء Journal فایل ایجاد نمی‌کند؛ فایل فقط با اولین `append` ساخته می‌شود. اتصال به collector موجود از طریق `make_journal_sink(journal, symbol)` انجام می‌شود و می‌توان آن را به پارامتر `event_sink` در `BitpinWebSocketResearchCollector` داد.

نمونه استفاده:

```python
from bitpin.market_journal import JsonlMarketJournal, make_journal_sink
from bitpin.websocket_research import BitpinWebSocketResearchCollector

journal = JsonlMarketJournal(
    "./data/bitpin-public-market.jsonl",
    max_bytes=10 * 1024 * 1024,
    max_files=3,
    fsync=True,
)
collector = BitpinWebSocketResearchCollector(
    public_async_client,
    event_sink=make_journal_sink(journal, "DOGE_USDT"),
)
sample = await collector.collect_once("DOGE_USDT")
```

این نمونه فقط داده عمومی را جمع می‌کند؛ برای اجرا به یک AsyncBitpin-compatible client نیاز است. هیچ‌یک از این کدها به Runner یا مسیر سفارش متصل نیستند.

## قالب و داده‌های ذخیره‌شده

هر خط یک JSON مستقل با `schema_version=1` دارد و شامل این فیلدهاست:

- `event_id`: شناسه یکتای رکورد
- `source` و `event_type`: منشأ و نوع رویداد عمومی
- `symbol`: نماد بازار
- `received_at`: زمان دریافت محلی (Unix timestamp)
- `source_timestamp`: timestamp موجود در payload، اگر باشد
- `payload`: فقط فیلدهای مجاز عمومی مانند bids، asks، price، amount، side و trade id

Serializer از allowlist استفاده می‌کند و اشیای ناشناخته را دور می‌اندازد؛ هیچ config، header، API key، token، اطلاعات حساب یا wallet را serialize نمی‌کند. داده‌های عمق دفتر سفارش و معاملات محدود به تعداد/طول مشخص هستند.

## دوام، بازیابی و محدودیت فضا

- نوشتن با `O_APPEND` انجام می‌شود؛ مجوز فایل در صورت پشتیبانی سیستم‌عامل به `0600` تنظیم می‌شود.
- مسیر والد در صورت وجود symlink در اجزای مسیر رد می‌شود؛ فایل مقصد باید regular file با یک hard link باشد و در سیستم‌عامل‌های پشتیبانی‌کننده، `O_NOFOLLOW` نیز استفاده می‌شود.
- timestamp محلی باید عدد متناهی و مثبت باشد؛ مقادیر NaN و بی‌نهایت رد می‌شوند.
- `fsync=True` دوام بیشتر در برابر crash را با هزینه I/O بالاتر فراهم می‌کند.
- حداکثر اندازه هر فایل و تعداد فایل‌های نگهداری‌شده قابل تنظیم است؛ با پر شدن فایل، فایل‌های قدیمی‌تر طبق retention چرخانده می‌شوند.
- چرخش چندفایلی با تراکنش محلی انجام می‌شود: ابتدا نسخه‌های پشتیبان مستقل و فایل‌های stage ساخته و sync می‌شوند؛ سپس Manifest نسخه‌دار با نوشتن موقت، `fsync` و `os.replace` منتشر می‌شود. نصب قطعه‌ها پس از آن انجام می‌شود و وضعیت `committed` فقط پس از sync دایرکتوری ثبت می‌شود.
- اگر فرایند با Manifest در وضعیت `prepared` متوقف شود، راه‌اندازی بعدی پیش از اعتبارسنجی/append، قطعه‌های اصلی را از backupها بازیابی می‌کند. بازیابی نیز restart-safe است: وضعیت `rolled_back` پیش از پاک‌سازی backupها پایدار می‌شود. Manifest خراب یا backup مفقود باعث توقف fail-closed می‌شود.
- فایل Manifest با نام `<journal>.rotation-manifest.json` و فایل‌های تراکنش موقت کنار Journal قرار می‌گیرند. فایل‌های یتیم ناشی از crash پیش از انتشار Manifest بی‌اثرند و خودکار به‌عنوان داده Journal خوانده نمی‌شوند؛ پاک‌سازی آن‌ها در حال حاضر دستی است.
- این پروتکل مجموعه‌ای از renameها را به یک عملیات اتمیک واقعی تبدیل نمی‌کند؛ در عوض با backup پایدار و recovery قابل‌تکرار، وضعیت نیمه‌کاره را در startup برمی‌گرداند. تضمین دوام به رفتار `fsync` و دایرکتوری در filesystem/OS وابسته است؛ روی پلتفرم‌هایی که directory fsync ندارند، تضمین crash durability ضعیف‌تر است.
- در شروع، تمام خطوط کامل فایل جاری از نظر JSON و schema بررسی می‌شوند. اگر فقط انتهای فایل ناقص باشد، همان tail ناقص پس از اعتبارسنجی prefix حذف و `recovery_status` برابر `truncated_incomplete_final_line` می‌شود.
- خط خراب در میانه فایل یا schema ناشناخته باعث خطای fail-closed می‌شود؛ فایل به‌صورت خودکار بازنویسی نمی‌شود.
- Journal برای چند process مستقل قفل بین‌پردازه‌ای فراهم نمی‌کند؛ برای یک process و threadهای همان نمونه طراحی شده است. در صورت نیاز به چند writer باید یک writer واحد یا قفل بین‌پردازه‌ای جداگانه اضافه شود.
- rotation یک retention محدود است؛ فایل‌های قدیمی‌تر از سقف تعیین‌شده نگهداری نمی‌شوند. مسیر داده را در دیسکی با فضای کافی و دسترسی محدود انتخاب کنید.

## مواردی که هنوز انجام نشده‌اند

- Journal هنوز به‌صورت خودکار به ResearchCycle یا scheduler وصل نشده است؛ اتصال فعلی به collector از طریق sink اختیاری است.
- این journal منبع truth برای معاملات یا اثبات پیوستگی WebSocket نیست. افت پیام در صف داخلی SDK ممکن است قابل شمارش نباشد.
- هیچ replay، backtest، سفارش یا نتیجه معاملاتی از این ماژول تولید نمی‌شود.


## بازخوانی امن (Replay)

ماژول مستقل `bitpin.market_replay.JournalReplayReader` می‌تواند یک فایل JSONL مشخص را فقط‌خواندنی بخواند. پیش از تحویل رویدادها، schema، منبع ثبت، نوع رویداد، نماد، شناسه رویداد، timestampها، ترتیب زمان دریافت و کامل بودن آخرین خط را بررسی می‌کند.

- فایل ناقص یا رکورد خراب، schema ناشناخته، منبع نامعتبر، شناسه رویداد تکراری یا زمان دریافت عقب‌گردکرده باعث توقف Replay می‌شود؛ فایل اصلی اصلاح نمی‌شود.
- معاملات عمومی با شناسه معامله تکراری در خروجی Replay حذف و شمارنده آن گزارش می‌شود.
- محدودیت اندازه فایل و تعداد رکوردها وجود دارد؛ فیلتر نماد پس از اعتبارسنجی تمام رکوردها اعمال می‌شود.
- فقط یک فایل مشخص خوانده می‌شود؛ این نسخه هنوز آرشیوهای چرخشی را به هم متصل نمی‌کند.
- وضعیت پیوستگی همیشه `unknown` است، چون نبود sequence ID قابل اتکا و افت پیام‌های داخلی SDK قابل اثبات نیست.
- Replay فقط داده تحقیق را می‌خواند؛ نه بک‌تست است، نه Paper fill simulator و نه مسیر سفارش. خروجی ثابت `paper_only` و `order_authorized=False` دارد.

## اتصال به شبیه‌سازی مرحله‌ای Paper (Run 13)

ژورنال به‌تنهایی شبیه‌سازی نمی‌کند، اما از این پس دو مسیر مستقل و ناهم‌سان، رکوردهای همین ژورنال را به مدل‌های Paper می‌دهند:

- `scripts/run_portfolio_replay.py` (از پیش موجود) ژورنال را به `event_execution_replay.simulate_snapshot_execution` می‌دهد؛ اندازهٔ سفارش بر پایهٔ مقدار base است و صف مدل نمی‌شود.
- `scripts/paper_fill_sim.py --journal PATH` (Run 13) رکورد را با ماژول جدید `bitpin.journal_staged_fill` به snapshot مدل مرحله‌ای `simulate_staged_fill` تبدیل می‌کند؛ اندازهٔ سفارش مبلغ quote است و تأخیر، مشارکت صف و پرکردن جزئی به‌صورت مرحله‌ای مدل می‌شوند.

این مسیر دوم **گسترش پوشش مدل مرحله‌ای به شواهد ضبط‌شده** است، نه نخستین مسیر ژورنال به Paper؛ هیچ‌کدام جای دیگری را نمی‌گیرد. جزئیات قرارداد و فهرست کامل خودداری‌های نام‌دار در `docs/PAPER_FILL_SIMULATION_FA.md` بخش «۳-۱» آمده است.

نکات مهم برای خواندن ژورنال در این مسیر:

- `observed_at` برابر `received_at` همان رکورد است؛ هیچ timestamp بورسی ساخته نمی‌شود.
- allowlist ژورنال `mid_price` را ذخیره نمی‌کند. آداپتر به‌صورت پیش‌فرض سیاست `recorded_only` را اجرا می‌کند و رکورد بدون mid را با `refused_journal_mid_price` رد می‌کند؛ CLI مسیر `--journal` صریحاً سیاست `allow_book_derived` را انتخاب می‌کند و midpoint بهترین bid/ask ثبت‌شده را به‌صورت `Decimal` می‌سازد و آن را در `inputs.journal_mid_price_policy` گزارش می‌دهد.
- `schema_version`، `source`، `status`، نوع رویداد دفتری، تطابق نماد، ترتیب `received_at`/`source_timestamp`، تازگی، ترتیب و عدم تکرار سطوح و crossed نبودن دفتر بررسی می‌شود؛ هر تخلف یک وضعیت نام‌دار `refused_journal_*` است.
- خوانندهٔ `read_journal` محدود به سقف اندازه و تعداد رکورد است؛ یک خط خراب کل جریان را قطع نمی‌کند و فقط همان خط با شمارهٔ خط و وضعیت نام‌دار گزارش می‌شود.
- رکورد رد‌شده هرگز به پرکردن تبدیل نمی‌شود و خروجی همیشه `execution_mode="paper_only"` و `order_authorized=False` دارد.
