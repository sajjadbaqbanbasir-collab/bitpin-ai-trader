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
می‌شوند.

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

## ۴. اجرای CLI

```
python scripts/paper_fill_sim.py --snapshots recorded.jsonl --intents intents.jsonl \
       [--ledger fills.jsonl] [--latency-seconds 2] [--queue-ahead-ratio 0.5] \
       [--max-snapshot-age-seconds 120] [--taker-fee-rate 0.0035] \
       [--max-intents 200] [--format json|text]
```

- `--report PATH` جایگزین `--snapshots` برای گزارش پژوهش ذخیره‌شده است.
- بدون `--ledger` هیچ فایلی نوشته نمی‌شود.
- کدهای خروج: `0` گزارش تولید شد؛ `2` ورودی خوانده/تفسیر نشد؛ `3` نوشتن ledger
  شکست خورد **ولی** گزارش کامل روی stdout چاپ شد.
- گزارش شامل شمارش وضعیت‌ها، جمع quote شبیه‌سازی‌شده، `net_quote`، میانگین
  `total_round_trip_cost_bps`، فرض‌ها و محدودیت‌ها است.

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
  گزارش کامل، و شمارش رکوردهای غیرقابل‌استفاده.
- `tests/test_research_isolation.py`: ماژول شبیه‌ساز در فهرست ماژول‌های پژوهش با
  allowlist ثابت import قرار دارد.
