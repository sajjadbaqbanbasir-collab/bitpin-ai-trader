# آزمون فشار اجرای استراتژی

ماژول `bitpin/execution_stress.py` سناریوهای مستقل را روی ارزیاب Walk-Forward اجرا می‌کند. هر سناریو دوباره fitter را فقط با داده‌های train فراخوانی می‌کند و عملکرد را روی foldهای خارج از نمونه می‌سنجد.

## پارامترهای قابل تغییر

- کارمزد (`fee`)
- لغزش قیمت (`slippage`)
- سقف مشارکت از حجم کندل (`max_volume_participation`)
- تأخیر اجرا برحسب کندل (`latency_bars`)
- ضریب اثر بازار (`impact_coefficient`)

## نمونه سناریو

```python
from bitpin.execution_stress import run_execution_stress_suite

report = run_execution_stress_suite(
    panel,
    strategy_fitter,
    [
        {"name": "baseline"},
        {"name": "high_cost", "fee": 0.02, "slippage": 0.02},
        {"name": "thin_liquidity", "max_volume_participation": 0.005},
        {"name": "delayed", "latency_bars": 2},
    ],
    train_size=500,
    test_size=100,
)
```

## تفسیر و محدودیت‌ها

- خروجی‌ها برای هر سناریو و هر fold جداگانه نگه داشته می‌شوند؛ foldها مرکب نمی‌شوند.
- سناریوها با پارامترهای اجرای متفاوت از نو ارزیابی می‌شوند؛ fitterهای stateful باید deterministic باشند تا مقایسه معتبر بماند.
- مدل OHLCV جایگزین صف واقعی دفتر سفارش، نقدینگی پنهان، قطعی صرافی یا latency شبکه نیست.
- انتخاب بهترین پارامتر بر اساس همین test foldها باعث overfitting می‌شود؛ holdout زمانی دست‌نخورده لازم است.
- ماژول هیچ broker، API یا مسیر سفارش واقعی ندارد و خروجی همیشه `historical_simulation_only` و `order_authorized=False` است.