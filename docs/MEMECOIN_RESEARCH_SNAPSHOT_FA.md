# snapshot تحقیق میم‌کوین — نسخهٔ ۲

## هدف

`bitpin.research_snapshot` خروجی گزارش تحقیق تکمیل‌شده را به یک سند JSON نسخه‌دار تبدیل می‌کند تا پنل و شبیه‌ساز paper بتوانند آن را بدون parse کردن متن خام RSS یا اعتماد به فیلدهای دلخواه گزارش بخوانند. این ماژول فقط از کتابخانهٔ استاندارد پایتون استفاده می‌کند و هیچ ماژول اجرا، کیف پول، سفارش، اطلاع‌رسانی یا مدل را import نمی‌کند.

این سند فقط شواهد تحقیق و paper است. هیچ سفارشی را مجاز نمی‌کند و هیچ مسیر اجرایی برای بیت‌پین نمی‌سازد.

## مرز paper-only و ممنوعیت سفارش

- هر snapshot همیشه `execution_mode="paper_only"` و `order_authorized=false` دارد.
- اگر payload گزارش `order_authorized=true` یا `execution_mode` غیر از `paper_only` داشته باشد، سازنده به‌جای بازنویسی، با خطای `invariant_violation` آن را رد می‌کند. این fail-closed است و مقدار ناامن را پنهان نمی‌کند.
- هیچ کلید، مقدار یا summary هزینه در snapshot مجوز سفارش نیست. `eligible_for_paper` فقط نتیجهٔ دروازهٔ مستقل غربالگری است و حتی آن هم اجازهٔ معامله نیست.
- snapshot هیچ کلید یا مقدار credential-like ندارد. کلیدهای `api_key`، `apikey`، `secret`، `secret_key`، `token`، `access_token`، `password`، `passwd`، `authorization`، `client_secret`، `private_key` و variants آن‌ها حذف می‌شوند. تطبیق کلید به‌صورت دقیق و بر اساس جداکننده است تا فیلدهای دامنه‌ای مثل `token_risk_status` اشتباه حذف نشوند.

## طرح‌وارهٔ نسخهٔ ۲

نسخهٔ فعلی `2` است و `SUPPORTED_SCHEMA_VERSIONS = {1, 2}` اعلام می‌شود؛ پنل هر دو نسخه را می‌پذیرد، اما نسخهٔ ۱ بلوک
`technical_scoring` ندارد و در نتیجه هیچ شناسهٔ وزنی نشان نمی‌دهد. تغییر نسخه فقط یک بلوک افزودنی است و هیچ مقدار
محاسبه‌شده‌ای را تغییر نمی‌دهد.

```json
{
  "schema_version": 2,
  "generated_at": 1700000000.0,
  "status": "completed_with_candidates",
  "execution_mode": "paper_only",
  "order_authorized": false,
  "universe": {
    "active_symbol_count": 0,
    "catalogue_symbol_count": 0,
    "scanned_symbol_count": 0,
    "unscanned_symbol_count": 0,
    "scan_coverage_pct": 0.0,
    "screened_count": 0,
    "eligible_for_paper_count": 0,
    "rejected_count": 0,
    "error_count": 0,
    "quote_scan_coverage": {}
  },
  "news": {
    "status": "headlines_only",
    "headline_count": 0,
    "source_count": 0,
    "feeds_tried": 0,
    "feeds_ok": 0,
    "feeds_failed": 0,
    "feeds": [
      {"site": "reuters.com", "ok": true, "status": 200, "entry_count": 0, "route": "proxy"}
    ]
  },
  "screened_candidates": [
    {
      "symbol": "DOGE_USDT",
      "screening_status": "rejected",
      "eligible_for_paper": false,
      "order_authorized": false,
      "screening_score": 20,
      "rejection_reasons": ["stale_market_data", "contract_risk_unknown"],
      "research_priority_rank": 2,
      "quote_volume_status": "unknown",
      "contract_risk_status": "unknown",
      "token_risk_status": "not_assessed",
      "market_integrity_status": "stale",
      "technical_score": null,
      "data_coverage_pct": null,
      "execution_feasibility_status": "not_simulated"
    }
  ],
  "screened_candidates_truncated": false,
  "shortlist": [
    {
      "symbol": "DOGE_USDT",
      "research_priority_rank": 1,
      "technical_score": 71.5,
      "data_coverage_pct": 92.0,
      "momentum_alignment": "bullish",
      "hourly_confirmation": true,
      "paper_eligible": true,
      "order_authorized": false
    }
  ],
  "shortlist_truncated": false,
  "technical_scoring": {
    "weight_set_id": "trend-weights-0123456789abcdef",
    "weight_schema_version": 1,
    "consistent": true,
    "reporting_row_count": 2,
    "execution_mode": "paper_only",
    "order_authorized": false
  },
  "rejection_reason_counts": {"stale_market_data": 1},
  "forecast_journal": {
    "status": "ok",
    "run_id": "run-abc123",
    "horizon_seconds": 900,
    "baseline_rule": "momentum-baseline-v1",
    "forecast_count": 2,
    "issued_count": 1,
    "not_issued_count": 1,
    "appended_count": 1,
    "duplicate_count": 0,
    "write_error_count": 0,
    "refusal_reason_counts": {"insufficient_history": 1},
    "error": null,
    "execution_mode": "paper_only",
    "order_authorized": false
  },
  "execution_cost_floor": {
    "configured_notional_quote": "250000.5",
    "configured_depth_levels": 10,
    "model_version": "cost-floor-v1",
    "status_counts": {"simulated": 1},
    "candidates": [
      {
        "symbol": "DOGE_USDT",
        "status": "simulated",
        "reason": "simulated",
        "model_version": "cost-floor-v1",
        "total_round_trip_cost_bps": "12.5"
      }
    ],
    "execution_mode": "paper_only",
    "order_authorized": false
  }
}
```

`forecast_journal` فقط وقتی در snapshot می‌آید که گزارش چنین summary داشته باشد، و `execution_cost_floor` فقط وقتی که config هزینه یا نتیجهٔ per-candidate موجود باشد. همهٔ بخش‌ها allowlist هستند: هر کلید ناشناخته حذف می‌شود.

`technical_scoring` همیشه در snapshot نسخهٔ ۲ هست و **یک نسخه در هر گزارش** است، نه یک نسخه در هر نامزد. این بلوک
از `technical_analysis.technical_opportunity` هر نامزد و از فیلدهای `weight_set_id`/`weight_schema_version` هر ردیف
shortlist ساخته می‌شود:

- اگر هیچ ردیفی این جفت را گزارش نکند، هر دو مقدار `null`، `consistent=false` و `reporting_row_count=0` است.
- اگر همهٔ ردیف‌های گزارش‌دهنده روی یک شناسه توافق داشته باشند، همان شناسه و همان نسخه با `consistent=true` می‌آید.
- اگر شناسه‌ها اختلاف داشته باشند، `weight_set_id=null`؛ اگر نسخه‌ها اختلاف داشته باشند، `weight_schema_version=null`؛ در هر دو حالت `consistent=false`. هیچ شناسه‌ای حدس زده یا به ردیف «اکثریت» نسبت داده نمی‌شود.
- شناسهٔ بیش از ۸۰ نویسه یا بدشکل (برای مثال دارای فاصله یا کاراکتر غیرمجاز) به‌جای برش‌خوردن، دور انداخته می‌شود؛ بریدن یک شناسه، شناسهٔ جعلی می‌سازد.
- این شناسه **به‌گزارش تولیدکننده** است. snapshot عمداً `bitpin/candle_analysis.py` را import نمی‌کند، بنابراین هش وزن‌ها را بازمحاسبه نمی‌کند و ادعای تأیید مستقل ندارد؛ فقط شکل و هم‌خوانی ردیف‌ها را بررسی می‌کند.
- این بلوک هیچ امتیاز، رتبه، پوشش داده یا مقدار محاسبه‌شده‌ای را تغییر نمی‌دهد و `order_authorized` آن همیشه `false` است.

### قواعد allowlist و متن

- فقط کلیدهای تعریف‌شده در بالا کپی می‌شوند. کلیدهای ناشناخته، فیلدهای decoy و هر کلید credential-like حذف می‌شوند.
- `screened_candidates` و `shortlist` ترتیب گزارش اصلی را حفظ می‌کنند. صرفه‌جویی در ذخیره‌سازی هرگز ترتیب یا eligibility را تغییر نمی‌دهد.
- متن‌ها حداکثر ۱۲۰ نویسه، شناسه‌ها حداکثر ۸۰ نویسه، و reasonها حداکثر ۶۴ نویسه با الگوی `[a-z][a-z0-9_]*` هستند.
- متن خام تیتر RSS، URL فید، متن خطا و فیلدهای آزاد خبری کپی نمی‌شوند. فقط شمارنده‌ها و شناسهٔ امن منبع (مثل `site` و `route`) نگه داشته می‌شوند.
- خروجی canonical است: `json.dumps` با `sort_keys=True`، جداکنندهٔ `,` و `:` و UTF-8. برای ورودی برابر، بایت خروجی برابر است.
- سقف اندازه ۱ مگابایت است. تعداد نامزدها حداکثر ۲۰۰ و shortlist حداکثر ۵۰ ردیف است؛ در صورت عبور، پرچم `*_truncated` روی `true` قرار می‌گیرد.

## استفاده

حالت عادی بدون نوشتن فایل (stdout دقیقاً مثل قبل):

```bash
python scripts/memecoin_research.py --quote IRT --quote USDT --max-symbols 100
```

ذخیرهٔ اتمیک snapshot پس از گزارش تکمیل‌شده:

```bash
python scripts/memecoin_research.py \
  --quote IRT --quote USDT --max-symbols 100 \
  --save /var/lib/bitpin-memecoin-research/research.json
```

- `--save` فقط پس از گزارش با وضعیت `completed_with_candidates`، `completed_no_markets` یا `completed_with_errors` می‌نویسد. گزارش ناتمام چیزی نمی‌نویسد.
- `--save` با `--evaluate-journal` ترکیب نمی‌شود؛ حالت ارزیابی چیزی نمی‌نویسد.
- بدون `--save` هیچ فایلی نوشته نمی‌شود و stdout برای ورودی برابر بایت‌به‌بایت ثابت می‌ماند.
- `--save` روی `--format text` هم کار می‌کند: stdout متن خلاصه است و فایل ذخیره‌شده همچنان snapshot JSON است.

## مسیر و مالکیت

مسیر پیشنهادی و پایدار:

```text
/var/lib/bitpin-memecoin-research/research.json
```

- پوشه باید از قبل وجود داشته باشد. CLI پوشه نمی‌سازد و برای پوشهٔ ناموجود با کد `invalid_target` شکست می‌خورد.
- مالک فایل همان کاربر سرویسی است که CLI را اجرا می‌کند (مثلاً کاربر سرویس تحقیق، نه root). حالت پیشنهادی فایل `0640` و مالکیت `bitpin:bitpin` یا معادل آن است.
- پوشه باید فقط برای همان کاربر و گروه سرویس قابل نوشتن باشد. هیچ secret یا credential در این مسیر ذخیره نمی‌شود.
- نوشتن با فایل موقت در همان پوشه و سپس `os.replace` انجام می‌شود. خواننده یا فایل کامل قبلی را می‌بیند یا فایل کامل جدید را؛ فایل نیمه‌نوشته دیده نمی‌شود.
- هدف symlink یا غیر-regular (مثل FIFO، دستگاه، یا پوشه) پذیرفته نمی‌شود. هدف باید فایل معمولی موجود یا مسیر جدید در پوشهٔ موجود باشد.

## نگهداری و retention

- هر اجرا فایل canonical را اتمیک جایگزین می‌کند. بنابراین فقط آخرین snapshot در آن مسیر می‌ماند و رشد بی‌پایان رخ نمی‌دهد.
- برای آرشیو تاریخی، فایل را بیرون از این مسیر و با سیاست retention خودتان کپی کنید؛ این کار بخشی از CLI نیست.
- سقف اندازه ۱ مگابایت است. اگر snapshot بزرگ‌تر شود، با `snapshot_too_large` رد می‌شود و فایل قبلی دست‌نخورده می‌ماند.

## شکست و تعمیر

اگر ذخیره شکست بخورد:

1. گزارش کامل همچنان در stdout چاپ می‌شود؛ داده از دست نمی‌رود.
2. یک خط نام‌دار در stderr چاپ می‌شود: `research snapshot error: <code>: <detail>`.
3. کد خروج متمایز `5` برگردانده می‌شود. این کد با `2` (نتیجهٔ تحقیق ناتمام) و `3` (شکست journal) متفاوت است.

کدهای خطا:

| کد | معنا | تعمیر |
|---|---|---|
| `invalid_payload` | payload نگاشت نیست یا گزارش تکمیل نشده | اجرای تحقیق را کامل کنید؛ گزارش ناتمام ذخیره نمی‌شود |
| `invariant_violation` | گزارش ادعای سفارش یا حالت غیر-paper دارد | کد تولید گزارش را بررسی کنید؛ هرگز مقدار را دستی به paper تغییر ندهید |
| `invalid_target` | مسیر خالی، پوشهٔ ناموجود، symlink یا هدف غیر-regular | پوشهٔ موجود و فایل معمولی انتخاب کنید؛ symlink را جایگزین نکنید |
| `snapshot_too_large` | خروجی از سقف ۱ مگابایت بیشتر است | دامنهٔ اسکن را کوچک‌تر کنید یا سقف را در کد با بازبینی تغییر دهید |
| `write_failed` | خطای I/O در نوشتن فایل موقت یا replace | فضای دیسک، مجوز پوشه و مالکیت را بررسی کنید و دوباره اجرا کنید |

فایل موقت با نام `.research-snapshot-*.tmp` در همان پوشه ساخته می‌شود و در هر شکست پاک می‌شود. اگر پس از قطع ناگهانی فایل موقت باقی ماند، پس از بررسی مالکیت و محتوا می‌توان آن را حذف کرد؛ فایل canonical هرگز دستی ویرایش نمی‌شود. برای ترمیم، اجرای تحقیق را تکرار کنید.

## مشاهده در پنل

صفحهٔ «پژوهش و داده‌ها» (`/research`) یک منبع ششم با کلید `memecoin_research` دارد که همین فایل را از مسیر ثابت
`/var/lib/bitpin-memecoin-research/research.json` فقط‌خواندنی می‌خواند. این خواندن از مسیر درخواست کاربر یا آرگومان
CLI نمی‌آید و از همان خوانندهٔ محدود بقیهٔ منابع استفاده می‌کند: سقف اندازه، رد symlink/FIFO/دستگاه، رد کلید تکراری
و رد عدد نامتناهی.

قواعد پذیرش در پنل سخت‌گیرانه و fail-closed است:

| شرط | نتیجهٔ رد |
|---|---|
| فایل وجود ندارد | `missing` (نه «صفر کاندید») |
| `schema_version` عدد صحیح در `{1, 2}` نیست | `invalid` |
| `execution_mode` برابر `paper_only` نیست | `invalid` |
| `order_authorized` دقیقاً `false` نیست | `invalid` |
| `status` در `completed_with_candidates`، `completed_no_markets`، `completed_with_errors` نیست | `invalid` |
| `generated_at` بیرون از پنجرهٔ ۱۲ ساعته یا در آینده است | `stale` |

پنل فقط این فیلدها را نمایش می‌دهد: شمار نمادهای کاتالوگ/اسکن‌شده/ردشده/واجد شرایط paper، تاریخچهٔ دلایل رد،
فهرست کوتاه (نماد، رتبه، امتیاز فنی، پوشش داده، واجد شرایط paper)، حداکثر ۲۰ کاندید (نماد، وضعیت غربالگری، امتیاز،
رتبه، دلایل رد) و در صورت وجود، یک ردیف «شناسهٔ وزن‌های امتیازدهی (به‌گزارش تولیدکننده)» با نسخهٔ طرح وزن، هم‌خوانی
ردیف‌ها و شمار ردیف‌های گزارش‌دهنده. پنل این شناسه را فقط بازنشر می‌کند و آن را بازمحاسبه یا تأیید نمی‌کند؛ شناسهٔ
بدشکل هرگز رندر نمی‌شود و به‌جای آن «ثبت نشده» نمایش داده می‌شود. فیلدهای ناشناخته، متن دارای کاراکتر کنترلی،
نماد یا دلیل نامعتبر، عدد بزرگ‌تر از سقف و ردیف‌های غیرنگاشتی حذف می‌شوند و حذف‌شدنشان به کاربر گفته می‌شود. همهٔ
متن‌ها هنگام رندر دوباره escape می‌شوند.

از Run 10c دو بلوک منتشرشدهٔ اسنپ‌شات هم رندر می‌شوند و اگر در سند نباشند، صریحاً «ثبت نشده» نمایش داده می‌شوند:

- **شواهد خبری**: سطح ریسک خبر، شمار تیتر/منبع و شمار فیدهای تلاش‌شده/موفق/ناموفق، به‌همراه حداکثر ۸ ردیف فید
  (نام، موفق/ناموفق، کد وضعیت، تعداد ورودی، مسیر). نبود بلوک به معنی «هیچ خبری نبود» نیست و شمارش تیتر، درستی یا
  اثرگذاری خبر را تأیید نمی‌کند.
- **کف هزینهٔ اجرا (برآورد پژوهشی)**: مبلغ اسمی و سطوح عمق پیکربندی‌شده، نسخهٔ مدل هزینه، شمار وضعیت‌های
  امکان‌سنجی و حداکثر ۱۰ ردیف کاندید (نماد، وضعیت، دلیل، نسخهٔ مدل، هزینهٔ رفت‌وبرگشت bps). بلوکی که
  `execution_mode` آن `paper_only` نباشد یا `order_authorized` آن دقیقاً `false` نباشد کنار گذاشته می‌شود؛ نبود
  بلوک به معنی هزینهٔ صفر نیست.

هیچ وضعیت پذیرفته‌شده‌ای در پنل «سبز» یا «تازه» نمایش داده نمی‌شود و این بخش هیچ دکمهٔ سفارش، فعال‌سازی یا
تغییر تنظیمات ندارد. اسنپ‌شات در پنل فقط شاهد ذخیره‌شده است: نه مجوز معامله، نه اثبات واجد شرایط بودن paper و
نه ادعای دقت پیش‌بینی.

## محدودیت‌ها

- snapshot فقط آنچه گزارش داده را بازتاب می‌دهد؛ کیفیت دادهٔ عمومی، دقت forecast یا واقع‌گرایی fill را اثبات نمی‌کند.
- `order_authorized=false` یک مرز است، نه تأیید سودآوری یا eligibility.
- این ماژول مسیر DEX/on-chain نمی‌سازد و هیچ دادهٔ on-chain را به مسیر سفارش بیت‌پین وارد نمی‌کند.
- زمان‌بندی خودکار تحقیق تا وقتی workflow روی شاخهٔ پیش‌فرض و با اجازهٔ مالک فعال نشود بی‌اثر است؛ این سند آن را فعال نمی‌کند.
