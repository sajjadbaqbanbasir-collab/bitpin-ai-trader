# ارزیابی Walk-Forward بدون نشت داده

ماژول `bitpin/walk_forward_evaluation.py` برنامه‌ریز split را به بک‌تست اجرای OHLCV وصل می‌کند.

## قرارداد ایمنی داده

- تابع `strategy_fitter(train_panel, fold_metadata)` فقط پنل داده‌های train را دریافت می‌کند؛ داده‌های test به آن داده نمی‌شود.
- fitter باید مدل/پارامتر را فقط با train تنظیم کند. این ارزیاب هیچ grid search یا tuning روی test انجام نمی‌دهد.
- پس از fit، وزن‌های هدف روی پیشوندهای زمانی محاسبه می‌شوند. برای هر کندل test، وزن همان کندل با اجرای مجدد روی داده‌های قطع‌شده تا همان کندل مقایسه می‌شود؛ اختلاف بیش از tolerance به‌عنوان lookahead رد می‌شود.
- purge و embargo از split planner موجود استفاده می‌کنند.
- هر fold با سرمایه اولیه مستقل آغاز می‌شود؛ سرمایه fold قبلی به fold بعدی منتقل نمی‌شود.
- عملکرد استراتژی با benchmark خرید و نگهداری مساوی‌وزن، با همان مدل کارمزد، لغزش، مشارکت حجم، تأخیر و partial fill مقایسه می‌شود.
- خروجی‌ها برای هر fold جدا هستند؛ هیچ تجمیع گمراه‌کننده‌ای از testها و هیچ tuning براساس نتایج test انجام نمی‌شود.

## نمونه استفاده

```python
from bitpin.walk_forward_evaluation import evaluate_walk_forward

def fit_on_train_only(train_panel, fold):
    # نمونه: ساخت/تنظیم استراتژی فقط با train_panel
    return fitted_strategy

report = evaluate_walk_forward(
    panel,
    fit_on_train_only,
    train_size=500,
    test_size=100,
    step_size=100,
    purge_bars=5,
    embargo_bars=5,
)
```

## محدودیت‌ها

- تست prefix-invariance می‌تواند بسیاری از خطاهای lookahead را کشف کند، اما صحت تمام feature engineering یا استقلال داده‌ها را اثبات نمی‌کند.
- fitter یک قرارداد اجرایی است؛ پیاده‌سازی آن باید واقعاً از داده test استفاده نکند.
- هر fold از سرمایه تازه شروع می‌شود و اثر پیوسته سرمایه‌گذاری بین foldها را مدل نمی‌کند.
- شبیه‌سازی مبتنی بر OHLCV است؛ صف سفارش، مسیر intrabar، عمق لحظه‌ای و latency شبکه واقعی مدل نمی‌شوند.
- benchmark مساوی‌وزن به‌صورت هدف وزن ثابت شبیه‌سازی می‌شود و در هر کندل ممکن است rebalance کند؛ بنابراین benchmark صرفاً مرجع شفاف و هم‌مدل است، نه الزاماً خرید اولیه و نگهداری بدون تغییر.

## حالت اجرا

این ماژول فقط محاسبه تاریخی انجام می‌دهد. `execution_mode=historical_simulation_only` و `order_authorized=False` است. هیچ broker، API صرافی، کلید یا مسیر سفارش زنده‌ای وارد نمی‌کند.
