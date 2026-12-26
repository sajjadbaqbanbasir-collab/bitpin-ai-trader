# ارزیابی Walk-Forward بدون نشت داده

ماژول `bitpin/walk_forward_evaluation.py` برنامه‌ریز split را به بک‌تست اجرای OHLCV وصل می‌کند.

## قرارداد ایمنی داده

- تابع `strategy_fitter(train_panel, fold_metadata)` فقط پنل و metadata مربوط به train را دریافت می‌کند؛ حتی اندیس‌ها و زمان‌های test نیز به fitter داده نمی‌شوند.
- fitter باید مدل/پارامتر را فقط با train تنظیم کند. این ارزیاب هیچ grid search یا tuning روی test انجام نمی‌دهد.
- پس از fit، وزن‌های هدف روی پیشوندهای زمانی محاسبه می‌شوند. برای هر کندل test، وزن همان کندل با اجرای مجدد روی داده‌های قطع‌شده تا همان کندل مقایسه می‌شود؛ اختلاف بیش از tolerance به‌عنوان lookahead رد می‌شود.
- purge و embargo از split planner موجود استفاده می‌کنند.
- هر fold با سرمایه اولیه مستقل آغاز می‌شود؛ سرمایه fold قبلی به fold بعدی منتقل نمی‌شود.
- عملکرد استراتژی با benchmark واقعی خرید و نگهداری مساوی‌وزن مقایسه می‌شود: ورود در اولین open ممکن و سپس نگهداری واحدها بدون rebalance. کارمزد و لغزش پایه مشترک‌اند؛ برخلاف استراتژی اصلی، volume cap و latency در benchmark مدل نمی‌شوند.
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
- benchmark خرید و نگهداری در اولین open ممکن وارد می‌شود و سپس واحدها را نگه می‌دارد؛ کارمزد و لغزش پایه مشترک است اما volume cap و latency ندارد، بنابراین مقایسه از نظر فرض‌های اجرای سفارش کاملاً همسان نیست.

## حالت اجرا

این ماژول فقط محاسبه تاریخی انجام می‌دهد. `execution_mode=historical_simulation_only` و `order_authorized=False` است. هیچ broker، API صرافی، کلید یا مسیر سفارش زنده‌ای وارد نمی‌کند.
