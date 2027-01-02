# ماتریس ردیابی محصول Bitpin AI Trader

> نسخهٔ baseline ممیزی: 2026-12-27. شاخهٔ هدف: feature/memecoin-intelligence-paper-first. مبنای کد: 641b6f71b6871d55107cfb82c6401f63f07d3c92.
>
> **محدودیت بازیابی:** در تاریخچهٔ مکالمات و منابع قابل‌دسترسی فعلی، سند یا پیام حاوی فهرست تاریخی دقیق «۴۰ کاستوم/ابزار منتخب اولیه» پیدا نشد. جدول زیر فقط تطبیق ۴۰ حوزهٔ فنی مشخص‌شده در مأموریت جدید است؛ این جدول به‌هیچ‌وجه ادعا نمی‌کند همان ۴۰ انتخاب تاریخی است. فهرست تاریخی تا زمان ارائهٔ مدرک/بازیابی مستقل با وضعیت «نیازمند بازیابی» باقی می‌ماند.
>
> **قاعدهٔ وضعیت:** «اجزای موجود» به معنی تکمیل نیست. هیچ موردی تا زمان عبور از معیار پذیرش و تست‌های مرتبط، تکمیل‌شده محسوب نمی‌شود. این نسخه baseline است و موارد باید با اجرای تست و بررسی مسیرهای فراخوانی تکمیل شوند.

## فهرست تاریخی ۴۰ مورد اولیه

| فیلد | وضعیت |
|---|---|
| نام دقیق ۴۰ مورد | بازیابی‌نشده |
| منبع تاریخی/لینک‌های رسمی | در منابع فعلی پیدا نشد |
| تصمیم | عدم جعل یا جایگزینی؛ نیازمند بازیابی مستقل |
| معیار تعیین تکلیف | مدرک مکالمه/commit/config/issue که نام و دلیل انتخاب را نشان دهد |

## ماتریس ۴۰ حوزهٔ فنی

| # | حوزه | شواهد/مسیرهای اولیه | وضعیت اولیه | معیار پذیرش | تست و وابستگی |
|---:|---|---|---|---|---|
| 1 | **Technical Analysis** | bitpin/technical.py, indicators.py, candle_analysis.py | اجزای موجود؛ تکمیل/اتصال تأییدنشده | اندیکاتورها و ساختار روند با داده بسته‌شده، بدون look-ahead؛ خروجی قابل بازتولید | تست اندیکاتور، داده ناقص، کندل باز، مرز عددی و چندبازه‌ای; وابستگی: Market Data Adapter؛ candles |
| 2 | **Strategy Evaluation** | bitpin/strategy_*.py, strategy_walkforward.py | اجزای موجود؛ معیارهای پذیرش نیازمند ممیزی | ارزیابی خارج از نمونه و مقایسه بر مبنای هزینه و ریسک | تست walk-forward، جلوگیری از leakage، مقایسه استراتژی; وابستگی: Backtesting؛ Strategy |
| 3 | **Risk Management** | bitpin/risk.py, capital.py | اجزای موجود؛ سیاست‌ها و پیش‌فرض‌ها نیازمند ممیزی | محدودیت exposure، زیان، نقدشوندگی و توقف fail-closed | تست مرزها، داده نامعتبر، drawdown و توقف; وابستگی: Portfolio Risk؛ Broker |
| 4 | **Backtesting** | bitpin/backtest.py, execution_backtest.py | اجزای موجود؛ واقع‌گرایی fills نیازمند ارزیابی | کارمزد، لغزش، زمان‌بندی و داده تاریخی بدون سوگیری آینده | تست fill، fee/slippage، chronology و replay; وابستگی: Market Data؛ Strategy |
| 5 | **Memecoin Intelligence** | bitpin/memecoin_policy.py, memecoin_research.py | پیاده‌سازی پایه موجود؛ paper eligibility محدود | غربالگری با شواهد مستقل، داده تازه و ریسک fail-closed | تست unknown contract/news/liquidity و عدم مجوز سفارش; وابستگی: Market Data؛ Token Risk؛ News |
| 6 | **Market Opportunity Scanner** | bitpin/memecoin_research.py, scripts/memecoin_research.py | اسکنر پژوهشی محدود موجود؛ بازارهای غیرمیمی و پوشش کامل نیازمند توسعه | رتبه‌بندی فرصت‌های همه بازارهای فعال IRT/USDT با شواهد و پوشش گزارش‌شده | تست universe، rotation، scan coverage و snapshot errors; وابستگی: Market Discovery؛ Technical Analysis |
| 7 | **Capital Flow Analysis** | bitpin/flow_*.py, docs/FLOW_CONTEXT_FA.md | اجزای پژوهشی موجود؛ کیفیت و اتصال نیازمند ممیزی | جریان سرمایه با منبع/زمان/coverage و عدم استنتاج از داده ناقص | تست missing/stale/partial data و عدم ارتقای eligibility; وابستگی: Public Data; Market Integrity |
| 8 | **Whale Activity Analysis** | bitpin/whale_*.py, personal_whale.py | اجزای عمومی و shadow موجود؛ هویت‌سنجی/دقت نیازمند ممیزی | فقط فعالیت عمومی قابل انتساب؛ عدم شناسایی هویت از printها | تست attribution، dedup، stale data و privacy boundaries; وابستگی: Public On-chain/DEX; Evidence |
| 9 | **Public DeFi Intelligence** | bitpin/defi_*.py, bitpin/defi_context.py | اجزای موجود؛ منابع رایگان و محدودیت مجوز نیازمند ممیزی | تحقیق عمومی با منبع و مجوز؛ بدون مسیر سفارش Bitpin | تست source attribution، license metadata و fail-closed; وابستگی: External Public Data; Evidence |
| 10 | **Market Regime Detection** | `bitpin/market_regime.py`; `bitpin/market_regime_evaluation.py`; `scripts/market_regime_eval.py`; `tests/test_market_regime.py`; `tests/test_market_regime_evaluation.py`; `tests/test_market_regime_eval_cli.py`; `docs/MARKET_REGIME_DETECTION_FA.md`; `docs/MARKET_REGIME_EVALUATION_FA.md` | طبقه‌بند و ارزیابی خارج از نمونه پیاده‌سازی و تست شده‌اند؛ اتصال به pipeline همچنان انجام نشده و تصمیم مالک است | طبقه‌بندی deterministic پنج‌حالته با دادهٔ کندل بسته، اعتبارسنجی ورودی و خروجی research-only؛ ارزیابی خارج از نمونه با پنجرهٔ برچسب مجاور، پیامد پس از پنجره، شمارش پنجرهٔ حذف‌شده و تصمیم بستهٔ `blocked_insufficient_sample`/`no_observed_discrimination`/`observed_discrimination_requires_owner_review`؛ اتصال به استراتژی فقط پس از این ارزیابی و بازبینی مالک | ۹ تست طبقه‌بند + ۲۰ تست ماژول ارزیابی + ۱۱ تست CLI + تست ایزوله‌سازی؛ خروجی همیشه `research_only=true`، `order_authorized=false` و `promotion_authorized=false`; وابستگی: Candles; Technical Analysis |
| 11 | **Multi-Timeframe Analysis** | bitpin/candle_analysis.py, memecoin_research.py | جمع‌آوری 1m/5m/15m/1h/4h/1d در adapter؛ اعتبار و freshness هر بازه همچنان وابسته به دادهٔ برگشتی است | هم‌ترازی زمان، حذف کندل باز و عدم ترکیب بازه‌های stale؛ 4h و 1d صرفاً context هستند و امتیاز intraday را تغییر نمی‌دهند؛ دریافت 4h و 1d از adapter با تست قرارداد | تست gaps، resolution، timestamp و alignment; وابستگی: Market Data; Technical Analysis |
| 12 | **Signal Scoring** | bitpin/memecoin_research.py research priority; bitpin/candle_analysis.py (منبع وزن‌ها) | رتبه‌بندی پژوهشی موجود؛ امتیاز سیگنال قابل معامله اثبات نشده؛ وزن‌های intraday از یک تعریف واحد و نسخه‌بندی‌شده می‌آیند (`weight_set_id` و `weight_schema_version=1`) و این هویت اکنون در سطح گزارش و پنل منتشر می‌شود (اسنپ‌شات نسخهٔ ۲، بلوک `technical_scoring`) | امتیاز قابل توضیح با وزن‌ها و جداسازی ranking از eligibility؛ `weight_set_id` و `weight_schema_version` فقط از ثابت واحد `_TREND_WEIGHTS` مشتق می‌شوند و هیچ مقدار محاسبه‌شده‌ای را تغییر نمی‌دهند؛ انتشار `weight_set_id` در snapshot و پنل انجام شد (Run 10b) با برچسب «به‌گزارش تولیدکننده»؛ پنل و اسنپ‌شات آن را بازمحاسبه یا تأیید نمی‌کنند، `consistent=false` هرگز به‌عنوان توافق نمایش داده نمی‌شود و نسخهٔ ۱ همچنان پذیرفته است | تست deterministic scoring، consistency با ثابت، تغییر id در اثر mutation، پایداری id و عدم تبدیل رتبه به order authorization; وابستگی: Strategies; Evidence |
| 13 | **Bitpin SDK Integration** | scripts/memecoin_research.py, bitpin/api.py | SDK در مسیر پژوهش استفاده می‌شود؛ سازگاری کامل نیازمند ممیزی | نسخه‌بندی، timeout/retry و قراردادهای رسمی پایدار | تست adapter contract و SDK compatibility; وابستگی: REST; WebSocket |
| 14 | **Market Data Adapter** | bitpin/data.py, markets.py, memecoin_market_data.py | اجزای موجود؛ پوشش همه بازارها نیازمند اثبات | یک قرارداد واحد برای داده عمومی با وضعیت freshness/completeness | تست schema، stale, empty, malformed و retry; وابستگی: SDK; REST; Market Discovery |
| 15 | **WebSocket Integration** | bitpin/websocket_research.py, research CLI | تحقیق محدود موجود؛ پایداری/coverage تأییدنشده | اتصال read-only با reconnect، heartbeat و وضعیت coverage | تست timeout، disconnect، parser و bounded subscriptions; وابستگی: SDK; Market Data |
| 16 | **REST API Integration** | bitpin/api.py, markets.py | اجزای موجود؛ endpoint coverage و limits نیازمند ممیزی | endpointهای عمومی read-only با rate-limit و retry امن | تست status codes، throttling، schema drift; وابستگی: Market Data Adapter |
| 17 | **Token and Authentication Management** | bitpin/api.py, scripts/run_bot.py | مدیریت مسیر قدیمی احراز هویت موجود؛ جداسازی تحقیق رایگان نیازمند ممیزی | هیچ credential برای research لازم نباشد؛ secrets در log/commit ظاهر نشوند | تست no-credential research و secret redaction; وابستگی: REST; Security |
| 18 | **Decimal Precision and Market Constraints** | bitpin/markets.py, api.py | منطق precision/market موجود؛ همه نمادها نیازمند پوشش | اعشار، step، min/max و notional از metadata معتبر بازار | تست roundtrip و boundary برای IRT/USDT; وابستگی: Market Discovery; Broker |
| 19 | **Market Discovery** | bitpin/markets.py, memecoin_research.py | کاتالوگ فعال و rotation موجود؛ پوشش هر اجرا bounded است | تمام بازارهای فعال quoteها کشف و status غیرفعال/محدود مشخص شود | تست pagination/catalog completeness و rotation fairness; وابستگی: REST; Market Data |
| 20 | **Order Book and Liquidity Analysis** | bitpin/market_integrity.py, memecoin_market_data.py | snapshot/depth checks موجود؛ turnover 24h نامعلوم در بعضی feeds | spread/depth/impact با timestamp و completeness؛ no invented turnover | تست empty book, crossed book, stale levels, Decimal bounds; وابستگی: Order Book; Risk |
| 21 | **Paper Trading** | bitpin/paper_first.py, scripts/run_bot.py | مسیر Paper موجود؛ محدود به Paper CLI guard | Paper mode مستقل و fail-closed؛ هیچ live transport در paper tests | تست concrete PaperBroker, mode mutation, CLI guard; وابستگی: Paper Broker; Risk |
| 22 | **Paper Broker** | bitpin/broker.py; bitpin/paper_fill_simulation.py (`JsonlPaperFillLedger`، `simulate_staged_fill`); bitpin/public_book_record.py; scripts/paper_book_record.py; scripts/paper_fill_sim.py (`--ledger`) | PaperBroker موجود؛ صف/تأخیر اجرای واقعی محدود؛ ledger شبیه‌سازی fill کاغذی اکنون هم تولیدکنندهٔ snapshot عمومی (`paper_book_record.py`) و هم مصرف‌کنندهٔ فقط‌خواندنی دارد (`bitpin/paper_ledger_report.py`)؛ N102 در سطح recorder پیاده‌سازی شده و آزمون E2E CI لازم است | fills با fee/slippage و محدودیت صف به‌صورت شفاف مدل شوند | تست partial fill، persistent order، restart، fee، اعتبارسنجی schema/content_hash و امتناع paper-only (tests/test_paper_fill_simulation.py)؛ اتصال خروجی به تجمیع در tests/test_paper_ledger_report.py; وابستگی: Order Book; Paper Trading |
| 23 | **Trade Replay** | bitpin/market_replay.py, event_execution_replay.py, bitpin/public_book_record.py, scripts/paper_book_record.py | اجزای replay موجود؛ recorder اکنون رویدادهای `rest_initial_order_book` را به journal سازگار با replay می‌نویسد (N102)؛ parity کامل همچنان نیازمند ممیزی | بازپخش deterministic از رویدادهای نسخه‌بندی‌شده | تست ordering، duplicate events، restart parity; وابستگی: Audit Trail; Broker |
| 24 | **Performance Analytics** | bitpin/performance.py, strategy_report.py; bitpin/paper_ledger_report.py (`build_report`، `render_json`، `render_text`); scripts/paper_ledger_report.py; bitpin/paper_intent_journal.py; scripts/paper_intent_report.py (N100); docs/PAPER_LEDGER_REPORT_FA.md | اجزای گزارش موجود؛ معیارها و محاسبات نیازمند ممیزی. **بخشی (N87/N89/N90):** جمع `spent_quote`/`received_quote`/`entry_fee_quote`/`exit_fee_quote`/`net_quote`، گردش ناخالص، آماره‌های `total_round_trip_cost_bps`، drawdown روی منحنی `net_quote`، سود به زیان و فاصلهٔ اطمینان اعلام‌شده از ledger واقعی Paper محاسبه می‌شوند و در حالت ledger خراب/ناقص/کم‌نمونه تجمیع رد می‌شود. **N90 معیار بازده را برآورده کرد:** `return_ratios.gross_return_ratio` و `return_ratios.net_return_ratio` بازده درصدی روی notional به‌کار‌رفته (و `fee_share_ratio` تفاضل آن‌ها) را به تفکیک نماد و در مجموع می‌دهند؛ با مخرج نامثبت `null` می‌شوند و هرگز `0`/`inf`/`NaN` نیستند. benchmark، بازده روی سرمایه (portfolio return)، نرخ پرشدن و سنجه‌های ریسک همچنان ارائه نمی‌شوند (دلیل: نبود دادهٔ لازم در ledger) | بازده، benchmark، drawdown و ریسک از ledger واقعی Paper — **بازده: برآورده‌شده (N90)**؛ benchmark/بازده روی سرمایه/ریسک همچنان باز | تست تجمیع دستی‌محاسبه‌شده، drawdown، سود به زیان، فاصلهٔ اطمینان، امتناع corrupt/truncated، determinism و عدم تغییر فایل مبدأ (tests/test_paper_ledger_report.py); نسبت‌های بازده ناخالص/خالص و مخرج نامثبت (tests/test_paper_ledger_report.py::ReturnRatioTests); تست حسابداری، timezone، zero/negative edge cases; وابستگی: Paper Trading; Portfolio |
| 25 | **Portfolio Risk** | bitpin/portfolio_replay.py, capital.py, risk.py | اجزای موجود؛ correlation/concentration coverage نیازمند ممیزی | کنترل exposure، همبستگی، concentration و liquidity budget | تست covariance gaps، concentration و max drawdown; وابستگی: Risk; Performance |
| 26 | **Strategy Comparison** | bitpin/strategy_report.py, strategy_walkforward.py | اجزای موجود؛ مقایسه استاندارد نیازمند ممیزی | مقایسه روی داده/هزینه/بازه یکسان و out-of-sample | تست fairness و metric reproducibility; وابستگی: Strategy Evaluation; Backtesting |
| 27 | **Learning from Errors** | bitpin/market_journal.py, replay/report modules | حافظه و journal موجود؛ حلقه یادگیری اندازه‌پذیر تأییدنشده | ثبت خطا، علت، اقدام اصلاحی و مقایسه قبل/بعد با نسخه | تست replayability و no-regression evidence; وابستگی: Audit Trail; Analytics |
| 28 | **Decision Evidence and Audit Trail** | bitpin/evidence_*.py, decision_report.py, market_journal.py | اجزای evidence موجود؛ completeness نیازمند ممیزی | هر تصمیم به داده، زمان، منبع، نسخه و دلیل وصل باشد | تست serialization, provenance, immutable evidence; وابستگی: All analyzers |
| 29 | **Dashboard** | bitpin/panel_*.py, panel_web.py | پنل موجود؛ اتصال به قابلیت‌های جدید نیازمند ممیزی | وضعیت بازار/فرصت/ریسک/سیستم از داده واقعی و بدون secrets | تست auth, localization, data freshness, redaction; وابستگی: Research; Portfolio; Health |
| 30 | **Telegram Reporting** | bitpin/notify.py | خبررسان موجود؛ پوشش گزارش پژوهش نیازمند ممیزی | گزارش خلاصه با منبع، زمان، خطا و بدون اطلاعات محرمانه | تست formatting, delivery failure, redaction; وابستگی: Research Reports; System Health |
| 31 | **Live Market Monitoring Panel** | bitpin/panel_research.py, panel_web.py | پنل پژوهش موجود؛ live update/freshness نیازمند ممیزی | به‌روزرسانی با timestamp و stale indicator | تست stale status و partial data; وابستگی: WebSocket; Dashboard |
| 32 | **Portfolio and Positions** | bitpin/panel_web.py, performance.py, wallet_context.py | اجزای موجود؛ تطبیق Paper/Live و source نیازمند ممیزی | نمایش تفکیک‌شدهٔ Paper و Live و position provenance | تست account/mode isolation و ledger consistency; وابستگی: Broker; Performance |
| 33 | **Strategy Monitoring** | bitpin/strategy_shadow.py, strategy_report.py | اجزای shadow موجود؛ هشدار و status نیازمند ممیزی | نمایش وضعیت، drift و معیارهای سلامت هر strategy | تست state transitions و stale metrics; وابستگی: Strategies; Dashboard |
| 34 | **System Health Monitoring** | deploy/check_server.py, panel_web.py | ابزارهای health موجود؛ پوشش end-to-end نیازمند ممیزی | health شامل API, data freshness, queue, disk, process و safe failure | تست dependency unavailable و secret-free diagnostics; وابستگی: All services |
| 35 | **Research Reports** | bitpin/methods_report.py, memecoin_research.py, flow_report.py, research_snapshot.py, panel_research.py | گزارش‌های متعدد موجود؛ قالب یکپارچه نیازمند ممیزی؛ بلوک‌های `news` و `execution_cost_floor` اسنپ‌شات پژوهش اکنون در پنل رندر می‌شوند (Run 10c) | گزارش با timestamp, source, coverage, errors و limitations؛ هر بلوک منتشرشده در پنل قابل مشاهده یا صریحاً «ثبت نشده» باشد | تست schema, reproducibility, run identity, رندر بلوک غایب/بدشکل و بلوک غیر-paper یا دارای ادعای سفارش; وابستگی: Research modules |
| 36 | **Kimi Integration** | bitpin/llm.py, kimi.example.json, scripts/run_bot.py | مسیر legacy موجود؛ رایگان‌بودن تضمین نیست و در صفرهزینه باید optional/off باشد | عدم وابستگی core به Kimi؛ فعال‌سازی فقط با هزینه صفر تأییدشده | تست disabled/no-key path و timeout/fallback; وابستگی: LLM Abstraction |
| 37 | **OpenRouter Integration** | bitpin/llm.py, config examples | مسیر legacy موجود؛ پرداختی/هزینه‌دار ممکن است | در حالت صفرهزینه خاموش؛ هیچ کلید یا مصرف پولی | تست provider disabled و cost guard; وابستگی: LLM Abstraction |
| 38 | **LLM Provider Abstraction** | bitpin/llm.py, news.py | انتزاع provider موجود؛ هزینه صفر و failover نیازمند ممیزی | core بدون LLM کار کند؛ timeout/fallback و provenance ثبت شود | تست no-provider, timeout, malformed output; وابستگی: Kimi; OpenRouter |
| 39 | **Memecoin Research Module** | bitpin/memecoin_research.py, scripts/memecoin_research.py, bitpin/paper_intent_projection.py, scripts/paper_intent_project.py, bitpin/public_book_record.py, scripts/paper_book_record.py | ماژول مستقل read-only موجود؛ اتصال به paper runner اکنون از طریق `scripts/paper_intent_project.py` کامل است (N97 بسته شد) | گزارش مستقل و safe; هر اتصال paper-only بدون authorization | تست no Broker imports, fail-closed gates, report integrity, projection→paper_fill_sim و public-book-recorder→journal→paper_fill_sim end-to-end; وابستگی: Market Scanner; News; Token Risk |
| 40 | **Automated Testing and CI** | .github/workflows/*, tests/ | CI فعال؛ تعداد/پوشش و معیارهای محصول نیازمند ممیزی | تست‌های Python، امنیت و research با artifact قابل بازبینی | CI matrix 3.11/3.12، security, integration, coverage gaps; وابستگی: All modules |

## ردیابی N87/N89 — گزارش تجمیعی ledger Paper

یافتهٔ N87 (ledger شبیه‌سازی fill فقط‌نوشتنی بود) و N89 (دامنهٔ گزارش از معیارهای
ردیف ۲۴ عقب بود) با یک قابلیت محصول برطرف شدند. یافتهٔ N90 (نبود بازده درصدی
ناخالص/خالص) با `_return_ratios` در همان ماژول برطرف شد:

| مورد | مرجع واقعی |
|---|---|
| ماژول تجمیع فقط‌خواندنی | `bitpin/paper_ledger_report.py` — `build_report`, `render_json`, `render_text` |
| نسبت‌های بازده (N90) | `bitpin/paper_ledger_report.py` — `_return_ratios`، بلوک `return_ratios` در `totals` و هر نماد |
| مسیر CLI | `scripts/paper_ledger_report.py` — `--ledger`, `--format json\|text`, `--min-records`, `--confidence-z` |
| تست‌ها | `tests/test_paper_ledger_report.py` — از جمله `ReturnRatioTests` (N90) |
| مستند | `docs/PAPER_LEDGER_REPORT_FA.md` |
| منبع داده | `JsonlPaperFillLedger.inspect()` در `bitpin/paper_fill_simulation.py` |

رفتارهای قفل‌شده با تست:

- تجمیع فقط روی فیلدهای اقتصادی موجود در ledger و با `Decimal(str(value))`؛
  هیچ جمع float در خروجی نیست.
- `status` یکی از `ok`، `empty`، `insufficient_sample`، `refused_corrupt_ledger`،
  `refused_unreadable_ledger` است و در سه حالت آخر هر تجمیع عددی `null` است، نه صفر.
- خط خراب یا خط آخر ناقص باعث امتناع کامل می‌شود؛ رکوردهای باقی‌مانده میانگین
  نمی‌گیرند. تکرار `fill_id` هم امتناع می‌کند تا یک fill دوبار شمرده نشود.
- نرخ پرشدن و نرخ رد ادعا نمی‌شوند: ledger فقط `filled` و `partial_fill` را می‌پذیرد
  و جمعیت intent تلاش‌شده/ردشده را ندارد. `intent_outcome_coverage` همیشه
  `unavailable_from_ledger` است.
- benchmark و بازده درصدی روی سرمایه ادعا نمی‌شوند: نه سری قیمت مرجع در ledger است و
  نه موجودی کیف پول. `benchmark_coverage` همیشه `unavailable_from_ledger` است.
- خروجی `execution_mode="paper_only"`، `order_authorized=false` و
  `profitability_claim=false` را حفظ می‌کند؛ ledger مبدأ تغییر نمی‌کند و هیچ مسیر
  eligibility یا order routing لمس نمی‌شود.

### آنچه پیش از «تکمیل» ردیف ۲۴ باقی است

1. **benchmark:** نیازمند یک سری قیمت مرجع نسخه‌بندی‌شده و رایگان به‌صورت شواهد
   جداگانه؛ در ledger فعلی وجود ندارد.
2. **بازده روی سرمایه:** نیازمند سری equity یا موجودی اولیهٔ اعلام‌شده؛ ledger
   موجودی کیف پول ندارد.
3. **نرخ پرشدن / نرخ رد — برآورده‌شده (N100):** ژورنال intent تلاش‌شده در فایلی جدا
   از ledger fill ثبت می‌شود (`bitpin/paper_intent_journal.py`) و
   `scripts/paper_intent_report.py` آن نرخ‌ها را فقط‌خواندنی گزارش می‌کند.
4. **سنجه‌های ریسک ردیف ۲۴:** مواجهه، تمرکز و سقف زیان به دادهٔ کیف پول و portfolio
   وابسته‌اند و در این گزارش نیستند.
5. **شاهد عملکرد بازار:** تا وقتی ledger با fillهای ثبت‌شده از snapshotهای عمومی
   واقعی در دسترس نباشد، اعداد این مسیر فقط شاهد کارکرد هستند، نه شاهد سوددهی.

هیچ‌کدام از این پنج مورد با ادعا یا مقدار ساختگی پر نمی‌شود؛ تا فراهم‌شدن شواهد،
وضعیت ردیف ۲۴ «بخشی» می‌ماند.

## ردیابی N100 — گزارش فقط‌خواندنی ژورنال intent

N100 (نرخ‌های intent محاسبه می‌شد ولی هیچ فرمانی آن‌ها را به کاربر نمی‌داد) با یک
CLI فقط‌خواندنی بسته شد:

| مورد | مرجع واقعی |
|---|---|
| مسیر CLI | `scripts/paper_intent_report.py` — `--journal`, `--format json\|text` |
| منبع داده | `bitpin/paper_intent_journal.py` — `read_intent_journal`، `aggregate_intent_outcomes` |
| تست‌ها | `tests/test_paper_intent_report_cli.py` (۲۲ تست) |

رفتارهای قفل‌شده با تست:

- `attempted`، `filled`، `partial_fill`، `refused`، `refused_by_status` و سه نرخ
  `fill_rate`/`refusal_rate`/`partial_fill_rate` هر یک با `denominator` و
  `unavailable_reason` گزارش می‌شوند؛ `basis="attempted_intents"`.
- ژورنال موجود با صفر ردیف، نرخ‌ها را `null` با
  `unavailable_reason="no_attempted_intents"` می‌دهد، هرگز `0`؛ خروج ۴.
- ژورنال نبودنی/غیرقابل‌بازکردن/غیرفایل‌منظم/بزرگ‌تر از سقف با
  `refused_unreadable_journal` و ژورنال ناقص/دست‌کاری‌شده/شناسه‌تکراری با
  `refused_corrupt_journal` رد می‌شود؛ خروج ۵، نام دقیق `refused_journal_*` و
  هیچ نرخی چاپ نمی‌شود.
- خروجی برای ورودی یکسان بایت‌به‌بایت یکسان است، ژورنال مبدأ تغییر نمی‌کند، و
  `execution_mode="paper_only"`، `order_authorized=false`،
  `profitability_claim=false` حفظ می‌شود.

## ردیابی N97/N100/N101 — زنجیرهٔ intent به paper

یافته‌های باز، اندازه‌گیری‌شده در
`docs/AUDIT_2027-01-02_FORTYFIFTH_PASS_OPENHANDS.md`، مسیر «پژوهش → intent → شبیه‌سازی paper →
گزارش» را ناقص نگه می‌دارند. هیچ‌کدام با مقدار ساختگی پر نمی‌شود. **N97، N100 و N101 بسته شدند**
(`docs/AUDIT_2027-01-02_FORTYSEVENTH_PASS_OPENHANDS.md`، بخش «ردیابی N100»، و
`docs/AUDIT_2027-01-02_FIFTYFIRST_PASS_OPENHANDS.md`، بخش «ردیابی N97»).

| یافته | شاهد واقعی | اثر بر ردیف |
|---|---|---|
| **N97 — بسته شد** | `bitpin/paper_intent_projection.py:project_paper_intents` تنها نگاشتِ `build_paper_buy_decisions` به `INTENT_FIELDS` را انجام می‌دهد و `scripts/paper_intent_project.py` تنها فراخوان‌کنندهٔ محصولی آن است: `--report`، `--quote-asset`، `--budget-quote` (اجباری)، `--out`، `--max-positions`، `--allocation-pct`، `--format json\|text`، کدهای خروج ۰/۲/۴/۵. `notional_quote` از `budget_quote` همان تصمیم و با برش (نه گرد کردن) به ۸ رقم اعشار ساخته می‌شود؛ `decision_at` همان `generated_at` واقعی گزارش است. گزارش بدون timestamp، بودجهٔ نامثبت، یا quote نامعتبر با نام رد می‌شود و `--out` نوشته نمی‌شود. `grep -rn "project_paper_intents" --include=*.py . \| grep -v ^./tests/` سه مورد (تعریف، CLI، تست) را نشان می‌دهد؛ تست end-to-end خروجی را به `scripts/paper_fill_sim.py` می‌دهد و `filled` می‌گیرد | ردیف ۳۹ («اتصال به paper runner واقعی کامل نیست») |
| **N100 — بسته شد** | `scripts/paper_intent_report.py` تنها فراخوان‌کنندهٔ محصولی `report_from_path`/`aggregate_intent_outcomes` است: `--journal`، `--format json\|text`، کدهای خروج ۰/۴/۵، رد fail-closed با نام `refused_journal_*` و بدون هیچ نرخی. `grep -rn "report_from_path\\|aggregate_intent_outcomes" --include=*.py . | grep -v ^./tests/` اکنون دو تعریف به‌علاوهٔ همین CLI را نشان می‌دهد | ردیف ۲۴ (نرخ پرشدن/رد اکنون از ژورنال intent قابل دریافت است) |
| **N101 — بسته شد** | `IntentOutcomeJournal.append` اکنون قفل انحصاری قابل‌حمل (`fcntl.flock` / `msvcrt.locking`) را پیش از بررسی شناسه می‌گیرد و تا پایان نوشتن نگه می‌دارد؛ کش شناسه‌ها با `(dev, inode, size, mtime)` اعتبارسنجی مجدد می‌شود. دو فرایند واقعی که هر دو از پیش بارگذاری کرده‌اند: `['appended', 'duplicate']`، یک ردیف روی دیسک، `attempted=1`. کران انتظار `--journal-lock-timeout` (۰٫۰۵..۶۰ ثانیه) است و قفل نویسندهٔ زنده هرگز گرفته نمی‌شود | ردیف ۲۴ (دوام شاهد ثبت‌شده) |

## موانع و ریسک‌های تأییدشده در baseline

1. مسیرهای LiveBroker و CLI زنده در پروژه وجود دارند؛ این شاخه/مأموریت نباید به‌اشتباه «کل محصول فاقد live» توصیف شود.
2. پژوهش میم‌کوین مستقل و read-only است و طبق مستندات فعلی به Runner متصل نیست؛ هر integration باید به‌طور اختصاصی به مسیر Paper محدود شود و پیش از هر چرخه broker/mode را مجدداً اعتبارسنجی کند.
3. گزارش‌های قبلی بازار، turnover و پوشش معاملات محدودیت‌هایی داشته‌اند؛ نمونهٔ bounded یا candle volume نباید به‌عنوان turnover کامل ۲۴ساعته تعبیر شود.
4. تأیید مستقل ریسک قرارداد هنوز فراهم نیست؛ unknown باید fail-closed باقی بماند.
5. Kimi/OpenRouter در مسیر legacy وجود دارند، اما هزینهٔ صفر آن‌ها تضمین نیست؛ در مأموریت حاضر باید خاموش/اختیاری باشند مگر رایگان‌بودن واقعی ثابت شود.
6. README فعلی دربارهٔ معاملات زنده و هزینهٔ مدل توضیح می‌دهد؛ اسناد پروژه باید این تفاوت میان محصول upstream/legacy و دامنهٔ توسعهٔ paper-first را شفاف نگه دارند.

## سیاست به‌روزرسانی

- هر وضعیت فقط با ارجاع به فایل/تابع واقعی، تست و خروجی CI تغییر می‌کند.
- برای هر ردیف، معیار پذیرش، تست‌ها، وابستگی‌ها و commit باید هنگام پیشرفت تکمیل شوند.
- «موجود»، «مستند»، «در حال اجرا» یا «تست واحد پاس‌شده» به‌تنهایی به معنی تکمیل end-to-end نیست.
- درصد پیشرفت محصول از این جدول به‌تنهایی محاسبه نمی‌شود؛ وزن و پذیرش end-to-end هر قابلیت باید پس از ممیزی تعریف شود.
- تمام داده‌های on-chain/DEX صرفاً شواهد پژوهشی هستند و هرگز مجوز سفارش Bitpin ایجاد نمی‌کنند.
