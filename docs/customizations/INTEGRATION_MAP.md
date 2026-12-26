# نقشهٔ یکپارچه‌سازی کاستوم‌ها

## لایهٔ دادهٔ رسمی Bitpin
Market Discovery → REST/SDK Adapter → Market Data Normalization → Candle/Order Book Integrity → Technical & Multi-Timeframe Analysis

- تمام بازارهای فعال IRT و USDT باید از فهرست رسمی Bitpin کشف شوند.
- هر snapshot باید freshness و coverage داشته باشد.
- هیچ حجم یا turnover ناشناخته‌ای از روی قیمت و حجم نامعلوم تخمین زده نشود.

## لایهٔ پژوهش عمومی
Public News / RSS ─┐  
Public DeFi / DEX ─┼→ Evidence & Provenance → Research Context  
Public Whale Data ─┤  
Capital/Flow Data ─┘

این لایه صرفاً پژوهشی است. داده‌های DEX/on-chain، اخبار و داده‌های عمومی به‌تنهایی نه مجوز سفارش هستند و نه اثبات امنیت.

## لایهٔ فرصت و تصمیم
Market Opportunity Scanner → Signal Scoring → Strategy Evaluation → Independent Risk Gate → Paper Eligibility

- امتیاز فرصت از صلاحیت Paper جداست.
- رتبهٔ بالا به معنی سیگنال قطعی یا سفارش مجاز نیست.
- unknown/stale/degraded در دروازه‌های حیاتی باید fail-closed شود.

## لایهٔ ارزیابی
Paper Broker → Trade/Event Journal → Replay → Backtest & Performance Analytics → Strategy Comparison → Learning from Errors

نتایج باید با هزینه، لغزش، partial fill و محدودیت مدل اجرای Paper برچسب‌گذاری شوند.

## لایهٔ مشاهده‌پذیری
Research Reports / System Health / Portfolio & Positions → Dashboard / Telegram

- Paper و Live باید در نمایش و ذخیره‌سازی تفکیک شوند.
- secrets هرگز در داشبورد یا پیام‌ها نمایش داده نشوند.
- freshness، source، coverage و error برای هر گزارش قابل مشاهده باشد.

## لایهٔ هوش مصنوعی اختیاری
Kimi / OpenRouter → LLM Provider Abstraction → Optional Summarization/Reasoning

هستهٔ ضروری باید بدون LLM کار کند. providerهای پولی در حالت هزینه صفر خاموش می‌مانند. هیچ خروجی LLM نمی‌تواند محدودیت‌های deterministic ریسک یا مرز Paper را دور بزند.

## مرزهای ممنوع
- Public DEX/on-chain → Bitpin order authorization: ممنوع
- Research module → LiveBroker: ممنوع
- LLM output → تغییر risk limits/kill switch: ممنوع
- Paper test → شبکهٔ سفارش واقعی: ممنوع
