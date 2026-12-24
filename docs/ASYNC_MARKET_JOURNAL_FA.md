# ذخیره‌سازی غیرمسدودکننده رویدادهای بازار

`BoundedAsyncJournalSink` یک صف محدود و یک نویسنده مستقل برای ژورنال محلی فراهم می‌کند. callback آن فقط رویداد را با `put_nowait` به صف می‌سپارد؛ نوشتن دیسک در thread جداگانه انجام می‌شود.

## راه‌اندازی

```python
from bitpin.market_journal import JsonlMarketJournal, make_async_journal_sink

journal = JsonlMarketJournal("/var/lib/bitpin/market.jsonl")
sink = make_async_journal_sink(
    journal,
    symbol="DOGE_USDT",
    max_queue=1000,
)
# sink را به event_sink در BitpinWebSocketResearchCollector بدهید.
```

## رفتار fail-closed

- صف محدود است؛ هیچ رشد نامحدود حافظه‌ای وجود ندارد.
- callback مسدود نمی‌شود؛ اگر صف پر باشد، `submit` فوراً `JournalError` می‌دهد.
- overflow به‌صورت دائمی sink را ناسالم می‌کند؛ Collector باید چرخه را degraded بداند و از داده ناقص برای تصمیم استفاده نکند.
- خطای نوشتن دیسک نیز در وضعیت sink ثبت می‌شود و از `flush` یا `close` به caller منتقل می‌شود. `flush(timeout=...)` نیز برای انتظار محدود استفاده می‌شود و در صورت تمام‌شدن مهلت، `JournalError` می‌دهد؛ بدون timeout همچنان ممکن است تا پایان عملیات دیسک منتظر بماند.
- پس از خطا، رویدادهای صف‌شده‌ای که هنوز نوشته نشده‌اند عمداً کنار گذاشته می‌شوند؛ شمارنده accepted و written تفاوت را نشان می‌دهد.
- فقط یک worker به فایل می‌نویسد تا ترتیب صف حفظ شود.

## خاموش‌سازی صحیح

```python
try:
    # run collection cycles
    ...
finally:
    sink.close(timeout=10)
```

`close` همه رویدادهای پذیرفته‌شده را تا sentinel تخلیه می‌کند و thread را join می‌کند. اگر timeout یا خطای دیسک رخ دهد، خطا می‌دهد. در صورت crash یا kill -9، رویدادهای داخل صف حافظه ممکن است از دست بروند؛ برای همین این sink جایگزین fsync، ذخیره‌سازی durable queue یا تأیید پیوستگی صرافی نیست.

## دوام دیسک در حالت fsync

برای فعال‌کردن حالت سخت‌گیرانه‌تر، ژورنال را با `fsync=True` بسازید. در این حالت پس از نوشتن، فایل sync می‌شود و در سیستم‌های POSIX فایل‌سیستم والد نیز sync می‌شود تا metadata مربوط به ایجاد فایل و renameهای rotation دوام بیشتری داشته باشد. این کار می‌تواند latency نوشتن را افزایش دهد و باید با workload واقعی benchmark شود. در پلتفرم‌هایی که directory fsync در دسترس نیست، فقط خود فایل sync می‌شود؛ بنابراین تضمین دوام metadata یکسان نیست. حتی در POSIX نیز رفتار نهایی به فایل‌سیستم، mount options و سخت‌افزار ذخیره‌سازی وابسته است و این گزینه تضمین مطلق در برابر خرابی سخت‌افزار نیست.

## پایش

`sink.snapshot()` این مقادیر را برمی‌گرداند: `healthy`, `queue_depth`, `queue_capacity`, `accepted`, `written`, `overflows`, `failed`. اختلاف accepted و written، پس از flush/close، نشان‌دهنده رویدادهای ذخیره‌نشده است. `flush(timeout=5)` برای پایش بدون انتظار نامحدود مناسب است؛ timeout به معنی توقف نوشتن نیست و worker ممکن است همچنان مشغول تکمیل عملیات باشد.

این قابلیت فقط برای ثبت داده عمومی و پژوهش است؛ `execution_mode=paper_only` و `order_authorized=false`. سالم بودن صف یا ژورنال هیچ مجوز معامله‌ای صادر نمی‌کند.
