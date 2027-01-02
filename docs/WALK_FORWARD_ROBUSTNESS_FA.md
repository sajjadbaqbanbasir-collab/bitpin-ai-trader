# سنجش پایداری نتایج Walk-Forward

ماژول `bitpin/walk_forward_robustness.py` خلاصه‌ای توصیفی از پراکندگی عملکرد foldهای خارج از نمونه تولید می‌کند.

## شاخص‌ها

- میانگین، میانه و انحراف معیار بازده foldها
- بدترین بازده و بدترین بازده مازاد نسبت به Buy & Hold
- سهم foldهای مثبت و درصد foldهایی که benchmark را شکست داده‌اند
- بیشترین افت سرمایه fold استراتژی و benchmark
- مقایسه بازده مازاد هر fold به‌صورت جداگانه

## محدودیت و جلوگیری از برداشت اشتباه

- foldها مستقل و با سرمایه اولیه تازه ارزیابی شده‌اند؛ بنابراین میانگین گزارش‌شده بازده مرکب یک سرمایه‌گذار واقعی نیست.
- هیچ منحنی equity بین foldها به هم متصل یا مرکب نمی‌شود.
- این ماژول فقط گزارش completed با حالت `historical_simulation_only` و `order_authorized=False` را می‌پذیرد.
- این شاخص‌ها ابزار انتخاب مدل روی test نیستند. انتخاب یا تنظیم مدل بر اساس این نتایج می‌تواند باعث overfitting به دوره‌های آزمون شود؛ برای انتخاب نهایی باید یک holdout زمانی دست‌نخورده نگه داشت.
- این گزارش به‌تنهایی سودآوری آینده، پایداری در رژیم‌های جدید بازار یا کیفیت اجرای زنده را اثبات نمی‌کند.

## نمونه

```python
from bitpin.walk_forward_robustness import summarize_walk_forward_robustness

diagnostics = summarize_walk_forward_robustness(walk_forward_report)
print(diagnostics["worst_fold_excess_return"])
```

این ماژول صرفاً تحلیلی است و هیچ broker، API یا مسیر سفارش ندارد.
