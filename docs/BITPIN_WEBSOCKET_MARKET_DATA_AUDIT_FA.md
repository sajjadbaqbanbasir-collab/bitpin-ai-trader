# ممیزی فنی WebSocket عمومی بیت‌پین

تاریخ بررسی: 2026-12-24

## منابع بررسی‌شده
- SDK رسمی Python: https://github.com/bitpin-dev/bitpin-sdk
- راهنمای رسمی WebSocket: https://github.com/bitpin-dev/bitpin-sdk/blob/main/docs/fa/websocket.md
- نمونه رسمی: `examples/python/stream_orderbook.py`
- پیاده‌سازی SDK: `python/src/bitpin_sdk/ws/client.py`, `ws/parse.py`, `ws/transport.py`

## آنچه مستندات و کد SDK تأیید می‌کنند
- استریم‌های عمومی از Centrifugo استفاده می‌کنند؛ نصب قابلیت اختیاری با `pip install "bitpin-sdk[ws]"` است.
- کانال معاملات عمومی: `matches:<symbol>` و رویداد `matches_update`.
- کانال دفتر سفارش: `orderbook:<symbol>` و رویداد `market_data`.
- برای هر بازار یک اتصال مشترک می‌تواند چند کانال را حمل کند؛ SDK reconnect را از طریق Centrifuge transport مدیریت می‌کند.
- کانال عمومی بدون API key قابل استفاده است؛ کانال خصوصی نیازمند اعتبارنامه و `POST /api/v1/usr/ws-info/` است. این پروژه نباید برای تحلیل عمومی به کانال خصوصی وابسته شود.
- SDK توصیه می‌کند وضعیت اولیه دفتر سفارش از REST گرفته شود و سپس پیام‌های WebSocket اعمال شوند.
- `watch_trades` لیست معاملات جدید را می‌دهد؛ فیلدهای parser شامل id, side, price, amount, cost, timestamp هستند.
- parser دفتر سفارش bids/asks را به OrderBook تبدیل می‌کند، اما `nonce` را صریحاً null می‌گذارد.

## محدودیت‌های حیاتی
- در API سطح بالای SDK، sequence number / update ID برای مرتب‌سازی و تشخیص قطعی gap در order-book stream نمایان نیست.
- کد parser هیچ شناسه توالی یا شناسه snapshot را به OrderBook منتقل نمی‌کند؛ timestamp رویداد به تنهایی جای sequence را نمی‌گیرد.
- SDK برای هر watch صف محدود دارد (پیش‌فرض 1000) و در پر شدن صف قدیمی‌ترین پیام را حذف می‌کند. پس مصرف‌کننده کند می‌تواند داده از دست بدهد.
- مستندات می‌گوید پیام دفتر سفارش هنگام تغییر ارسال می‌شود و الگوی REST snapshot سپس apply updates را توصیه می‌کند؛ اما قرارداد دقیق delta-vs-full-snapshot، semantics بازسازی پس از reconnect و تضمین replay باید از payload/protocol رسمی سرور تأیید شود. تا آن زمان نباید فرض کنیم پیام‌ها delta یا snapshot کامل‌اند.
- بنابراین استریم فعلی برای پایش و ثبت مشاهدات مناسب است، اما بدون تأیید sequence/gap recovery نباید مبنای تشخیص قطعی spoofing/layering یا بازسازی قابل اتکای L2 قرار گیرد.

## طرح امن collector پیشنهادی
1. ماژول اختیاری جداگانه؛ نصب WebSocket نباید وابستگی پایه پروژه را تغییر دهد.
2. فقط کانال‌های عمومی بازار؛ هیچ ws-info، API key، کانال خصوصی یا سفارش.
3. ابتدا REST snapshot؛ سپس اتصال stream؛ پس از reconnect یا timeout، snapshot مجدد و علامت‌گذاری بازه گمشده.
4. صف محدود با شمارنده drop، latency و reconnect؛ هر drop/gap داده را stale/incomplete می‌کند و تحلیل دست‌کاری را fail-closed می‌کند.
5. journal append-only محلی با سقف حجم/زمان و rotation؛ timestamp دریافت محلی و timestamp منبع جداگانه ذخیره شوند.
6. dedup معاملات با شناسه معامله، نه timestamp/price به تنهایی؛ رویدادهای out-of-order جداگانه علامت‌گذاری شوند.
7. تا زمان تأیید semantics پیام دفتر سفارش، snapshotها جداگانه ذخیره شوند و هیچ order-book delta فرضی روی هم اعمال نشود.
8. تشخیص spoofing/layering فقط پس از اثبات lifecycle سفارش‌ها و امکان دنبال‌کردن add/change/cancel و کنترل gap فعال شود. در غیر این صورت فقط «الگوی نیازمند بررسی» گزارش شود.

## تصمیم
فعلاً collector اجرایی یا ادعای تشخیص spoofing/layering اضافه نمی‌شود. ابتدا باید قرارداد raw publication و recovery با مستندات/fixture رسمی بیت‌پین یا آزمایش کنترل‌شده read-only تأیید شود. این تصمیم از تولید سیگنال کاذب و بازسازی اشتباه دفتر سفارش جلوگیری می‌کند.
