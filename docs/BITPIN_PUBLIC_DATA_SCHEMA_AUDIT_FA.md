# ممیزی قرارداد دادهٔ عمومی Bitpin

تاریخ بررسی: 2026-12-24  
شاخهٔ هدف: `feature/memecoin-intelligence-paper-first`  
وضعیت: ممیزی زندهٔ public API و cross-check تشخیصی حجم کامل شده است؛ واحد حجم و پوشش کامل معاملات همچنان تأییدنشده است.

## یافته‌های اجرای زندهٔ API (2026-12-24)

اجرای read-only در GitHub Actions روی `DOGE_USDT` و فهرست بازارهای عمومی نشان داد:

- markets: تعداد ۱٬۳۹۷ رکورد؛ فیلدهای نماد/پایه/مظنه/وضعیت/precision، بدون آدرس قرارداد.
- tickers: تعداد ۱٬۳۹۷ رکورد؛ برای DOGE/SHIB/PEPE فقط `symbol`, `price`, `daily_change_price`, `high`, `low`, `timestamp`؛ نه `base_volume` و نه `quote_volume`.
- currencies: تعداد ۷۷۰ رکورد؛ فقط `currency`, `name`, `precision`, `tradable`.
- networks: تعداد ۶۳ رکورد؛ `address_pattern` قالب آدرس شبکه است و رابطهٔ دارایی-شبکه یا قرارداد را مشخص نمی‌کند.
- recent matches برای DOGE: دقیقاً ۱۰۰ رکورد نمونه با `base_amount`, `quote_amount`, `price`, `side`, `time`; این پاسخ به تنهایی ۲۴ ساعت را پوشش نمی‌دهد.
- candles: درخواست `1m` برای پنجرهٔ ۸۶٬۴۰۰ ثانیه‌ای، ۱٬۴۴۱ ردیف برگرداند. هر ردیف کلیدهای `open`, `high`, `low`, `close`, `volume`, `ts`, `resolution`, `time` دارد. شمارش ردیف‌ها به‌تنهایی اثبات نبود شکاف یا معنای واحد `volume` نیست. در اجرای تشخیصی بعدی، ۳ معامله از نمونهٔ ۱۰۰تایی در دقیقهٔ آخر بسته‌شده پیدا شد؛ خطای نسبی حجم کندل در مقایسه با مجموع `base_amount` حدود ۶۶٫۷٪ و در مقایسه با `quote_amount` حدود ۹۸٫۳٪ بود. این نمونه برای تعیین واحد حجم یا کامل بودن معاملات کافی نیست و به همین دلیل استفاده از `volume` برای turnover رد می‌شود.

نکتهٔ تکمیلی از parser رسمی SDK: `parse_ticker` مقادیر `base_volume` و `quote_volume` را از همین کلیدهای خام می‌خواند، اما پاسخ زندهٔ ticker این دو کلید را نداشت؛ بنابراین در SDK هم این دو مقدار در دادهٔ زندهٔ مشاهده‌شده تهی خواهند بود. `parse_ohlcv` مقدار خام `volume` را صرفاً به ستون آخر OHLCV منتقل می‌کند و واحد آن را تعیین نمی‌کند.

Artifact ممیزی و پژوهش زنده: [GitHub Actions run 51650920410](https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/51650920410).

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
  - SDK رسمی `fetch_trades` را «معاملات اخیر» توصیف می‌کند و کد پیاده‌سازی نشان می‌دهد endpoint را بدون پارامترهای بازه/صفحه‌بندی فراخوانی می‌کند؛ سپس `since` و `limit` را فقط پس از دریافت، سمت کلاینت فیلتر می‌کند. بنابراین `since` و `limit` راهی برای پیمایش تاریخچهٔ کامل نیستند و وجود `quote_amount` در معاملات اخیر به‌تنهایی پوشش کامل ۲۴ ساعت را تضمین نمی‌کند.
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

## نتیجهٔ پژوهش نامزدهای میم‌کوین (اجرای 2026-12-24)\n\nاجرای read-only پژوهش روی ۱۲ نماد `DOGE`, `SHIB`, `PEPE`, `BONK`, `FLOKI`, `WIF`, `TURBO`, `POPCAT`, `BRETT`, `BOME`, `PNUT`, `PENGU` بدون خطای اجرایی کامل شد. هر ۱۲ نامزد به دلیل `contract_risk_unknown`, `rss_only_requires_manual_review` و `quote_volume_unknown` رد شدند؛ ۴ مورد نیز شرط `spread_too_wide` داشتند. دادهٔ بازار برای بعضی نمادها به علت کهنگی معاملات اخیر برای تحلیل یکپارچگی کافی نبود. این خروجی `completed_with_candidates` فقط به معنی تولید snapshot و گزارش نامزدهاست؛ هیچ نمادی Paper-eligible نشد و `order_authorized=false` باقی ماند. [گزارش پژوهش و ممیزی](https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/51650920410).\n\n## نتیجهٔ بررسی ریسک قرارداد

از پاسخ زنده و fixtureهای رسمی markets و networks نمی‌توان آدرس قرارداد توکن را استخراج کرد. `address_pattern` فقط قالب آدرس شبکه است و نباید به‌عنوان contract address استفاده شود. در مشخصات SDK رسمی، endpoint مرتبط با شبکه‌های کیف‌پول `/api/v2/wlt/networks/` از نوع private/authenticated است. پیاده‌سازی SDK متد `fetch_currency_networks(code)` را با پارامتر `currency_code` به همین endpoint می‌فرستد و برای آن API key لازم است. endpoint عمومی `/api/v1/mkt/networks/` فقط فهرست عمومی شبکه‌ها را می‌دهد و رابطهٔ دارایی-شبکه را مشخص نمی‌کند. این ممیزی endpoint خصوصی را فراخوانی نکرده و هیچ اعتبارنامه‌ای استفاده نکرده است.

برای contract-risk provider باید نگاشت مستقل و قابل ممیزی `Bitpin asset code → chain/network → verified contract address` از منبع معتبر و قابل استناد (مثلاً وب‌سایت رسمی پروژه و explorer همان شبکه) فراهم شود. در نبود نگاشت قطعی، وضعیت باید `unknown` باقی بماند؛ تطبیق صرفاً بر اساس نام یا ticker ممنوع است.

## کار بعدی

- اجرای read-only زندهٔ ticker/markets/currencies/networks و نمونهٔ محدود candles/matches ثبت شده است؛ فقط کلیدها و metadata ساختاری در Artifact ذخیره می‌شوند.
- تطبیق تشخیصی حجم کندل با معاملات اخیر انجام شد؛ اختلاف بزرگ و محدودیت نمونه، واحد حجم را نامشخص نگه می‌دارد. هیچ quote turnover از این داده ساخته نمی‌شود.
- اجرای بعدی یک cross-check تشخیصی انجام می‌دهد: مقدار حجم آخرین کندل بسته را با مجموع `base_amount` و `quote_amount` معاملات نمونه در همان دقیقه مقایسه می‌کند. این مقایسه به دلیل محدودیت ۱۰۰ معامله، فقط diagnostic است و حتی تطبیق عددی، پوشش کامل معاملات یا واحد حجم را به‌تنهایی اثبات نمی‌کند.
- schema زنده با fixtureهای SDK مقایسه شود.
- در صورت نبود quote turnover رسمی، برای screening سخت‌گیرانه حجم مظنه همچنان unknown باقی بماند؛ تخمین کندلی فقط یک معیار تحلیلی مجزا باشد.
- پیش از افزودن provider قرارداد، طرح نگاشت verified و تست‌های fail-closed تهیه شود.

هیچ API key، secret، wallet data، order endpoint یا قابلیت اجرای سفارش در این ممیزی استفاده نشده است.
