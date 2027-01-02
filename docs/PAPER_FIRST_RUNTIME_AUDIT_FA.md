# گزارش ممیزی مسیر اجرا و ایمنی — 2026-12-24


### ممیزی تطبیق رزولوشن و cadence کندل‌ها
- ممیزی عمومی read-only اکنون برای 1m، 5m و 1h، رزولوشن درخواستی و مقادیر واقعی فیلد `resolution` برگشتی را جداگانه ثبت می‌کند.
- فاصله میانه/بیشینه timestampها، نسبت cadence مشاهده‌شده به فاصله مورد انتظار و تعداد فاصله‌های بزرگ‌تر از 1.5 برابر نیز ثبت می‌شود.
- این diagnostics کمک می‌کند fallback رزولوشن یا داده sparse تشخیص داده شود؛ cadence غیرعادی به‌تنهایی علت را اثبات نمی‌کند.
- نبود فیلد resolution به معنی تأیید رزولوشن نیست. هیچ کندل مصنوعی ساخته نمی‌شود و این ممیزی Paper eligibility یا مجوز سفارش را تغییر نمی‌دهد.

## دامنه
بازبینی ایستا روی شاخه `feature/memecoin-intelligence-paper-first` انجام شد. فایل‌های اصلی بررسی‌شده: `bitpin/runner.py`، `bitpin/news.py`، `bitpin/news_feeds.py`، `bitpin/news_risk.py`، `bitpin/memecoin_policy.py`، `bitpin/broker.py` و `bitpin/api.py`.

این گزارش جایگزین اجرای محلی، تست integration یا ممیزی نفوذ نیست.

## یافته‌های تأییدشده

1. **Runner خبر را دریافت می‌کند، اما policy تازه را اجرا نمی‌کند.**
   در مسیر brain، Runner متد `_research_news` را فراخوانی می‌کند و brief را به `brain.decide(news=brief)` می‌دهد. در کد بررسی‌شده هیچ فراخوانی از `screen_candidate_with_news` در Runner وجود ندارد. بنابراین موتور ریسک تازه فعلاً یک API مستقل آزمایشگاهی است، نه veto عملیاتی سفارش.

2. **RSS-only رایگان در ماژول پژوهش جدید پیاده‌سازی شده، اما با خبررسانی اصلی Runner یکی نیست.**
   `bitpin.memecoin_research.MemecoinResearchCycle` متد RSS researcher را مستقل فراخوانی می‌کند و `bitpin.news_risk.evaluate_rss_only_brief` تیترهای RSS را بدون مدل پولی ارزیابی می‌کند. قواعد phrase-based فقط high/severe را veto می‌کنند؛ خروجی کم‌ریسک/ساکت عمداً `unknown` می‌ماند و `apply_rss_only_news_risk` آن را برای Paper خودکار واجد شرایط نمی‌کند. بنابراین ادعای «RSS-only پیاده‌سازی نشده» در نسخه قبلی این سند منسوخ است. این قابلیت هنوز به مسیر Runner متصل نیست.

3. **مرز Paper و Live در معماری upstream واقعی است.**
   `PaperBroker` و `LiveBroker` دو پیاده‌سازی مجزا هستند. `Runner` broker تزریق‌شده را استفاده می‌کند و به‌تنهایی تضمین نمی‌کند که اجرای سفارش حتماً Paper باشد. پس اضافه‌کردن یک policy به Runner بدون قفل‌کردن انتخاب broker و mode کافی نیست.

4. **API احراز هویت‌شده دارای allowlist محدود است.**
   `bitpin/api.py` فقط market/ticker/commission/orderbook/matches، خواندن wallet، سفارش‌ها، fills و دو مسیر احراز هویت را مجاز می‌کند. در allowlist بررسی‌شده مسیر برداشت، واریز، انتقال یا آدرس کیف پول وجود ندارد. این یک محدودیت مفید در همین API client است، نه تضمین امنیت کل فرایند یا هر افزونه ثالث.

5. **PaperBroker از order book عمومی برای شبیه‌سازی استفاده می‌کند.**
   مستندات کد، کارمزد taker/maker، پرشدن جزئی و سفارش limit ماندگار را ذکر می‌کند. بااین‌حال کیفیت واقع‌گرایی صف سفارش، تأخیر شبکه و رفتار fill باید جداگانه با تست و مقایسه داده ارزیابی شود؛ وجود PaperBroker به معنی شبیه‌سازی کامل بازار نیست.

6. **پوشش خبر و تشخیص ریسک محدودیت ذاتی دارد.**
   RSS-only فعلی از تیترها و قواعد کلیدواژه‌ای/عبارتی استفاده می‌کند؛ صحت رویداد، ارتباط دقیق هر خبر با نماد، شایعه/تأیید رسمی، duplicate clustering و پوشش کامل منابع را اثبات نمی‌کند. نبود تطبیق پرریسک معادل نبود ریسک نیست؛ وضعیت quiet/clean همچنان `unknown` است و نیاز به بازبینی انسانی دارد. مسیر NewsBrief مدل‌محور Runner نیز جداگانه می‌تواند degraded باشد.

## ممیزی تکمیلی ورودی‌های CLI و تست مرز Paper — 2026-12-24

بازبینی تکمیلی `scripts/run_bot.py` و تست‌های `tests/test_paper_first.py` انجام شد:

1. فرمان `paper` در CLI یک `BitpinClient` بدون کلید می‌سازد و آن را برای داده عمومی به `PaperBroker` می‌دهد؛ سپس `Runner(..., mode="paper")` ساخته می‌شود. در این مسیر از factory مربوط به `make_live` استفاده نمی‌شود.
2. فرمان `live` مسیر جداگانه‌ای دارد: `make_live`، احراز هویت و ساخت `LiveBroker`. توضیحات CLI نیز `--i-accept-the-risk` و فایل `LIVE_CONFIRMED` را به‌عنوان gates اجرای زنده نشان می‌دهند. این‌ها حفاظت مسیر live هستند، نه قفل سراسری که LiveBroker را از کل برنامه حذف کند.
3. CLI paper در حال حاضر `runner.run_once_with_retry()` یا `runner.loop()` را مستقیماً فراخوانی می‌کند؛ wrapper مستقل `run_paper_cycle()` در این فرمان فراخوانی نمی‌شود. پس تست wrapper به‌تنهایی اثبات نمی‌کند تمام ورودی‌های برنامه paper-only هستند.
4. `run_paper_cycle()` فقط Runner واقعی با `PaperBroker` دقیق و هر دو mode برابر `paper` را می‌پذیرد و پیش از فراخوانی `run_once()` اعتبارسنجی را دوباره انجام می‌دهد. تست integration با Runner و PaperBroker واقعی، داده‌های ساختگی و mock کردن متدهای سفارش LiveBroker اجرا می‌شود.
5. این تست integration، وجود transport سفارش زنده در همان fixture را رد می‌کند؛ اما اثباتی دربارهٔ تمام فرآیندهای CLI، deployment یا هر entrypoint ثالث نیست.

**نتیجهٔ دقیق:** مسیر paper CLI بر اساس کد فعلی با PaperBroker ساخته می‌شود و تست‌های مرز Paper موفق‌اند؛ اما هیچ ادعای global kill switch یا حذف امکان اجرای live از کل پروژه مطرح نمی‌شود. مسیر live هنوز در محصول upstream وجود دارد و فقط با کنترل‌های صریح خودش محدود شده است.

CI commit `0a57aa6e274f6b383f5cc7c62758a5cd2fd68f3b` با موفقیت در Python 3.11 و 3.12 اجرا شد:
https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/51653812256
## تصمیم‌های ایمنی

- PR شماره 1 نباید merge شود.
- LiveBroker، API سفارش و تنظیمات اجرای زنده در این مرحله تغییر نکنند.
- هیچ API key یا token وارد مخزن نشود.
- Paper باید با broker و state directory مستقل اجرا شود؛ state زنده و Paper هرگز مشترک نباشند.
- خروجی news risk فقط annotation/veto برای پژوهش و Paper است و مجوز سفارش نیست.
- اگر خبر unavailable، stale، undated یا degraded باشد، candidate به‌طور خودکار تأیید نشود.

## مراحل بعدی لازم پیش از integration

1. **اتصال کنترل‌شده RSS-only به جریان پژوهش/غربالگری:** اکنون RSS-only در `MemecoinResearchCycle` فراخوانی می‌شود، اما هنوز Runner آن را اجرا نمی‌کند. قبل از هر اتصال، قرارداد ورودی/خروجی و وضعیت unknown/manual-review حفظ شود.
2. **بازبینی امنیت fetch فیدها:** کد فعلی محدودیت اندازه پاسخ، timeout، parsing بدون entity/DTD و اعتبارسنجی دامنه منبع برای headline را دارد؛ بااین‌حال باید مسیر URLهای اضافی و سیاست redirect، IP literal، localhost/private/link-local و allowlist با تست‌های منفی مستقل بررسی شوند. از وجود برخی محافظت‌ها، امنیت کامل شبکه نتیجه نمی‌شود.
3. توسعه schema خروجی خبر برای ثبت source، published_at، fetched_at، freshness، duplicate cluster، rumor/unverified و token/symbol relevance.
4. تعریف رفتار مشخص برای ریسک moderate و relevance نماد؛ high/severe و unavailable باید fail-closed بمانند و هیچ نتیجه RSS کم‌ریسکی به‌تنهایی clearance ندهد.
5. طراحی integration جداگانه در مسیر Paper که فقط پس از تأیید mode و نوع broker اجرا شود؛ در صورت broker غیر-Paper باید قبل از هر تغییر state/order fail closed شود.
6. تست‌های integration اثبات کنند که هیچ مسیر جدیدی به `LiveBroker` یا endpoint سفارش دسترسی ندارد و هیچ test جدیدی سفارش واقعی ارسال نمی‌کند.

## محدودیت ارزیابی
این بررسی ایستا بوده است؛ نه اتصال به حساب Bitpin انجام شد، نه شبکه/API واقعی فراخوانی شد، نه سفارش ثبت شد. نتایج CI قبلی فقط صحت تست‌های موجود در Python 3.11 و 3.12 را نشان می‌دهد، نه سودآوری یا آمادگی عملیاتی.


## CLI Paper guard — 2026-12-24 (cycle-boundary enforcement)

`guard_paper_runner(runner)` is now installed by `cmd_paper` immediately after constructing the Runner and before calling the shared CLI `run()` function. It replaces only that Runner instance's `run_once` with a thin closure that re-runs `validate_paper_runner` immediately before invoking the original bound `run_once`.

Because `run_once_with_retry()` dispatches through `self.run_once()`, this check runs on every retry attempt and every iteration of `Runner.loop()` without copying or changing retry/loop scheduling semantics. The guard checks exact `Runner` and `PaperBroker` types and both `mode == "paper"` values. If the broker or mode is changed after startup, the next cycle attempt fails closed before the original cycle runs.

This is a runtime guard on the `cmd_paper` Runner instance, not a global ban on `LiveBroker`; the separate `live` CLI command remains present. The guard does not prove that every third-party entrypoint or external process is paper-only. Tests use synthetic data/mocks and do not authenticate or place exchange orders.


## ممیزی دسترسی تاریخی معاملات Bitpin — 2026-12-25

مستندات و پیاده‌سازی SDK رسمی `bitpin-dev/bitpin-sdk` بررسی شد:

- endpoint عمومی معاملات `GET /api/v1/mth/matches/{symbol}/` است و در تعریف endpoint پارامترهای صفحه‌بندی یا بازه زمانی ندارد.
- متد `fetch_trades(symbol, since, limit)` در SDK ابتدا کل پاسخ endpoint را می‌گیرد و سپس `since` و `limit` را سمت کلاینت اعمال می‌کند؛ بنابراین این دو پارامتر امکان بازیابی معاملات قدیمی‌تر از پاسخ خام سرور را ایجاد نمی‌کنند.
- کندل‌های تاریخی عمومی از endpoint جداگانه قابل دریافت‌اند، اما OHLCV جایگزین پرینت معاملات نیست و نباید از آن تعداد معاملات تازه، شناسه معامله‌گر یا شرایط واجد صلاحیت ۵ دقیقه‌ای را جعل یا استنتاج کرد.
- پژوهش REST محدودشده فقط می‌تواند بررسی کند آیا در پاسخ‌های متوالی شناسه معامله جدیدی ظاهر شده است یا خیر. تکرار همان snapshot باید با `no_new_trades` گزارش شود، نه به‌عنوان داده تازه.
- تا زمانی که Bitpin endpoint رسمی مستند و قابل‌تأییدی برای تاریخچه معاملات/صفحه‌بندی ارائه نکند، هیچ backfill تاریخی برای trade prints فرض نمی‌شود.

منابع فنی بررسی‌شده:
- `https://github.com/bitpin-dev/bitpin-sdk/blob/main/docs/en/market-data.md`
- `https://github.com/bitpin-dev/bitpin-sdk/blob/main/python/src/bitpin_sdk/_sync/client.py`
- `https://github.com/bitpin-dev/bitpin-sdk/blob/main/spec/bitpin.yaml`


## تحلیل چندبازه‌ای کندل‌های عمومی Bitpin — 2026-12-25

مسیر پژوهش فقط از endpoint عمومی OHLCV استفاده می‌کند و هیچ API key لازم ندارد:

- endpoint: `GET /api/v1/mkt/candles/`
- پارامترهای درخواست: `symbol`, `res`, `from`, `to` (زمان Unix بر حسب ثانیه)
- بازه‌های جمع‌آوری‌شده: `1m`, `5m`, `1h`
- سقف هر snapshot در این پروژه: 120 کندل برای هر بازه؛ در نتیجه حداکثر 3 درخواست کندل به‌ازای هر نماد.
- SDK رسمی حداکثر 10,000 کندل در هر درخواست و سقف پیش‌فرض 300 درخواست کندل در دقیقه را مستند می‌کند؛ این پروژه عمداً بسیار پایین‌تر از این سقف کار می‌کند.
- کندل در حال تشکیل از محاسبه شاخص‌ها کنار گذاشته می‌شود. timestamp ناقص، OHLC نامعتبر، حجم منفی، کندل تکراری، داده آینده یا داده کهنه به‌عنوان داده معتبر پذیرفته نمی‌شود.
- شاخص‌های توصیفی: EMA20، EMA50، RSI14، ATR14 و درصد ATR، حجم آخرین کندل و میانگین حجم 20 کندل؛ روند هر بازه فقط وقتی تاریخچه کافی باشد برچسب‌گذاری می‌شود.
- هم‌جهتی فقط زمانی اعلام می‌شود که هر سه بازه داده کافی و روند یکسان داشته باشند. در غیر این صورت نتیجه `mixed_or_incomplete` باقی می‌ماند.
- اگر بیش از 5٪ فواصل کندل‌ها گپ داشته باشد (با حداقل آستانه 2 گپ)، آن بازه `gappy` و برای هم‌جهتی نامعتبر می‌شود. حجم خام کندل نیز بدون قرارداد رسمی معنای آن، turnover مظنه تلقی نمی‌شود.
- این شاخص‌ها سیگنال خرید/فروش یا مجوز سفارش نیستند؛ اجرای پروژه همچنان Paper-only و `order_authorized=false` است.

منابع رسمی:
- https://github.com/bitpin-dev/bitpin-sdk/blob/main/docs/en/market-data.md
- https://github.com/bitpin-dev/bitpin-sdk/blob/main/spec/bitpin.yaml


### کنترل تطابق resolution واقعی کندل — 2026-12-25

- تحلیل‌گر هر کندل را با فیلد بازگشتی `resolution` کنترل می‌کند؛ مقدار باید دقیقاً با بازه درخواست‌شده (`1m`، `5m` یا `1h`) برابر باشد.
- کندل فاقد `resolution` یا دارای مقدار متفاوت کنار گذاشته می‌شود و شمارنده‌های `resolution_missing_count` و `resolution_mismatch_count` ثبت می‌شوند.
- اگر در snapshot حتی یک مورد resolution مفقود یا ناسازگار وجود داشته باشد، وضعیت کل تایم‌فریم `resolution_unverified` است و آن تایم‌فریم برای تحلیل روند/هم‌جهتی قابل استفاده نیست؛ این قاعده fail-closed است.
- تست‌های مستقل برای resolution مفقود و ناسازگار اضافه شده‌اند. این کنترل هیچ تغییری در Paper eligibility یا مجوز سفارش ایجاد نمی‌کند.

### ممیزی فیلدهای ارز و شبکه در API عمومی بیت‌پین

اسکریپت ممیزی عمومی، علاوه بر شکل کلی پاسخ‌های currencies و networks، اکنون ردیف‌هایی را که از طریق فیلدهای شناسهٔ شناخته‌شده به نمادهای پایهٔ کاندیداهای DOGE، SHIB و PEPE مرتبط‌اند، جداگانه علامت‌گذاری می‌کند. این گزارش فقط نام فیلدها، نوع داده‌ها و شناسهٔ نماد کاندیدا را نگه می‌دارد و مقادیر خام ردیف‌ها یا آدرس قرارداد را منتشر نمی‌کند.

این مرحله صرفاً کشف schema و قابلیت اتصال metadata است؛ وجود یک ردیف currency یا network به‌تنهایی اثبات نمی‌کند که توکن دقیقاً با قرارداد مورد انتظار یکی است، شبکهٔ برداشت/واریز برای بازار مربوط فعال است، یا قرارداد امن است. هیچ‌یک از این خروجی‌ها مجوز عبور از gate مربوط به contract risk یا Paper eligibility نیستند. تا زمان وجود تطبیق مستقل و دقیق بین دارایی، شبکه و قرارداد، وضعیت باید fail-closed باقی بماند.

در خروجی ممیزی زنده، فقط فیلدهای عمومیِ محدود و غیرحساس برای ردیف‌های کاندیدا ثبت می‌شوند: برای ارزها `currency`، `name` و `tradable)؛ برای شبکه‌ها `code`، `title`، `title_fa`، `can_deposit` و `can_withdraw`. فیلدهایی مانند الگوی آدرس، آدرس قرارداد یا سایر مقادیر خام منتشر نمی‌شوند. وجود کد شبکه‌ای هم‌نام با نماد ارز، رابطهٔ قطعی ارز-شبکه را ثابت نمی‌کند؛ خروجی صرفاً برای کشف امکان تطبیق بعدی است.

ممیزی بازارها نیز ردیف‌های کاندیدا را از فیلد `base` پیدا می‌کند و فقط `base`، `quote`، `symbol`، `tradable` و `suspended` را در metadata عمومی ثبت می‌کند. این فیلدها برای شناسایی جفت‌ارزهای موجود و وضعیت معاملاتی آن‌ها هستند؛ با metadata شبکه یا قرارداد توکن یکی نیستند.


## نتیجهٔ ممیزی زنده بازار/ارز/شبکه Bitpin — 2026-12-25

اجرای read-only پژوهش و ممیزی عمومی در GitHub Actions، run `51681264035`، با موفقیت تمام شد. artifact ممیزی schema نشان داد:

- endpoint بازارها 1,397 ردیف داشت و با تطبیق فیلد `base`، برای هر یک از DOGE، SHIB و PEPE جفت‌های `_IRT` و `_USDT` پیدا شدند؛ هر شش ردیف نمونه `tradable=true` و `suspended=false` داشتند.
- endpoint ارزها 770 ردیف داشت؛ metadata عمومی DOGE، SHIB و PEPE هر سه `tradable=true` گزارش شد. این فیلد، به‌تنهایی وضعیت یک جفت‌ارز یا شبکه را اثبات نمی‌کند.
- endpoint شبکه‌ها 63 ردیف داشت؛ فقط یک ردیف با `code=DOGE` به candidate bases فعلی match شد و `can_deposit=false` و `can_withdraw=false` داشت. این ردیف را نباید به‌عنوان وضعیت بازار یا mapping قطعی قرارداد تعبیر کرد. نبود match برای SHIB/PEPE نیز اثبات نبود شبکه آن‌ها نیست.
- رزولوشن برگشتی کندل‌ها در هر سه تایم‌فریم با درخواست تطابق داشت؛ بااین‌حال cadence یک‌دقیقه‌ای برای نمونه DOGE دارای gap بود (میانه 3 دقیقه و 83 فاصله بیش از 1.5 برابر انتظار)، و 5m نیز 36 gap داشت. این داده sparse بودن/علت آن را به‌تنهایی توضیح نمی‌دهد.
- گزارش پژوهش همان اجرا: 12 نماد screened، صفر Paper-eligible، 12 rejected، صفر error؛ news status برابر unknown؛ 150 headline از 14 منبع و 24/26 feed موفق؛ `execution_mode=paper_only` و `order_authorized=false`.

## محدودیت CoinPaprika در تطبیق قرارداد — 2026-12-25

CoinPaprika Free API بدون API key قابل استفاده است، اما مستندات فعلی آن Free را برای استفاده شخصی معرفی می‌کنند؛ استفاده تجاری به پلن پولی نیاز دارد. بنابراین این پروژه فقط در چارچوب مجاز شخصی می‌تواند از آن به‌عنوان cross-check کمکی استفاده کند و نباید وابستگی پولی ایجاد کند.

endpoint قرارداد CoinPaprika می‌تواند از ترکیب platform ID و آدرس قرارداد به شناسه/اطلاعات coin هدایت کند؛ این فقط یک cross-check هویت در منبع CoinPaprika است. این endpoint به‌تنهایی ثابت نمی‌کند که:
- آن قرارداد همان دارایی پایهٔ فهرست‌شده در Bitpin است؛
- شبکهٔ دقیق مورد استفاده برای واریز/برداشت در Bitpin با همان platform مطابقت دارد؛
- قرارداد از نظر honeypot، مالیات، مالکیت متمرکز، قابلیت mint/blacklist/pause یا ریسک rug امن است.

در نتیجه CoinPaprika verifier مجاز برای clearance خودکار نیست. تا زمانی که Bitpin یک mapping رسمی و قابل اتکای currency-to-network/contract یا منبع مستقل معتبر و هم‌تراز ارائه نکند و provider ممیزی امنیت قرارداد جداگانه پیکربندی نشود، `contract_risk_unknown` باید fail-closed باقی بماند. نبود داده، نماد مشابه، یا تطبیق صرفاً بر اساس ticker هرگز نباید به Paper eligibility تبدیل شود.

منابع:
- https://coinpaprika.com/api
- https://github.com/coinpaprika/skills/blob/main/coinpaprika-api/references/openapi.yml


### سخت‌گیری اعتبارسنجی URL و ترتیب verifier — 2026-12-25

- URLهای شواهد باید HTTPS و دارای hostname معتبر باشند؛ URLهای دارای username/password و port نامعتبر رد می‌شوند.
- اعتبارسنجی ساختاری URLها، تطبیق currency، نوع منبع، وضعیت شبکه/اکسپلورر و timestamp پیش از فراخوانی verifier انجام می‌شود.
- verifier مستقل فقط پس از عبور همه کنترل‌های ارزان و ساختاری اجرا می‌شود؛ در نتیجه ورودی نامعتبر نباید باعث درخواست خارجی غیرضروری شود.
- خروجی verifier باید دقیقاً مقدار boolean برابر `True` باشد؛ مقادیر truthy مانند عدد `1`، exception یا نبود verifier به معنی عدم تأیید هستند.
- این کنترل‌ها اعتبارسنجی ورودی و ترتیب اجرا را سخت‌گیرانه‌تر می‌کنند؛ به‌خودی‌خود هیچ منبع واقعی Bitpin یا verifier امنیت قرارداد را پیکربندی نمی‌کنند. وضعیت ریسک قرارداد تا زمان اتصال verifier مستقل و ممیزی‌شده همچنان `unknown` است.


## annotation مستقل Token Risk در گزارش پژوهش — 2026-12-25

ماژول `bitpin/token_risk.py` اکنون به‌صورت اختیاری از چرخه read-only پژوهش فراخوانی می‌شود و خروجی هر نماد را در فیلد جداگانه `token_risk` قرار می‌دهد. این مسیر فقط annotation است:

- provider پیش‌فرضی پیکربندی نشده؛ خروجی `not_assessed` است، نه `no_flags_detected`.
- خطای provider با وضعیت `unavailable` ثبت می‌شود و باعث توقف کل گزارش نمی‌شود.
- هشدار قابلیت خطرناک صریح (مثلاً `mint_authority_enabled`) حتی بدون verifier حفظ می‌شود؛ در عین حال provenance ناشناخته باقی می‌ماند.
- هیچ‌یک از فیلدهای token risk وارد `screen_candidate`، screening reasons یا شمار Paper-eligible نمی‌شود. تست رگرسیون برابری تصمیم screening را با/بدون annotation بررسی می‌کند.
- همه خروجی‌های token risk و screening همچنان `order_authorized=false` دارند. هیچ provider زنجیره‌ای، API پولی یا verifier واقعی متصل نشده است.

این جداسازی عمدی است: ابتدا باید مجوز و کیفیت منبع داده و verifier مستقل مشخص شود؛ سپس هر تغییر احتمالی در policy باید در یک مرحله مستقل و با تست‌های fail-closed بررسی شود.


### محدودسازی دامنه فیدهای سفارشی — 2026-12-25

- URL فید سفارشی فقط با HTTPS و پورت پیش‌فرض 443 پذیرفته می‌شود؛ HTTP، پورت‌های غیرمعمول، IP مستقیم و URL دارای credential رد می‌شوند.
- دامنه‌های special-use و غیرعمومی مانند `.localhost`، `.local`، `.internal`، `.test`، `.example`، `.invalid`، `.onion` و `home.arpa` نیز رد می‌شوند؛ این پسوندها نباید به‌عنوان مقصد عمومی فید استفاده شوند.
- این کنترل، اعتبارسنجی نحوی و دفاع تکمیلی است؛ تضمین نمی‌کند یک دامنه عمومی از طریق DNS یا شبکه به IP خصوصی resolve نشود. بنابراین نباید آن را معادل ممیزی کامل SSRF یا کنترل خروجی شبکه دانست.

- لایه HTTP فیدها redirect را خودکار دنبال نمی‌کند؛ پاسخ redirect باید به‌عنوان پاسخ HTTP ناموفق/غیرمحتوای فید مدیریت شود. تست واحد نیز بررسی می‌کند که handler مقصد جدید را دنبال نمی‌کند.
- محدودیت باقی‌مانده: اعتبارسنجی hostname پیش از اتصال، به‌تنهایی جلوی DNS rebinding یا resolve شدن دامنه عمومی به IP خصوصی را تضمیناً نمی‌گیرد. برای تضمین قوی‌تر باید اتصال خروجی با resolver/egress policy قابل اتکا محدود شود؛ این پروژه فعلاً چنین تضمین شبکه‌ای را ادعا نمی‌کند.


## ممیزی زندهٔ تکمیلی بازار و پژوهش — 2026-12-25

این بخش بر اساس artifactهای عمومی read-only از اجرای workflow با commit `7e67e7a1ec3b8fcccd8b120e9e3ec785a828d773` ثبت شده است. هیچ credential استفاده نشد و `orders_submitted=false` بود.

### کیفیت کندل‌ها و حجم
- نمونهٔ DOGE_USDT: برای 1h تعداد 121 کندل با رزولوشن `1h` و cadence میانهٔ 3600 ثانیه، بدون gap مشاهده شد.
- برای 5m تعداد 121 کندل با رزولوشن `5m` و cadence میانهٔ 300 ثانیه ثبت شد، اما 35 فاصله بیش از 1.5 برابر انتظار وجود داشت.
- برای 1m تعداد 121 کندل با رزولوشن `1m` و cadence میانهٔ 180 ثانیه (نسبت 3 برابر) ثبت شد؛ 83 فاصله بیش از 1.5 برابر انتظار داشت.
- برچسب resolution با درخواست منطبق بود؛ این موضوع gapها را رفع نمی‌کند و علت آن‌ها را نیز اثبات نمی‌کند.
- cross-check حجم صرفاً diagnostic است: یک trade sample در بازهٔ کندل یافت شد و حجم کندل با مجموع base/quote همان نمونه تطابق نداشت. چون endpoint معاملات فقط snapshot محدود می‌دهد، این اختلاف نه semantics حجم را اثبات می‌کند و نه دادهٔ حجم را قابل‌تبدیل به quote turnover می‌سازد. واحد و معنای حجم کندل همچنان unverified است.

### تازگی معاملات
- در اجرای پژوهش 12 نماد بررسی شدند؛ هر 12 مورد در REST poll سه‌مرحله‌ای هیچ شناسهٔ معاملهٔ جدیدی نسبت به snapshot اولیه نشان ندادند (`matches_rest_poll_new_count=0`).
- این نتیجه فقط به معنی نبود trade ID جدید در آن پنجرهٔ کوتاه polling است؛ به معنی توقف معاملات بازار یا outage صرافی نیست.
- timestamp آخرین trade در ranking اولیه برای بعضی نمادها تازه‌تر از 5 دقیقه بود، اما این پنجرهٔ 15 دقیقه‌ای فقط اولویت جمع‌آوری را تعیین می‌کند و مجوز Paper نیست.

### پوشش پژوهش و ارزیابی توکن
- 12 نماد screened، صفر Paper-eligible، 12 rejected و صفر خطای اجرا ثبت شد.
- token risk برای هر 12 نماد `not_assessed` بود؛ هیچ‌کدام `no_flags_detected` یا امن تلقی نمی‌شوند. علت، نبود provider و verifier مستقل پیکربندی‌شده است.
- 150 تیتر از 14 منبع جمع‌آوری شد؛ 24 از 26 feed موفق بود، اما `news_status=unknown` باقی ماند و clearance خودکار خبری صادر نشد.
- گزارش همچنان `execution_mode=paper_only` و `order_authorized=false` داشت.

این یافته‌ها صرفاً وضعیت یک snapshot زمانی‌اند. برای Paper eligibility باید دادهٔ تازه، حجم قابل‌تفسیر، شواهد مستقل قرارداد/ریسک و clearance خبر جداگانه احراز شوند؛ هیچ thresholdی برای عبور از این موانع تضعیف نمی‌شود.


### تفکیک نمادهای pollشده و pollنشده
- collector محدود REST فقط یک نماد منتخب را poll می‌کند. در snapshot نمادهای دیگر، وضعیت `matches_rest_poll_status=not_selected` ثبت می‌شود؛ این وضعیت نباید با `empty` (درخواست انجام شده و پاسخ خالی) اشتباه شود.
- این تفکیک از تفسیر نادرست پوشش polling جلوگیری می‌کند و هیچ داده یا مجوز معاملاتی ایجاد نمی‌کند.


## تجمیع تشخیصی گزارش پژوهش — 2026-12-25

گزارش پژوهش اکنون علاوه بر جزئیات هر نماد، سه خلاصهٔ تجمیعی نیز تولید می‌کند:

- `rejection_reason_counts`: تعداد تکرار هر دلیل رد در میان نمادهای اسکن‌شده؛ یک نماد می‌تواند چند دلیل رد داشته باشد، بنابراین جمع این شمارنده الزاماً برابر تعداد نمادها نیست.
- `market_integrity_status_counts`: تعداد نمادها به تفکیک وضعیت تحلیل یکپارچگی معاملات/دفتر سفارش.
- `technical_timeframe_status_counts`: برای هر تایم‌فریم `1m`، `5m` و `1h`، تعداد نمادها به تفکیک وضعیت کیفیت دادهٔ کندل.

این خلاصه‌ها فقط برای مشاهده‌پذیری و اولویت‌بندی رفع موانع هستند؛ هیچ‌کدام screening، Paper eligibility یا مجوز سفارش را تغییر نمی‌دهند. تست رگرسیون بررسی می‌کند شمارنده‌های وضعیت بازار و هر تایم‌فریم دقیقاً به تعداد نمادهای گزارش‌شده جمع شوند و شمارندهٔ دلایل رد با دلایل هر کاندیدا مطابقت داشته باشد.


### کنترل serialization خروجی گزارش
- تست تکمیلی، تبدیل dataclass گزارش به ساختار قابل JSON را با `dataclasses.asdict()` بررسی می‌کند تا سه خلاصهٔ تجمیعی در خروجی CLI حفظ شوند.
- همان تست اطمینان می‌دهد `execution_mode=paper_only` و `order_authorized=false` پس از serialization نیز تغییر نکنند.
- این کنترل فقط صحت خروجی و حفظ مرز ایمنی را می‌سنجد؛ تأیید داده یا فعال‌سازی معامله محسوب نمی‌شود.

### جلوگیری از دنبال‌کردن خودکار تغییرمسیرهای RSS
- انتقال خودکار HTTP در transport خوراک‌ها غیرفعال است؛ پاسخ redirect باید به‌عنوان پاسخ HTTP به لایهٔ فراخوان برگردد و مقصد جدید را خودکار واکشی نکند.
- تست transport پنج وضعیت استاندارد `301`، `302`، `303`، `307` و `308` را بررسی می‌کند؛ در هر پنج حالت handler درخواست redirect جدید نمی‌سازد.
- این کنترل، تضمین کامل ایمنی شبکه یا رفع DNS rebinding نیست؛ سیاست resolver/egress همچنان یک محدودیت مستقل است.

### محدودیت باقی‌مانده: DNS rebinding و دسترسی شبکهٔ RSS
- اعتبارسنجی hostname و محدودکردن URL به HTTPS/پورت استاندارد، به‌تنهایی تضمین نمی‌کند مقصد DNS در لحظهٔ اتصال یک IP عمومی باقی بماند؛ پاسخ DNS می‌تواند بین بررسی و اتصال تغییر کند.
- غیرفعال‌کردن redirect نیز فقط دنبال‌کردن خودکار مقصد جدید را می‌بندد و جلوی resolve شدن hostname اولیه به loopback، شبکهٔ خصوصی، link-local یا آدرس‌های رزروشده را نمی‌گیرد.
- در پیاده‌سازی فعلی، مسیر مستقیم RSS و مسیر proxy هر دو وجود دارند. بدون resolver/transport که IP را اعتبارسنجی و همان IP را برای اتصال pin کند، یا egress proxy/firewall مستقل با deny-by-default برای شبکه‌های داخلی، نباید این لایه را در برابر SSRF/DNS rebinding ایمنِ کامل اعلام کرد.
- اقدام بعدی باید یکی از این دو کنترل را در محیط اجرا فراهم کند: (۱) egress proxy اجباری با allowlist دامنه و مسدودسازی تمام رنج‌های خصوصی/رزروشده در سمت اتصال؛ یا (۲) transport سفارشی که تمام A/AAAA پاسخ‌ها را بررسی کند، IP عمومی را pin کند و TLS SNI/Host را حفظ کند. بررسی DNS جدا از اتصال به‌تنهایی کافی نیست.
- تا پیش از فراهم‌شدن کنترل اتصال/egress، RSS باید یک سطح ریسک شبکهٔ باقیمانده تلقی شود؛ این محدودیت به‌صورت صریح ثبت می‌شود و با تست‌های URL یا redirect بسته‌شده فرض نمی‌شود.


### حالت اختیاری RSS فقط از طریق Proxy — 2026-12-25

- تنظیم `news.feeds_require_proxy` به‌صورت پیش‌فرض `false` است تا رفتار فعلی پروژه بدون تغییر باقی بماند.
- اگر این گزینه `true` شود، خواندن RSS بدون proxy پیکربندی‌شده fail-closed متوقف می‌شود؛ همهٔ feedها فقط از route برابر `proxy` درخواست می‌شوند و در صورت خطای proxy هیچ fallback مستقیمی انجام نمی‌شود.
- این گزینه فقط جلوی اتصال مستقیم برنامه و دور زدن proxy را می‌گیرد؛ به‌تنهایی ثابت نمی‌کند خود proxy در برابر DNS rebinding یا مقصدهای خصوصی/رزروشده محافظت دارد. proxy مورد استفاده باید در سمت resolve و اتصال، allowlist و denylist شبکه‌ای را واقعاً اعمال کند.
- حالت RSS-only بدون مدل نیز پارامترهای مستقل `require_proxy` و `proxy` دارد؛ وقتی حالت سخت‌گیرانه فعال است، مسیر fallback هم همهٔ feedهای داخلی را فقط از proxy می‌خواند و در نبود proxy یا خطای آن fail-closed می‌شود. این مسیر نباید کنترل سخت‌گیرانهٔ RSS اصلی را دور بزند.
- بنابراین این قابلیت یک کنترل اجرایی اختیاری و دفاع در عمق است، نه رفع کامل SSRF/DNS rebinding. مقدار پیش‌فرض آن عمداً تغییر نکرده و فعال‌سازی آن نیازمند تنظیم صریح محیط اجراست.
- تست‌ها نبود proxy، عدم fallback به DIRECT، اجبار feedهایی که در جدول داخلی `direct` هستند به route پراکسی در حالت سخت‌گیرانه، و اعتبارسنجی Boolean تنظیم را پوشش می‌دهند.


### اتصال حالت Proxy اجباری به CLI پژوهش — 2026-12-25

- مسیر واقعی اجرا در `scripts/memecoin_research.py` نیز اکنون پارامترهای RSS-only را دریافت می‌کند؛ پیش از این، سازندهٔ واقعی `RSSOnlyResearcher()` بدون پارامتر ساخته می‌شد و قابلیت سخت‌گیرانه فقط در تست/استفادهٔ مستقیم کلاس موجود بود.
- گزینهٔ `--require-rss-proxy` حالت strict را در CLI فعال می‌کند. proxy فقط از متغیر محیطی `KIMI_HTTPS_PROXY` خوانده می‌شود؛ اگر proxy تنظیم نشده باشد، RSS-only بدون اتصال مستقیم fail-closed می‌شود.
- این CLI همچنان فایل config یا API credential نمی‌خواند. حالت strict اختیاری است و بدون این flag رفتار قبلی حفظ می‌شود.
- تست‌های CLI بررسی می‌کنند که flag و proxy محیطی به همان RSSOnlyResearcher واقعی تزریق شوند و در نبود proxy نیز `require_proxy=true` به سازنده برسد.
- این اتصال صرفاً routing را enforce می‌کند؛ proxy باید خودش مقصدهای private/reserved را در سطح egress مسدود کند. DNS rebinding تا زمان وجود این سیاست مستقل همچنان ریسک باقیمانده است.


### به‌روزرسانی DNS pinning در RSS

برای درخواست‌های RSS با route مستقیم، transport جدید `bitpin/pinned_https.py` تمام پاسخ‌های DNS از نوع A/AAAA را fail-closed اعتبارسنجی می‌کند و TCP را به IP دقیقاً تأییدشده متصل می‌کند؛ hostname اصلی برای TLS SNI و اعتبارسنجی گواهی حفظ می‌شود. این transport در مسیر direct مربوط به NewsResearcher و RSS-only استفاده می‌شود. مسیر proxy همچنان به سیاست DNS و egress خود proxy وابسته است و صرفاً با اجبار route، DNS rebinding آن حل‌شده محسوب نمی‌شود.


## ممیزی سراسری مسیر سفارش زنده — 2026-12-27

- بازبینی زندهٔ `scripts/run_bot.py` نشان داد فرمان‌های `live` و `confirm-live` و مسیر `cancel-resting --mode live` همچنان وجود داشتند؛ guard قبلی فقط روی Runner مربوط به Paper نصب می‌شد و قفل سراسری نبود.
- ورود به این فرمان‌ها اکنون در ابتدای handler با fail-closed متوقف می‌شود.
- در `bitpin/api.py` پرچم ثابت `LIVE_ORDER_EXECUTION_ENABLED = False` اعمال شده است؛ متدهای عمومی place/cancel و لایهٔ transport درخواست POST/DELETE سفارش را پیش از ارسال رد می‌کنند.
- تست‌های پروتکل قدیمی فقط با fake transport، در setup تست، پرچم را موقتاً فعال می‌کنند؛ تست جدید ثابت می‌کند در حالت پیش‌فرض چهار مسیر بدون هیچ درخواست شبکه‌ای رد می‌شوند.
- این تغییر مانع سفارش از مسیر BitpinClient همین پروژه است؛ تضمین دربارهٔ برنامه‌های خارجی یا دسترسی مستقیم به حساب Bitpin ادعا نمی‌شود.
- تا تکمیل CI جدید، این تغییر فقط پیاده‌سازی‌شده است و Accepted محسوب نمی‌شود.
