# آزمون فشار اجرا و شوک بازار

ماژول bitpin/execution_stress.py سناریوهای مستقل را روی ارزیاب Walk-Forward اجرا می‌کند. هر سناریو fitter را فقط با داده‌های train همان سناریو فراخوانی می‌کند و نتایج foldهای خارج از نمونه را جدا نگه می‌دارد.

## پارامترهای اجرای قابل تغییر
- کارمزد (fee)
- لغزش قیمت (slippage)
- سقف مشارکت از حجم کندل (max_volume_participation)
- تأخیر اجرا برحسب کندل (latency_bars)
- ضریب اثر بازار (impact_coefficient)

## سناریوهای شوک بازار
فیلد market_stress از چهار نوع پشتیبانی می‌کند:
- price_gap: تغییر سطح قیمت از یک کندل به بعد؛ multiplier و مدت اختیاری.
- flash_crash: افت شدید یک‌کندلی؛ کندل بعدی از داده اصلی پیروی می‌کند.
- market_halt: حجم قابل معامله صفر و OHLC روی آخرین close شناخته‌شده ثابت می‌ماند.
- stale_feed: شبیه‌سازی توقف/کهنگی فید؛ حجم صفر و قیمت mark روی آخرین close ثابت می‌ماند.

نمونه:
```python
scenarios = [
    {"name": "baseline"},
    {"name": "gap_down", "market_stress": {
        "type": "price_gap", "start_index": 700, "multiplier": 0.65}},
    {"name": "flash_crash", "market_stress": {
        "type": "flash_crash", "start_index": 700, "drop_fraction": 0.45}},
    {"name": "exchange_halt", "market_stress": {
        "type": "market_halt", "start_index": 700, "duration_bars": 5}},
    {"name": "feed_outage", "market_stress": {
        "type": "stale_feed", "start_index": 700, "duration_bars": 3}},
]
```

## محدودیت‌ها و ایمنی
- پنل ورودی mutate نمی‌شود؛ هر سناریو یک کپی مستقل می‌سازد.
- halt/stale-feed با mark ثابت و حجم صفر مدل می‌شود؛ این proxy است و قیمت قابل اجرا یا سازوکار دقیق توقف صرافی را اثبات نمی‌کند.
- flash crash یک شوک کندلی است و مسیر درون‌کندلی یا بازیابی microstructure را مدل نمی‌کند.
- صف سفارش، نقدینگی پنهان و تأخیر واقعی شبکه مدل نمی‌شوند.
- انتخاب پارامتر با نتایج test-fold باعث overfit می‌شود؛ holdout زمانی دست‌نخورده لازم است.
- خروجی فقط historical_simulation_only و order_authorized=False است؛ هیچ broker یا مسیر سفارش واقعی فراخوانی نمی‌شود.
