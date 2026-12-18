# نقشه راه اجرایی و پژوهشی Local RAG — v1.0
۱۴ دسامبر ۲۰۲۶ | مبنا: e99d015cbfe0498031189df7e73a45fecb68b219
## تصمیم مالک
ترتیب توسعه: retrieval محلی + generation API، سپس مدل بومی روی مک، سپس runtime بومی روی سرور مستقل. نمونه آفلاین کوچک موجود حفظ شود. هدف نهایی اجرای کاملاً آفلاین، فارسی دقیق و Factory عمومی است. این ترتیب، بخش generation در PROJECT_BRIEF و docs/m00/EXECUTION_PLAN را اصلاح می‌کند؛ سایر معیارها معتبرند. هیچ API پولی بدون preflight و مجوز همان اجرا، هیچ انتقال داده حساس بدون مجوز، هیچ نصب/استقرار روی مقصد بدون اختیار. سه مخزن مرجع فقط خواندنی.
ماتریس ۵۵ دارایی مبنای استخراج است؛ قبل از ساخت هر قابلیت، شناسه و فایل/تابع موجود بررسی شود؛ ممیزی تکراری یا بازنویسی کلی ممنوع. در صورت استفاده مستقیم، SHA/blob، حقوق و تست ثبت شود. Codex مالک اجرای محلی، ناظر مالک بازبینی مستقل و ثبت وضعیت، مالک پروژه صاحب پذیرش است.
## رجیستر
DOCUMENTED=مدرک طراحی، PARTIAL=بخشی از شاهد، TODO=شاهد مفقود، VERIFIED=اجرای واقعی در محیط مشخص با رسید، ACCEPTED=پذیرش مالک. وضعیت‌های اولیه مستندند و نه پذیرش نهایی؛ گزارش اجرا e99d015 و رسید pilot مبناست.
| ID | وضعیت | خروجی و شرط خروج | مبنای استخراج |
|---|---|---|---|
| R0-01 | DOCUMENTED | Brief، ماتریس ۵۵ دارایی، موجودی مک، اختلاف SHA و حقوق | M00.1 |
| R0-02 | DOCUMENTED | نقشه، گیت و گزارش فارسی | این سند |
| R0-03 | PARTIAL | حقوق و منشأ fixture، کد، مدل، dependency و hash؛ بازنشر ثالث جدا | M00.2/PILOT_RUN |
| R0-04 | PARTIAL | preflight E5/GGUF/runtime و مدل/نسخه/API profile | K47/F07؛ E5/GGUF محلی گزارش شده |
| R0-05 | PARTIAL | TXT→normalization→chunk→E5→NumPy، شناسه/offset و تکرارپذیری؛ دو corpus مستقل | K42/K45/K48/F01/F02؛ smoke کوچک موجود |
| R0-06 | PARTIAL | DTO و adapter مشترک API/Local، backend صریح، timeout و بدون fallback پنهان | K50/K51/F13/A28 |
| R0-07 | PARTIAL | preflight API و pilot مجاز؛ پاسخ فارسی مولد و citation واقعی، no-answer؛ usage/cost | R0-05/06 |
| R0-08 | PARTIAL | آزمون mismatch، نبود وزن، context، خطا و عدم تکرار درخواست؛ رسید و گیت | R0-03..07 |
| R1-01 | PARTIAL | Schema نسخه‌دار Document/Chunk/Locator؛ ID پایدار منبع و نسخه محتوا جدا | F01/K44/A36 |
| R1-02 | PARTIAL | TXT/HTML/PDF/DOCX/CSV مصوب؛ locator، خطا/قرنطینه؛ OCR مستقل | K42/K43/A31 |
| R1-03 | PARTIAL | نرمال‌سازی فارسی با map اصل متن، QC و dedup | F02/F03 |
| R1-04 | PARTIAL | chunking ساختاری در برابر کاراکتری؛ coverage و offset | F05/K45/K46 |
| R1-05 | PARTIAL | embedding batch/checkpoint، dense/sparse index و manifest، membership | F07/F08/F09/K47/K48 |
| R1-06 | PARTIAL | build افزایشی در برابر rebuild کامل؛ دو corpus مستقل | R1-01..05 |
| R2-01 | PARTIAL | Dense/Sparse/Hybrid با candidate pool ثابت، سنجش پوشش و rank | F09/F10/F18/F19 |
| R2-02 | PARTIAL | reranking/ablation، تنظیم فقط Dev، latency/RSS | F11/M03 |
| R2-03 | PARTIAL | Context builder، tokenizer واقعی، حفظ source/locator | F12/F19 |
| R2-04 | PARTIAL | generation API، Claim/Citation ساختاری و معنایی، no-answer/clarify/safety | F13/F14/A28/A29 |
| R2-05 | PARTIAL | Golden/qrel جدید، شاهد و داوری مستقل؛ split Dev/Test گروه‌بندی‌شده | F06/F21 |
| R2-06 | PARTIAL | Recall/MRR/nDCG، پوشش Hybrid، کیفیت citation/claim، فارسی و no-answer | F15/F16 |
| R2-07 | PARTIAL | پژوهش گلوگاه و آزمایش منفی؛ regression مالی مجاز؛ گیت کیفیت | F16/F17 |
| R3-01 | PARTIAL | registry پیکره/نسخه، Stage/Confirm، job/checkpoint و idempotency | A30/A32/F16 |
| R3-02 | PARTIAL | افزودن/اصلاح/حذف، delta و cache invalidation | R1-06 |
| R3-03 | PARTIAL | publish اتمیک، job رقیب، شکست stage و حفظ active | R3-01/02 و G2 |
| R3-04 | PARTIAL | حذف از dense/sparse/context/citation/cache؛ retention و منع rollback داده ممنوع | R3-02/03 |
| R3-05 | VERIFIED | rollback مجاز و restore، consistency manifest؛ آزمون کامل Factory دو پیکره Linux + امضا/پین جاری fixture، شاهد Q05 پایین | R3-03/04 |
| R4-01 | PARTIAL | API/DTO نسخه‌دار، errors، health/readiness/capability | A27/A28/F17 |
| R4-02 | PARTIAL | DB/migration/ledger، ownership/auth مطابق دامنه مصوب | A27/A32/A41 |
| R4-03 | PARTIAL | UI چت RTL، تاریخچه، استناد، retry/cancel، mobile/keyboard | A24–A29 |
| R4-04 | VERIFIED | پنل ورود گروهی، پیشرفت واقعی، Stage/Confirm، dashboard و نسخه | A30/A31/R3 |
| R4-05 | VERIFIED | journey browser→API→engine→citation→DB؛ خطا و isolation | R4-01..04 |
| R5-01 | PARTIAL | backend بومی Mac، GGUF و مدل کاندیدا، hash/license/CPU؛ Qwen smoke موجود | K50/K51/PILOT_RUN |
| R5-02 | PARTIAL | benchmark Mac: TTFT، tokens/s، p50/p95، RSS، context و فشار حافظه؛ دو اجرای کوچک قبلی کافی نیست | R5-01 |
| R5-03 | PARTIAL | مقایسه API/Local با evidence و سؤال مشترک، generation آزاد فارسی و داوری مستقل | R2-04..07 |
| R5-04 | PARTIAL | air-gap واقعی extraction/retrieval/generation/eval/UI؛ فقط CLI شاهد کوچک موجود | R5-01..03/R4 |
| R6-01 | PARTIAL | workload/هزینه و مشخصات سرور از benchmark؛ تصویب مالک قبل از خرید/اجاره | R5-02/03 |
| R6-02 | PARTIAL | بسته نصب مستقل، pin platform، model manifest، native/container benchmark | A35–A38 |
| R6-03 | TODO | نصب مجاز سرور مستقل، امنیت، backup/restore؛ سرور مالی دست‌نخورده | R6-01/02 |
| R6-04 | TODO | کیفیت/ظرفیت/latency/هزینه روی سرور؛ همان Test و حالت API | R6-03 |
| R7-01 | PARTIAL | پیکره A صد مقاله: ingest از UI، ارزیابی، انتشار بدون تغییر کد | R1..R4/R6 |
| R7-02 | PARTIAL | اضافه کردن B صد مقاله، حذف A، فعال‌سازی B؛ cache/locator و شکست gate | R7-01/R3 |
| R7-03 | PARTIAL | restore روی مقصد خالی، rollback مجاز، قطع اینترنت و re-run | R7-02/R5/R6 |
| R7-04 | PARTIAL | گزارش جامع علمی، نصب، راهنما، هزینه واقعی و پذیرش مالک | R7-01..03 |

## گیت‌ها (همه باز؛ فقط smoke محلی محدود گزارش شده)
| Gate | شرط |
|---|---|
| G0A | pilot API واقعی و مجاز: پاسخ grounded فارسی مولد و abstention، receipt قابل بازتولید |
| G1 | schema/ID/lineage/locator بدون نقص، دو پیکره و rebuild مقایسه‌شده |
| G2 | معیار علمی مصوب پیش از holdout: مرجع پیشنهادی فاز دو Recall@10≥0.85، nDCG@10≥0.75، Citation correctness≥0.95، claim coverage≥0.90، No-answer F1≥0.85، critical unsupported=0، critical safety pass=100%؛ تغییر تنها با تصمیم مالک و بدون تنظیم روی Test |
| G3 | publish اتمیک، شکست بدون تغییر active، حذف کامل در مسیر فعال و rollback مجاز |
| G4 | UI/API/DB یکپارچه، امنیت و مالکیت مطابق دامنه |
| G5 | اجرای واقعی Local روی Mac و نتیجه benchmark؛ اگر ظرفیت نامناسب بود صریح FAIL/BLOCKED، نه ادعای PASS |
| G6 | local runtime روی سرور مستقل، egress خارجی قطع، کیفیت و ظرفیت/هزینه و restore طبق مصوبه |
| G7 | سناریوی A+B→B، نصب، گزارش پژوهش و پذیرش مالک |

## پژوهش فارسی و API
Qwen2-1.5B قدیمی baseline کوچک است نه مدل برنده. مالک سنگینی و فارسی ضعیف تاریخی را گزارش کرده. نتیجه اخیر فقط انتخاب یک شناسه شاهد یا NONE و نقل‌قول عینی است؛ توان تولید آزاد یا چندشاهدی ثابت نشده. وضعیت مدل‌های جدید Qwen یا سایر خانواده‌ها اینجا بررسی نشده و انتخاب قطعی نیست. Gemini تاریخی اپ مالی نیز انتخاب فعلی محسوب نمی‌شود.
مدل‌های API و محلی را روی evidence ثابت، prompt هم‌هدف و سؤال یکسان مقایسه کن: روانی فارسی، دقت مفهومی، اعداد/اصطلاحات، استناد معنایی و locator، claim coverage، چندشاهدی، no-answer، ابهام و injection. داوری فارسی و صحت علمی جدا؛ انسانی و ماشینی تفکیک و داور مستقل؛ خطاها، حجم نمونه و عدم قطعیت ثبت شود. Dev برای تنظیم، Test قفل‌شده برای سنجش نهایی. retrieval metrics مستقل از generation. آستانه و بودجه قبل از آزمون نهایی تصویب شوند.
preflight API: مدل/version/endpoint، tokenizer/context، شمار requestهای تازه و checkpoint، توکن ورودی/خروجی و بدبینانه، نرخ رسمی و تاریخ، هزینه pilot و سقف batch، timeout/retry محدود و usage واقعی. Secret در Git/log ممنوع؛ درخواست پولی فقط پس از مجوز همان pilot، retry در billing نامعلوم ممنوع. داده خصوصی بدون مجوز به API ارسال نشود.
## زمان و ترتیب
R0 سپس R1/R2 با DTO مشترک، سپس R3/R4؛ UI/DB مستقل می‌توانند با قرارداد پایدار موازی باشند. R5 و R6 بعد از baseline API و با حفظ pilot محلی موجود؛ R7 پذیرش. برآورد قبلی Codex ۳۱–۵۴ روز کاری مربوط به طرح قبلی است و تعهد جدید نیست. بعد از pilot API و benchmark محلی زمان/هزینه مرحله‌ای به‌روزرسانی شود. پیشرفت با VERIFIED و ACCEPTED از تعداد واقعی IDهای رجیستر و ۸ گیت جدا محاسبه شود، نه تعداد تست یا فایل.

## به‌روزرسانی چرخه 003
مبنای بررسی 74b51d3fb02b3bdddf9643ea77fe48d71c50992c. R0-06/07/08 از TODO به PARTIAL: قرارداد و mock tests، preflight و خطاهای adapter موجودند؛ شبکه زنده، ledger، بودجه واقعی، داوری معنایی و integration بازند. G0A باز است. گزارش مستقل: ../reports/supervision/2026-12-14_003_FA.md.


## به‌روزرسانی چرخه 004 — تصمیم مالک
مسیر اولیه API اکنون Arvan/Gemini است؛ OpenAI adapter صرفاً کاندیدای مقایسه باقی می‌ماند و پایلوت پولی OpenAI مجوز ندارد. حساب/اعتبار و کلید مستقل Local RAG، تأیید مدل/endpoint/auth/تعرفه در پنل جدید، adapter مشترک، mock و پیش‌پرواز ریالی قبل از مجوز پایلوت. R0-04/06/07/08 PARTIAL و G0A باز. [گزارش ناظر](../reports/supervision/2026-12-14_004_FA.md).


## به‌روزرسانی چرخه 008/009
مبنای بررسی 294a33b71be7022c5d70fba3737f8689cc9c0d3c. R1-01 و R1-03 به PARTIAL تغییر کردند: قرارداد اولیه TXT و نگاشت نرمال‌سازی به اصل متن موجود است؛ ادغام، تعمیم NB07/NB08، QC و Dedup باقی است. R0-04/06/07/08 همچنان PARTIAL؛ TLS، manifest، ledger و budget guard موجودند، اما تعرفه حساب، اثبات سقف توکن، مجوز و canary واقعی بازند. G0A باز. [گزارش ناظر](../reports/supervision/2026-12-14_009_FA.md).


## به‌روزرسانی چرخه 010 — مجوز کلی آزمون
مالک در ۱۴ دسامبر ۲۰۲۶ همه آزمون‌های لازم API پروژه را با هزینه تجمعی کمتر از ۱۰۰٬۰۰۰ تومان مجاز کرد؛ تعداد درخواست محدودیت مستقل ندارد. نرخ پنل Gemini-2.5-Flash-lite: ورودی ۳۲۰٬۰۰۰ ریال و خروجی ۱٬۲۸۰٬۰۰۰ ریال بر میلیون توکن، cache read ۳۱٬۲۰۰ ریال؛ اعتبار نمایان ۲٬۰۰۰٬۰۰۰ ریال. [مجوز اجرایی](API_TEST_AUTHORIZATION_FA.md) جایگزین الزام کسب تأیید مالک برای هر canary/batch در همین دامنه است؛ گیت فنی، ledger، هزینه تجمعی، حقوق داده، کیفیت و پذیرش علمی همچنان برقرارند. R0-04/06/07/08 همان PARTIAL، G0A باز تا اجرای واقعی. [گزارش مستقل](../reports/supervision/2026-12-14_010_FA.md).

## به‌روزرسانی ناظر پس از چرخه 011
مبنای قابل بررسی GitHub: ce4c5a812e30c4f91f51f9bc5ee09be6bc561bd6. R1-05/R2-05/R2-06 به PARTIAL: رسید E5، qrels کوچک DEV و Recall/MRR موجود است؛ ایندکس پایدار، corpus بزرگ، Test مستقل و معیارهای G2 بازند. G0A باز: canary HTTP 200 با شکست envelope، هزینه UNKNOWN و رزرو داخلی 629145.60 IRR. تغییرات محلی گزارش‌شده در تصویر جدید هنوز در GitHub مشاهده نشده‌اند. [گزارش مستقل](../reports/supervision/2026-12-14_012_FA.md).


## به‌روزرسانی ناظر پس از checkpoint 027 — ۱۵ دسامبر ۲۰۲۶
مبنا 5e9c2d8a9026cb744f7bd5465aed6ec5ae32026e. R1-02/04/06 و R2-01/02/03 از TODO به PARTIAL: استخراج چندفرمتی، مقایسه پوشش chunking، rebuild دو پیکره داخلی، سه بازوی retrieval، rerank و Context محلی شواهد اجرایی محدود دارند. سایر موارد بدون تغییر. G0A/G1/G2 باز: رسید صورتحساب آروان، داوری PDF چندستونی/اسکن و جدول، qrels مستقل و کیفیت تولید مولد بازند. [گزارش مستقل تجمیعی چرخه‌های 012 تا 027](../reports/supervision/2026-12-15_028_FA.md).


## به‌روزرسانی ناظر پس از checkpoint 030 — ۱۵ دسامبر ۲۰۲۶
مبنا 3e077b2482b0eb4b466e3cac21752e8fb51cddcc. R3-01 و R4-01/02/04 به PARTIAL: ثبت پیش‌نویس معتبر در SQLite و API خواندنی و پیش‌نمایش RTL با آزمون WSGI ثبت شدند؛ Confirm، انتشار، نسخه فعال، migration/ownership و UI واقعی بازند. R1-02/03 و R2-01 همان PARTIAL: ترتیب هندسی PDF متقارن و علت افت B03 در cutoff RRF بررسی شدند. G0A/G1/G2/G3/G4 باز. [گزارش مستقل](../reports/supervision/2026-12-15_031_FA.md).


## به‌روزرسانی ناظر پس از checkpoint 034 — ۱۵ دسامبر ۲۰۲۶
مبنا 115be5d9cdc257e861ca9038ef9643f33dbe0a1d. R3-03/05 به PARTIAL: اشاره‌گر فعال تراکنشی، کنترل نسخه مورد انتظار و rollback با snapshotهای هم‌عضویت و callback آزمایشی شاهد دارند؛ داوری واقعی، رقابت هم‌زمان، حذف و جلوگیری از بازگشت داده حذف‌شده و restore بازند. R1-03 و R2-01 همان PARTIAL: persian.v2 با نگاشت offset و آزمایش عمق RRF روی DEV تشخیصی انجام شده است. G0A/G1/G2/G3/G4 باز. [گزارش مستقل](../reports/supervision/2026-12-15_035_FA.md).


## به‌روزرسانی ناظر پس از checkpoint 036 — ۱۵ دسامبر ۲۰۲۶
مبنا fdb79d4dd7f272a627c17fd9ab1b53b21a279a69. R3-02/04 و R4-05 به PARTIAL: چرخه سه membership متفاوت، منع بازگشت هش بازنشسته، شکست تراکنش، restart و مسیر Chrome→HTTP→DB→Sparse روی fixture شاهد دارند. حذف فیزیکی، revision تغییرشکل‌یافته، cache/history، restore مستقل، رقابت هم‌زمان، generation و journey کامل بازند. G0A/G1/G2/G3/G4 باز. [گزارش مستقل](../reports/supervision/2026-12-15_037_FA.md).


## به‌روزرسانی ناظر پس از checkpoint 039 — ۱۵ دسامبر ۲۰۲۶
مبنا 50ef0d3473a30691f982df845eee359c952fa6cc. R2-04/R4-03 به PARTIAL: چت POST و history مقید به نسخه، Qwen استخراجی no_evidence و استناد fixture شاهد دارند؛ پاسخ مولد درست و داوری معنایی باز. R3-04/05 همچنان PARTIAL با lineage و restore فعال. هیچ گیت بسته نشده. از این پس مأموریت جامع [LR-01](EXECUTION_MISSION_LR01_FA.md) مبنای اجرای مستقل است؛ checkpointهای داخلی به تأیید ناظر وابسته نیستند. [گزارش ناظر](../reports/supervision/2026-12-15_040_FA.md).

## به‌روزرسانی ناظر پس از checkpoint 048 — ۱۵ دسامبر ۲۰۲۶
مبنا 42952a1d5f35d4b229fd2359e625ac40b128eca2؛ بسته جامع LR-01، چرخه‌های 041–048. R2-07 به PARTIAL؛ R0-07 و R5-03 به BLOCKED به دلیل همان تراکنش unknown و نبود مقایسه API/Local. OCR آفلاین و آزمون مرورگر تا پاسخ استخراجی، کنترل رقابت/restore و بسته داوری کور موجودند ولی گیت‌های محصول بازند. ادامه LR-01 با [بسته رفع موانع و یکپارچه‌سازی](LR01_CONTINUATION_FA.md)؛ [گزارش جامع ناظر 049](../reports/supervision/2026-12-15_049_FA.md).


## اصلاح سیاست هزینه و بازیابی API — ۱۵ دسامبر
مالک اختلاف موجودی ۳۸۶ ریال و قواعد جدید هزینه را اعلام کرد. توقف سراسری unknown با حسابداری رزرو در بودجه جایگزین شد و canary جدید با شناسه مستقل ممکن است. G0A هنوز باز و R0-07/R5-03 تا نتیجه اجرای مک و پاسخ معتبر نهایی نشده‌اند. [دستور بازیابی](ARVAN_RECOVERY_FA.md).

## به‌روزرسانی ناظر پس از checkpoint 064 — ۱۵ دسامبر ۲۰۲۶
مبنا 33a12c9e655fa3bec1c972a04f1b1438045accd1. R0-07 و R5-03 از BLOCKED به PARTIAL: ۱۶ اجرای تازه Gemini، سه مورد مسیر مرورگر و ledger بدون رزرو باز؛ مقایسه واقعی مولد محلی و تطبیق مالی پنل باز است. R6-01/02 از TODO به PARTIAL: طرح ظرفیت اولیه و بسته هسته قابل نصب Intel Mac، نه نصب سرور کامل. G0A شاهد عملیاتی دارد اما پذیرش رسمی ثبت نشده؛ G1/G2/G3/G4/G5 و G6/G7 باز. [گزارش ناظر 065](../reports/supervision/2026-12-15_065_FA.md). مرجع شروع نشست جدید: [دفترچه اجرایی](SESSION_RESUME_FA.md).


## بررسی ناظر 075 پس از checkpoint 074 — ۱۵ دسامبر ۲۰۲۶
R7-01/02/03/04 به PARTIAL با شواهد 070–074: نصب کامل Mac، restore دو پیکره آزمایشی، چرخه 100+20 بند و مستندات. نه دو پیکره 100 مقاله کامل، نه مقصد سرور و نه پذیرش نهایی. 2 DOCUMENTED، 39 PARTIAL، 2 TODO (R6-03/04)، هیچ VERIFIED یا ACCEPTED. [گزارش ناظر](../reports/supervision/2026-12-15_075_FA.md). ادامه از دفترچه SESSION_RESUME_FA.md.

## بررسی ناظر پس از checkpoint 078 — ۱۵ دسامبر ۲۰۲۶
پایلوت تک‌کاربره قابل اجرا، قرنطینه OCR، کنترل فشار حافظه/حرارت، اصلاح DEV و ابزار داوری 076–078 شواهد جدیدند. 22 complete و debit احتیاطی 10420.80 IRR؛ قبض تازه نامعلوم. وضعیت 2 DOCUMENTED، 39 PARTIAL، 2 TODO بدون تغییر؛ هیچ گیت پذیرفته نشده. [گزارش ناظر 079](../reports/supervision/2026-12-15_079_FA.md)، [رویه ارزیابی مالک](OWNER_VALIDATION_WORKFLOW_FA.md).


## DF-01 — شاهد ابری ۱۵ دسامبر ۲۰۲۶
R1-01/02 و R4-04/05: Run 49497273490 روی `0d70f0a` مسیر Chromium ZIP/PDF/Markdown/بازبینی را واقعاً تأیید کرد؛ وضعیت کل IDها PARTIAL باقی است. اصلاحات چرخه بعد در [گزارش DF-01](../reports/execution/2026-12-15_DF01_CLOUD_CYCLE_FA.md) ثبت شده و باید با CI همان SHA سنجیده شود. R3-01/03، R4-01/03 و G1/G3/G4 باز؛ همه ۸ Gate بدون پذیرش رسمی.

## راهبری جاری — صف واحد تا هدف نهایی
[EXECUTION_QUEUE_FA.md](EXECUTION_QUEUE_FA.md) ترتیب Q01–Q09 و نگاشت به همین ۴۳ ID و ۸ گیت را تعیین می‌کند. از این پس چت اجرایی پس از هر بسته شواهد و delta وضعیت را همین‌جا ثبت می‌کند؛ ناظر عندالرجوع بررسی مستقل می‌کند. نقش قدیمی Codex محلی و تقسیم چت‌ها لغو شده است. وضعیت رجیستر/گیت فقط با شواهد تغییر می‌کند؛ پذیرش نیازمند مالک است. این افزوده مدیریتی وضعیت هیچ ID یا گیت را ارتقا نمی‌دهد.

Q01: Run 49498650839 مسیر تبدیل را دوباره تأیید کرد اما ساخت دانش ناموفق بود. اصلاح قرارداد مختصات snapshot و آزمون مرحله نهایی در گزارش چرخه ثبت شد؛ هیچ R یا Gate پذیرفته نشده است.


Q01: روی a9178a5 Run 49499266015 (۶۷ تست) و 49499266077 (دو مسیر Chromium) PASS؛ R1-05/R3-01/03/R4-01/03/04/05 شاهد جدید دارند ولی کیفیت مدل/پذیرش نهایی بازند. Q02: [ارزیابی و parser v2](../reports/execution/2026-12-15_DF01_SCIENCE_FA.md)، fixture کوچک، R1-01..04 PARTIAL؛ نتیجه تست تازه از CI و نمونه مستقل لازم است. G1/G3/G4 و سایر گیت‌ها باز.

DF-01: 070505b، Run 49499803283 دو مسیر مرورگر PASS؛ Run 49499803224 یک شکست DOCX delimiter، اصلاح در بسته بعد. [گزارش بسته](../reports/execution/2026-12-15_DF01_DELIVERY_FA.md)، آزمون تازه هنوز NOT_RUN. R1/R3/R4 شواهد افزوده، وضعیت PARTIAL و گیت‌ها باز.

DF-01: 982836d، ۷۱ تست/دو مرورگر/اجرای بسته تازه PASS؛ R1-01/02/04/05 و R4-01..05 و بسته R6-01 شواهد جدید، وضعیت PARTIAL. [تحویل](../reports/execution/2026-12-15_DF01_DELIVERY_FA.md). کنترل هش مدل و آزمون E5 واقعی/viewport جدید ثبت شد، نتیجه جدید هنوز NOT_RUN. پذیرش رسمی صفر.

DF-01، b26523f: ۷۲ تست، دو مرورگر، E5 واقعی (۹ فایل پین، ۲ عضو، 384 بعد، sparse/hybrid) و artifact source-only همگی PASS. [شواهد کامل و حدود](../reports/execution/2026-12-15_DF01_E5_CLOUD_FA.md). R1-01/02/04/05، R2-01، R3-01/02/03، R4-01..05 و R6-01 شواهد جدید در محیط ابری/fixture؛ وضعیت مرکزی 2 DOCUMENTED، 39 PARTIAL، 2 TODO بدون ارتقای پذیرش. G1/G3/G4 و سایر گیت‌ها باز؛ Q02 ارزیابی علمی نماینده و Q06 آزمون واقعی مک باقی.

Q02: پیشنهاد هندسی RTL، نگهداری منشأ بخش‌های کنارگذاشته‌شده، هش نسخه مادر و کنترل اصلاح در [گزارش Q02](../reports/execution/2026-12-15_Q02_LAYOUT_QC_FA.md) ثبت شدند. آزمون این SHA هنوز NOT_RUN؛ R0-03/R1-01..04 PARTIAL و G1 باز. وضعیت مرکزی بدون تغییر.

Q02: e987cc5، Run 49503302749 (۷۵ تست)، 49503302937 (دو Chromium) PASS؛ نمونه تألیفی چندستونی CER 43.8356%→0.6849%، منشأ بلوک مادر حفظ. [شاهد](../reports/execution/2026-12-15_Q02_LAYOUT_QC_FA.md). آزمون مقاله CC BY 4.0 با چکیده ناشر افزوده شد؛ هنوز NOT_RUN. R0-03/R1-01..04 PARTIAL؛ G1 باز، بدون پذیرش.

Q02: روی `a222cab65e914dc1c4a955cbff8e9df0eb221c53`، Run 49503724552 مقاله واقعی CC BY 4.0، CER/WER Factory=13.81%/55.12%، pypdf=6.43%/24.42%، pdfplumber=74.06%/95.71%؛ توالی عدد هر سه FAIL؛ ۳۸۷ locator داخل صفحه، نه داوری معنایی. XML و دقت سلول/فرمول باز. 49503724512 (75 تست)، 49503724439 (دو Chromium) PASS. [گزارش](../reports/execution/2026-12-15_Q02_PUBLIC_PDF_FA.md). R0-03/R1-01..04 PARTIAL، G1 باز؛ هیچ ارتقای وضعیت یا پذیرش. تصمیم حفظ موتور اصلی و بازبینی اجباری تا شواهد مستقل.

Q02: اصلاح موضعی بلوک/سلول/فرمول موجود PDF، نگهداری مختصات و متن قبل، بازه revision، audit تغییر عدد و UI شواهد در [گزارش](../reports/execution/2026-12-15_Q02_LOCATED_REVIEW_FA.md)؛ آزمون تازه NOT_RUN. R0-03/R1-01..04 PARTIAL؛ G1 باز.

Q02: f274262، ۷۸/۷۸ تست و دو Chromium PASS، رد تغییر عدد بدون تأیید و بازیابی شاهد اصلاح‌شده با bbox اصل. [گزارش](../reports/execution/2026-12-15_Q02_LOCATED_REVIEW_FA.md). R0-03/R1-01..04 PARTIAL؛ مقایسه کنترل‌شده flags و مقاله مستقل جدید NOT_RUN، G1 باز.

Q02: Run 49505578806 روی 6ad8a40 هر دو چکیده واقعی MEASURED؛ CER native 13.81% و 5.22%، pypdf 6.43% و 3.68%، حذف فاصله 13.36% و 5.22%، عدد سخت‌گیرانه همه FAIL. [گزارش](../reports/execution/2026-12-15_Q02_TEXT_FLAGS_FA.md) و رسید JSON ثابت. موتور اصلی بدون تغییر؛ اصلاح موضعی با 78 تست و مرورگر واقعی تایید فنی شد، نه داوری علمی. R0-03/R1-01..04 PARTIAL و G1 باز؛ Q03 مستقل قابل اجرا. وضعیت مرکزی 2 DOCUMENTED/39 PARTIAL/2 TODO، بدون پذیرش.

Q03: [جدول بلند و چرخه دلتا](../reports/execution/2026-12-15_Q03_FACTORY_DELTA_FA.md)، ساخت دانش سطرمحور با tokenizer واقعی و آزمون E5 دو پیکره چندفرمتی اضافه شد؛ CI هنوز NOT_RUN. R0-04/05/R1-04/05/06/R2-01..03 PARTIAL؛ G1/G2 باز. بدون ارتقای پذیرش.

Q03: روی `96214d5306963d607561156b44c2f7e942fd863d`، 49507317110 (79 تست)، 49507317086 (دو Chromium)، 49507317105 (E5 واقعی) PASS؛ دو پیکره تألیفی مختلط، 15 قطعه، 11 reuse/4 ورودی تازه، بازسازی کامل بردار و برابری manifest/postings/رتبه، دو جدول بلند با slice دقیق، 6/6 source-level در سه بازو. [شواهد و حدود](../reports/execution/2026-12-15_Q03_FACTORY_DELTA_FA.md). R0-04/05/R1-04/05/06/R2-01..03 PARTIAL؛ corpus مقاله، relevance مستقل، rerank/Context، G1/G2 باز. بدون پذیرش.

Q03: [بازیابی صریح و ظرفیت پرسش](../reports/execution/2026-12-15_Q03_RETRIEVAL_MODES_FA.md)، UI/API و آزمون ردیف DEV افزوده شد؛ CI هنوز NOT_RUN. R2-01..03 و G1/G2 باز، وضعیت مرکزی بدون تغییر.

Q03: روی `38f1e139fb085ebb4d68218cf75ba878aa3e16a9`، 49508934523 (81 تست)، 49508934552 (دو Chromium)، 49508934724 (E5 واقعی) PASS؛ mode صریح UI/API، no fallback و query-token guard. 6/6 row-level Recall@3، top1 4/6 Sparse و 5/6 Dense/Hybrid روی fixture؛ Context probe دو حذف، gold retention NOT_MEASURED؛ reranker تازه fixture فقط. [شواهد](../reports/execution/2026-12-15_Q03_RETRIEVAL_MODES_FA.md). R1-04..06/R2-01..03 PARTIAL، G1/G2 باز؛ corpus نماینده/Context واقعی جدول/rerank جدید و داوری مستقل باز. بدون پذیرش.

Q03: [شاهد ردیف/سرستون](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_FA.md)، Context اتمیک و آزمون واقعی tokenizer اضافه شد؛ CI هنوز NOT_RUN. R1-04/05/R2-01..03 PARTIAL؛ G1/G2 باز.

Q03: روی `f62538312154fb4fae75ed16a56e4cbb6ce76385`، 49510947776 (84 تست)، 49510947876 (دو Chromium)، 49510947856 (E5 واقعی) PASS؛ 109 قطعه، 6/6 Recall@3 هر بازو و افت Top1/MRR، E5 probe صفر حذف. [شواهد](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_FA.md). Qwen Run 49510947814 pending. R1-04/05/R2-01..03 PARTIAL؛ G1/G2 باز، بدون پذیرش.

Q03: 49510947814 روی f625383 SUCCESS؛ Context واقعی Qwen 256، gold/header 0/6→6/6، 11→0 حذف، نه generation. [رسید](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_QWEN_RECEIPT.json). [reranker اختیاری](../reports/execution/2026-12-15_Q03_RERANKER_FA.md) روی 340616b004cdda8a02a8a926ac8f1e8b8042a882، CI جدید و پین نهایی pending؛ R2-01..03 PARTIAL، G1/G2 باز.

Q03: 340616b، 49511860357 (87 تست)، 49511860388 (دو Chromium)، 49511860391 (E5+mMARCO واقعی) PASS؛ Top1 Hybrid 4/6→6/6 raw/header، Recall@3 هر سه 6/6 در DEV تألیفی ثابت؛ شش SHA مدل تثبیت شد. [گزارش](../reports/execution/2026-12-15_Q03_RERANKER_FA.md). R2-01..03 PARTIAL، corpus نماینده و داوری مستقل و آزمون بسته نهایی باز؛ G1/G2 باز، بدون پذیرش.

Q04: [مرز اعتبارسنجی پاسخ](../reports/execution/2026-12-15_Q04_CHAT_BOUNDARY_FA.md)، کنترل structural و آزمون‌های یکپارچه Q03 اضافه شد؛ CI هنوز NOT_RUN. R2-04..07/R4-05 PARTIAL، گیت‌ها باز.

Q04: 4b9ef72379da81d945bf8be06f77a1b2ca3f8bb7، Run 49515436845 90/90 PASS؛ migration/چت DB fixture، رد استناد جعلی و کنترل structural، بسته نهایی. 49515321669 روی 056a2ef E5+mMARCO loader پین نهایی PASS؛ مرورگر 49515437629 in_progress/pending. [شواهد](../reports/execution/2026-12-15_Q04_CHAT_BOUNDARY_FA.md). R2-04..07/R4-05 PARTIAL؛ داوری معنایی/عدد/پوشش، مدل مولد واقعی، corpus نماینده و گیت‌ها باز.

Q04: 49515437629 روی 4b9ef723 SUCCESS، دو Chromium و reranked. [Qwen و انتخاب چندشاهدی DEV](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_FA.md) افزوده شد؛ CI هنوز NOT_RUN. R2-04..07 PARTIAL؛ پیش‌فرض محصول بدون تغییر، G2 باز.

Q04: 6984430e63af4114d57137ab0034aa00e6b2c1a9، 49516490328 92/92 PASS، 49516490323 دو Chromium SUCCESS؛ Qwen واقعی 49516490603 in_progress/pending. [شواهد](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_FA.md). R2-04..07 PARTIAL، G2 باز، پیش‌فرض محصول بدون تغییر.

Q04: 49516490603 روی 6984430 SUCCESS؛ single 7/10، multi 6/10، چندمنبعی 0/2→2/2 و افت no-answer/injection، gold retention 7/7. [رسید](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_RECEIPT.json). [focused آزمایشی](../reports/execution/2026-12-15_Q04_FOCUSED_SELECTOR_FA.md) افزوده شد؛ CI هنوز NOT_RUN. R2-04..07 PARTIAL، G2 باز.

Q04: d6dd702d9e8b559a19091710af7c105baf7c533b، 49521448874 94/94 PASS، مرورگر in_progress/pending، Qwen focused 49521448925 in_progress/pending. [گزارش](../reports/execution/2026-12-15_Q04_FOCUSED_SELECTOR_FA.md). R2-04..07 PARTIAL؛ G2 باز.

Q04: 49521448925 روی d6dd702d SUCCESS ولی کیفیت focused 1/16، multi 8/16، focused رد؛ 49521448764 مرورگر SUCCESS. [رسید](../reports/execution/2026-12-15_Q04_FOCUSED_RECEIPT.json). Q05: [بازنشستگی صریح](../reports/execution/2026-12-15_Q05_RETIREMENT_PREVIEW_FA.md) افزوده شد؛ CI هنوز NOT_RUN. R3-01..05/R4-04..05 PARTIAL؛ G2/G3/G4 باز.

Q05: b3a34324f4e272ca8a23cecf50ae5bd1b909032f، 49522835711 95/95 PASS؛ preview پین‌شده، ABA و rollback ممنوع، اتمیک و restore fixture؛ مرورگر completed/success. [گزارش](../reports/execution/2026-12-15_Q05_RETIREMENT_PREVIEW_FA.md). R3-01..05/R4-04..05 PARTIAL، G3/G4 باز؛ lineage/alias و پاکسازی فیزیکی ادعا نشده‌اند.

Q05: [alias closure و رقابت انتشار](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md)، کنترل lineage/hash زنجیره‌ای، Stage، preview و ledger موثر و تست‌های رقابت/restore؛ CI NOT_RUN. R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: 32f89e5df8af6846e6cfe09732c89a441eee2a9b، 49524615952 97/97 PASS؛ closure و رقابت/restore/ABA fixture. مرورگر completed/failure؛ CI lifecycle امضاشده جدید NOT_RUN. [گزارش](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md). R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: 49524899206 روی e78d6fc SUCCESS چهار قرارداد restart/race/lineage/restore امضاشده دو پیکره، [رسید](../reports/execution/2026-12-15_Q05_LIFECYCLE_RECEIPT.json). مرورگر اولیه locator تکراری FAIL؛ تست اصلاح‌شده e53e2f21d3e2ab0ef2126b67a6f86e035a174841، رگرسیون completed/success و مرورگر in_progress/pending. R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: 49524954486 روی e53e2f21 SUCCESS، دو Chromium و بازنشستگی کامل journey؛ 49524954478 97/97 و 49524899206 چهار قرارداد fixture SUCCESS. [شواهد](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md). R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: [حفظ تاریخچه هویت](../reports/execution/2026-12-15_Q05_IDENTITY_RESTORE_FA.md)، v2 و پین مستقل identity، edge metadata، رد v1/backup قدیمی؛ CI NOT_RUN. R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: c322a8dafad4f86cf085b04e23247b8f29de3d66، 49525769276 98/98 PASS، 49525769449 چهار قرارداد lifecycle/restore امضاشده SUCCESS، v2 identity history و freshness fixture؛ مرورگر completed/success. [شواهد](../reports/execution/2026-12-15_Q05_IDENTITY_RESTORE_FA.md). R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: [ممیزی orphan](../reports/execution/2026-12-15_Q05_ORPHAN_RETENTION_FA.md)، audit/explicit apply پین‌شده و حفظ ارجاعات و هویت، تست خودبسنده؛ CI NOT_RUN. R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: 905433d8e521c0f8c9d1238cdf290b9ce0b5fbb3، 49526340083 99/99 PASS؛ CLI retention fixture و حفظ همه ارجاعات/هویت، 49526340153 چهار قرارداد SUCCESS؛ مرورگر completed/success. [شواهد](../reports/execution/2026-12-15_Q05_ORPHAN_RETENTION_FA.md). R3-01..05/R4-04..05 PARTIAL، G3/G4 باز.

Q05: [مرز HTTP](../reports/execution/2026-12-15_Q05_LOCAL_HTTP_FA.md) همه routeهای serve؛ CI NOT_RUN؛ R4 PARTIAL، G4 باز.

Q05/Q04: [external guard](../reports/execution/2026-12-15_Q05_EXTERNAL_GUARD_FA.md) رد split table پیش از dispatch، اعتبار cache؛ CI NOT_RUN؛ R2/R4 PARTIAL.

Q05: [مرجع مستقل restore](../reports/execution/2026-12-15_Q05_RESTORE_AUTHORITY_FA.md)، namespace امضا و سه پین و نسخه مقصد؛ CI NOT_RUN. R3/R4 PARTIAL، G3/G4 باز.

Q06: [پین GGUF](../reports/execution/2026-12-15_Q06_GGUF_PINS_FA.md)، verifier قبل native و مشخصات رسمی ثبت‌شده؛ CI NOT_RUN. R5/R6 PARTIAL؛ G5 باز.

Q06: [نصب Linux تازه مدل‌-آزاد](../reports/execution/2026-12-15_Q06_OFFLINE_INSTALL_FA.md)، namespace فقط loopback، wheel receipts و venv و CLI؛ CI NOT_RUN. R5/R6 PARTIAL؛ G5 باز.

پنج گام Q05/Q06 ثبت و آزموده: [گام 1](../reports/execution/2026-12-15_Q05_LOCAL_HTTP_FA.md)، [گام 2](../reports/execution/2026-12-15_Q05_EXTERNAL_GUARD_FA.md)، [گام 3](../reports/execution/2026-12-15_Q05_RESTORE_AUTHORITY_FA.md)، [گام 4](../reports/execution/2026-12-15_Q06_GGUF_PINS_FA.md)، [گام 5](../reports/execution/2026-12-15_Q06_OFFLINE_INSTALL_FA.md)؛ 100→102→102→104→104 تست موفق، lifecycle امضاشده 49527485177 SUCCESS، نصب تازه model-free 49528015135 SUCCESS با namespace فقط lo. مرورگر نهایی completed/success. R3/R4/R5/R6 PARTIAL، G3/G4/G5 باز، Q04 علمی باز؛ 0/8 پذیرش.

Q06: [Q06 — قفل مستقل از دریافت مجدد wheelهای Linux](../reports/execution/2026-12-15_Q06_LINUX_WHEEL_REPLAY_FA.md)؛ قفل از رسید قبلی، آزمون replay جدید NOT_RUN، R6-02 PARTIAL و G5 باز.

Q06: [Q06 — نصب کامل آزمایشی Linux با مدل واقعی](../reports/execution/2026-12-15_Q06_FULL_OFFLINE_REAL_FA.md)؛ CI NOT_RUN، R5/R6 PARTIAL و G5 باز.

Q04/Q06: [Q04 — مقایسه دو وزن واقعی با شاهد و بودجه یکسان](../reports/execution/2026-12-15_Q04_PAIRED_MODELS_FA.md)؛ ۱۲ DEV و دو وزن پین‌شده، CI NOT_RUN، R2/R5 PARTIAL و G2/G5 باز.

### نتیجه و اصلاح Q06/Q04
Replay پنج wheel PASS؛ نصب ۳۵ wheel و acquisition مدل PASS، مسیر HTTP build FAIL؛ Q04 تست قرارداد PASS اما metadata کاندیدا FAIL. اصلاح محدود و اجرای مجدد؛ هیچ گیت ارتقا ندارد.

### Q02 ممیزی notation
[R1 شواهد جدید](../reports/execution/2026-12-15_Q02_NUMERIC_NOTATION_FA.md)؛ اصلاح عدد/توان/زیرنویس و تأیید صریح، CI NOT_RUN؛ R1 PARTIAL/G1 باز.

### Q06 پیش‌بررسی Mac
[گزارش](../reports/execution/2026-12-15_Q06_MAC_INPUT_PREFLIGHT_FA.md)؛ preflight hash/host/read-only و قرارداد، CI NOT_RUN. R5/R6 PARTIAL، G5 باز.

### Q06 شاهد واقعی
49530895195 SUCCESS؛ نصب ۳۵ wheel و E5/GGUF، دو سند، HTTP local history، ENETUNREACH. قفل کامل ثبت شد؛ replay جدید باز. Q02 fixture delimiter اصلاح شد، CI جدید باز. G1/G5/G6 باز.

Q07: [حساسیت ظرفیت](../reports/execution/2026-12-15_Q07_CAPACITY_ENVELOPE_FA.md)؛ CI NOT_RUN؛ R6-01/02 PARTIAL، R6-03/04 TODO و G6 باز.
Q02 و preflight Mac رگرسیون نهایی 49531384720 و مرورگر 49531384735 موفق.

نتیجه نهایی نوبت: Q06 full lock replay SUCCESS 49531384887، 112/112 و مرورگر موفق روی 4b107cf؛ Q04 49530895069 SUCCESS اجرای آزمایش ولی کیفیت علمی ناکافی (single 5/12 و 7/12، free invalid 10/12 و 12/12). 0/8 گیت؛ 2 DOCUMENTED/39 PARTIAL/2 TODO. Q07 فقط شاخه بازیابی و تست NOT_RUN.

Q02: [کنترل PDF ترکیبی](../reports/execution/2026-12-15_Q02_PARTIAL_SCAN_GUARD_FA.md)؛ CI NOT_RUN؛ R1 PARTIAL/G1 باز.

Q04: [تولید محدود آزمایشی](../reports/execution/2026-12-15_Q04_BOUNDED_GENERATION_FA.md)؛ CI NOT_RUN، G2 باز.

Q07: [ظرفیت سریالی](../reports/execution/2026-12-15_Q07_SERIAL_LATENCY_FA.md)؛ CI NOT_RUN، G6 باز.

Q08: [پیش‌بررسی دو پیکره](../reports/execution/2026-12-15_Q08_CORPUS_PREFLIGHT_FA.md)؛ CI NOT_RUN؛ R7 PARTIAL، G7 باز.

Q08: [چرخه ۲۰۰ سند مصنوعی](../reports/execution/2026-12-15_Q08_SYNTHETIC_LIFECYCLE_FA.md)؛ CI NOT_RUN، G7 باز.

Q02: [کنترل revision پین‌شده](../reports/execution/2026-12-15_Q02_PINNED_SCAN_MEMBERSHIP_FA.md)؛ CI NOT_RUN، G1 باز.

### شواهد تازه Q07/Q08/Q09
Q07 49532367773 SUCCESS، 10 نوبت تکراری واقعی آفلاین؛ Q08 49532657204 SUCCESS، 121/121 و 200 سند مصنوعی با fixture encoder. [ممیزی رجیستر](../reports/execution/2026-12-15_Q09_MATRIX_AUDIT_FA.md)، CI NOT_RUN. G1/G2/G5/G6/G7 باز، هیچ ارتقای پذیرش.

Q02: [OCR عددی آفلاین Linux](../reports/execution/2026-12-15_Q02_OFFLINE_OCR_FA.md)؛ CI NOT_RUN، G1 باز.

### پایان نوبت ۹ گام
[گزارش و شواهد](../reports/execution/2026-12-15_SESSION_NEXT_NINE_STEPS_FA.md)؛ 124 تست، completed/success؛ OCR واقعی عددی FAIL علمی، Q04 in_progress/pending؛ هیچ ارتقای پذیرش، 0/8.

Q01/Q05: [رفع race پایان کار](../reports/execution/2026-12-15_FACTORY_TERMINAL_HANDOFF_FA.md)؛ CI NOT_RUN. Q04 49532270927 اجرای موفق، 3/12 exact هر دو مدل محدود، کیفیت رد. G2/G3/G4 باز.

Q02: [پوشش صریح صفحه اسکن](../reports/execution/2026-12-15_FACTORY_EXPLICIT_SCAN_COVERAGE_FA.md)؛ CI NOT_RUN، G1/G3/G4 باز.

Q02: 49546407611 126/126 PASS؛ [رابط و منع میراثی](../reports/execution/2026-12-15_FACTORY_SCAN_UI_LEGACY_FA.md)، CI NOT_RUN، G1 باز.

Q01/Q06/Q08: [بازگشایی واقعی و مقاله کامل](../reports/execution/2026-12-15_FACTORY_REOPEN_FULL_ARTICLE_FA.md)؛ CI NOT_RUN؛ R1/R3/R4/R5/R7 PARTIAL؛ گیت‌ها باز.


### شاهد افزوده 2026-12-15 — Factory
[اجرای مسیر واقعی آفلاین و بازگشایی](../reports/execution/2026-12-15_FACTORY_REOPEN_FULL_ARTICLE_FA.md): 49547253175 SUCCESS، دو مقاله کامل تا مرحله بازبینی، ساخت مقاله تاییدنشده مسدود؛ پاسخ کنترل تألیفی E5/GGUF و حفظ تاریخچه. پوشش صریح صفحات اسکن و منع پیش‌نویس میراثی: 126/126 رگرسیون. وضعیت گیت‌ها و شمار الزام‌ها بدون تغییر؛ بازبینی علمی، Mac و مقصد مستقل باز.

Q02/Q04: [ممیزی مقاله و چکیده ناشر](../reports/execution/2026-12-15_Q02_Q04_PUBLISHER_REVIEW_FA.md)؛ CI NOT_RUN؛ کیفیت PDF کامل و داوری مستقل باز، هیچ ارتقای گیت.

Q02/Q01: [مقابله اصل صفحه در رابط](../reports/execution/2026-12-15_Q02_PDF_PAGE_COMPARISON_FA.md)؛ CI NOT_RUN، G1 باز.

Q02: [ممیزی نگاشت رقم فونت](../reports/execution/2026-12-15_Q02_EMBEDDED_DIGIT_AUDIT_FA.md)؛ CI NOT_RUN، تشخیص آزمایشی، G1 باز.

Q01/Q05: [رفع نقص فرم بومی با مرز واقعی](../reports/execution/2026-12-15_FACTORY_NATIVE_FORM_ORIGIN_FA.md)؛ CI NOT_RUN. کنترل امنیتی حفظ شده؛ هیچ ارتقای گیت.

- 2026-12-15 Q02: کنترل جایگزینی کامل صفحات دارای اختلاف نگاشت رقم؛ [گزارش](../reports/execution/2026-12-15_Q02_PAGE_REPAIR_GUARD_FA.md). CI در انتظار؛ R1 PARTIAL، G1 باز.

### نتیجه نوبت جدید — 2026-12-15
Q02/Q04 ممیزی 26 صفحه و چکیده ناشر 49549642302 SUCCESS، علمی 3/11 proxy (1/8 پاسخ مثبت، 2/3 بی‌شاهد). Q02 49550732208 SUCCESS، 117 اختلاف نگاشت رقم در صفحات 5/6/7/8/11 مقاله دوم. تصویر/فرم 49551082782 PASS؛ Q02 کنترل بازخوانی صفحه 49552201734 132/132 PASS؛ browser 49552201691 completed/success. 2 مقاله کامل review_required باقی؛ آزمون خاص UI بازخوانی رقم هنوز مستقل نیست. هیچ ارتقای گیت؛ 0/8، API صفر.

Q04/Q03: [تشخیص Context و مرز قطعه](../reports/execution/2026-12-15_Q04_PUBLISHER_CONTEXT_DIAGNOSIS_FA.md)؛ CI NOT_RUN؛ R1-04/R2-01..07 PARTIAL، معیار علمی ثابت.

Q02/Q01: [نمایش اختلاف رقم و آزمون مرورگر بازخوانی](../reports/execution/2026-12-15_Q02_DIGIT_RISK_BROWSER_FA.md)؛ CI NOT_RUN، R1/R4 PARTIAL.

Q04/Q03: 49564761422 SUCCESS اجرایی؛ rank/context تشخیص داده شد، Cross-Encoder 8/11 علمی نامقبول. [نمایه محلی Context گسترده](../reports/execution/2026-12-15_Q04_EXPANDED_CHAT_CONTEXT_FA.md) CI NOT_RUN، R2 PARTIAL، G2 باز.

Q02 49565297789 مرورگر خاص رقم SUCCESS، 132/132 regression. Q04 49564761422 تشخیص قطعه/رتبه/context و 8/11 DEV rerank؛ کیفیت رد. Q04 نمایه اختیاری 9: 49565988668 133/134، شکست harness JSON اصلاح شد؛ CI جدید نتیجه‌گیری نشده. معیارها و 0/8 گیت ثابت؛ API صفر.

### نتیجه نوبت Executor جدید
Q04 49564761422: تشخیص رتبه/Context و 8/11 DEV reranker، هنوز علمی FAIL؛ Q02 49565297789: UI خاص رقم PASS؛ Q04 نمایه اختیاری 9، 49566302663 134/134 و 49566302601 Chromium SUCCESS. 49566302643: اجرای success، حضور شاهد مثبت Context 5=7/8 و Context 9=8/8؛ a2_sample status=answered، تطابق proxy=false، citation_exact=true، history=true، زمان 21.208s. فقط همان یک تولید جدید، نه نتیجه کل 11 سؤال. محیط شبکه ENETUNREACH. R1/R2/R4 PARTIAL، همه 8 گیت باز. هزینه API صفر.

Q04: [Span QA و کالیبراسیون امتناع](../reports/execution/2026-12-15_Q04_PERSIAN_SPAN_QA_FA.md)؛ CI NOT_RUN؛ R2-04..07 PARTIAL؛ بدون تغییر معیار/G2.

Q04 49578383478 SUCCESS اجرایی، علمی FAIL: holdout تألیفی 13/22 relevance (9 امتناع کاذب) و 9/22 QA (4 unsupported، 9 امتناع کاذب). هر دو رد؛ مدل/معیار ثابت. [مشاهده شاهد نسخه فعال](../reports/execution/2026-12-15_Q04_PINNED_WITNESS_VIEW_FA.md) CI NOT_RUN. R2/R4 PARTIAL، 0/8 گیت، API صفر.

Q04/Q02 مشاهده شاهد پین‌شده: رگرسیون نهایی 49580610964 SUCCESS (136/136)، artifact 16898729910؛ Chromium 49580169294 SUCCESS روی همان کد محصول، اجرای مجدد 49580610777 in_progress؛ lifecycle/restore 49579764120 SUCCESS. کنترل CSP، retirement و شناسه/بازه/سرستون حفظ شد. R2/R4 PARTIAL؛ علمی FAIL، 0/8 گیت، API صفر.

Q08/Q02: [ورود PDF کامل و صف بازبینی](../reports/execution/2026-12-15_Q08_PUBLISHER_FULL_PDF_INTAKE_FA.md)؛ inventory نامزدهای دو گروه و نمونه واقعی محدود، CI NOT_RUN؛ R1/R7 PARTIAL، G1/G7 باز. Chromium 49580610777 SUCCESS.

Q02: [بازخوانی افزایشی صفحات PDF دارای هشدار](../reports/execution/2026-12-15_Q02_INCREMENTAL_PAGE_REVIEW_FA.md)؛ CI NOT_RUN؛ R1/R4 PARTIAL، G1/G4 باز. Q08 49582854465 در حال اجرای تبدیل واقعی؛ 138/138 49583087427 و Chromium 49582854307 SUCCESS پیش از این تغییر.

### نتیجه واقعی Q08 و Q02
49582854465 SUCCESS اجرایی: A/B هرکدام 10 PDF مجاز کامل مطابق range، 203 صفحه، 20/20 تبدیل و preview، 20/20 منع ساخت دانش، همه نیازمند داوری، 11 سند/51 صفحه repair؛ 70/108 لینک نامزد. 36,588,764 bytes فضای خصوصی واقعی، سناریوی 200≈349MiB بیش از quota 256MiB بدون ایندکس و backup. R1/R7 PARTIAL؛ G1/G7 باز. Q02 incremental repair 49583786183 138/138 SUCCESS، Chromium 49583786220 in_progress/pending؛ هیچ ارتقای گیت، API صفر.

Q08: [سهمیه فضای کاری](../reports/execution/2026-12-15_Q08_WORKSPACE_STORAGE_FA.md) CI NOT_RUN؛ سقف پیش‌فرض محفوظ، ظرفیت 200 هنوز اندازه‌گیری نشده؛ R1/R3/R5/R7 PARTIAL. Chromium 49583786220 SUCCESS.

Q08: رگرسیون 49586365191 SUCCESS 140/140؛ artifact source-only 16903070046. مرورگر اجرای اول 49586107766 cancelled به علت concurrency پس از ثبت همه PASSهای journey؛ اجرای نهایی 49586365223 completed/success. اجرای تکراری 20 مقاله 49586107762 in_progress/pending؛ نه نمونه جدید و نه پذیرش علمی. سقف 256MiB پیش‌فرض، انتخاب 256..4096MiB و حاشیه 128MiB سیاست مهندسی فعلی است نه اندازه تأییدشدهٔ میزبان؛ نوشتن همزمان Factory عمداً رد می‌شود، عملیات خواندنی پیشین برقرار. محدودیت‌های 16MiB فایل/32MiB دسته/2MiB متن و عدم حذف داده حفظ شدند. آزمون sparse fixture و disk mock برای quota، نه آزمون واقعی 200 مقاله/مک. R1/R3/R5/R7 PARTIAL؛ بدون ارتقای گیت، API صفر.

Q08: رگرسیون ورود 20 مقاله 49586107762 SUCCESS. [ورود دو گروه 100+100](../reports/execution/2026-12-15_Q08_FULL_CORPUS_INTAKE_FA.md) CI NOT_RUN؛ حقوق/صفحات ناشر و بازبینی مستقل تفکیک، quota صریح 1024 فقط CI؛ R1/R7 PARTIAL، G7 باز.

Q08: 141/141 رگرسیون SUCCESS، اجرای 100+100 49588138161 in_progress/pending؛ Chromium completed/success. R1/R7 PARTIAL؛ G7 باز، API صفر.

Q08: [نتیجه 165 PDF واقعی و تکمیل هدفمند کسری](../reports/execution/2026-12-15_Q08_FULL_CORPUS_INTAKE_FA.md)، 49588138161 completed/failure (هدف شمار A ناقص A65/B100 نه خطای تبدیل)، 165/165 تبدیل و منع build، 1762 صفحه، repair 67 سند/401 صفحه، همه NOT_REVIEWED، فضای خصوصی 323,282,641 bytes؛ [پین metadata-only](../reports/execution/2026-12-17_Q08_SCALE_BASELINE.json). اصلاح کسری 35: 6/6 آزمون mock محلی، CI واقعی تکمیلی NOT_RUN؛ R1/R7 PARTIAL، هیچ ارتقای گیت، API صفر.

Q08: CI تکمیلی 50099490698 in_progress (mock guards SUCCESS، acquisition جاری)، regression 50099490619 و Chromium 50099490490 جاری. R1/R7 PARTIAL؛ 0/8 گیت.

به‌روزرسانی شاهد: 50099490619 completed/success، لاگ 147/147 OK، artifact 17137049535؛ 50099490490 completed/success، artifact 17136444113 (Chromium واقعی fixture). 50099490698 هنوز in_progress در acquisition، نتیجه 35 جدید احراز نشده. R1/R7 PARTIAL؛ صفر API و 0/8 گیت.


Q08/Q02: 50099490698 completed/failure؛ 65/65 TimeoutError در landing page، A0/B0 تازه، تجمعی A65/B100، 1762 صفحه NOT_REVIEWED، 165 منع build. [گزارش بازیابی انتخابی و circuit breaker](../reports/execution/2026-12-17_Q08_PINNED_REVIEW_REPLAY_FA.md)، 5/5+8/8 آزمون هدفمند محلی، CI جدید NOT_RUN. R1/R4/R7 PARTIAL؛ 0/8 گیت، API صفر.


### شاهد نهایی همین بسته
کد آزموده `01fe6bd822e6101d6f3b5648af9b3f501cf3ba02`، [50106392445](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50106392445) completed/success، job 154491375864، لاگ 154/154 OK (شامل هر 7 تست افزوده)، artifact 17141296972. [50106392731](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50106392731) completed/success، job 154491379158، 12 PASS ثبت شده مرورگر Chromium واقعی روی fixture (از PDF/اصلاح/پین تا فعال‌سازی/تاریخچه)، artifact 17141247569. هر دو خودکار در push، نه dispatch مجدد؛ Q08 publisher-scale به عمد NOT_RUN پس از guard جدید، outage واقعی 50099490698 هنوز مانع بیرونی است. شمار 165 و 0/8 گیت ثابت؛ API صفر. ادامه از بازسازی PDF واقعی در cache یا دسترسی ناشر/منبع مستقل، نه تکرار همین CI.


Q08: [منبع مستقل مجاز، مجله علوم طبی غالب](../reports/execution/2026-12-18_Q08_ALTERNATE_PUBLISHER_FA.md)، مسیر محدود 35 جدید A، تکرار 165 انجام نشد، 6+8 آزمون هدفمند محلی PASS، CI واقعی NOT_RUN؛ R1/R7 PARTIAL؛ G1/G7 باز، API صفر.


Q08 — شاهد نهایی کد `f4fb882bf1407ffa83b7ebb915b51fb7ddefe918`: [50210815981](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50210815981) completed/failure، 2 URLError در issueهای 2 و 3، توقف publisher_transport_unavailable؛ A0/B0 تازه، 0 bytes، مجموع A65/B100 و 1762 صفحه NOT_REVIEWED. [رسید artifact با SHA تطبیق‌یافته](../reports/execution/2026-12-18_Q08_ALTERNATE_PUBLISHER_RECEIPT.json). [50210815877](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50210815877) completed/success (160/160)، [50210815878](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50210815878) completed/success (12 PASS مرورگر fixture). هر دو workflow ناشر فقط دستی؛ بدون replay در outage. 35 کسری، workspace مشترک 200، بازبینی و Q04/E5 باز؛ R1/R7 PARTIAL، 0/8 گیت، API صفر. ادامه از cache اصل PDFهای پین‌شده برای review یا شواهد جدید رفع دسترسی/منبع مجاز؛ نه تکرار تست سبز.


## Q04 — شاهد جمله با مرجع مستقل PQuAD (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q04_PQUAD_WITNESS_FA.md)، [رسید](../reports/execution/2026-12-18_Q04_PQUAD_WITNESS_RECEIPT.json). مبنا `49d8a8d14a5d0ab1023e3e17d65f42378648abc3`: اصل PDFهای Q08 در cache/آرتیفکت نبود، screenshot وب صفحه 5 ناموفق؛ بدون replay ناشر. بازیابی واقعی Validation PQuAD پین 062 با SHA/حقوق منطبق، 16 گروه قبلی حذف و 16 DEV/16 holdout تازه، 520 سؤال انسانی در مجموع، بدون دسترسی Train/Test؛ منفی فقط در بند. 7/7 تست هدفمند PASS، اجرای واقعی 257 DEV + 263 holdout. oracle 234/236 مثبت؛ literal 27/263 (0 شاهد درست)، distinctive_contrast 40/263 (15 شاهد درست، 25 امتناع درست، 2 شاهد غلط، 2 پاسخ کاذب، 219 امتناع کاذب). cutoff ثابت پیش از holdout، صفر retune، علمی FAIL برای هر دو، هیچ مدل/پیش‌فرض/API تغییر نکرد. R2-04..07 PARTIAL، G2 باز، Q08 A65/B100 و 0/8 گیت. CI عمومی NOT_RUN هنگام ثبت. گام بعد: روش متفاوت انتخاب/امتناع با گروه تازه و خطر leakage روشن؛ Q08 فقط با اصل PDF پین‌شده یا رفع واقعی دسترسی، نه تکرار آزمون‌های موفق/ناکام بی‌تغییر.


### شاهد نهایی همین بسته
کد آزموده `6f1c3ecf3ae8f110b93566899eb290a18a33aa1f`. [50212347428](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50212347428) completed/success، job 154859703370، 167/167 OK از لاگ، هر 7 تست witness تازه موفق، artifact 17189171558. [50212347365](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50212347365) completed/success، job 154859698175، 12 PASS Chromium واقعی روی fixture، artifact 17189643046. اجرای خودکار push (بدون dispatch مجدد). این CI شاهد سلامت رگرسیون مهندسی است نه کیفیت علمی؛ نتیجه مستقل محلی 40/263 و 4 unsupported همچنان رد، Q08 بدون PDF تازه، 0/8 گیت، API صفر. ادامه از روش دیگر یا رفع مستند مانع Q08؛ replay آزمون موفق ممنوع.


## Q04 — جداسازی خطای rank/امتناع با verifier OOF (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q04_SUPERVISED_WITNESS_FA.md)، [رسید](../reports/execution/2026-12-18_Q04_SUPERVISED_WITNESS_RECEIPT.json). مبنا `7fe72192b0f9f496f4cc5c3c03151c2ed49e9206`. PQuAD Validation پین واقعی: 48 گروه قبلی حذف؛ 24 train (887)، 16 calibration (589)، 16 holdout (532)، 16 رزرو بدون باز شدن پرسش. 8/8 تست هدفمند PASS. fit رتبه‌بند/OOF verifier جدا و آستانه freeze قبل از holdout: oracle 401/407 مثبت؛ rank بدون gate (فقط diagnostic) 352 شاهد درست و 180 unsupported، رتبه‌بند gated 125/532 (صفر شاهد درست)، verifier 126/532 (فقط 1 شاهد درست، 406 امتناع کاذب، 0 unsupported). نتیجه علمی مردود برای محصول؛ R2-04..07 PARTIAL، 0/8 گیت، Q08 A65/B100، API صفر. CI عمومی NOT_RUN. بعد از دو بازوی ناکافی دیگر lexical/logistic را دست‌کاری نکن: probe معنایی SQuAD2 با منشأ مدل مشخص `deutsche-telekom/bert-multi-english-german-squad2@5111b462dee79e37b10425b7d5b4bd5eafa8e7fd` (فایل 709MB safetensors، SHA ادعایی main در گزارش؛ pin و حقوق/حجم از HF API پیش از دانلود لازم، NOT_RUN)، فقط [104,112) calibration و [112,120) holdout تازه، بدون تغییر معیار یا تولید/ارسال خارجی. یا رفع مستند مانع Q08؛ نه تکرار تست سبز.


### شاهد نهایی همین بسته
کد آزموده `83adc87e66317b8e34507152bcd1918379d009ea`. [50213538306](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50213538306) completed/success، job 154863636682، لاگ 175/175 OK (هر 8 تست جدید)، artifact 17190098287. [50213538329](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50213538329) completed/success، job 154863636449، 12 PASS مرورگر Chromium واقعی روی fixture، artifact 17188938221. اجرای خودکار push (نه dispatch مجدد). این سلامت رگرسیون مهندسی است؛ 352 شاهد مثبت بدون gate همراه 180 unsupported و gate تقریباً خاموش، علمی FAIL و بدون ارتقای گیت. رسید واقعی و هر دو blob کد/تست با محتوای محلی تطبیق یافت. API صفر؛ Q08 بدون PDF جدید؛ 0/8 گیت. ادامه دقیق از preflight مدل no-answer نام‌برده/گروه‌های رزرو یا رفع مستند Q08، نه retune روی holdout.


## Q04 — probe مدل معنایی مستقل روی گروه‌های رزرو (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q04_SEMANTIC_PQUAD_FA.md). مبنا `ba0d198d0dec9523a27931630ed8dbc010295b0c`؛ مدل ثابت deutsche-telekom/bert-multi-english-german-squad2@5111b462dee79e37b10425b7d5b4bd5eafa8e7fd، SHA وزن مستقل/مجوز/پین API پیش از acquisition، سقف 800MiB و بدون pickle. عضویت واقعی پین Validation: 104 گروه قبلی حذف؛ 275 calibration و 279 holdout از 16 گروه رزرو؛ خواندن label holdout و inference بعد از freeze؛ معیار strict offset و no-answer در بند. 8/8 unit هدفمند، AST/YAML PASS؛ CI واقعی NOT_RUN هنگام ثبت. گام بعد: نتیجه همان run و لاگ SEMANTIC_QA_PREFLIGHT/MODEL/FROZEN/RESULT یا FAILURE و artifact metadata-only را بخوان، سپس فقط علت مؤثر را رفع و معیار بدون تقلیل؛ workflow یکباره را دستی کن. R2-04..07 PARTIAL، Q08 A65/B100، 0/8 گیت، صفر API، هیچ انتشار/مک/مرجع.


### شاهد نهایی Q04 مدل معنایی
کد `44c2add96575deb6ac486e6f398eb778c68cbc9d` [50214751773](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50214751773) completed/success، وزن 709,085,090 bytes SHA/rights/pins verified، kernel isolation لو و ENETUNREACH، 554 پرسش واقعی، 147.209s، 1,065,960 KiB RSS. [رسید واقعی](../reports/execution/2026-12-18_Q04_SEMANTIC_PQUAD_RECEIPT.json) ZIP artifact 17190417195 SHA مطابق؛ freeze cutoff24 روی 275 calibration؛ holdout 279: 0 مثبت صحیح، 64 امتناع درست، 215 کاذب، 0 unsupported؛ margin>0: 103 span دقیق، 50 امتناع درست، 88 unsupported؛ ungated 116 span و 163 unsupported. موفقیت اجرایی نه علمی، محصول FAIL. [50214751779](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50214751779) 183/183 OK، [50214751640](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50214751640) 12 PASS Chromium fixture، خودکار، probe فقط دستی. R2-04..07 PARTIAL؛ Q08 A65/B100، 0/8 گیت، API صفر. PQuAD Validation دیگر گروه تازه ندارد؛ no retune/replay. ادامه فقط با داده مستقلِ حقوق و عدم overlap احراز‌شده (PersianQA candidate metadata در گزارش، فایل داده هنوز باز نشده) یا رفع واقعی Q08/بسته مستقل Q06/Q07.


## Q04 — ممیزی منبع PersianQA و freeze مرجع نامزد (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q04_PERSIANQA_AUDIT_FA.md) و [رسید واقعی](../reports/execution/2026-12-18_Q04_PERSIANQA_AUDIT_RECEIPT.json). مبنا `c87c33fb72460611c85a819b49d24ef03a5598be`؛ فایل رسمی train ناشر `sajjjadayobi/PersianQA@ba4806eb7894b1e78e214e16e7e717840c129450`، SHA/اندازه و Git blob مطابق، مجوز ریشه GPL-3.0/دعوت ناشر به دانلود؛ حقوق corpus برای بازنشر/تولید احراز نشده، فقط ممیزی خصوصی. 9,008 سؤال، 23 گروه آلوده (239 سؤال)، 2 سؤال برابر PQuAD، 39 سؤال تکراری، 1 سؤال تهی حذف؛ 8,727 باقی. 16 گروه calibration=160 (112 span دقیق، 48 منفی معتبر)، 16 گروه holdout=159 (gold نخوانده)، 838 گروه reserve=8,408؛ freeze عضویت `3d7eb7a6cef1d53ace50ebd8029a0faefe4866f97694e106fa311f6896dd83fb`. غربال lexical فقط علیه Validation قبلی، نه اثبات استقلال معنایی/آموزش مدل؛ هیچ replay یا inference، publisher test دست‌نخورده، 8/8 unit هدفمند OK؛ CI جدید هنگام ثبت NOT_RUN. R2-04..07 PARTIAL؛ Q08 A65/B100، 1762 NOT_REVIEWED؛ 0/8 گیت، API صفر، هیچ انتشار/مک. بعد: نتیجه CI همین push سپس preflight رویکرد متفاوت فارسی no-answer با provenance مستقل/حقوق/pin/سقف محاسباتی معلوم یا آموزش فقط روی reserve و freeze قبل از holdout؛ اگر ناموفق، کار مستقل Q06/Q07، نه تکرار PQuAD. پذیرش رسمی فقط مالک.


### شاهد نهایی CI همین بسته
کد `2e8c6e238ecd7984a59a93fcca42cbbb787d1b8b`؛ main و محتوای هر 7 فایل با GitHub تطبیق یافت. [Model-free regression 50216666500](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50216666500) completed/success، job 154873968308، 191/191 OK (8 آزمون جدید، 14.392s مجموع)، artifact 17189909957. [Factory browser regression 50216666568](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50216666568) completed/success، job 154873968289، 12 PASS مرورگر Chromium واقعی روی fixture، artifact 17191921215. هر دو خودکار در push، بدون dispatch مجدد یا replay مدل/مرجع. نتیجه فقط سلامت مهندسی؛ gate علمی و حقوق بازنشر هنوز احراز نشده‌اند. نقطه ادامه: preflight روش فارسی مستقلِ no-answer یا آموزش فقط از reserve با تفکیک و حفظ holdout، نه تکرار PQuAD؛ در صورت انسداد به Q06/Q07 مستقل. هیچ پذیرش رسمی، API پولی، مدل اجراشده یا PDF جدید.


## تحویل اولویت ۱–۲ مطابق Supervisor-v3 — ۱۸ دسامبر
[گزارش و حدود نتیجه](../reports/execution/2026-12-18_DELIVERY_PRODUCT_FA.md)، [رسید واقعی](../reports/execution/2026-12-18_DELIVERY_PRODUCT_RECEIPT.json). کد eab4bdfe11ac631572d93e3c1f9251e1441b9efa، [Run 50219154730](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154730) completed/success: نصب پاک 35 wheel و بسته 71 فایل با پین‌ها، Chromium واقعی Linux CPU در namespace فقط lo/ENETUNREACH؛ 2 راهنمای واقعی و مجاز (29 بلوک با بایت/offset دقیق)، guard سند تأییدنشده، 43 chunk E5، Stage→Confirm، Hybrid شاهد رتبه 3 و 1، منشأ نمایشی معتبر، 4 پیام پس از cold reopen. Qwen: 0/2 مثبت صحیح و 2/2 امتناع درست (2/4 کیفیت FAIL)؛ مدل استخراجی پین‌شده به‌عنوان پاسخ صحیح یا مولد پذیرفته نشد. artifact 17193121268 و bundle SHA مستقل تطبیق یافت. [191/191](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154635)، [12 PASS fixture](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154597). R4-04 و R4-05 VERIFIED فنی تک‌کاربره loopback Linux؛ هیچ ACCEPTED. نقص مؤثر اصلاح: Factory اکنون انتخاب Gemini صریح با policy/hash/ledger موجود و canary تأییدشده، بدون fallback/ارث‌گیری مخفی؛ لینک مراجعه به شواهد همین پرسش، fragment مرورگر و بدون ارسال خودکار. 7 آزمون هدفمند محلی OK، اجرای واقعی API همین نصب NOT_RUN به دلیل نبود کلید .env و policy نسخه و ledger خصوصی در محیط چت، CI اصلاح جدید در لحظه ثبت NOT_RUN؛ workflow مدل واقعی به دستی برگشت تا replay نشود. R0-07/R2-04..07 PARTIAL؛ G4 ناقص (migration/ownership و retry/cancel چت و سایر شروط R4)، G1 ناقص (اصل PDF و داوری/OCR و دو پیکره نماینده)، G3 ناقص (چرخه واقعاً نماینده/restore کامل workspace Factory و مرجع اعتماد)، G0A/G2 شاهد قبلی آروان حفظ ولی کیفیت همین مسیر ناتمام، G5/G6/G7 مقصد/مقیاس باز. هزینه جدید صفر، A65/B100، 0/8 پذیرش. **ادامه:** تکمیل Q05/G3 بازیابی کامل workspace و کنترل اعتماد + Q06 نصب؛ اگر policy/کلید/ledger واقعی در محیط خصوصی مجاز حاضر شد API روی همان مسیر و پرسش/شاهد ثابت، نه تکرار شکست Qwen/PQuAD. هیچ ارسال کلید به چت/Git.


### شاهد نهایی اصلاح تحویل
کد `93b95b218eef2f6e22c0d9ec343aae5f1628da17` روی main و محتوای 14 فایل تغییرکرده تأیید شد. [CI 50220507676](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507676)، job 154886631591، 198/198 OK (7 آزمون جدید، 14.897s)؛ [CI مرورگر 50220507831](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507831)، job 154886631706، 12 PASS fixture شامل لینک جدید (پیش‌پر سؤال بدون درخواست retrieval یا dispatch). [بستهٔ جدید source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507676/artifacts/17192567706) با دریافت ZIP و اعتبارسنجی SHA بیرونی `604934ab896480fd91804178290f72c3856bbffa11acd94cbdeb051e680313e3`، ZIP داخلی 190,404 bytes SHA256 `544aea7f56070e59d6bd1dcfce33229618ae23b50cfd5a1ff66374d1cc9600fe` و 71 فایل مطابق manifest؛ 5 فایل کد/JS اصلاح‌شده داخل بسته با بایت محلی برابر. این بستهٔ اصلاح‌شده با رگرسیون model-free و مرورگر fixture آزموده شد؛ نصب مدل واقعی قبلی روی eab4bdfe شاهد مستقل است، عمداً تکرار نشد. Gemini واقعی هنوز NOT_RUN، کیفیت Qwen FAIL 2/4. R4-04/R4-05 VERIFIED فنی؛ 0/8 پذیرش. ادامه ثبت‌شده Q05/G3 بازیابی کامل workspace Factory و اعتماد؛ API واقعی فقط با policy/کلید/ledger خصوصی معتبر در محیط مجاز. هیچ هزینه یا PDF تازه.


## Q05/G3 — بازیابی کامل Factory (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q05_FACTORY_WORKSPACE_RESTORE_FA.md)، مبنا `ed9b81167e1764fa72bb889b67e9688982dfc21b`. 3/3 تست هدفمند واقعی مسیر CLI/DB/تبدیل با دو سند پروژه و encoder/generator و review fixture؛ دو corpus، A+B→B retirement، backup/restore کامل با پین جاری مستقل و امضای OpenSSH آزمایشی، تاریخچه/اصل/بازبینی/job/version و witness حفظ، rollback retired ممنوع و rollback سازگار مجاز، ZIP/WAL و کنترل فایل/مقصد/قفل. R3-05 VERIFIED فنی تک‌کاربره Linux؛ R3-04 PARTIAL (حذف فیزیکی و alias تبدیل‌شده عمومی اثبات نشده)، G3 ناقص: رجیستر جاری مرجع واقعی مالک و چرخه مقیاس A100+B100→B تأیید نشده. 0/8 ACCEPTED؛ این قابلیت کیفیت مدل یا پذیرش مالک را اثبات نمی‌کند. CI خودکار در لحظه ثبت NOT_RUN؛ پس از نتیجه، ادامه Q06 بسته نصب، G4 و API مشروط به دسترسی واقعی.


### شاهد نهایی همین بسته
کد `48334cda00ad8f025ef0e86952bc5fcc47a35579` روی main و محتوای همه 9 فایل تغییرکرده با GitHub تطبیق یافت. [Model-free regression 50243622123](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622123) completed/success، job 154961860422، 201/201 OK (سه آزمون تازه هر سه OK، 16.176s). [Factory browser regression 50243622137](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622137) completed/success، job 154961860546، 12 PASS مرورگر Chromium واقعی روی fixture، artifact 17203255622. [بستهٔ ساخته‌شده source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622123/artifacts/17202961919) 190703 bytes بیرونی، SHA256 ثبت‌شده GitHub `613a813891579f676dd8a5ca5fc7a75901fc6d43a29ccb6372be6e452905d8e1`؛ دانلود/اعتبارسنجی مستقل ZIP در این نوبت انجام نشد. CI نصب dependency و ساخت بسته/آزمون بستهٔ واقعی موفق، سه آزمون جدید خارج از بسته از checkout؛ اجرای backup/restore از bundle در نصب پاک مستقل Q06 باقی است. هیچ dispatch دوباره یا replay مدل/API؛ 0/8 ACCEPTED؛ Q05/R3-05 VERIFIED فنی Linux با اعتماد fixture و نه مرجع مالک، G3 ناقص. گام بعد: Q06 قابلیت backup/restore از نصب پاک بسته پین‌شده، سپس شروط باقیمانده G4؛ API واقعی فقط با policy/کلید/ledger مجاز موجود. هزینه صفر.
