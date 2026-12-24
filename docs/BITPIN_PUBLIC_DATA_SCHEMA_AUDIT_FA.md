# ممیزی قرارداد دادهٔ عمومی Bitpin

تاریخ بررسی: 2026-12-24  
شاخهٔ هدف: `feature/memecoin-intelligence-paper-first`  
وضعیت: پژوهش مستنداتی؛ هنوز پاسخ خام زندهٔ endpointها از داخل CI ثبت نشده است.

## نتیجهٔ اجرایی

تا زمان ثبت و اعتبارسنجی پاسخ خام زنده، فیلد `quote_volume_24h` باید `unknown` بماند. هیچ فیلد حجمی حدس‌زده یا با حجم دارایی پایه جایگزین نشود.

## منابع رسمی SDK و fixtureهای آن

منبع اصلی: [Bitpin official SDK](https://github.com/bitpin-dev/bitpin-sdk)

- [Ticker fixture](https://github.com/bitpin-dev/bitpin-sdk/blob/main/fixtures/public_get_mkt_tickers.json)
  - نمونهٔ fixture شامل `symbol`, `price`, `daily_change_price`, `low`, `high`, `timestamp` است.
  - در این fixture فیلد حجم پایه یا حجم مظنه وجود ندارد.
- [Candle fixture](https://github.com/bitpin-dev/bitpin-sdk/blob/main/fixtures/public_get_mkt_candles.json)
  - نمونهٔ OHLCV شامل `open`, `close`, `low`, `high`, `volume`, `ts`, `resolution`, `time` است.
  - SDK رسمی OHLCV را به شکل `[timestamp_ms, open, high, low, close, volume]` تعریف می‌کند؛ `volume` حجم کندل است و مستندات آن را حجم مظنه معرفی نمی‌کند.
  - ضرب حجم پایه در close فقط تخمین گردش مالی است، نه turnover دقیق. این تخمین نباید در فیلد الزامی `quote_volume_24h` قرار بگیرد.
- [Recent matches fixture](https://github.com/bitpin-dev/bitpin-sdk/blob/main/fixtures/public_get_mth_matches_symbol.json)
  - نمونهٔ معامله شامل `price`, `base_amount`, `quote_amount`, `side`, `time` است.
  - SDK رسمی `fetch_trades` را «معاملات اخیر» توصیف می‌کند و `since` و `limit` را پس از دریافت، سمت کلاینت فیلتر می‌کند؛ بنابراین وجود `quote_amount` در معاملات اخیر به‌تنهایی پوشش کامل ۲۴ ساعت را تضمین نمی‌کند.
- [Markets fixture](https://github.com/bitpin-dev/bitpin-sdk/blob/main/fixtures/public_get_mkt_markets.json)
  - نمونه شامل نماد، base، quote، tradable/suspended و precision است؛ آدرس قرارداد توکن در آن وجود ندارد.
- [Public networks fixture](https://github.com/bitpin-dev/bitpin-sdk/blob/main/fixtures/public_get_mkt_networks.json)
  - نمونه شامل کد شبکه، نام و الگوی آدرس واریز/برداشت است؛ این الگو، آدرس قرارداد توکن نیست.
- [Official market-data documentation](https://github.com/bitpin-dev/bitpin-sdk/blob/main/docs/en/market-data.md)
  - روش‌های عمومی بدون API key شامل markets، currencies، networks، tickers، order book، trades و OHLCV است.
- [Official API endpoint specification](https://github.com/bitpin-dev/bitpin-sdk/blob/main/spec/bitpin.yaml)
  - endpointهای عمومی candles و networks را فهرست می‌کند.

## تصمیم‌های ایمنی برای پیاده‌سازی

1. فهرست فعلی `_QUOTE_VOLUME_KEYS` فقط نامزدهای استخراج است؛ تا زمانی که پاسخ خام زندهٔ Bitpin وجود فیلد را اثبات نکند، هیچ‌یک به‌عنوان schema قطعی تلقی نشود.
2. مقدار `base volume` هرگز به‌عنوان `quote volume` استفاده نشود.
3. معاملات اخیر فقط زمانی می‌توانند گردش مالی ۲۴ساعته را بسازند که API پوشش کامل بازه، صفحه‌بندی قابل پیمایش و timestampهای بدون شکاف را تضمین کند؛ مستندات/fixture فعلی چنین تضمینی نمی‌دهند.
4. مجموع `quote_amount` در نمونهٔ محدود معاملات اخیر فقط یک مقدار نمونه/بازهٔ مشاهده‌شده است، نه ۲۴h turnover.
5. کندل‌ها می‌توانند برای تحلیل روند استفاده شوند. تخمین `sum(volume × close)` باید جداگانه با برچسب estimated ثبت شود و تا زمان اعتبارسنجی خطای تخمین، جایگزین فیلد الزامی quote volume نشود.
6. تا وقتی حجم مظنهٔ معتبر موجود نیست، سیاست fail-closed باید نامزد را رد کند.

## نتیجهٔ بررسی ریسک قرارداد

از fixtureهای رسمی markets و networks نمی‌توان آدرس قرارداد توکن را استخراج کرد. `address_pattern` فقط قالب آدرس شبکه است و نباید به‌عنوان contract address استفاده شود.

برای contract-risk provider باید نگاشت مستقل و قابل ممیزی `Bitpin asset code → chain/network → verified contract address` از منبع معتبر و قابل استناد (مثلاً وب‌سایت رسمی پروژه و explorer همان شبکه) فراهم شود. در نبود نگاشت قطعی، وضعیت باید `unknown` باقی بماند؛ تطبیق صرفاً بر اساس نام یا ticker ممنوع است.

## کار بعدی

- در یک اجرای read-only از CI، پاسخ زندهٔ ticker/markets/currencies/networks و نمونهٔ محدود candles/matches برای چند نماد ثبت شود؛ فقط کلیدهای JSON و metadata غیرحساس در گزارش debug ذخیره شوند.
- schema زنده با fixtureهای SDK مقایسه شود.
- در صورت نبود quote turnover رسمی، برای screening سخت‌گیرانه حجم مظنه همچنان unknown باقی بماند؛ تخمین کندلی فقط یک معیار تحلیلی مجزا باشد.
- پیش از افزودن provider قرارداد، طرح نگاشت verified و تست‌های fail-closed تهیه شود.

هیچ API key، secret، wallet data، order endpoint یا قابلیت اجرای سفارش در این ممیزی استفاده نشده است.
