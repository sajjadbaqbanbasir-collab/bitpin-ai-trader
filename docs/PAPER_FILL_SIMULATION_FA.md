# شبیه‌سازی مرحله‌ای پرکردن سفارش در حالت Paper

این سند فقط برای مسیر **پژوهش و Paper** است. ماژول
`bitpin.paper_fill_simulation` و اسکریپت `scripts/paper_fill_sim.py` فقط شواهد
شبیه‌سازی روی snapshotهای **ثبت‌شدهٔ عمومی** تولید می‌کنند؛ هیچ سفارش واقعی،
مسیر بروکر، کیف پول، اتصال احراز‌هویت‌شده یا کلید محرمانه‌ای در آن‌ها وجود ندارد.

## ۱. هدف و مرزها

- پاسخ به این پرسش پژوهشی: «اگر یک سفارش paper با مبلغ مشخص روی دفتر سفارش
  ثبت‌شده اجرا می‌شد، با فرض‌های صریح تأخیر و صف، چه پرکردنی و چه هزینه‌ای
  نتیجه می‌شد؟» (بخش F نقشهٔ راه)
- ورودی فقط snapshot عمومی از پیش ثبت‌شده است. شبیه‌ساز هیچ درخواست شبکه‌ای انجام
  نمی‌دهد و هیچ کلاینتی نمی‌سازد.
- ماژول فقط `bitpin.execution_feasibility` را import می‌کند؛ `broker`، `runner`،
  `notify`، `paper_first`، `llm`، `capital`، `risk`، `api`، `markets` و ماژول‌های
  کیف پول در آن قابل import نیستند (تست AST و تست subprocess این را تثبیت می‌کند).
- خروجی همیشه `execution_mode="paper_only"` و `order_authorized=false` دارد؛ حتی
  نتیجه‌های خودداری هم همین دو مقدار را نگه می‌دارند.
- شبیه‌سازی موفق یا ledger، مجوز معاملهٔ واقعی نیست.

## ۲. مراحل (stages)

هر نتیجه فهرست `stages` دارد و مرحله‌های بعدی پس از خودداری، `not_reached`
می‌شوند. مرحلهٔ `intent` **همیشه اول و مستقل از در دسترس بودن snapshot** ارزیابی
می‌شود (بخش ۴-۲)؛ پس یک intent غیر paper هرگز با وضعیت خانوادهٔ snapshot گزارش
نمی‌شود.

| مرحله | شرط عبور | دلیل خودداری نام‌دار |
|---|---|---|
| `intent` | intent باید دقیقاً فیلدهای مجاز را داشته باشد، `execution_mode=paper_only`، `order_authorized=false` و `side=buy` | `refused_non_paper_intent`، `refused_unknown_intent_field`، `refused_invalid_intent` |
| `latency` | snapshot باید در زمان `decision_at + latency_seconds` تازه باشد و هرگز بعد از آن نباشد | `refused_stale_at_fill`، `refused_invalid_snapshot` |
| `participation` | فقط سهم `1 − queue_ahead_ratio` از مقدار هر سطح قابل مشاهده در دسترس شبیه‌سازی است | `refused_no_queue_access`، `refused_invalid_snapshot` |
| `cost_model` | هزینه و VWAP از `bitpin.execution_feasibility.simulate_round_trip` بدون تغییر گرفته می‌شود | `refused_cost_model`، `refused_stale_at_fill` |
| `ledger` (اختیاری، بیرون از ماژول شبیه‌ساز) | فقط نتیجه‌های `filled` یا `partial_fill` ثبت می‌شوند | خطای ژورنال، کد خروج ۳ |

وضعیت‌های نهایی پرکردن: `filled` (کل مبلغ هدف پر شد) و `partial_fill`
(عمق قابل مشاهدهٔ باقی‌مانده کافی نبود). خودداری هرگز به «پرکردن صفر» تبدیل
نمی‌شود و هرگز به‌عنوان پرکردن شمرده نمی‌شود.

### فرض‌های صریح

- سفارش شبیه‌سازی‌شده فقط taker buy است؛ limit، cancel و modify مدل نمی‌شوند.
- تأخیر، زمان تلاش برای پرکردن را جابه‌جا می‌کند؛ **هیچ رانش قیمتی در طول تأخیر
  مدل نمی‌شود**.
- `queue_ahead_ratio` (پیش‌فرض `0.5`) یعنی نیمی از مقدار هر سطح در صف جلوتر از
  سفارش شبیه‌سازی‌شده فرض می‌شود. این یک **فرض محافظه‌کارانه** است، نه اندازه‌گیری.
- خروج (exit) یک mark کاغذی روی همان snapshot است؛ تغییرات دفتر در فاصلهٔ زمانی
  مدل نمی‌شود.

## ۳. طرح‌وارهٔ رکوردها

### snapshot ثبت‌شده

```json
{"symbol":"DOGE_USDT","observed_at":1000.0,"mid_price":"0.1234",
 "bid_levels":[["0.1230","1000"]],"ask_levels":[["0.1240","1000"]],
 "depth_levels":10}
```

`observed_at` زمان محلی دریافت است. `bid_levels` و `ask_levels` باید از بالا به
پایین مرتب و مقدارها مثبت باشند. گزارش JSON اسکریپت
`scripts/memecoin_research.py --format json` هم پذیرفته می‌شود؛ در آن حالت
snapshotها از `candidates[].snapshot` خوانده می‌شوند.

### intent (paper-only)

```json
{"symbol":"DOGE_USDT","notional_quote":"150","decision_at":1000.0,
 "side":"buy","execution_mode":"paper_only","order_authorized":false}
```

فیلد اضافی (مانند `api_key`، `order_type`، `limit_price`) کل intent را رد می‌کند؛
هیچ ورودی خارج از این قرارداد تفسیر نمی‌شود.

### انتخاب snapshot

برای هر intent، **جدیدترین** snapshot همان نماد که `observed_at <= decision_at`
است انتخاب می‌شود. snapshot بعد از زمان تصمیم هرگز استفاده نمی‌شود؛ اگر چنین
snapshotی وجود نداشته باشد نتیجه `refused_no_recorded_snapshot` است.

## ۳-۱. مسیر ژورنال: آداپتر `bitpin.journal_staged_fill` (Run 13)

این بخش **پوشش مدل مرحله‌ای را به شواهد ضبط‌شده گسترش می‌دهد**؛ این مسیر
«نخستین مسیر ژورنال به Paper» نیست. مسیر دیگری از پیش وجود دارد:
`scripts/run_portfolio_replay.py` با `bitpin.portfolio_replay` همان ژورنال
اعتبارسنجی‌شده را به `event_execution_replay.simulate_snapshot_execution` می‌دهد
و کارمزد، تأخیر و سقف تازگی را اعمال می‌کند. تفاوت دو مسیر در جدول زیر است و
هیچ‌کدام جای دیگری را نمی‌گیرد:

| | `run_portfolio_replay` (از پیش موجود) | مسیر `--journal` (Run 13) |
|---|---|---|
| مدل اجرا | `simulate_snapshot_execution` | `simulate_staged_fill` |
| اندازهٔ سفارش | مقدار پایه (base) | مبلغ quote |
| تأخیر | جابه‌جایی زمانی ثانیه‌ای | گیت مرحله‌ای `decision_at + latency` |
| صف | مدل نمی‌شود | مقیاس مشارکت `queue_ahead_ratio` |
| پرکردن جزئی | محدود به عمق | وضعیت صریح `partial_fill` با شواهد مرحله‌ای |
| خروجی | حساب‌داری پرتفوی | رکورد شواهد هر پرکردن + ledger |

### قرارداد تبدیل

`adapt_journal_record(record, symbol=None, *, now, max_book_age_seconds,
mid_price_policy)` یک رکورد ژورنال را به snapshot دقیق `simulate_staged_fill`
تبدیل می‌کند: تنها کلیدهای `symbol`، `observed_at`، `mid_price`، `ask_levels`،
`bid_levels` و `depth_levels`. قواعد:

- `observed_at` همیشه `received_at` ژورنال است؛ هیچ timestamp بورسی ساخته
  نمی‌شود.
- `schema_version == 1`، `source == "bitpin_public_market"`،
  `status == "recorded"` و `event_type` فقط از سه نوع دفتر سفارش مجاز.
- نماد رکورد باید با نماد درخواستی و با `payload.symbol` یکی باشد.
- `received_at >= source_timestamp`، `received_at` نه در آینده و نه کهنه‌تر از
  سقف تازگی، و فاصلهٔ `received_at - source_timestamp` هم در همان سقف.
- سطوح باید ناتهی، با قیمت مثبت و متناهی، و bids نزولی اکید و asks صعودی اکید
  (بدون قیمت تکراری) باشند؛ دفتر crossed یا locked رد می‌شود.
- سطوح خروجی همیشه `str`/`Decimal` هستند؛ عدد JSON خام هرگز عبور نمی‌کند.
- کلیدهای شبیه اعتبارنامه و `execution_mode` غیر `paper_only` و
  `order_authorized` غیر از `false` رکورد را رد می‌کنند. مقدار اعتبارنامه هرگز
  خوانده یا چاپ نمی‌شود.

### سیاست `mid_price` (N72)

`mid_price` در مرز آداپتر اعتبارسنجی و نرمال می‌شود تا خطای رکورد به مدل هزینه
نسبت داده نشود. دو سیاست صریح وجود دارد:

- `recorded_only` (پیش‌فرض): اگر رکورد `mid_price` نداشته باشد، خودداری نام‌دار
  `refused_journal_mid_price` رخ می‌دهد؛ mid هیچ‌گاه بی‌صدا تخمین زده نمی‌شود.
- `allow_book_derived`: midpoint بهترین bid و بهترین ask ثبت‌شده به‌صورت
  `Decimal` محاسبه می‌شود (حساب روی سطوح ثبت‌شده، نه برآورد بازار).

در هر دو سیاست، `mid_price` اعلام‌شده اگر float، null، غیرمتناهی، غیرمثبت یا
بیرون از اسپرد ثبت‌شده باشد با `refused_journal_mid_price` رد می‌شود؛ هرگز به
`refused_cost_model` تبدیل نمی‌شود. طرح‌وارهٔ ژورنال (allowlist) `mid_price` را
ذخیره نمی‌کند، بنابراین CLI مسیر `--journal` سیاست `allow_book_derived` را
انتخاب می‌کند و آن را در `inputs.journal_mid_price_policy` گزارش می‌دهد.

### خودداری‌های نام‌دار آداپتر

| وضعیت | شرط |
|---|---|
| `refused_journal_record_malformed` | رکورد mapping نیست |
| `refused_journal_missing_field` | فیلد الزامی پاکت/پیام یا یک سمت دفتر غایب است |
| `refused_journal_unknown_field` | فیلد ناشناخته/اضافی در پاکت یا پیام |
| `refused_journal_credential_field` | کلید شبیه اعتبارنامه در هر سطحی |
| `refused_journal_schema_version` | `schema_version` نامعتبر |
| `refused_journal_untrusted_source` | منبع نامعتبر |
| `refused_journal_not_recorded` | `status` غیر از `recorded` |
| `refused_journal_event_type` | نوع رویداد غیردفتری |
| `refused_journal_symbol_mismatch` | ناسازگاری نماد |
| `refused_journal_execution_mode` | `execution_mode` غیر `paper_only` |
| `refused_journal_order_authorized` | `order_authorized` غیر از `false` |
| `refused_journal_timestamp` | timestamp غایب/غیرقابل‌تفسیر |
| `refused_journal_timestamp_order` | `source_timestamp` بعد از `received_at` |
| `refused_journal_future_evidence` | `received_at` در آینده |
| `refused_journal_stale_evidence` | شواهد کهنه‌تر از سقف تازگی |
| `refused_journal_mid_price` | mid غایب/float/نامعتبر |
| `refused_journal_empty_side` | یک سمت دفتر خالی |
| `refused_journal_level` | سطح بدشکل/غیرمتناهی/غیرمثبت |
| `refused_journal_level_order` | سطح تکراری یا نامرتب |
| `refused_journal_crossed_book` | دفتر crossed یا locked |
| `refused_journal_payload` | `payload` mapping نیست |
| `refused_journal_line_not_json` | خط ژورنال JSON معتبر نیست |

### خوانندهٔ جریان JSONL

`read_journal(path, *, symbol=None, now, max_book_age_seconds,
mid_price_policy, max_bytes, max_records)` ژورنال را با سقف اندازه و سقف تعداد
رکورد می‌خواند. یک خط خراب یا یک رکورد نامعتبر فقط خودداری نام‌دار همان خط را
ثبت می‌کند (با شمارهٔ خط) و جریان را قطع نمی‌کند؛ فقط خطای کل فایل (نبود فایل،
فایل خالی، عبور از سقف اندازه/تعداد) استثنای `JournalReadError` می‌دهد.

`now` ساعت مرجع خواننده است و **اختیاری** است. هر دو کرانِ «تازگی»
(`max_book_age_seconds`) و «شواهد آینده» (`FUTURE_TOLERANCE_SECONDS`) نسبت به
همین ساعت سنجیده می‌شوند. اگر `now=None` باشد، ساعت دیوار (`time.time()`) به کار
می‌رود. پیامد این پیش‌فرض مهم است: دفتری که چند ساعت پیش ثبت شده، با ساعت دیوار
«کهنه» است و پذیرفته نمی‌شود. برای بازپخش، ساعت مرجع باید صریحاً داده شود
(بخش ۴-۳).

## ۴. اجرای CLI

```
python scripts/paper_fill_sim.py --snapshots recorded.jsonl --intents intents.jsonl \
       [--ledger fills.jsonl] [--latency-seconds 2] [--queue-ahead-ratio 0.5] \
       [--max-snapshot-age-seconds 120] [--taker-fee-rate 0.0035] \
       [--max-intents 200] [--format json|text]

python scripts/paper_fill_sim.py --journal bitpin-public-market.jsonl \
       --intents intents.jsonl [--format json|text] [--as-of EPOCH]
```

- `--report PATH` جایگزین `--snapshots` برای گزارش پژوهش ذخیره‌شده است.
- `--journal PATH` ژورنال JSONL نوشته‌شده با `bitpin.market_journal` را
  می‌خواند و از طریق `bitpin.journal_staged_fill` به snapshot تبدیل می‌کند.
- **دقیقاً یکی** از `--journal`، `--snapshots` یا `--report` باید داده شود. صفر
  یا بیش از یک منبع با کد خروج ۲ و payload امن `invalid_input` رد می‌شود
  (پیش‌تر `--snapshots` بی‌صدا بر `--report` اولویت داشت).
- در مسیر ژورنال، شمارش‌ها و خودداری‌های هر رکورد در `inputs.journal_records`،
  `inputs.adapted_journal_records`، `inputs.journal_mid_price_policy` و
  `inputs.journal_refusals` گزارش می‌شوند؛ رکورد رد‌شده هرگز به پرکردن تبدیل
  نمی‌شود.
- گزارش پژوهش ذخیره‌شده **به‌خاطر طراحی امنیتی** دفتر سفارش ندارد: تولیدکننده
  `bid_levels`، `ask_levels`، `recent_trades` و `candles_by_timeframe` را پیش از
  نوشتن حذف می‌کند. پس `--report` هرگز پرکردن تولید نمی‌کند و برای بازپخش دفتر
  ثبت‌شده باید از `--journal` استفاده کرد.
- بدون `--ledger` هیچ فایلی نوشته نمی‌شود.
- کدهای خروج: `0` گزارش تولید شد؛ `2` ورودی خوانده/تفسیر نشد؛ `3` نوشتن ledger
  شکست خورد **ولی** گزارش کامل روی stdout چاپ شد.
- گزارش شامل شمارش وضعیت‌ها، جمع quote شبیه‌سازی‌شده، `net_quote`، میانگین
  `total_round_trip_cost_bps`، فرض‌ها و محدودیت‌ها است.

### ۴-۱. دروازهٔ قابلیت پرکردن snapshotهای ثبت‌شده (Run 14)

پیش از Run 14 هر رکوردی که `symbol` و `observed_at` قابل‌استفاده داشت در ایندکس
پرکردن قرار می‌گرفت، حتی اگر هیچ سطحی برای قیمت‌گذاری نداشت. چون انتخاب،
«جدیدترین رکورد در یا پیش از زمان تصمیم» است، یک رکورد بدون دفتر که **جدیدتر**
بود رکورد کامل‌تر را پنهان می‌کرد و فرصت پرکردن ثبت‌شده بی‌صدا از دست می‌رفت
(N75). اکنون:

- رکورد فقط وقتی در ایندکس قرار می‌گیرد که `symbol` و `observed_at` قابل‌استفاده
  داشته باشد **و** هر دو سمت `bid_levels`/`ask_levels` فهرست غیرخالی از جفت‌های
  قیمت/مقدار با مقدارهای متناهی و مثبت باشند. یعنی همان شکلی که قرارداد
  `bitpin.paper_fill_simulation` می‌تواند مصرف کند؛ هیچ سطحی اختراع نمی‌شود.
- رکوردی که خوانده می‌شود ولی در ایندکس قرار نمی‌گیرد در
  `inputs.invalid_snapshot_records` شمرده می‌شود و **دقیقاً یک بار** در
  `inputs.snapshot_refusals` نام‌گذاری می‌شود، با `line` (شمارهٔ خط JSONL یا ترتیب
  گزینهٔ گزارش)، `symbol` و یک وضعیت نام‌دار از مجموعهٔ بستهٔ پنج‌عضوی:
  `refused_snapshot_missing_levels` (سمت غایب/خالی/غیرفهرست)،
  `refused_snapshot_malformed_levels` (فهرست بدشکل یا مقدار غیرمثبت/غیرمتناهی)،
  `refused_snapshot_not_a_mapping` (رکورد نگاشت نیست)،
  `refused_snapshot_unusable_symbol` (نماد رشتهٔ ناتهی نیست) و
  `refused_snapshot_unusable_observed_at` (زمان مشاهده قابل‌خواندن نیست).
  پس همیشه `inputs.invalid_snapshot_records == len(inputs.snapshot_refusals)`
  است و این نابرابری در هر سه مسیر `--snapshots`، `--report` و `--journal`
  برقرار می‌ماند. مجموعهٔ بستهٔ پنج‌عضوی بالا **فقط** واژگان مسیرهای
  `--snapshots` و `--report` است؛ مسیر ژورنال وضعیت‌های خود آداپتر
  (`refused_journal_*` از `bitpin.journal_staged_fill.REFUSED_STATUSES`) را
  بدون تغییر در همین قالب تکرار می‌کند (بخش ۴-۴).
- `symbol` در مسیرهای `--snapshots` و `--report` تنها وقتی بازگو می‌شود که از
  پیش رشتهٔ ناتهی باشد؛ در غیر این صورت مقدار `null` است، تا هیچ مقدار
  اعتبارسنجی‌نشدهٔ payload تکرار نشود. هیچ مقدار دیگر payload بازگو نمی‌شود
  (برای مسیر ژورنال بخش ۴-۴ را ببینید).
- چون رکورد غیرقابل‌استفاده هرگز وارد ایندکس نمی‌شود، دیگر نمی‌تواند رکورد
  قابل‌استفادهٔ قدیمی‌تر را پنهان کند؛ در هر دو ترتیب رکوردها، رکورد سالم
  پرکردن را انجام می‌دهد.
- اگر برای نمادِ یک intent هیچ رکورد قابل‌استفاده‌ای در یا پیش از زمان تصمیم
  نباشد ولی رکورد رد‌شده‌ای وجود داشته باشد، وضعیت نام‌دار
  `refused_snapshot_without_levels` با دلیلی که `--journal` را به‌عنوان مسیر
  بازپخش دفتر ثبت‌شده نام می‌برد برگردانده می‌شود؛ این حالت با
  `refused_no_recorded_snapshot` (نبود کامل رکورد) قاطی نمی‌شود و شمارندهٔ
  `summary.no_usable_book` آن را جدا می‌شمارد.
- اگر رکوردهای نمادِ یک intent فقط به دلیل هویت (نماد یا `observed_at`
  غیرقابل‌استفاده) کنار گذاشته شده باشند، وضعیت نام‌دار جدید
  `refused_snapshot_unusable_record` برگردانده می‌شود که می‌گوید رکوردی برای این
  نماد وجود داشته ولی قابل‌استفاده نبوده است؛ `refused_no_recorded_snapshot` فقط
  برای نمادهای بدون هیچ رکورد می‌ماند و شمارندهٔ `summary.no_usable_record` این
  حالت را جدا می‌شمارد. رکوردی که `observed_at` قابل‌استفاده ندارد را نمی‌توان
  نسبت به زمان تصمیم جای داد، پس به‌جای انکار وجودش، نام‌گذاری می‌شود.
- برای منبع `--report` شمارندهٔ `inputs.report_snapshots_without_levels` هم
  اضافه می‌شود تا معلوم باشد گزارش ذخیره‌شده چند گزینهٔ بدون دفتر داشته است.
- `execution_mode="paper_only"` و `order_authorized=false` در همهٔ این
  خودداری‌ها حفظ می‌شود و هیچ سطحی برای پرکردن ساخته نمی‌شود.

### ۴-۲. تقدم دروازهٔ intent بر هر پرسش دربارهٔ دفتر ثبت‌شده (Run 17 / N78)

پیش از Run 17، اسکریپت نخست snapshot را انتخاب می‌کرد و تنها اگر snapshotی پیدا
می‌شد intent را اعتبارسنجی می‌کرد. نتیجه این بود که یک intent زنده یا بدشکل، در
نبود دفتر قابل‌استفاده، به‌جای وضعیت دروازه با
`refused_no_recorded_snapshot` گزارش می‌شد؛ یعنی مهم‌ترین شاهدِ کارکردن دروازهٔ
paper-only پنهان می‌ماند و ترتیب مرحله‌ها هم از خروجی خوانا نبود. اکنون:

- مرحلهٔ `intent` **همیشه اول و مستقل از در دسترس بودن snapshot** ارزیابی می‌شود.
  `bitpin.paper_fill_simulation.gate_intent(...)` تنها سازوکار این دروازه است و
  هم `simulate_staged_fill` و هم `scripts/paper_fill_sim.py` آن را صدا می‌زنند؛
  قاعده‌ها یک‌جا و یک‌بار تعریف شده‌اند و هیچ قاعده‌ای تکرار یا بازچینش نشده است.
- اگر دروازه رد کند، همان وضعیت نام‌دار (`refused_non_paper_intent`،
  `refused_unknown_intent_field`، `refused_invalid_intent`) برگردانده می‌شود،
  مرحلهٔ `intent` مقدار `refused` و همهٔ مرحله‌های بعدی `not_reached` دارند.
- سه وضعیت خانوادهٔ snapshot (`refused_no_recorded_snapshot`،
  `refused_snapshot_without_levels`، `refused_snapshot_unusable_record`) فقط برای
  intentهایی تولید می‌شوند که از دروازه گذشته باشند. نتیجهٔ آن‌ها مرحلهٔ `intent`
  را `passed` و مرحلهٔ `latency` را `refused` نشان می‌دهد و `fill_attempt_at`
  برابر `decision_at + latency_seconds` است، پس ترتیب چهار مرحله از خروجی خوانا
  است.
- `decision_at` غیرقابل‌تفسیر پیش‌تر روی همهٔ مسیرها `refused_no_recorded_snapshot`
  می‌گرفت؛ اکنون `refused_invalid_intent` است، چون ایراد در intent است نه در دفتر.
- `summary.intent_gate_refusals` شمار خودداری‌های دروازه را جدا می‌شمارد (مجموع
  سه وضعیت بالا، مشتق از `summary.status_counts`) و خروجی `--format text` آن را
  در خط `Intent gate refusals: N` چاپ می‌کند، تا نقض دروازه بدون تجزیهٔ
  `status_counts` دیده شود. شمارنده‌های `no_recorded_snapshot`، `no_usable_book`
  و `no_usable_record` معنای پیشین خود را نگه می‌دارند.
- قاعده‌های دروازه، قرارداد اعتبارسنجی snapshot، رفتار آداپتر
  `bitpin.journal_staged_fill` و قاعدهٔ حذف دفتر در تولیدکنندهٔ پژوهش تغییر
  نکرده‌اند؛ intentهایی که از دروازه می‌گذرند بیت‌به‌بیت همان نتیجهٔ پیش از Run 17
  را می‌دهند.
- `execution_mode="paper_only"` و `order_authorized=false` در همهٔ این
  خودداری‌ها حفظ می‌شود و هیچ سطحی برای پرکردن ساخته نمی‌شود.

### ۴-۳. ساعت مرجع بازپخش: `--as-of EPOCH` (Run 18 / N79)

پیش از Run 18، `load_journal_snapshots` هرگز ساعت مرجع را به
`read_journal(now=…)` نمی‌داد. در نتیجه آداپتر روی ساعت دیوار می‌افتاد و هر دفتری
که بیش از `--max-snapshot-age-seconds` پیش ثبت شده بود با
`refused_journal_stale_evidence` رد می‌شد. پیامد این بود که **همان بایت‌ها** در
لحظهٔ ثبت خودشان شاهد معتبر بودند، ولی بعداً از مسیر مستندشدهٔ `--journal` هرگز
بازپخش نمی‌شدند؛ در حالی که همین سند `--journal` را مسیر بازپخش دفتر ثبت‌شده
معرفی می‌کند. ردیف ۲۳ ماتریس ردیابی (Trade Replay) به همین دلیل باز بود.

اکنون:

```
python scripts/paper_fill_sim.py --journal bitpin-public-market.jsonl \
       --intents intents.jsonl --as-of 1798772794
```

- `--as-of EPOCH` ساعت مرجع بازپخش است و به آداپتر می‌رسد؛ هم کران تازگی و هم
  کران «شواهد آینده» نسبت به همین لحظه سنجیده می‌شوند.
- مقدار در `config.replay_reference_time` (JSON) و در خط
  «Replay reference time:» (قالب `text`) بازتاب داده می‌شود تا گزارش
  خودتوصیف باشد.
- **بدون `--as-of` خروجی دقیقاً مثل قبل است**: کلید
  `config.replay_reference_time` اصلاً نوشته نمی‌شود و ساعت، همان ساعت دیوار است.
- `--as-of` فقط با `--journal` معنا دارد. این پرچم با `--snapshots` یا `--report`
  بی‌صدا نادیده گرفته **نمی‌شود**؛ با کد خروج ۲ و payload `invalid_input` رد
  می‌شود، چون آن دو مسیر اصلاً ساعتی نمی‌خوانند.
- مقدار نامعتبر (`bogus`، خالی، صفر، منفی، `nan`، `inf`) با کد خروج ۲ رد می‌شود،
  نه با traceback.
- **هیچ دروازه‌ای سست نشد**: ساعت مرجع فقط به آداپتر می‌رسد. دروازهٔ تازگی
  `simulate_staged_fill` مستقل از آن است و دفتر را همچنان در
  `decision_at + latency_seconds` می‌سنجد؛ اگر آنجا کهنه باشد
  `refused_stale_at_fill` می‌دهد. `--as-of` پیش از `received_at` رکورد هم به
  `refused_journal_future_evidence` منتهی می‌شود.
- بازپخش تکرارپذیر است: همان بایت‌های ژورنال با همان `--as-of` خروجی
  بیت‌به‌بیت یکسان می‌دهد.

### ۴-۴. نماد در خودداری‌ها و انتساب رکورد رد‌شده (Run 19a/19b — N81/N85، N80، N86)

پیش از Run 19، نتیجهٔ خودداری آداپتر هیچ کلید `symbol` نداشت و
`load_journal_snapshots` نه `refused_at` و نه `unusable_record_symbols` را
برمی‌گرداند. نتیجه این بود که هر رکورد رد‌شدهٔ ژورنال (مثلاً دفتر ضربدری) در
گزارش اپراتور `refused_no_recorded_snapshot` می‌گرفت، یعنی «هیچ رکوردی وجود
ندارد»، و شمارنده‌های `summary.no_usable_book` و `summary.no_usable_record` روی
این مسیر به‌طور ساختاری صفر می‌ماندند؛ در حالی که `inputs.journal_refusals`
وضعیت درست را نگه می‌داشت و گزارش را ناسازگار می‌کرد.

اکنون:

- هر نتیجهٔ خودداری آداپتر کلیدهای `symbol` و `observed_at` را دارد. نماد
  **فقط پس از** عبور از `SYMBOL_PATTERN` مقدار می‌گیرد؛ هر خودداری پیش از آن
  (نبود یا ناشناخته‌بودن فیلد، `schema_version`، `source`، `status`،
  `event_type`، نماد نامعتبر) و نیز هر رکورد دارای کلید اعتبارنامه‌مانند،
  `symbol: null` و `observed_at: null` گزارش می‌کند. `observed_at` همان
  `received_at` رکورد است و فقط پس از خوانده‌شدن موفق آن مقدار می‌گیرد. بنابراین
  هیچ فیلد اعتبارسنجی‌نشده از رکوردی که گارد اعتبارنامه آن را قرنطینه کرده بازگو
  نمی‌شود.
- `load_journal_snapshots` اکنون `refused_at` و `unusable_record_symbols` را با
  همان معنای مسیر `--snapshots` برمی‌گرداند: خودداری سطح دفتر
  (`refused_journal_empty_side`، `refused_journal_level`،
  `refused_journal_level_order`، `refused_journal_crossed_book`،
  `refused_journal_mid_price`) با زمان ثبت‌شده در `refused_at` جای می‌گیرد و
  intent را به `refused_snapshot_without_levels` و شمارندهٔ
  `summary.no_usable_book` می‌برد؛ هر خودداری دیگری که نمادش اعتبارسنجی شده
  باشد (مثل `refused_journal_stale_evidence` یا
  `refused_journal_future_evidence`) در `unusable_record_symbols` می‌نشیند و به
  `refused_snapshot_unusable_record` و `summary.no_usable_record` می‌رسد.
- `refused_no_recorded_snapshot` همچنان فقط برای نمادهای بدون هیچ رکورد
  **قابل‌انتساب** می‌ماند. رکوردی که پیش از اعتبارسنجی نماد رد شده باشد قابل
  انتساب به هیچ نمادی نیست، پس به‌جای بازگویی نماد اعتبارسنجی‌نشده در همین دسته
  می‌ماند. fail-closed دست‌نخورده است: هیچ رکورد رد‌شده‌ای قابل‌استفاده نمی‌شود،
  هیچ سطحی اختراع نمی‌گردد و هیچ شمارنده‌ای برای راضی‌کردن گزارش تغییر نمی‌کند.
- `symbol` در `inputs.snapshot_refusals` مسیر ژورنال همان نماد اعتبارسنجی‌شدهٔ
  آداپتر است و برای رکورد قرنطینه‌شده `null` می‌ماند.
- متن راهنمای `scripts/paper_fill_sim.py` (که همان توضیح `--help` است) اکنون
  رفتار را **به‌ازای هر مسیر** بیان می‌کند: مجموعهٔ بستهٔ
  `SNAPSHOT_REFUSAL_STATUSES` برای `--snapshots`/`--report` است و `--journal`
  واژگان `refused_journal_*` را بدون تغییر عبور می‌دهد.

## ۵. طرح‌وارهٔ ledger و رویهٔ تعمیر

هر خط یک JSON با این کلیدها است: `schema_version`، `fill_id`، `content_hash`،
`recorded_at`، `model_version`، `symbol`، `decision_at`، `fill_attempt_at`،
`snapshot_observed_at`، `target_notional_quote`، `queue_ahead_ratio`،
`latency_seconds`، `status`، `filled_base`، `spent_quote`، `entry_vwap`،
`entry_fee_quote`، `exit_sold_base`، `received_quote`، `exit_fee_quote`،
`net_quote`، `total_round_trip_cost_bps`، `partial_fill`، `execution_mode`،
`order_authorized`.

- `fill_id` = هش قطعی از (نسخهٔ مدل، نماد، `decision_at`، `fill_attempt_at`،
  مبلغ هدف، `queue_ahead_ratio`، `latency_seconds`). تکرار همان شبیه‌سازی
  وضعیت `duplicate` می‌دهد و رکورد دوم نوشته نمی‌شود.
- `content_hash` = هش محتوای رکورد بدون `recorded_at`. اگر مقدارهای عددی رکورد
  دست‌کاری شوند، بازخوانی/append با خطا رد می‌شود.
- فایل با `O_APPEND`، مجوز `0600`، `O_NOFOLLOW` و فقط به‌صورت فایل regular
  تک‌لینک نوشته می‌شود؛ پوشهٔ والد باید موجود و non-symlink باشد.
- خط خراب در میانهٔ فایل یا schema ناشناخته باعث توقف fail-closed می‌شود؛ فایل
  خودکار بازنویسی نمی‌شود. tail ناقص (`truncated_final_line`) هم append را
  متوقف می‌کند.
- تعمیر دستی: ابتدا از فایل نسخهٔ پشتیبان بگیرید، سپس فقط tail ناقص را حذف کنید
  یا خط خراب را پس از بررسی با شواهد اصلی بازسازی کنید؛ هیچ رکوردی را حدس نزنید.
  اگر `content_hash` یا `fill_id` قابل بازسازی نیست، رکورد را حذف و شبیه‌سازی را
  از snapshot اصلی دوباره اجرا کنید.
- ledger برای یک writer در یک process طراحی شده است و قفل بین‌پردازه‌ای ندارد.
- مسیر ledger باید بیرون از state بروکر/Runner انتخاب شود؛ این ماژول هیچ فایل
  state بروکر را نمی‌خواند و نمی‌نویسد.

## ۶. محدودیت‌ها و ادعاهای نادرست

- نتیجه برآورد سود، سیگنال معاملاتی یا مجوز سفارش نیست.
- داده‌ای برای موقعیت صف وجود ندارد؛ `queue_ahead_ratio` فرض است.
- impact بازار فراتر از سطح‌های ثبت‌شده مدل نمی‌شود.
- `partial_fill` می‌تواند معنای «snapshot در `depth_levels` بریده شده» داشته باشد،
  نه «بازار نازک است».
- رانش قیمت در طول تأخیر مدل نمی‌شود؛ لذا نتیجه خوش‌بینانه‌تر از بازار واقعی است
  و باید محافظه‌کارانه تفسیر شود.
- هزینهٔ رفت‌وبرگشت از همان مدل Run 3 می‌آید و **کف هزینه** است، نه بازده مورد
  انتظار.

## ۷. تست

- `tests/test_paper_fill_simulation.py`: گیت intent، تازگی در زمان پرکردن، عدم
  استفاده از دادهٔ آینده، اثر صف، بازاستفاده از مدل هزینه، قطعیت (determinism)،
  ایزوله‌بودن importها و رفتار ledger.
- `tests/test_paper_fill_sim_cli.py`: اجرای کامل CLI، نبود فایل بدون `--ledger`،
  تکرار idempotent، خودداری intent زنده، عدم انتخاب snapshot آینده، کد خروج ۳ با
  گزارش کامل، شمارش رکوردهای غیرقابل‌استفاده، و دروازهٔ قابلیت پرکردن: رکورد
  بدون دفترِ جدیدتر که رکورد سالم قدیمی‌تر را پنهان نمی‌کند (N75) در هر دو ترتیب،
  نام‌دار بودن رکورد بدشکل، گزارش تولیدکننده با دفتر حذف‌شده که پرکردن نمی‌دهد و
  `refused_snapshot_without_levels` را با ارجاع به `--journal` برمی‌گرداند، و
  گزارش دست‌سازِ دارای دفتر که همچنان پر می‌کند؛ و ترتیب مرحله‌ها (Run 17): هر
  وضعیت دروازهٔ intent بدون هیچ snapshot قابل‌استفاده، حفظ
  `refused_no_recorded_snapshot` برای intent معتبر، چاپ‌نشدن مقدار فیلد ناشناخته،
  یکسان‌بودن پاسخ روی مسیرهای `--snapshots`، `--journal` و `--report`، نرسیدن
  intent زنده به ledger، و شمارندهٔ `summary.intent_gate_refusals` در JSON و متن.
- `tests/test_research_isolation.py`: ماژول شبیه‌ساز در فهرست ماژول‌های پژوهش با
  allowlist ثابت import قرار دارد.
- `tests/test_journal_staged_fill.py`: قرارداد snapshot آداپتر، `observed_at`
  برابر `received_at`، تبدیل سطوح عددی به متن، سیاست‌های `mid_price`، همهٔ
  خودداری‌های نام‌دار، خوانندهٔ محدود JSONL بدون قطع جریان، مسیر انتها‌به‌انتها
  (ژورنال → `simulate_staged_fill` با `filled`/`partial_fill` و
  `execution_mode=paper_only`)، رد شدن رکورد کهنه/آینده/crossed/float-mid بدون
  پرکردن، ایزوله‌بودن importها، و مسیر CLI با اعتبارسنجی «دقیقاً یک منبع».
