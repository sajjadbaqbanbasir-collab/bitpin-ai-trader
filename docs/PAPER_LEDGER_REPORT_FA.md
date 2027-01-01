# گزارش تجمیعی ledger شبیه‌سازی fill کاغذی (فقط‌خواندنی)

ماژول `bitpin/paper_ledger_report.py` نخستین مصرف‌کنندهٔ فقط‌خواندنی ledger
`scripts/paper_fill_sim.py --ledger` است. تا پیش از این، ledger شبیه‌سازی staged fill
فقط نوشته می‌شد و هیچ مسیر محصولی آن را تجمیع نمی‌کرد؛ یعنی شواهد کاغذی وجود داشت
ولی گزارش عملکردی از آن ساخته نمی‌شد. این ماژول آن شکاف را با یک گزارش
deterministic و paper-only پر می‌کند.

این گزارش هیچ سفارشی نمی‌سازد، هیچ ledger را تغییر نمی‌دهد، هیچ معیار eligibility یا
مسیر سفارش را عوض نمی‌کند و هیچ ادعای سوددهی ندارد. همهٔ خروجی‌ها
`execution_mode="paper_only"`، `order_authorized=false` و
`profitability_claim=false` را حفظ می‌کنند.

## ورودی و مبنا

- ورودی فقط یک مسیر ledger JSONL است که با `JsonlPaperFillLedger.inspect()` خوانده
  می‌شود. `inspect()` فایل را با پرچم فقط‌خواندنی و `O_NOFOLLOW` باز می‌کند و
  اعتبارسنجی سخت‌گیرانه (schema، `fill_id`، `content_hash`، paper-only بودن) را
  انجام می‌دهد.
- فیلدهای اقتصادی موجود در هر رکورد: `spent_quote`، `received_quote`،
  `entry_fee_quote`، `exit_fee_quote`، `net_quote` و `total_round_trip_cost_bps`.
- واحدها: مقادیر quote بر حسب **واحد دارایی quote همان نماد** هستند
  (`quote_unit="quote_asset_units"`). ledger شناسهٔ ارز را ذخیره نمی‌کند، بنابراین
  جمع مبالغ دو نماد با quote متفاوت فقط «جمع خام همان فیلد» است و معنای اقتصادی
  مشترک ندارد. `total_round_trip_cost_bps` بر حسب **بیسیس‌پوینت** است
  (`cost_bps_unit="basis_points"`؛ ۱ bps = ۰٫۰۱٪).
- همهٔ محاسبات روی `Decimal(str(value))` انجام می‌شود، چون ledger اعداد را به شکل
  float ذخیره می‌کند و جمع float قابل قبول نیست. خروجی عددی به‌صورت رشتهٔ دهدهی
  بدون نماد علمی منتشر می‌شود.

## ترتیب تجمیع و deterministic بودن

- ترتیب رکوردها `(recorded_at, fill_id, content_hash)` است، نه ترتیب خطوط فایل.
  بنابراین جابه‌جایی خطوط فایل هیچ تجمیعی، از جمله منحنی drawdown، را تغییر نمی‌دهد.
- دو اجرا روی بایت‌های یکسان، JSON یکسان (با `sort_keys=True`) تولید می‌کند.
- مسیر فایل در خروجی گزارش نمی‌آید تا خروجی فقط به محتوای ledger وابسته باشد.

## معیارهای محاسبه‌شده

| میدان | تعریف |
|---|---|
| `sums.spent_quote` … `sums.net_quote` | جمع دقیق پنج فیلد اقتصادی روی همهٔ رکوردها و به تفکیک نماد |
| `turnover.gross_traded_quote` | `Σ spent_quote + Σ received_quote` (گردش ناخالص معامله‌شده) |
| `round_trip_cost_bps` | کمینه، میانه، بیشینه و میانگین `total_round_trip_cost_bps`؛ میانهٔ نمونهٔ زوج، میانگین دو مقدار میانی است |
| `net_quote_distribution` | تعداد `net_quote > 0`، `== 0`، `< 0`، `win_ratio = positive / n`، `gross_profit_quote`، `gross_loss_quote` و `profit_to_loss_ratio = gross_profit / gross_loss` |
| `drawdown.max_drawdown_quote` | بیشترین افت از سقف در منحنی تجمعی `net_quote` که از صفر شروع می‌شود |
| `drawdown.max_drawdown_ratio` | همان افت تقسیم بر سقف؛ اگر سقف هرگز بالای صفر نرود `null` است (تقسیم بر صفر انجام نمی‌شود) |
| `drawdown.peak_fill_id` / `trough_fill_id` | شناسهٔ fill سقف و کف همان افت |
| `return_ratios.gross_return_ratio` | `(Σ received_quote − Σ spent_quote) / Σ spent_quote` — بازده ناخالص روی notional واقعاً به‌کار‌رفته |
| `return_ratios.net_return_ratio` | `Σ net_quote / Σ spent_quote` — بازده خالص پس از fee و slippage مدل‌شده |
| `return_ratios.fee_share_ratio` | `(Σ entry_fee_quote + Σ exit_fee_quote) / Σ spent_quote` — سهم fee مدل‌شده از notional به‌کار‌رفته |
| `return_ratios.deployed_notional_quote` | `Σ spent_quote`؛ مخرج هر سه نسبت بالا |
| `return_ratios.basis` | همیشه `"deployed_notional_quote"` تا مبنای نسبت صریح باشد |
| `return_ratios.unavailable_reason` | وقتی مخرج نامثبت است، دلیل `null` بودن نسبت‌ها؛ در حالت عادی `null` |
| `confidence_interval` | فاصلهٔ اطمینان اعلام‌شده: `mean ± z · s / √n` روی `net_quote` هر رکورد، با `z=1.96` پیش‌فرض و `method="normal_approximation_z_times_sample_std_over_sqrt_n"` |

قواعد صریح:

- `profit_to_loss_ratio` وقتی `gross_loss == 0` باشد `null` است و هرگز `inf` نیست.
- `gross_return_ratio` و `net_return_ratio` وقتی `Σ spent_quote <= 0` باشد `null` هستند، هرگز
  `0`، `inf` یا `NaN`؛ دلیل در `return_ratios.unavailable_reason` می‌آید. «صفر اندازه‌گیری‌شده»
  (مخرج مثبت و بازده واقعاً صفر) از «بدون مخرج» جدا نگه داشته می‌شود.
- تفاضل `gross_return_ratio − net_return_ratio` همان سهم fee مدل‌شده از notional به‌کار‌رفته است
  که `fee_share_ratio` آن را مستقیم گزارش می‌کند. این اتحاد روی جمع‌های
  quantize‌نشده برقرار است؛ هر نسبت مستقل quantize می‌شود.
- `confidence_interval` وقتی `n < max(2, min_records)` باشد `null` است. این فاصله
  یک تقریب نرمال اعلام‌شده است، نه آزمون معناداری.
- `drawdown` روی منحنی سود تحقق‌یافتهٔ `net_quote` است، نه منحنی equity؛ پوزیشن
  باز و سود تحقق‌نیافته در آن نیست.
- هر رکورد `partial_fill` یک مشاهدهٔ مستقل با اندازهٔ fill‌شدهٔ خودش است؛ به
  notional هدف مقیاس نمی‌شود و باقی‌ماندهٔ پرنشده استنتاج نمی‌شود.

## معیارهایی که عمداً گزارش نمی‌شوند

- **نرخ پرشدن (fill rate) و نرخ رد (refusal rate):** ledger فقط `filled` و
  `partial_fill` را می‌پذیرد
  (`_record_from_result` هر نتیجهٔ دیگر را با خطا رد می‌کند)، پس هیچ جمعیت
  intent تلاش‌شده یا ردشده‌ای در فایل نیست. نرخ پرشدن قابل استخراج نیست و
  گزارش نمی‌شود. مقدار `intent_outcome_coverage` همیشه
  `"unavailable_from_ledger"` است و دلیل آن در `intent_outcome_reason` می‌آید.
- **نرخ برد در سطح intent:** همان محدودیت بالا؛ فقط نرخ برد در سطح رکورد
  (`win_ratio`) گزارش می‌شود.
- **بازده نسبت به benchmark:** ledger هیچ سری قیمت benchmark و هیچ موجودی کیف
  پول ذخیره نمی‌کند. `benchmark_coverage="unavailable_from_ledger"` و دلیل آن در
  `benchmark_reason` می‌آید. بازده درصدی روی سرمایه هم محاسبه نمی‌شود.
- **بازده روی سرمایه (portfolio/capital return):** ledger موجودی کیف پول ندارد.
  آن‌چه گزارش می‌شود بازده روی **notional واقعاً به‌کار‌رفته** است
  (`return_ratios.basis="deployed_notional_quote"`)، نه بازده روی سرمایه؛ سرمایهٔ
  به‌کار‌نرفته، پوزیشن باز و سود تحقق‌نیافته در آن نیست. این تفکیک در
  `limitations` نیز صریح آمده است.

## وضعیت‌ها و حالت‌های امتناع

| `status` | معنا | مقادیر تجمیعی |
|---|---|---|
| `ok` | ledger پاک و نمونه به‌اندازهٔ کافی است | محاسبه می‌شوند |
| `empty` | فایل وجود ندارد یا خالی است | همه `null`؛ شمارنده‌ها صفر |
| `insufficient_sample` | `0 < n < min_records` | همه `null`؛ شمارنده‌ها و فهرست رکوردها گزارش می‌شوند |
| `refused_corrupt_ledger` | خط خراب، خط آخر ناقص، یا تکرار `fill_id` | همه `null`، `records=[]`، `corrupt_lines` و `truncated_final_line` گزارش می‌شوند |
| `refused_unreadable_ledger` | ledger قابل خواندن ایمن نیست (مثلاً فایل معمولی تک‌لینک نیست) | همه `null` |

دلیل امتناع در حالت corrupt صریح است: `inspect()` خطوط خراب را از `records` حذف
می‌کند و فقط شمارهٔ آن‌ها را در `corrupt_lines` می‌آورد؛ اگر گزارش‌دهنده این وضعیت را
نادیده بگیرد، میانگین روی شواهد ناقص ارائه می‌کند. تکرار یک `fill_id` هم امتناع
می‌کند، چون شمارش هر خط یعنی دوبار شمردن همان fill شبیه‌سازی‌شده. بنابراین هر تجمیع عددی
(`totals`، `symbols`، `record_count`، `filled_count`، `partial_fill_count`،
`ledger_schema_versions`) در این حالت `null` است و هیچ میانگینی از رکوردهای باقی‌مانده
ساخته نمی‌شود. «تهی» و «نمونهٔ ناکافی» هم هرگز صفر گزارش نمی‌شوند تا با اندازه‌گیری
واقعی اشتباه نشوند.

## ساختار خروجی

کلیدهای سطح بالا: `schema_version` (نسخهٔ گزارش)، `ledger_schema_versions`،
`status`، `status_reason`، `record_count`، `filled_count`، `partial_fill_count`،
`corrupt_lines`، `truncated_final_line`، `records`، `symbols`، `totals`،
`quote_unit`، `cost_bps_unit`، `config` (`min_records`، `confidence_z`،
`confidence_method`)، `intent_outcome_coverage`، `intent_outcome_reason`،
`benchmark_coverage`، `benchmark_reason`، `limitations`، `assumptions`،
`execution_mode`، `order_authorized`، `profitability_claim`.

`totals` و هر بلوک داخل `symbols` این کلیدها را دارند: `record_count`،
`filled_count`، `partial_fill_count`، `first_recorded_at`، `last_recorded_at`،
`sums`، `turnover`، `return_ratios`، `round_trip_cost_bps`، `net_quote_distribution`،
`drawdown`، `confidence_interval`. شکل `sums` بدون تغییر مانده است؛ نسبت‌های بازده در
بلوک جداگانهٔ `return_ratios` می‌آیند تا مصرف‌کنندهٔ قدیمی `sums` نشکند.
`schema_version` گزارش از `1` به `2` افزایش یافت چون قرارداد خروجی کلیدهای جدید گرفت.

هر ردیف `records` شامل `fill_id`، `symbol`، `status`، `partial_fill`،
`recorded_at`، `decision_at`، `target_notional_quote`، `spent_quote`،
`received_quote`، `entry_fee_quote`، `exit_fee_quote`، `net_quote` و
`total_round_trip_cost_bps` است. مقادیر quote و نسبت‌ها رشتهٔ دهدهی‌اند؛
`recorded_at` و `decision_at` همان عدد JSON ذخیره‌شده در ledger هستند.

## اجرای خط فرمان

```bash
python scripts/paper_ledger_report.py --ledger /var/lib/bitpin-bot/paper-fills.jsonl
python scripts/paper_ledger_report.py --ledger paper-fills.jsonl --format text
python scripts/paper_ledger_report.py --ledger paper-fills.jsonl --min-records 10 --confidence-z 1.96
```

- `--ledger PATH` اجباری است؛ `--format json|text` پیش‌فرض `json` است.
- `--min-records N` آستانهٔ نمونهٔ حداقلی برای ارائهٔ تجمیع است (پیش‌فرض ۵). این
  عدد یک آستانهٔ گزارش‌دهی است، نه حد ریسک و نه آستانهٔ ارتقا.
- `--confidence-z Z` ضریب z فاصلهٔ اطمینان اعلام‌شده است (پیش‌فرض ۱٫۹۶).

کدهای خروج:

| کد | معنا |
|---|---|
| `0` | `ok` |
| `2` | ورودی نامعتبر (آرگومان یا مقدار نامعتبر) |
| `4` | `empty` یا `insufficient_sample` |
| `5` | `refused_corrupt_ledger` یا `refused_unreadable_ledger` |

فرمان کاملاً آفلاین است: هیچ درخواست شبکه، هیچ کلید API، هیچ اتصال به بیت‌پین و
هیچ مسیر سفارشی ندارد و ledger را تغییر نمی‌دهد.

## تست‌ها

`tests/test_paper_ledger_report.py` شامل تست‌های تجمیع دستی‌محاسبه‌شده با
`Decimal`، گردش، آماره‌های cost bps، drawdown روی منحنی چندمرحله‌ای، سود به زیان با
حالت بدون زیان، فاصلهٔ اطمینان و حالت `null` آن، ledger خالی، نمونهٔ ناکافی، خط
خراب، خط آخر ناقص، ledger غیرقابل خواندن، گروه‌بندی per-symbol، دقت عددی،
determinism، استقلال از ترتیب خطوط، عدم تغییر فایل مبدأ، پرچم‌های ثابت خروجی،
ایزوله‌سازی import و کدهای خروج CLI است.

کلاس `ReturnRatioTests` (N90) نسبت‌های بازده را پوشش می‌دهد: مقدار دستی‌محاسبه‌شدهٔ
ناخالص/خالص روی ledger برد/باخت مختلط، برابری با `(Σreceived−Σspent)/Σspent` و
`Σnet_quote/Σspent`، برابری تفاضل ناخالص−خالص با سهم fee، نسبت مستقل هر نماد،
`null` بودن هنگام `Σ spent_quote` صفر و منفی، `null` ماندن در حالت‌های
امتناع/تهی/کم‌نمونه، صفر اندازه‌گیری‌شده که `null` نیست، نبود `Infinity`/`NaN`،
حضور نسبت‌ها در خروجی JSON و متن، تفکیک «بازده روی notional به‌کار‌رفته» از
«بازده روی سرمایه» در `limitations`، و determinism/استقلال از ترتیب خطوط.

اجرای فقط این تست‌ها:

```bash
PYTHONDONTWRITEBYTECODE=1 TZ=UTC python3 -m unittest tests.test_paper_ledger_report
```

## آنچه برای تکمیل ردیف ۲۴ ماتریس باقی است

این گزارش ردیف ۲۲ (Paper Broker) را به ردیف ۲۴ (Performance Analytics) وصل می‌کند،
اما ردیف ۲۴ را کامل نمی‌کند. معیار پذیرش آن ردیف «بازده، benchmark، drawdown و
ریسک از ledger واقعی Paper» است. با اجرای N90 معیار **بازده** برآورده شد:
`return_ratios.gross_return_ratio` و `return_ratios.net_return_ratio` بازده درصدی روی
notional به‌کار‌رفته را می‌دهند (تست:
`tests/test_paper_ledger_report.py::ReturnRatioTests`). موارد زیر همچنان باز است:

1. **benchmark:** هیچ سری قیمت مرجع در ledger نیست؛ برای ادعای بازده نسبت به
   benchmark باید یک منبع قیمت مرجع نسخه‌بندی‌شده و رایگان به‌صورت شواهد جداگانه
   ثبت شود. تا آن زمان این معیار «قابل ارائه نیست».
2. **بازده روی سرمایه:** ledger موجودی کیف پول ندارد؛ بازده درصدی روی سرمایه نیازمند
   سری equity یا موجودی اولیهٔ اعلام‌شده است. `return_ratios` عمداً بازده روی
   notional به‌کار‌رفته است و جای این معیار را نمی‌گیرد.
3. **نرخ پرشدن و نرخ رد:** نیازمند ثبت intentهای تلاش‌شده در یک فایل جداگانه است؛
   ledger فعلی فقط fill را می‌پذیرد.
4. **ریسک:** سنجه‌های ریسک (مواجهه، تمرکز، سقف زیان) به داده‌های کیف پول و
   portfolio بستگی دارند و در این گزارش نیستند.
5. **دادهٔ واقعی:** تا زمانی که یک ledger با fillهای واقعیِ ثبت‌شده از snapshotهای
   عمومی در دسترس نباشد، اعداد این گزارش فقط شاهد کارکرد مسیر هستند، نه شاهد
   عملکرد بازار. نسبت‌های بازده هم از همین مدل هزینهٔ محافظه‌کارانه می‌آیند و شاهد
   سوددهی نیستند.
