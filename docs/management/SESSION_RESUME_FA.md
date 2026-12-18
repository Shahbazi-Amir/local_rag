# دفترچه اجرایی و بازیابی نشست Local RAG — ۱۵ دسامبر ۲۰۲۶

## قرارداد شروع هر نشست
این فایل نقطه ورود مشترک مالک، ناظر و Codex است. جایگزین تاریخچه طولانی چت نیست بلکه به اسناد معتبر مخزن ارجاع می‌دهد. مأموریت LR-01 و ادامه آن همچنان برقرارند. ابتدا AGENTS.md، PROJECT_BRIEF.md، ROADMAP_AND_CHECKLIST_FA.md، EXECUTION_MISSION_LR01_FA.md، LR01_CONTINUATION_FA.md، API_TEST_AUTHORIZATION_FA.md و آخرین گزارش/checkpoint را بخوان. سیاست جدید هزینه و بازیابی آروان بر دستور قدیمی متعارض مقدم است. وضعیت واقعی Git و checkpointهای بعد از این سند را بررسی کن؛ به SHA قدیمی reset نکن.

## وضعیت تاریخی checkpoint 064 (وضعیت جاری در انتهای فایل)
remote main: 33a12c9e655fa3bec1c972a04f1b1438045accd1، checkpoint 064. ممکن است روی مک یا remote جدیدتر باشد. تصویر مالک محدودیت سهمیه Codex را نشان می‌دهد؛ ممکن است تغییرات پس از آخرین commit محفوظ مانده باشند. پیش از هر اجرای تازه وضعیت فایل‌ها و شواهد محلی را بررسی کن. Git clean یا reset مخرب/force push ممنوع.
- Gemini آروان عملیاتی است: 12 DEV در 057، یک ادغام active در 058، سه درخواست مرورگر در 060. ledger: 16 complete + 1 reconciled، reserve صفر، debit احتیاطی 6659.6 IRR، شاهد اختلاف موجودی قدیمی 386 IRR؛ هزینه نهایی تازه پنل نامعلوم. اتصال موفق را تکرار نکن مگر تغییر مؤثر یا رگرسیون.
- 050: دو گروه 58 سند عمومی و 1197 locator؛ delta/rebuild برابر در حدود تحمل عددی. مقیاس صد مقاله محصول هنوز آزموده نشده.
- 061/064: OCR واقعی روی دو صفحه تاریخی، CER/WER نامناسب؛ تغییر dpi 130/200/250 برنده عمومی نداشت. نمونه مصنوعی 042 معیار عمومی نیست.
- 062: PQuAD validation، 16 سؤال تک‌شاهدی، 120 قطعه. Dense/Sparse/Hybrid/Hybrid+Reranker nDCG@10 به ترتیب .9644/.9375/.9769/1؛ p95 rerank 1115.34ms. Test باز نشده و qrels مستقل عملیاتی هنوز نیست.
- 063: بسته تکرارپذیر هسته 31 فایل، نصب NumPy پین‌شده در venv تازه Intel Mac و smoke بدون شبکه؛ backend کامل و Linux/سرور هنوز آزموده نشده.
- رجیستر canonical با ناظر است؛ برای وضعیت دقیق و هشت گیت به نقشه راه مراجعه شود. هیچ گیت محصول پذیرفته نشده است.

## صف اجرایی ادامه (اولویت‌های پیشنهادی ناظر)
1. بازیابی آخرین کار قطع‌شده؛ ثبت commit محلی مجاز و همگام‌سازی بدون از دست دادن تغییرات. بررسی گزارش‌ها و artifactهای جدید، عدم تکرار 060–064.
2. G1: پیش‌پردازش و segmentation OCR را جداگانه با معیار CER/WER، اعداد و locator بسنج؛ فقط تغییر dpi را دوباره تکرار نکن. نمونه اسکن فارسی مدرن مجاز با متن مرجع و جدول/چیدمان متنوع فراهم کن؛ اسکن تاریخی را به‌عنوان گروه دشوار جدا نگه دار. اگر داده معتبر موجود نیست، مانع را ثبت کن. از متن OCR نامطمئن برای استناد عددی استفاده نکن.
3. G2: ابزار داوری 051 و بسته کور 043 آماده است. مرجع مستقل عملیاتی، داوری شاهدهای چندمنبعی و no-answer، پروتکل و تفکیک DEV/Test را تکمیل کن؛ داوری انسانی جعل نشود. از PQuAD و نتایج قبلی به‌عنوان شاهد تکمیلی استفاده کن، نه پذیرش نهایی. در نبود داور انسانی کارهای مستقل را ادامه بده. تنظیم روی Test ممنوع.
4. G0A/G4: مسیر مرورگر و Gemini موجود را برای داده عمومی مجاز نماینده، سناریوهای چندشاهدی/عدد/بی‌شاهد، history و citation و خطا تکمیل کن؛ اجازه ارسال نسخه/شاهد و ledger واحد حفظ شوند. کنترل مالکیت مطابق دامنه مصوب، نه ادعای چندکاربره بدون شواهد. سیاست هزینه: زیر 100000 تومان بدون سؤال، 100000 تا کمتر از 500000 اطلاع سپس اجرا، از 500000 اجازه؛ شارژ خودکار ممنوع. هزینه واقعی و تخمین جدا.
5. G3: تکمیل retention/history، مرجع اعتماد عملیاتی و restore با دو پیکره؛ purge فقط fixture مجاز، release محصول مشروط به گیت. G5: مقایسه مولد آزاد فارسی API/Local با سؤال و evidence مشترک در صورت امکان، Qwen استخراجی صرفاً baseline. مدل سنگین غیرضروری روی Mac اجرا نشود.
6. R6/R7: بسته کامل وابستگی‌ها و model manifest، محیط مقصد قابل بازتولید، طراحی ظرفیت و هزینه با شواهد؛ بدون خرید، اجاره، استقرار یا دخالت در سرور قبلی. سناریوی صد مقاله و چرخه A+B→B طبق نقشه فقط در محیط مجاز؛ پذیرش نهایی بدون شواهد ممنوع.
7. همه فعالیت‌های مستقل قابل اجرا را پیوسته پیش ببر. اگر مانع خارجی (داور، داده، سخت‌افزار، مجوز یا سهمیه) باقی ماند، شرط دقیق رفع و شواهد را ثبت کن، نه تکرار بی‌نتیجه.

## پروتکل ذخیره وضعیت و محدودیت نشست
بعد از هر بسته کوچک قابل بازیابی، پیش از رفتن به مرحله بعد: گزارش فارسی، IDهای نقشه، SHA، آزمون و exit، شواهد، هزینه تجمعی، خطا و گام بعد را commit کن. در صورت دسترسی push کن. دفترچه حاضر را در بخش «آخرین انتقال نشست» به‌روز کن تا نشست بعد با یک دستور کوتاه ادامه دهد؛ گزارش کامل هر چرخه در مسیر docs/reports/execution حفظ شود. در قطع ناگهانی ممکن است checkpoint تازه ثبت نشود؛ نشست بعد تغییرات محلی را بازیابی کند. اجرای خودکار در زمان قطع سهمیه فرض نشود. چت جدید سقف حساب Codex را بازنشانی نمی‌کند.
مصرف مک: آزمون‌ها ترتیبی، محدودیت thread/batch مطابق ARVAN_RECOVERY_FA.md، reuse snapshot، مدل محلی فقط در صورت ضرورت. هیچ تغییر فن/سیستم. سه مخزن مرجع RAG_finance، RAG_finance_app و Kavir_RAG و Frozen V4 فقط خواندنی؛ کلید و داده خصوصی خارج Git.

## آخرین انتقال نشست
- checkpoint اجرایی: 074، commit حامل این تغییر؛ SHA پایه `20e500f`.
- [گزارش تجمیعی، ۴۳ شناسه و هشت گیت](../reports/execution/2026-12-15_074_FA.md)، [گزارش ناظر ۰۶۵](../reports/supervision/2026-12-15_065_FA.md).
- پروفایل سبک ۰۶۶ فعال است. در این نشست نام `lr01-066-20261215` مبنای مشترک Swap بود. برای آزمون با قطع شبکه، سرپرست `light_runtime.py` را بیرون از `sandbox-exec` اجرا کنید تا CPU و RSS را هم ثبت کند. نشست بعد خط مبنای تازه بگیرد.
- آزمون نصب کامل Intel Mac در ۰۷۰ خروج ۰ داشت. چرخهٔ مرورگری ۱۰۰+۲۰ بند و بازیابی دو پیکره در ۰۷۱/۰۷۲ تأیید آزمایشی‌اند. ۰۷۳ سه فراخوانی Gemini روی اسناد عمومی داشت. پاسخ‌های ۰۵۷ تا ۰۷۳ دوباره ارسال نشوند.
- ادامهٔ اول با شواهد تازه: داوری [بازیابی](../reports/execution/lr01-review/REVIEW_FA.md) و [تولید](../reports/execution/lr01-review/GENERATION_REVIEW_FA.md)، اسکن کامل مجاز برای G1، تعیین مرجع اعتماد و پیکره/مقصد مستقل برای G6/G7. Test همچنان باز نشده است.
- هزینه: ۱۹ complete، یک reconciled، debit احتیاطی تجمعی ۸۴۲۵٫۲۰ ریال، رزرو صفر و مبلغ پنل قدیمی ۳۸۶ ریال. صورتحساب متأخر مشاهده نشده است.
- وضعیت پذیرش: هیچ گیت محصول پذیرفته نشده است.

## صف جاری ناظر پس از 074 — مقدم بر صف قدیمی
1. هدف نشست بعد پایلوت تک‌کاربره قابل استفاده برای بررسی مالک است؛ نه پذیرش یا انتشار محصول. از snapshot عمومی و نصب 070/074 استفاده کن. دستور شروع/توقف ایمن، URL واقعی loopback، readiness و راهنمای کوتاه مالک را ارائه کن. رجیستر disposable، نه داده عملیاتی مالک. Confirm فقط آزمایشی. هیچ سرور دائمی بدون درخواست مالک روشن نماند.
2. پروفایل سبک 066 را حفظ کن: نام نشست تازه، baseline، دو thread محاسباتی، batch چهار، قفل و supervisor، توقف رشد Swap بیش از 1 GiB، cleanup. CPU/RSS فقط پایش می‌شوند؛ فشار حافظه و وضعیت حرارتی را نیز پیش از کار سنگین و بین مراحل بررسی کن. در فشار بالا کار سنگین متوقف شود؛ guard با نام نشست تازه دور زده نشود. هیچ تنظیم فن یا فرایند دیگر پروژه تغییر نکند.
3. G1: از OCR تکراری روی همان نمونه خودداری کن. متن و اعداد OCR نامطمئن را تا بازبینی انسانی از شواهد قطعی و انتشار جدا/قرنطینه کن؛ مسیر بازبینی و تست عدم ورود شاهد ضعیف. فقط با نمونه مستقل مجاز یا راهکار واقعاً متفاوت و سبک آزمایش تازه. PDF متن‌دار و OCR جدا باشند.
4. G2: بسته‌های داوری 043/051 (14 سؤال/220 نامزد) و 074 (6 سؤال/9 پاسخ) را با فرم و خروجی اعتبارسنجی‌شده و دستور محلی آماده تحویل داور مستقل کن. اگر ابزار موجود است reuse. کلید و نتایج قبلی به داور داده نشوند. هیچ داوری انسانی جعل نشود. روی false abstention و citation اضافی 073 اصلاح کنترل‌شده DEV انجام بده؛ همه 19 سؤال را تکرار نکن. Test قفل بماند.
5. G3/G4/R7: restore 071 و چرخه 072 را برای نمایش مالک قابل اجرا کن. دو مجموعه 100 مقاله کامل فقط با حقوق روشن و ظرفیت مک. بندهای 100+20 جایگزین مقیاس کامل نیستند. اعتماد انتشار، داده واقعی و دامنه چندکاربره نیازمند تصمیم مالک‌اند.
6. G5/G6: Qwen کوچک در 069 کافی نبود؛ اجرای همان پرسش‌ها ارزش ندارد. طراحی مقصد مستقل ادامه یابد، بدون خرید/استقرار یا دانلود سنگین. قوانین هزینه جدید و دفتر واحد حفظ شوند.
7. همه کارهای مستقل قابل انجام را تکمیل کن؛ خروجی نهایی دستور اجرای پایلوت، راهنمای داور، شواهد، نقص‌ها و تصمیم‌های مورد نیاز مالک باشد. آزمون موفق را بی‌دلیل تکرار نکن. گزارش 075 و آخرین checkpoint را ثبت کن.

## انتقال اجرایی پس از ناظر 075
- آخرین بستهٔ اجرا ۰۷۶ است. مبنا `280b897` و [گزارش پایلوت](../reports/execution/2026-12-15_076_FA.md) و [راهنمای مالک](../../packaging/OWNER_PILOT_FA.md) ثبت شدند.
- نشست سبک `lr01-owner-076` با مبنای Swap ۴۸٬۴۹۶٬۶۴۰ بایت است. پایلوت HTTP، قرنطینهٔ PDF مختلط، بازیابی، استناد ثبت‌شده و توقف سیگنالی اجرا شدند. هزینهٔ تازه صفر و حساب تجمعی ۸۴۲۵٫۲۰ ریال است.
- نقطهٔ ادامه، اصلاح کنترل‌شدهٔ دو خطای DEV در ۰۷۳ و فرم داوری مستقل تولید همراه فرم بازیابی موجود است. هیچ سرور پایلوت روشن نماند و هیچ گیت محصول پذیرفته نشد.

- ۰۷۷: [رسید اصلاح DEV](../reports/execution/2026-12-15_077_FA.md). پایلوت از سیاست پین‌شدهٔ `focused-evidence-v3` استفاده می‌کند. پاسخ شاهددار نسخهٔ OCR برگشت. بازخوانی کامل منبع روشن کرد استناد اضافهٔ ۰۷۳ تکراری بود و هر دو عدد را داشت. بازپخش فقط‌خواندنی ۳→۲ بدون حذف ادعا تأیید شد. دفتر ۲۲ complete، یک reconciled، debit احتیاطی ۱۰٬۴۲۰٫۸۰ ریال و رزرو صفر دارد. ادامه، ابزار داوری و تحویل نهایی است. پرسش‌های DEV ۰۷۷ دوباره ارسال نشوند.

- **Checkpoint ۰۷۸**، commit حامل این گزارش بر مبنای `7d3372e`. [تحویل پایلوت و داوری](../reports/execution/2026-12-15_078_FA.md) و [رسید](../reports/execution/2026-12-15_078_DELIVERY.json) ثبت شدند. رجیستر `.m00-runtime/owner-pilot` آماده است. [راهنمای مالک](../../packaging/OWNER_PILOT_FA.md) و [راهنمای داور](../../packaging/REVIEWER_FA.md) مسیر اجرا را دارند. دو ZIP در `.m00-runtime/owner-delivery-078` نگهداری می‌شوند.
- نقطهٔ ادامه، دریافت داوری انسانی مستقل، نمونهٔ کامل OCR دارای مرجع و تصمیم مالک دربارهٔ اعتماد/دامنهٔ عملیاتی و مقصد مستقل است. شواهد ۰۷۷ دوباره به API ارسال نشوند. نشست بعد خط مبنای تازه بگیرد. پایلوت و فرم‌ها پس از آزمون متوقف شدند. هیچ گیت محصول پذیرفته نشد.

## تغییر رویه پس از checkpoint 078 (پیشنهاد ناظر 079)
از [رویه تحویل و ارزیابی](OWNER_VALIDATION_WORKFLOW_FA.md) استفاده شود. ابتدا بررسی مالک و داوری مستقل بدون Codex، سپس بسته‌های اصلاحی مشخص. پایلوت و فرم‌های آماده به جای آزمایش‌های تکراری. گزارش 079 و آخرین شواهد ملاک‌اند. این تصمیم برای کاهش مصرف نشست است، نه پذیرش محصول. اجرای جدید Codex فقط در صورت کار مشخص و معیار خروج. 

## بازخورد مالک پس از مشاهده /import — پیشنهاد 080
رابط فعلی فنی و محدود است. [طرح تبدیل منابع پژوهشی و Markdown](DOCUMENT_CONVERSION_PROPOSAL_FA.md) برای بازبینی مالک ثبت شد؛ این طرح به معنی پیاده‌سازی یا پذیرش نیست. پس از تأیید، بسته اول با تمرکز بر رابط پیشرفت واقعی، Markdown و ZIP ایمن و قرارداد تبدیل/locator، در دامنه محدود و پروفایل سبک اجرا شود. مسیر پایلوت موجود و گیت‌ها حفظ شوند؛ OCR با تبدیل Markdown حذف نمی‌شود.

## اجرای مورد تأیید مالک — DF-01
مالک پس از مشاهده پایلوت، زیرسیستم تبدیل مستقل و بازطراحی رابط را تأیید کرد. مأموریت [DF-01](DOCUMENT_FACTORY_DF01_FA.md) اولویت جاری و معیار توقف این نشست است. پایه مستقل ZIP در conversion_archive.py و تست آن ثبت شد، هنوز یکپارچه/بازاجرا نشده. ابتدا تست و سپس تکمیل قرارداد، UI و مسیر مرورگری تا چت. این تغییر دامنه تکلیف جاری است، نه پذیرش گیت یا مجوز ارسال داده خصوصی.

## تغییر رویه مصوب — Cloud-first
مالک درخواست کرد توسعه در چت‌های همین پروژه و GitHub انجام شود و مک فقط مقصد تست واقعی باشد. [رویه Cloud-first](CLOUD_FIRST_WORKFLOW_FA.md) لازم‌الاجراست. WIP مک `868137e` با تطبیق پیشوند هش ۱۱ blob در `287846f` و اصلاحیه ناظر با تطبیق ۸ blob در `c99af66` روی main بازیابی شدند. مک لازم نیست Patch اعمال کند یا تست سبک بگیرد؛ local main مک متفاوت است و تا تحویل نهایی sync نشود. ادامه DF-01: CI model-free، رفع خطا، تست headless مرورگر، شواهد علمی فرمول/جدول و آماده‌سازی نسخه قابل تحویل. سه مرجع READ ONLY و گیت‌ها باز.


## DF-01 — بسته ابری مرورگر
مبنای CI `f631bfa`، Run 49496027099 و ۶۶ تست PASS واقعی. [گزارش بسته مرورگر](../reports/execution/2026-12-15_DF01_CLOUD_BROWSER_FA.md). آزمون جدید Chromium روی fixture به CI افزوده شد؛ نتیجه آن را از Run همان Commit بخوان؛ هنوز شاهد اجرای آن ثبت نشده. گام بعد: رفع خطای واقعی CI، سپس لغو/ادامه، ساخت دانش و بررسی علمی. هیچ گیتی پذیرفته نشده است.

نتیجه نخست: Run 49496840293، job 152376893159، شکست در نصب Playwright: ubuntu-latest به Ubuntu 26.04 نگاشت شد که نسخه پین‌شده Playwright پشتیبانی نمی‌کند؛ journey اجرا نشد. Run 49496840936 مدل‌-آزاد موفق بود. runner مرورگر به ubuntu-24.04 پین شد؛ اجرای تازه باید جداگانه بررسی شود.

## DF-01 — بازبینی مستقل اجرای دوم مرورگر
Run 49496933841 بر SHA 4451ce4: نصب مرورگر موفق؛ اجرای journey ناموفق در خط 66 به علت strict-mode locator: broken.zip هم در فهرست ورودی و هم جدول رد وجود داشت. لاگ job 152377214513 بازخوانی شد. ناظر assertion را به جدول «فایل ردشده» و ردیف دقیق، همراه بررسی علت رد محدود کرد؛ هیچ assertion حذف نشده و کد محصول تغییر نکرده است. نتیجه اجرای جدید هنوز باید خوانده شود. ادامه: تکمیل journey فعلی، سپس cancel/retry و explicit index/confirm/chat با fixture، سپس مقایسه علمی مبدل‌ها. هیچ اقدام مک یا گیت پذیرش انجام نشد.


## DF-01 — چرخه ابری دانش/شواهد
مبنای `0d70f0a`: مرورگر Run 49497273490 و رگرسیون Run 49497273396 موفق. [گزارش چرخه](../reports/execution/2026-12-15_DF01_CLOUD_CYCLE_FA.md). اصلاح محصول fresh DB، workspace مستقل، guard انتشار، جست‌وجوی محلی و GGUF lazy ثبت شد. آزمون چرخه تازه باید روی SHA حامل تغییر بررسی شود؛ نتیجه هنوز NOT_RUN. ادامه: رفع نقص واقعی CI و شواهد علمی/بسته‌سازی. هیچ گیت محصول پذیرفته نشده است.

## نقطه ورود مصوب چت اجرایی
ابتدا [EXECUTION_QUEUE_FA.md](EXECUTION_QUEUE_FA.md) را بخوان. پیام «برو بعدی» کافی است؛ یک چت اجرایی فعال، گزارش و چک‌لیست و Commit/Push در هر بسته، ناظر جداگانه فقط هنگام مراجعه مالک. Q01 جاری است؛ بر اساس HEAD/CI واقعی ادامه بده و سپس تا Q09 به ترتیب برو. در بازبینی 0d70f0a هر دو CI موفق و acd5d46 در حال آزمون بود؛ وضعیت جدید را از GitHub بخوان. هیچ اقدام روتین مک یا پذیرش گیت از این ثبت مدیریتی نتیجه نمی‌شود.

## اصلاح پس از CI چرخه (Q01)
Run 49498650839، job 152383140251 روی `acd5d464301757a5cda8ee0aa945fcfa9a6982fc`: journey قبلی PASS؛ چرخه جدید پس از لغو/ادامه، بازبینی و درخواست ساخت به وضعیت staged نرسید. خطای واقعی timeout assertion در انتظار پیش‌نویس، لاگ worker علت دقیق را ارائه نمی‌کرد. در کد، اعتبارسنجی snapshot مختصات PDF با parser `df-native.v1:pdf.v4...` را قطعاً رد می‌کرد؛ مسیر معتبر صفحه PDF و revision Markdown از هم تفکیک و unit test مثبت/منفی اضافه شد. آزمون مرورگر اکنون فاز نهایی و خطای امن job را فوری ثبت می‌کند. Run 49498650747 رگرسیون SUCCESS. نتیجه اصلاحیه هنوز نیازمند اجرای CI همان SHA است. مبنای این Commit `e3a08b6`، شامل مصوبه جدید ناظر، حفظ شد.


## Q01/Q02 — شواهد علمی و چرخه
روی `a9178a5`: [رگرسیون 49499266015](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499266015) ۶۷ تست OK و [مرورگر 49499266077](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499266077) هر دو journey PASS؛ لغو/ادامه، index fixture، Confirm، شواهد واقعی BM25 و چت fixture/SQL. [گزارش علمی](../reports/execution/2026-12-15_DF01_SCIENCE_FA.md) مقایسه واقعی سبک و پیاده‌سازی parser v2 محافظه‌کارانه را ثبت می‌کند. تست جدید علمی هنوز باید از CI همان SHA بررسی شود. ادامه: رفع نقص واقعی CI و بسته source-only/CLI مستقل؛ Q02 نمایندگی علمی و مدل پیچیده باز، گیت‌ها پذیرفته نشده‌اند.

## DF-01 — بسته مستقل
روی 070505b: Run 49499803283 هر دو Chromium PASS؛ Run 49499803224 یک شکست جداکننده LaTeX در ۷۰ تست. اصلاح، راهنمای فارسی و بسته source-only/CLI افزوده شد. [گزارش تحویل](../reports/execution/2026-12-15_DF01_DELIVERY_FA.md). ادامه از CI همین تغییر؛ اگر موفق، بررسی مستقل علم/مدل واقعی و آزمون سخت‌افزار طبق صف. پذیرش رسمی صفر.

## DF-01 — تثبیت بسته و آزمون واقعی مدل
982836d: 49500591427 (۷۱ تست، اجرای بسته/هش و artifact 16858979511) و 49500591528 (دو journey، artifact 16859877444) PASS. [گزارش](../reports/execution/2026-12-15_DF01_DELIVERY_FA.md). کنترل revision/هش E5 و آزمون مستقل CPU با مدل عمومی افزوده شد؛ [گزارش E5](../reports/execution/2026-12-15_DF01_E5_CLOUD_FA.md). ابتدا Runهای SHA جدید را بخوان؛ G1/G3/G4 و همه پذیرش‌ها باز.

## DF-01 — checkpoint سبز پایلوت عملیاتی
نسخه کد آزموده `b26523fbc0573ae1ff367f590fee30a23431e34b`: [۷۲ تست PASS](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49501049768)، [دو Chromium PASS](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49501049484)، [E5 واقعی PASS](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49501049409). [بسته کد مستقل](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49501049768/artifacts/16859996587)، راهنما packaging/FACTORY_PILOT_FA.md، [گزارش E5](../reports/execution/2026-12-15_DF01_E5_CLOUD_FA.md) و [تحویل](../reports/execution/2026-12-15_DF01_DELIVERY_FA.md). checkpoint مستندات پس از CI فقط docs را تغییر می‌دهد؛ SHA کد آزموده همان b26523f است. Q01 پایلوت انتقال‌پذیر با fixture چت و encoder واقعی؛ ادامه Q02 مجموعه علمی نماینده مجاز/مرجع مستقل، کیفیت ترتیب/فرمول/OCR و سپس Q03. هر مانع واقعی جدا ثبت؛ بدون تغییر مک، بدون هزینه API جدید؛ هیچ R یا Gate پذیرفته نشده است.

## Q02 — ترتیب و منشأ
مبنا 6607211، آخرین سه CI کد b26523f موفق. [گزارش Q02](../reports/execution/2026-12-15_Q02_LAYOUT_QC_FA.md): parser v3، ترتیب پیشنهادی بازبینی‌شدنی، ثبت قسمت‌های کنارگذاشته‌شده و gate تصحیح. CI این تغییر هنوز NOT_RUN. ادامه: نتیجه واقعی CI، مقایسه علمی مستقل با مقاله دارای مجوز و مرجع متن/جدول؛ سپس Q03. هیچ داده خصوصی و هیچ هزینه API تازه. گیت‌ها باز.

## اصلاح پس از CI اولیه
SHA `932537abbe80512a0930e0a63824671ab24017e5`، Run 49502997779، job 152397944295: ۷۵ تست، یک شکست واقعی. PyMuPDF دو خط هم‌ارتفاع از دو ستون را در یک بلوک پهن ادغام کرد؛ پیشنهاد قبلی به‌درستی از reorder بلوک مبهم خودداری کرد ولی مسیر مطلوب پوشش نداشت. اصلاح v4: شکستن فقط بلوک paragraph متقاطع دارای خطوط کاملاً جدا با تطبیق دقیق متن get_text(dict) و محدوده متن parent؛ کنترل عدم تداخل جدول و superscript، حفظ parent_part/parent_range/parent_text_sha256. متن خام، ترتیب اولیه و منشأ حفظ می‌شوند؛ پیشنهاد صرفاً با اقدام بازبین. در fixture همچنین نویسه غیرمنتظره در واژه تحلیل مشاهده شد؛ آزمون دیگر کیفیت متن را به‌اشتباه با صحت ترتیب یکی نمی‌گیرد و CER قبل/بعد را روی مرجع تألیفی ثابت ثبت می‌کند. هیچ assertion ایمنی حذف نشد. نتیجه اصلاحیه از Run همان SHA باید خوانده شود.

## نتیجه اصلاح v4
`e987cc525a6ec82b925d9c2ec6bcc9984198d4b2`: [Run 49503302749](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503302749)، job 152398959214، ۷۵ تست OK، 2.701s. مرجع تألیفی ثابت ۱۴۶ نویسه: native CER=0.438356، پیشنهاد CER=0.006849 (یک نویسه خطا باقی است). دو ستون چهار بلوک، بازسازی parent با SHA، revision مستقل، حفظ offset و عدم ساخت DB قبل از build. [Run 49503302937](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503302937)، job 152398959080، هر دو journey Chromium PASS، artifact 16860283209. Run قبلی مرورگر 49502997542 نیز SUCCESS. بسته source-only v4: artifact 16860807679، SHA256 37377d0d129526a7b7a35bfffaebc2dec78ab53001e190aa81f39fde1f9fb798. نتیجه نمونه تولیدشده نماینده مقالات واقعی نیست.

## Q02 — شاهد علمی مقاله مستقل
[گزارش](../reports/execution/2026-12-15_Q02_PUBLIC_PDF_FA.md): probe ثابت مقاله CC BY 4.0، PDF و چکیده HTML ناشر، معیار CER/WER محلی، عدد/locator و RAM، بدون انتشار متن. اجرای CI تازه هنوز NOT_RUN؛ ابتدا نتیجه واقعی آن را بخوان. سپس سایر زیرکارهای Q02 و Q03 طبق وابستگی. هیچ گیتی پذیرفته نشده است.

## Q02 — checkpoint اندازه‌گیری واقعی مقاله
کد `a222cab65e914dc1c4a955cbff8e9df0eb221c53`: Run 49503724552 اندازه‌گیری SUCCESS، 49503724512 (۷۵ تست)، 49503724439 (دو مرورگر) PASS. [گزارش کامل](../reports/execution/2026-12-15_Q02_PUBLIC_PDF_FA.md). CER: Factory/PyMuPDF 13.81%، pypdf 6.43%، pdfplumber 74.06%؛ توالی عدد در همه روش‌ها FAIL، XML BLOCKED_OR_UNVERIFIED، ۳۸۷ locator هندسی معتبر، دقت سلول/فرمول NOT_MEASURED. موتور اصلی عوض نشده؛ محتوا review_required. نمونه DEV، نه پذیرش. ادامه: تحلیل اختلاف استخراج با حفظ locator و منابع مستقل مجاز برای سلول/فرمول و ترتیب صفحه؛ بخش‌های نیازمند داوری مستقل باز بمانند و سایر کارهای مستقل Q03 طبق صف پیش بروند. هزینه API تازه صفر؛ آخرین debit احتیاطی تاریخی 10420.80 IRR بدون تغییر. ۲ DOCUMENTED، ۳۹ PARTIAL، ۲ TODO، ۰/۸ گیت پذیرفته. هیچ اقدام مالک اکنون لازم نیست.

## Q02 — اصلاح موضعی و عدد با حفظ locator
[گزارش](../reports/execution/2026-12-15_Q02_LOCATED_REVIEW_FA.md): اصلاح بلوک/سلول PDF با هش مادر و مختصات، بازه Markdown revision و تأیید عدد، UI/API و snapshot. آزمون تازه NOT_RUN؛ ابتدا CI همان SHA را بخوان. سپس Q02 ساختار جدول/نمونه مستقل و Q03 معماری/بازیابی. همه گیت‌ها باز، هزینه تازه صفر.

## نتیجه واقعی CI
SHA `f274262e826d56f170dfb6bcadcaee0418a4c6e0`: [Run 49505066245](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49505066245)، job 152404997576: ۷۸ تست OK در 2.669s (هر سه تست جدید PASS). [Run 49505067882](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49505067882)، job 152405003011: دو Chromium PASS شامل اصلاح عدد در UI، پاسخ 400 بدون تأیید، revision جدید و تأیید مجزا، ایجاد snapshot و BM25 واقعی با quote دقیق Markdown اصلاح‌شده و bbox اصل. Encoder و چت fixture بودند، تغییر 42→43 در PDF تألیفی تعمدی برای آزمون کنترل بود و تصحیح علمی واقعی محسوب نمی‌شود. [بسته source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49505066245/artifacts/16862490405)، SHA256 داخلی 615da64a53a76c41da636431a0609cccd8707c04faf360a81cefe26dc02395dc، 136211 بایت. [شواهد مرورگر](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49505067882/artifacts/16861907859). جدول اصلاح‌شده در ایندکس فعلی یک بلوک با bbox کل جدول است؛ bbox سلول و متن خام در sidecar خصوصی حفظ می‌شود، اما استناد تک‌سلولی مستقل هنوز پیاده نشده. اعمال ترتیب پیشنهادی قبل از اصلاح موضعی انجام شود؛ revision اصلاحی پیشنهاد قبلی را در sidecar مادر نگه می‌دارد ولی نامزدهای فعلی را پاک می‌کند. کنترل توکن عددی lexical است و روابط معنایی/واحد را تضمین نمی‌کند. هیچ پذیرش رسمی، هیچ API تازه، مک و سه مرجع دست‌نخورده.

## Q02 — مداخله پرچم‌های متن
[گزارش](../reports/execution/2026-12-15_Q02_TEXT_FLAGS_FA.md): مقایسه کنترل‌شده flags روی DEV پین و مقاله مستقل تازه مجاز؛ فعلاً NOT_RUN. نتیجه CI همان SHA، سپس تصمیم حفظ موتور/کاندیدا یا quarantine؛ اگر داوری مستقل مانع است، Q03 ادامه یابد.

## Q02 — checkpoint اصلاح موضعی و آزمایش دو مقاله
مبنای محصول `f274262e826d56f170dfb6bcadcaee0418a4c6e0`: ۷۸ تست و دو Chromium PASS، اصلاح موضعی با تأیید عدد و استناد bbox. کد benchmark `6ad8a40871f758f883515fd689dcf46f6148b461`: 49505578806 SUCCESS، هر دو چکیده واقعی، 49505578934 (۷۸ تست) PASS، 49505578692 SUCCESS. Run 49505578608، job 152406758541: SUCCESS؛ لاگ‌های PASS: PASS: real Chromium conversion, refresh, ZIP and Markdown download, provenance, PDF quarantine, review, CSRF, no model/index؛ PASS: real browser located correction, numeric acknowledgement, source bbox and revision offsets؛ PASS: active sparse snapshot cites corrected Markdown range and original PDF bbox؛ PASS: real browser cancel/retry -> review -> explicit fixture index -> CAS confirm -> local evidence -> fixture chat and SQL history [گزارش flags](../reports/execution/2026-12-15_Q02_TEXT_FLAGS_FA.md)، [رسید پایدار](../reports/execution/2026-12-15_Q02_TEXT_FLAGS_RECEIPT.json). حذف فاصله تنها بهبود کوچک DEV، در نمونه دوم بدون تغییر؛ pypdf CER کمتر اما هیچ بازو توالی عدد صحیح و locator مستقل را ثابت نکرد. پرچم/موتور اصلی تغییر نکرد؛ Q02 علمی باز، ادامه Q03 مستقل: مرور شواهد R1-05/06/R2-01..03، دو پیکره نماینده و مسیر واقعی Dense/Sparse/Hybrid/delta/rebuild/restart با E5 پین‌شده، بدون تنظیم روی Test. Q02 باقی‌مانده مستقل از آن (جدول، فرمول، OCR/داور و استناد سلولی) پیگیری شود. 2 DOCUMENTED، 39 PARTIAL، 2 TODO، 0/8 گیت پذیرفته. هزینه تازه صفر؛ هیچ اقدام مالک اکنون لازم نیست.

## Q03 — جدول بلند و delta/rebuild کارخانه
[گزارش](../reports/execution/2026-12-15_Q03_FACTORY_DELTA_FA.md): تقسیم سطری فقط جدول overlength با offset و bbox کل جدول، بدون truncation، ردیف بیش‌ازحد رد. آزمون تازه E5 واقعی دو پیکره تألیفی چندفرمتی و delta/full/reload، مقایسه Dense/Sparse/Hybrid با DEV ثابت؛ هنوز NOT_RUN. ادامه: CI همین SHA و اصلاح نقص، سپس Context/rerank و منابع مستقل. ۰/۸ گیت پذیرفته، هزینه تازه صفر.

## Q03 — checkpoint سبز جدول و دلتا
کد آزموده `96214d5306963d607561156b44c2f7e942fd863d`، Run 49507317110 (79 تست)، 49507317086 (دو Chromium)، 49507317105 (E5 واقعی دو پیکره تألیفی مختلط) هر سه SUCCESS. 15 قطعه، 11 reuse و 4 ورودی تازه، دو جدول 99 ردیفی split بدون حذف متن، برابری manifest/postings/رتبه، max vector error 1.006e-7، reload Factory/DB/model در process، 6 پرسش تألیفی source-level 6/6 در سه بازو. [گزارش](../reports/execution/2026-12-15_Q03_FACTORY_DELTA_FA.md) و [رسید](../reports/execution/2026-12-15_Q03_FACTORY_DELTA_RECEIPT.json). Q03 ادامه: ارزیابی retrieval در سطح قطعه/ردیف و قید توکن پرسش، فعال‌سازی مسیرهای بازیابی صریح بدون تغییر خاموش سیاست چت، Context/rerank با شواهد قبلی و داده مجاز مستقل؛ Q02 علمی همچنان باز. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت پذیرفته. هزینه تازه صفر؛ هیچ اقدام مالک اکنون لازم نیست.

## Q03 — انتخاب صریح بازیابی
[گزارش](../reports/execution/2026-12-15_Q03_RETRIEVAL_MODES_FA.md): Factory UI/API واژگانی/معنایی/ترکیبی با کنترل واقعی ظرفیت پرسش، بدون fallback، بدون تغییر چت. آزمون E5 تازه در سطح ردیف، Context probe و rerank fixture؛ NOT_RUN. ابتدا CI همان SHA، سپس معیارهای مستقل و Q04. شواهد واقعی rerank/Context قبلی 025/026 بازاستفاده؛ ۰/۸ گیت پذیرفته.

## Q03 — checkpoint بازیابی صریح و سطح ردیف
کد `38f1e139fb085ebb4d68218cf75ba878aa3e16a9`، Run 49508934523 (81 تست)، 49508934552 (دو Chromium)، 49508934724 (E5 واقعی) SUCCESS. [گزارش](../reports/execution/2026-12-15_Q03_RETRIEVAL_MODES_FA.md) و [رسید](../reports/execution/2026-12-15_Q03_RETRIEVAL_MODES_RECEIPT.json). 6/6 gold row chunk در top3 هر سه بازو؛ top1 Sparse 4/6، Dense/Hybrid 5/6، MRR .833/.889/.889. query overflow رد؛ Context E5 diagnostic دو نامزد حذف کرد، gold retention NOT_MEASURED، tokenizer مولد/جدول و reranker جدید NOT_RUN. شواهد 025/026/062 موجود، پیش‌فرض/چت بدون تغییر. ادامه: Context ردیفی و header/locator بدون جعل، gold-retention، tokenizer مولد و reranker اختیاری پین‌شده، سپس Q04. Q02 علمی باز؛ 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه جدید صفر. هیچ اقدام مالک اکنون لازم نیست.

## Q03 — شاهد ردیف و سرستون
[گزارش](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_FA.md): ردیف/سرستون مستقل با offset، header از snapshot فعال، Context اتمیک و دو citation محلی، مهاجرت با replace صریح همان عضویت قدیمی. آزمون E5 و GGUF پین واقعی برای gold retention و budget؛ NOT_RUN. ابتدا CI همان SHA، سپس اصلاح و بررسی reranker و Q04. بدون تغییر سیاست API، بدون پذیرش.

Q03 شاهد جدول روی `f62538312154fb4fae75ed16a56e4cbb6ce76385`: Run 49510947776 (84 تست)، 49510947876 (دو Chromium)، 49510947856 (E5 واقعی) SUCCESS. 109 قطعه، 6/6 Recall@3 هر بازو، افت Top1 Sparse 4→2، Dense 5→4، Hybrid 5→3 از 6، E5 context probe صفر حذف. [گزارش](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_FA.md) و [رسید](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_E5_RECEIPT.json). Qwen Run 49510947814 در حال اجرا؛ نتیجه واقعی بررسی و ثبت شود. ادامه: مقایسه gold/header retention، آزمون مهاجرت/چت محلی، rerank پین‌شده اختیاری و Q04. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه API تازه صفر. هیچ اقدام مالک اکنون لازم نیست.

## Q03 — نتیجه Qwen و اتصال Reranker
49510947814 روی f625383 SUCCESS؛ 0/6→6/6 gold/header در 256 توکن Qwen واقعی، 11→0 حذف، peak 2716488 KiB Linux، generation NOT_RUN. [رسید](../reports/execution/2026-12-15_Q03_TABLE_CONTEXT_QWEN_RECEIPT.json). کد `340616b004cdda8a02a8a926ac8f1e8b8042a882`، حالت reranked اختیاری با mMARCO پین، بدون truncation/fallback و header scoring-only. [گزارش](../reports/execution/2026-12-15_Q03_RERANKER_FA.md). Run 49511860357/49511860388/49511860391 در جریان؛ پین runtime هنوز ناقص، پس از CI شش SHA را ثبت و بررسی کن. ادامه: نتیجه ablation، کنترل مهاجرت و chat، Q04؛ 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه جدید صفر.

## Q03 — checkpoint بازرتبه‌بندی واقعی
کد آزموده 340616b004cdda8a02a8a926ac8f1e8b8042a882؛ Run 49511860357 (87 تست)، 49511860388 (دو Chromium)، 49511860391 (E5+mMARCO واقعی) SUCCESS. Top1 Hybrid 4/6→6/6 raw/header، Recall@3 هر سه 6/6، header برتری نشان نداد، p50 hybrid 24.13ms، raw scorer 217.05ms، header full path 368.57ms؛ 6 پین در فایل نسخه‌دار تثبیت شد. [گزارش](../reports/execution/2026-12-15_Q03_RERANKER_FA.md)، [رسید](../reports/execution/2026-12-15_Q03_RERANKER_RECEIPT.json). ادامه: رگرسیون بسته نهایی/مسیر UI reranked و مهاجرت/چت محلی، سپس Q04 با شواهد 073 و ارزیابی عدد/چندشاهدی/no-answer و qrels مستقل. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت؛ هزینه جدید صفر. هیچ اقدام مالک اکنون لازم نیست.

## Q04 — مرز پاسخ و تکمیل integration
[گزارش](../reports/execution/2026-12-15_Q04_CHAT_BOUNDARY_FA.md): کنترل استناد کامل قبل SQL، رد ساختار نامعتبر و ردیف بدون header، migration و chat fixture واقعی DB، UI reranked و بسته با pin نهایی. CI NOT_RUN؛ ابتدا بررسی/اصلاح CI، سپس مولد واقعی و سنجش چندشاهدی/عدد/no-answer/injection و qrels مستقل. ۰/۸ گیت، هزینه جدید صفر.

## Q04 — checkpoint مرز پاسخ
کد 4b9ef72379da81d945bf8be06f77a1b2ca3f8bb7، Run 49515436845 90/90 PASS، migration و chat DB fixture و رد locator جعلی، بسته 145156 bytes با پین‌های نهایی. Run 49515321669 روی 056a2ef، واقعی E5+mMARCO با loader نهایی PASS، 6/6 Top1 پس از rerank. Run 49515321465 مسیر مرورگری جدید PASS در لاگ ولی CANCELLED بعد commit؛ آخرین مرورگر in_progress/pending (49515437629). [گزارش](../reports/execution/2026-12-15_Q04_CHAT_BOUNDARY_FA.md). خطای اولیه 49515321211 از mock selector بود و در تست اصلاح شد. ادامه: Q04 تولید واقعی محلی DEV تازه، عدد/عدم پاسخ/injection/multi-source، بررسی معیارهای 073/077 و qrels مستقل، بدون replay پولی. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه جدید API صفر.

## Q04 — سنجش Qwen واقعی و چندشاهدی آزمایشی
مرورگر قبلی 49515437629 SUCCESS. [گزارش](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_FA.md): multi=True آزمایشی با grammar حداکثر 3 شاهد عینی، بدون تغییر پیش‌فرض. 10 سؤال تألیفی DEV و Qwen/E5 واقعی، ثبت gold/context/claim/history، no-answer/عدد/دستور مخرب؛ CI NOT_RUN. ادامه: نتیجه و اصلاح و qrels مستقل؛ ۰/۸ گیت، هزینه جدید صفر.

## Q04 — checkpoint Qwen و multi selector
کد 6984430e63af4114d57137ab0034aa00e6b2c1a9، Run 49516490328 92/92 PASS، 49516490323 دو Chromium SUCCESS؛ مرورگر قبلی 49515437629 هم SUCCESS. Qwen واقعی Run 49516490603 in_progress/pending؛ نتیجه نهایی باید خوانده شود. [گزارش](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_FA.md). گزینه آزمایشی multi=True، پیش‌فرض ثابت. ادامه: ثبت نتیجه یا اصلاح CI، تحلیل خطاهای عدد/چندشاهدی/عدم پاسخ/injection، داوری مستقل و قفل پروتکل. 043/051 از پیش بسته داوری 14/220 دارد، رأی مستقل صفر. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه جدید صفر.

## Q04 — نتیجه واقعی و focused selector
49516490603 SUCCESS، single 7/10 و multi 6/10، multi-source 0/2→2/2 ولی abstention و سناریوهای injection افت؛ 7/7 gold retention، نه مشکل retrieval. [رسید](../reports/execution/2026-12-15_Q04_LOCAL_GENERATION_RECEIPT.json). گزینه آزمایشی focused multi با JSON و حداقل شاهد/فرض غلط/عدم پاسخ و grammar بدون header، پیش‌فرض ثابت. [گزارش](../reports/execution/2026-12-15_Q04_FOCUSED_SELECTOR_FA.md)، CI NOT_RUN. ادامه: مقایسه 10 DEV قبلی + 6 fresh، بررسی خطا و عدم تنظیم Test، داوری مستقل 043/051 هنوز صفر؛ ۰/۸ گیت، هزینه جدید صفر.

## Q04 — checkpoint focused
کد d6dd702d9e8b559a19091710af7c105baf7c533b، 49521448874 94/94 PASS؛ مرورگر 49521448764 in_progress/pending، مدل واقعی 49521448925 in_progress/pending. [گزارش](../reports/execution/2026-12-15_Q04_FOCUSED_SELECTOR_FA.md). ادامه: بررسی خروجی مدل، تحلیل خطا و عدم تنظیم مکرر روی DEV؛ داوری مستقل 043/051، تثبیت پروتکل و پیشروی مستقل Q05 در صورت مانع داوری. 0/8 گیت، هزینه جدید صفر.

## Q05 — شروع بازنشستگی منابع
Q04 49521448925 SUCCESS ولی focused 1/16 vs multi 8/16، رد و عدم تغییر default؛ [رسید](../reports/execution/2026-12-15_Q04_FOCUSED_RECEIPT.json). 49521448764 دو Chromium SUCCESS. Q05: preview صریح بازنشستگی همه lineageهای حذف‌شده، pin مقید به target/base/epoch، ack و CAS اتمیک و رد rollback؛ اصل فیزیکی باقی می‌ماند. [گزارش](../reports/execution/2026-12-15_Q05_RETIREMENT_PREVIEW_FA.md)، CI NOT_RUN. ادامه: نتیجه CI، رقابت/lineage، restore و retention؛ Q04 علمی باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — checkpoint بازنشستگی صریح
کد b3a34324f4e272ca8a23cecf50ae5bd1b909032f، 49522835711 95/95 PASS، preview/ABA/rollback/atomicity/restore fixture PASS؛ مرورگر 49522835661 completed/success. [گزارش](../reports/execution/2026-12-15_Q05_RETIREMENT_PREVIEW_FA.md). ادامه: بررسی مرورگر و اصلاح نقص احتمالی، پوشش alias/lineage و تعارض‌های preview، امنیت و رقابت انتشار، restore/retention محصول. محدودیت تشخیص lineage ناشناخته و حذف فیزیکی پابرجاست. Q04 مستقل علمی باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — alias closure و رقابت انتشار
[گزارش](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md)، closure زنجیره‌ای lineage/hash در پیکره، رد تعارض preview، منع bridge جدید Stage، ledger موثر در active و restore؛ تست زنجیره و رقابت واقعی SQLite و ABA chat افزوده شد؛ CI NOT_RUN. ادامه: نتیجه CI و اصلاح، سپس restore/retention محصول و امنیت محلی. محدودیت نام+بایت تازه بدون پیوند، aliasهای بازنشسته‌نشده در active-only و حذف فیزیکی باقی است. 0/8 گیت، هزینه جدید صفر.

## Q05 — checkpoint alias closure
کد 32f89e5df8af6846e6cfe09732c89a441eee2a9b، 49524615952 97/97 PASS، زنجیره/تعارض preview/Stage bridge/restore/رقابت و ABA chat PASS؛ مرورگر 49524615993 completed/failure. workflow مستقل q05-lifecycle برای ۴ آزمون قدیمی واقعی fixture (از جمله restore امضاشده دو پیکره) افزوده شد؛ نتیجه هنوز NOT_RUN. [گزارش](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md). ادامه: بررسی CI جدید و مرورگر، اصلاح، سپس restore identity history/retention محصول و مرز local-only. محدودیت نام+بایت تازه بدون رابطه و حذف فیزیکی پابرجا. Q04 علمی باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — checkpoint lifecycle امضاشده
49524899206 روی e78d6fc SUCCESS، 4/4 فرمان مستقل، [رسید](../reports/execution/2026-12-15_Q05_LIFECYCLE_RECEIPT.json). 49524615993 شکست locator تکرار نام منبع؛ فقط تست در e53e2f21d3e2ab0ef2126b67a6f86e035a174841 اصلاح شد. رگرسیون مجدد 49524954478 completed/success؛ مرورگر 49524954486 in_progress/pending. [گزارش](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md). ادامه: بررسی نهایی CI سپس Q05 حفظ تاریخچه هویت در restore و retention و local security. Q04 علمی باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — نتیجه نهایی alias closure
49524954486 روی e53e2f21 SUCCESS، دو Chromium و بازنشستگی کامل journey؛ artifact 16870209318. 49524954478 97/97 PASS، بسته بایت‌برابر؛ 49524899206 چهار قرارداد مستقل fixture SUCCESS. [گزارش](../reports/execution/2026-12-15_Q05_ALIAS_CLOSURE_FA.md). مرحله بعد Q05 حفظ تاریخچه identity در restore و کنترل اعتماد/retention و امنیت local-only؛ Q04 علمی و G3/G4 باز، 0/8 گیت، هزینه جدید API صفر.

## Q05 — حفظ تاریخچه هویت در restore
[گزارش](../reports/execution/2026-12-15_Q05_IDENTITY_RESTORE_FA.md): active-export.v2، metadata تاریخی مستقل از artifact، پین identity_head و retirement_head و manifest، رد v1 و backup قدیمی حتی بدون retirement. آزمون restore قبل retirement و حذف edge/دستکاری و چهار قرارداد قدیمی به‌روزرسانی شد؛ CI NOT_RUN. ادامه: نتیجه CI و اصلاح، سپس retention و local security. Q04 علمی و G3/G4 باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — checkpoint identity restore v2
کد c322a8dafad4f86cf085b04e23247b8f29de3d66، 49525769276 98/98 PASS، 49525769449 چهار قرارداد مستقل SUCCESS؛ [رسید](../reports/execution/2026-12-15_Q05_IDENTITY_RESTORE_RECEIPT.json). مرورگر 49525769321 completed/success. [گزارش](../reports/execution/2026-12-15_Q05_IDENTITY_RESTORE_FA.md). ادامه: بررسی نهایی مرورگر، retention و audit با artifact fixture و local security. v1 رد و re-export لازم، backup کامل Factory و مرجع اعتماد مالک و شناسایی محتوای تازه بازند. Q04 علمی و G3/G4 باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — ممیزی orphan
[گزارش](../reports/execution/2026-12-15_Q05_ORPHAN_RETENTION_FA.md)، CLI audit-orphans فقط workspace بسته و اختصاصی، cutoff و pin پیش‌نمایش و اعتبارسنجی مجدد و حفظ active/inactive/draft/identity؛ پاک‌سازی صرفاً fixture و بدون حذف اصل. CI NOT_RUN؛ ادامه نتیجه CI و اصلاح سپس local security و اعتماد عملیاتی. Q04 علمی و G3/G4 باز، 0/8 گیت، هزینه جدید صفر.

## Q05 — checkpoint نگهداشت orphan
کد 905433d8e521c0f8c9d1238cdf290b9ce0b5fbb3، 49526340083 99/99 PASS، CLI audit/apply و نگهداشت active/inactive/draft/identity، دو orphan fixture حذف؛ 49526340153 چهار قرارداد SUCCESS. مرورگر 49526340007 completed/success. [گزارش](../reports/execution/2026-12-15_Q05_ORPHAN_RETENTION_FA.md). ادامه: بررسی نهایی مرورگر، local-only security و pre-dispatch external table، اعتماد عملیاتی و سپس Q06. هیچ حذف داده مالک، secure erase یا چندکاربره ادعا نشده. Q04 علمی و G3/G4 باز، 0/8 گیت، هزینه جدید صفر.

گام 1/5: [مرز HTTP محلی](../reports/execution/2026-12-15_Q05_LOCAL_HTTP_FA.md)؛ CI NOT_RUN. ادامه: external pre-dispatch، trust، GGUF pin و نصب آزمایشی بسته.

گام 2/5: [مرز ارسال خارجی](../reports/execution/2026-12-15_Q05_EXTERNAL_GUARD_FA.md)؛ CI NOT_RUN. ادامه: trust، pin GGUF و نصب آزمایشی بسته.

گام 3/5: [مرجع مستقل بازیابی](../reports/execution/2026-12-15_Q05_RESTORE_AUTHORITY_FA.md)؛ CI NOT_RUN. ادامه: pin GGUF و نصب آزمایشی بسته.

گام 4/5: [پین GGUF](../reports/execution/2026-12-15_Q06_GGUF_PINS_FA.md)؛ CI NOT_RUN. ادامه: نصب تازه بسته و تست منع egress.

گام 5/5: [نصب تازه بسته با منع egress](../reports/execution/2026-12-15_Q06_OFFLINE_INSTALL_FA.md)؛ CI NOT_RUN. ادامه: جمع‌آوری نتیجه پنج گام و اصلاح، سپس Q06 وابستگی/مجوز و benchmark هدف و مک واقعی. 0/8 گیت؛ هزینه جدید API صفر.

## جمع‌بندی پنج گام Q05/Q06
۱ کد 4f610ef665e4a64577dd2028db14da058415d5d7 100/100؛ ۲ 34e0106 102/102 و no dispatch؛ ۳ f91f4bf 102/102 و 49527485177 چهار قرارداد با مرجع مستقل fixture؛ ۴ 2c15af8 104/104 و GGUF guard fixture؛ ۵ 2b2f6c350e7e0af42f4b976184096d348300c1e9 104/104 و 49528015135 SUCCESS نصب تازه Linux model-free با namespace فقط lo، [رسید](../reports/execution/2026-12-15_Q06_OFFLINE_INSTALL_RECEIPT.json). مرورگر گام۳ cancelled به دلیل commit بعد و گام۴ SUCCESS؛ نهایی 49528015335 completed/success. گام بعد: اگر مرورگر pending نتیجه را بخوان؛ Q06 تکمیل lock/حقوق/نصب واقعی مدل‌های پین‌شده در Linux با قطع egress، آزمون GGUF loader جدید و آماده‌سازی یک نوبت Mac هدفمند؛ Q04 علمی و G3/G4/G5 باز، مرجع اعتماد عملیاتی مالک و پذیرش مستقل باقی. 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت، هزینه جدید API صفر؛ debit احتیاطی تاریخی 10420.80 IRR و قبض واقعی نامعلوم.

## Q06 — قفل مستقل از دریافت مجدد wheelهای Linux
[گزارش](../reports/execution/2026-12-15_Q06_LINUX_WHEEL_REPLAY_FA.md)؛ پنج hash از رسید قبلی، دریافت مجدد با require-hashes؛ CI جدید NOT_RUN. ادامه: نتیجه CI و پروفایل کامل مدل واقعی. 0/8 گیت؛ هزینه جدید API صفر.

## Q06 — نصب کامل آزمایشی Linux با مدل واقعی
[گزارش](../reports/execution/2026-12-15_Q06_FULL_OFFLINE_REAL_FA.md)؛ مسیر CI کامل E5/GGUF در نصب تازه و HTTP واقعی، CI NOT_RUN؛ ابتدا نتیجه و اصلاح اولین خطا، سپس قفل نهایی wheelها، Q04 و Q02 و آماده‌سازی Mac. OCR/reranker هنوز در مسیر جدید نیستند. 0/8 گیت؛ هزینه جدید API صفر.

## Q04 — مقایسه دو وزن واقعی با شاهد و بودجه یکسان
[گزارش](../reports/execution/2026-12-15_Q04_PAIRED_MODELS_FA.md)؛ کاندیدای دوم صرفاً پژوهشی، ۱۲ مورد DEV ثابت، CI NOT_RUN. بعد از دریافت نتیجه تحلیل شاهد/اعداد/خطای ساختار و عدم پاسخ؛ مدل محصول تغییر نکرد. ادامه Q02 و آماده‌سازی Mac. 0/8 گیت؛ هزینه جدید API صفر.

## اصلاح پس از CI اولیه
Q06 پنج wheel replay PASS؛ کامل 49530093040 نصب و وزن PASS اما build HTTP 400؛ Q04 49530466725 سه تست PASS، کاندیدا metadata FAIL. اصلاح retry فقط factory_busy و ثبت خطای HTTP؛ انتخاب revision پس از LICENSE با همان SHA و الزام license. بررسی CI جدید، سپس Q02 و آماده‌سازی Mac. 0/8 گیت، هزینه جدید API صفر.

## Q02 — ممیزی notation علمی
[گزارش](../reports/execution/2026-12-15_Q02_NUMERIC_NOTATION_FA.md)؛ نگهبان v2 و تست تغییر نقش عدد در PDF fixture، CI NOT_RUN. محدودیت OCR، جدول و فرمول واقعی و داوری مستقل باقی است. ادامه آماده‌سازی Mac و نتیجه CI Q04/Q06. 0/8 گیت، هزینه جدید API صفر.

## Q06 — پیش‌بررسی Mac هدف
[گزارش](../reports/execution/2026-12-15_Q06_MAC_INPUT_PREFLIGHT_FA.md)؛ preflight ورودی مستقل، بسته source-only و راهنما، CI NOT_RUN؛ Mac واقعی/ABI/حرارت/air-gap/داوری باز. بعد از نتیجه CI Q04/Q06/Q02، Q07 اجرای مستقل مجاز؛ Q08 100+100 مقاله کامل مجاز؛ Q09 ماتریس نهایی. 0/8 گیت، هزینه جدید API صفر.

## Q06 موفقیت کامل نصب Linux CPU و تثبیت قفل
716fb51142d47e5275939c1d919719639606a745، 49530895195 SUCCESS، [رسید](../reports/execution/2026-12-15_Q06_FULL_OFFLINE_REAL_RECEIPT.json). 35 wheel قفل مستقل replay جدید؛ Q02 49531037815 یک ERROR delimiter fixture، اصلاح شد. Q04 49530895069 هنوز در اجرا در آخرین بررسی. ادامه: خواندن CI همه، Q07 ظرفیت/مقصد مستقل، Q08 A/B کامل، Q09. G1/G2/G5/G6/G7 باز، 0/8 گیت؛ هزینه جدید API صفر.

## Q07 — حساسیت ظرفیت و checkpoint
[گزارش](../reports/execution/2026-12-15_Q07_CAPACITY_ENVELOPE_FA.md)، CI NOT_RUN. رگرسیون Q02+Mac روی 4b107cf: 49531384720 SUCCESS و مرورگر 49531384735 SUCCESS. Q06 replay 49531384887 و Q04 49530895069 هنوز در اجرا در آخرین بررسی. ادامه: دریافت و تحلیل نتایج، benchmark چندنوبتی، Q08 A/B کامل مجاز و Q09. 0/8 گیت، هزینه جدید API صفر.

## checkpoint نهایی این نشست
main تاییدشده 4b107cf56430cab8ac5e41e3ece0f726575ddbdd؛ 112/112 regression 49531384720 و browser 49531384735 موفق؛ full replay 49531384887 SUCCESS [رسید](../reports/execution/2026-12-15_Q06_FULL_LOCK_REPLAY_RECEIPT.json). Q04 49530895069 SUCCESS اجرای آزمون، single 5/12 vs 7/12، multi 1/12 vs 2/12، free invalid 10/12 vs 12/12 [رسید](../reports/execution/2026-12-15_Q04_PAIRED_MODELS_RECEIPT.json). مدل محصول ثابت. update_ref main سه بار Action failed با HEAD بدون drift؛ هیچ force، شاخه resume-q07-20261215 از 165317c6ae4edce64742b1cf69fcbc71b54f6db5 ایجاد و احراز شد. این شاخه حاوی Q07 worksheet و شواهد جدید است؛ ابتدا main و شاخه را بررسی و در صورت اختیار fast-forward عادی، سپس تست Q07 و ادامه benchmark/Q08/Q09. نه پذیرش علمی نه Mac جدید و نه سرور، 0/8 گیت، هزینه جدید API صفر.

## بازیابی و Q02
Fast-forward main به 22b92ca2172453675c846040e41d44dff7cadcb3 موفق. [کنترل PDF ترکیبی](../reports/execution/2026-12-15_Q02_PARTIAL_SCAN_GUARD_FA.md)؛ CI NOT_RUN. ادامه Q04/Q07/Q08/Q09. 0/8 گیت؛ API صفر.

## Q04 تولید محدود آزمایشی
[گزارش](../reports/execution/2026-12-15_Q04_BOUNDED_GENERATION_FA.md)؛ CI NOT_RUN؛ مدل محصول ثابت. ادامه Q07 و Q08. API صفر.

## Q07 ظرفیت سریالی
[گزارش](../reports/execution/2026-12-15_Q07_SERIAL_LATENCY_FA.md)؛ CI NOT_RUN. ادامه پیش‌بررسی پیکره Q08، Q09. API صفر.

## Q08 قرارداد پیکره
[گزارش](../reports/execution/2026-12-15_Q08_CORPUS_PREFLIGHT_FA.md)؛ CI NOT_RUN؛ دو مجموعه 100 مقاله واقعی هنوز احراز نشده‌اند. ادامه آزمون lifecycle مصنوعی 100+100 و Q09. API صفر.

## Q08 چرخه ۲۰۰ سند مصنوعی
[گزارش](../reports/execution/2026-12-15_Q08_SYNTHETIC_LIFECYCLE_FA.md)؛ CI NOT_RUN. بعد از نتیجه، Q09 کنترل ماتریس؛ مقیاس مقاله واقعی و مقصد مستقل باز. API صفر.

## Q02 کنترل عضویت قبلی
[گزارش](../reports/execution/2026-12-15_Q02_PINNED_SCAN_MEMBERSHIP_FA.md)؛ CI NOT_RUN؛ ادامه Q09 و ثبت نتایج. API صفر.

## Q09 ممیزی و رسیدهای واقعی
Q07 49532367773 SUCCESS [رسید](../reports/execution/2026-12-15_Q07_SERIAL_LATENCY_RECEIPT.json)، Q08 49532657204 SUCCESS 121/121 [رسید](../reports/execution/2026-12-15_Q08_SYNTHETIC_LIFECYCLE_RECEIPT.json). [ممیزی ماتریس](../reports/execution/2026-12-15_Q09_MATRIX_AUDIT_FA.md)؛ CI NOT_RUN. ادامه: نتیجه Q04 49532270927 و رگرسیون/مرورگر آخر، اصلاح نقص، OCR واقعی، پیکره 100+100 کامل و Mac/مقصد مجاز. 0/8 گیت، API صفر.

## Q02 OCR آفلاین Linux
[گزارش](../reports/execution/2026-12-15_Q02_OFFLINE_OCR_FA.md)؛ CI NOT_RUN. ادامه: نتیجه Q02/Q04 و رگرسیون آخر، داوری مستقل، 200 مقاله کامل، Mac و مقصد. API صفر.

## checkpoint نهایی نوبت ۹ گام
main کد 2005e6b31b26c3ead0caa14c19732c8f572420e9؛ [جمع‌بندی](../reports/execution/2026-12-15_SESSION_NEXT_NINE_STEPS_FA.md). رگرسیون 49533125184 completed/success، browser 49533125192 completed/success، OCR 49533125290 SUCCESS و کیفیت عدد FAIL، مدل Q04 49532270927 in_progress/pending. شروع بعدی از HEAD واقعی و نتایج CI. ادامه OCR/تولید فارسی و پرسش‌های متفاوت ظرفیت، Q08 واقعی و Mac/مقصد؛ 0/8 گیت، API صفر.

## ادامه مسیر واقعی Factory
[رفع race پایان کار](../reports/execution/2026-12-15_FACTORY_TERMINAL_HANDOFF_FA.md)؛ CI NOT_RUN. Q04 49532270927 SUCCESS اجرا، bounded 3/12 هر دو و false abstention 9/8، مدل محصول ثابت. ادامه آزمون نصب واقعی با سوال متفاوت، بازگشایی کامل و خروج؛ API صفر.

## دستور جاری ناظر — بستن نقص واقعی پوشش صفحات اسکن (Q02/R1-02/G1)
بازبینی مستقل بسته source-only Run 49533125184، artifact 16877945606، SHA کد 2005e6b؛ 68 هش فایل منطبق، blob factory_jobs.py efda1d692a9cd643829e9270a14a39f6de1281e9 مطابق Git. در محیط ناظر Chromium به ERR_BLOCKED_BY_ADMINISTRATOR خورد، سپس مسیر WSGI واقعی با سند تألیفی فارسی، BM25 واقعی، encoder/generator fixture اجرا شد: تبدیل بدون بارگذاری مدل، تأیید، Stage/Confirm، شاهد دقیق ۳۷٫۲ گرم، answered/no_evidence و بازگشایی رجیستر/تاریخچه موفق. این فقط شاهد مهندسی محدود است، نه کیفیت مدل یا پذیرش مالک.
نقص بازتولیدشده: PDF دوصفحه‌ای، صفحه 1 متن Native measurement: 42 kg، صفحه 2 تصویر واقعی فاقد لایه متن با Missing scanned measurement: 999 kg. pages_without_text=[2]. تأیید revision 0 به درستی HTTP 400 ocr_page_transcription_required؛ اما تغییر صرف عبارت Native measurement به Native measured value در صفحه اول، بدون ورود هیچ متن صفحه دوم، revision 1 ساخت؛ تأیید HTTP 200 approved، build HTTP 202 و job staged بدون خطا. علت require_scan_transcription صرف revision>0 و method=markdown_correction را کافی می‌داند. همان guard در 8f5480af91d087f1c7457d01038fc568d493c474 هنوز موجود است؛ اصلاح race اخیر حفظ شود. نتیجه Q04 49532270927 نیز اجرای SUCCESS ولی free_bounded فقط 3/12 برای هر دو مدل؛ موفقیت کیفیت نیست.
**اقدام بعدی واحد:** قبل از تکرار بنچمارک یا کار مقیاس، guard را در خود مسیر بازبینی/ساخت/فعال‌سازی اصلاح کن: برای هر صفحه فاقد متن، پوشش صریح دارای شماره صفحه و متن بازبینی‌شده با اصل و revision/hash، یا رد/قرنطینه صریح و عدم ادعای سند کامل؛ اصلاح عمومی Markdown به‌تنهایی مجوز کافی نیست. revision تازه پوشش قبلی را بدون احراز اعتبار به ارث نبرد؛ عضویت پین‌شده قدیمی ناقص نیز عبور نکند. نمونه دوصفحه‌ای فوق با اصلاح فقط صفحه 1 باید رد شود، سپس ثبت معتبر صفحه 2 و نمایش شاهد دارای منشأ باید مسیر را باز کند؛ اگر امکان احراز پوشش نیست fail closed. یک آزمون منفی و مثبت مسیر محصول کافی است؛ گزارش کوتاه، commit و CI هدفمند. بعد از رفع، چرخه نماینده چند مقاله کامل مجاز و مدل واقعی با پرسش پاسخ‌دار/بی‌شاهد، بازگشایی و بسته قابل مشاهده مالک؛ آزمون مصنوعی یا تعداد تست را جای هدف علمی/مقیاس نگذار. از تکرار همان OCR/پرامپت ناموفق و ریزوظیفه تازه اجتناب کن. ناظر کد اجرایی را تغییر نداده و هیچ گیتی را نپذیرفته است. تمام مرزهای قبلی برقرار.

## اصلاح نقص ناظر
[پوشش صریح صفحه اسکن](../reports/execution/2026-12-15_FACTORY_EXPLICIT_SCAN_COVERAGE_FA.md)؛ CI NOT_RUN. رگرسیون race قبلی یک mock ناسازگار، اصلاح شد. ادامه: نتیجه و رفع نقص، سپس چرخه بازگشایی و مدل واقعی. هیچ گیت ارتقا ندارد، API صفر.

## Q02 تکمیل مسیر رابط
49546407611 126/126 SUCCESS؛ [رابط و منع میراثی](../reports/execution/2026-12-15_FACTORY_SCAN_UI_LEGACY_FA.md)؛ CI NOT_RUN. ادامه: نتیجه مرورگر و مسیر مقاله کامل/بازگشایی واقعی. API صفر.

## بازگشایی و مقاله کامل
[گزارش](../reports/execution/2026-12-15_FACTORY_REOPEN_FULL_ARTICLE_FA.md)؛ CI NOT_RUN؛ دو PDF کامل پین‌شده تا مرز review واقعی، کنترل تألیفی با E5/GGUF و بازگشایی. نتیجه CI و اصلاح نخستین مانع؛ هیچ ارتقای گیت، API صفر.

اصلاح fixture مرورگر: 49546886415 document closed به علت shadowing نام pdf؛ اصلاح شد. CI جدید و full offline 49547253175 را بررسی کن.

## checkpoint اجرای مسیر واقعی طبق Executor-FA
رگرسیون 49547345196 SUCCESS 126/126. مرورگر 49547345207 FAIL فقط locator مبهم لینک بازبینی (منو و ردیف)، با انتخاب ردیف mixed.pdf در 4253dd8 اصلاح شد؛ CI 49547731751 in_progress/pending؛ رگرسیون 49547731822 completed/success.
آفلاین 49547253175 SUCCESS، [گزارش](../reports/execution/2026-12-15_FACTORY_REOPEN_FULL_ARTICLE_FA.md)، [رسید](../reports/execution/2026-12-15_FACTORY_REOPEN_FULL_ARTICLE_RECEIPT.json)، artifact 16882533322. E5/GGUF واقعی با بازگشایی و ۶ نوبت کنترل تألیفی؛ ۲ مقاله کامل ۲۶ صفحه تا review_required، build رد و generation NOT_RUN. پوشش صفحه اسکن و منع نسخه ناقص در regression PASS؛ آزمون مرورگر جدید را از نتیجه واقعی دنبال کن. Q04 bounded 3/12 برای هر مدل، کیفیت نپذیرفته. ادامه علمی: بازبینی واقعی اعداد/جدول/فرمول دو مقاله، فقط پس از آن build و پرسش/بی‌شاهد، سپس مقیاس و مقصد. هیچ گیت جدید، API صفر.


نتیجه نهایی: مرورگر Chromium واقعی Run 49547731751/job 152553365156 SUCCESS، commit 4253dd880a1fa1f0bf8f1f617880f90336e67083، artifact 16881654625؛ اصلاح نام fixture و محدود کردن locator به ردیف mixed.pdf فقط در آزمون بودند. مسیر UI تغییر نامرتبط رد شد، بازخوانی صریح صفحه ۲، تأیید، ساخت و فعال‌سازی، شاهد 999 kg با منشأ صفحه بدون bbox ساختگی PASS. رگرسیون 49547731822 SUCCESS. نقص ناظر در سناریوی مشخص بسته شد؛ پذیرش علمی و 0/8 گیت بدون تغییر. ادامه از بازبینی واقعی دو مقاله کامل و پرسش/بی‌شاهد بر مقاله تأییدشده؛ نه تکرار آزمون مصنوعی. API صفر.

## تصمیم ناظر — ادامه بدون توقف پس از هر بسته
بازبینی مبنا 744103f: کد guard پوشش صفحه و مسیر تأیید/build/activation و CIهای 49546407611، 49547253175، 49547731751 بررسی شد؛ هر سه SUCCESS. ناظر بسته artifact 16883451760 را دریافت کرد (SHA256 1ef0b30571a06f1eab0f9986b13d16afc36ab22773a8d5ada361960850f7b620، مطابق رسید اجرای آفلاین، 68 هش منطبق). آزمون مستقل FactoryJobs در محیط ناظر با PDF تازه سه صفحه‌ای (یک native، دو اسکن): اصلاح نامرتبط رد، پوشش فقط یکی از دو صفحه رد، پوشش صریح هر دو پذیرفته، استفاده از پوشش کهنه پس از revision تازه رد. مدل یا کل CI مجدداً اجرا نشد. نقص قبلی در دامنه آزموده بسته است؛ در نتیجه نیاز به تکرار آزمون یا توقف برای ناظر نیست. اقدام بعدی موجود حفظ شود: بازبینی واقعی دو مقاله کامل، سپس ساخت دانش با E5 واقعی و پاسخ مستند/بی‌شاهد، تطبیق با اصل و ثبت محدودیت علمی؛ پاسخ فعلی فقط روی اسناد تألیفی آزموده شده، دو مقاله review_required و generation NOT_RUN. مالک در کار عادی فقط «برو بعدی» بگوید؛ نظارت هنگام مراجعه، تحویل قابلیت مهم یا مانع تکرارشونده است، نه مجوز اجباری پیش از هر زیرکار. هیچ پذیرش رسمی گیت، تغییر کد، هزینه جدید یا مجوز تازه ایجاد نشد.

## Q02/Q04 مرور مقاله واقعی
[گزارش](../reports/execution/2026-12-15_Q02_Q04_PUBLISHER_REVIEW_FA.md)؛ CI NOT_RUN. ممیزی 26 صفحه و چکیده مستقل پین‌شده با qrels ثابت و مدل واقعی آفلاین در پیکره مجزا. PDF کامل review_required باقی می‌ماند؛ تصویر صفحه از وب قابل دریافت نبود، تأیید انسانی جعل نشد. ادامه: نتیجه CI، رفع نخستین نقص علمی، بازبینی کامل PDF. API صفر.

## Q02 ابزار مقابله صفحه
[گزارش](../reports/execution/2026-12-15_Q02_PDF_PAGE_COMPARISON_FA.md)؛ CI NOT_RUN. تصویر محلی و sidecar صفحه برای بازبینی واقعی؛ منتظر نتیجه ارزیابی ناشر 49549642302، هیچ تأیید انسانی/علمی ادعا نشده. API صفر.

PDF preview: 129/129 PASS؛ browser fixture فاقد wrapper امنیتی production بود و Origin assertion FAIL، اصلاح هر دو harness. ادامه CI جدید و ارزیابی ناشر.

## Q02 تشخیص نگاشت رقم
[گزارش](../reports/execution/2026-12-15_Q02_EMBEDDED_DIGIT_AUDIT_FA.md)؛ CI NOT_RUN. probe مستقل دو مقاله؛ پس از نتیجه درباره هشدار محصول تصمیم بگیر. ارزیابی ناشر 49549642302 و مرورگر preview را بخوان. API صفر.

## Q01/Q05 فرم بومی
[گزارش](../reports/execution/2026-12-15_FACTORY_NATIVE_FORM_ORIGIN_FA.md)؛ 49550409800 تصویر و cross-site PASS ولی فرم فعال‌سازی 403؛ اصلاح same-origin فقط HTML فرم. CI NOT_RUN. اجرای ناشر 49549642302 SUCCESS، علمی 3/11؛ رسید بعدی. API صفر.

### Q02 — کنترل بازخوانی رقم
مبنای fc2919baa222ff28dd8c20975c7032738177063c؛ اتصال ممیزی فونت به تبدیل و بازخوانی صفحه، پوشش پین‌شده در approval/build/activation. CI در انتظار. گزارش docs/reports/execution/2026-12-15_Q02_PAGE_REPAIR_GUARD_FA.md. کار بعد: دریافت CI، ثبت receipt واقعی ناشر و فونت، سپس اصلاح انتخاب شاهد Q04 بدون تغییر پیش‌فرض بر مبنای DEV و آزمون مستقل. API صفر؛ گیت‌ها باز.

## نقطه ادامه — نوبت مقاله، رقم و انتخاب شاهد
HEAD اجرایی 0e9a3aa764714745d00f7ba8b04db0209dafb6a5. تغییر مدیریتی ناظر 39a8c768de1c519d3951449666170dd2e92252dd حفظ شد. [ناشر](../reports/execution/2026-12-15_Q02_Q04_PUBLISHER_REVIEW_FA.md) 49549642302 SUCCESS اجرایی/3 از 11 علمی؛ [رقم](../reports/execution/2026-12-15_Q02_EMBEDDED_DIGIT_AUDIT_FA.md) 49550732208 SUCCESS، 117 اختلاف 5 صفحه. [رابط تصویر](../reports/execution/2026-12-15_Q02_PDF_PAGE_COMPARISON_FA.md) و فرم 49551082782 SUCCESS؛ [کنترل بازخوانی](../reports/execution/2026-12-15_Q02_PAGE_REPAIR_GUARD_FA.md) 49552201734 SUCCESS، 132/132، browser 49552201691 completed/success. دو receipt دقیق در index. اقدام بعدی Q04: تحلیل خطای a2_sample و مرز قطعه/رتبه، جدا کردن retrieval از selector؛ مقایسه سیاست انتخاب و امتناع روی DEV بدون بهینه‌سازی Test؛ سپس آزمون مستقل. بازخوانی انسانی PDF کامل با تصویر اصل هنوز انجام نشده و نباید تأیید جعل شود. آزمون خاص UI صفحه رقم و PDFهای دارای فونت unsupported باز. از تکرار بی‌دلیل مدل/CI خودداری؛ نه Mac، نه هزینه، نه انتشار نسخه. همه گیت‌ها باز.

## Q04 تشخیص شاهد بر اساس Executor جدید
[گزارش](../reports/execution/2026-12-15_Q04_PUBLISHER_CONTEXT_DIAGNOSIS_FA.md)؛ CI NOT_RUN. مقایسه بدون replay تولید Qwen، 11 DEV ثابت، بررسی کل membership/رتبه/context و window640/96 + cross-encoder. قدم بعد از دریافت نتیجه: محل شکست a2_sample، اصلاح قابل اثبات در محصول با حفظ پیش‌فرض مدل و تست مستقل. PDF کامل هنوز تأیید علمی نشده. API صفر.

## Q02 بازخوانی رقم در مرورگر
[گزارش](../reports/execution/2026-12-15_Q02_DIGIT_RISK_BROWSER_FA.md)؛ نمایش مستقیم صفحه و اختلاف‌ها؛ CI NOT_RUN. Q04 تشخیص context و rerank 49564761422 در حال اجرا؛ PDF ناشر هنوز از محیط چت بصری قابل دریافت نیست. هیچ مدل یا گیت جدید، API صفر.

## Q04 Context گسترده
تشخیص 49564761422 SUCCESS: a2_sample رتبه sparse9 و hybrid8، بقیه مثبت‌ها در Context؛ Cross-Encoder 8/11، هنوز خطا. [نمایه اختیاری](../reports/execution/2026-12-15_Q04_EXPANDED_CHAT_CONTEXT_FA.md) فقط GGUF و سقف 9؛ CI NOT_RUN؛ بعد از نتیجه، انتخاب شاهد و امتناع متفاوت با DEV/Test مستقل. UI رقم 49565297789 SUCCESS. API صفر.

## checkpoint تشخیص/رابط رقم/Context 9
رسید 49564761422: 8/8 شاهد موجود، a2_sample rank9/8، 7/8 در Context، 0 dropped؛ window640 بی‌اثر، reranker 8/11 و یک پاسخ کاذب. 49565297789 مرورگر مخصوص رقم PASS. نمایه Context 9 صریح (پیش‌فرض 5، مدل ثابت)، 49565988668 133/134 فقط mismatch tuple/list؛ harness و script اصلاح شدند. بررسی CI جدید و 49565988683؛ کیفیت پذیرفته نیست، مقاله کامل همچنان فاقد داوری بصری؛ هزینه API صفر.

## نقطه ادامه — پایان نوبت تشخیص و Context گسترده
HEAD اجرایی ad7f3b3b0988ab610ded072d76222b277f8f8287. 49564761422 SUCCESS، [گزارش تشخیص](../reports/execution/2026-12-15_Q04_PUBLISHER_CONTEXT_DIAGNOSIS_FA.md)، 8/11 cross-encoder DEV با 1 پاسخ کاذب، 2 شاهد غلط، مدل پیش‌فرض ثابت. Q02 [مرورگر رقم](../reports/execution/2026-12-15_Q02_DIGIT_RISK_BROWSER_FA.md) PASS و شماره/مختصات قابل مشاهده؛ PDF کامل از محیط چت بصری قابل دریافت نبود، تأیید علمی نشده. [Context گسترده](../reports/execution/2026-12-15_Q04_EXPANDED_CHAT_CONTEXT_FA.md)، 134/134 و Chromium SUCCESS، 49566302643 اجرای success، حضور شاهد مثبت Context 5=7/8 و Context 9=8/8؛ a2_sample status=answered، تطابق proxy=false، citation_exact=true، history=true، زمان 21.208s. فقط همان یک تولید جدید، نه نتیجه کل 11 سؤال. محیط شبکه ENETUNREACH. اقدام بعدی: اگر CI هنوز pending است فقط نتیجه همان run را بخوان. سپس رویکرد متفاوت انتخاب/امتناع: کالیبراسیون و ارزیابی cross-encoder روی DEV تألیفی از قبل موجود و مجموعه جدید مستقل با گروه‌بندی سند، بدون تنظیم روی Test یا تبدیل relevance به entailment. بررسی ضعف سؤال بدون زمینه عنوان و false premise با آزمایش مشخص، نه تکرار همان پرامپت. بازخوانی بصری دو PDF فقط با منبع قابل دسترس و شواهد، بدون جعل تأیید. 0/8 گیت، API صفر، Mac مالک و سه repo مرجع دست‌نخورده.

## Q04 مسیر متفاوت span QA
[گزارش](../reports/execution/2026-12-15_Q04_PERSIAN_SPAN_QA_FA.md)؛ CI NOT_RUN. کاندید Persian QA با احراز license/revision/hash در acquisition، بازه quote و null margin، کالیبراسیون DEV قبلی 12، holdout گروهی تألیفی جدید و publisher DEV title/no-title؛ پیش‌فرض ثابت. نتیجه CI و بررسی کیفیت پیش از اتصال runtime؛ PDF کامل هنوز قرنطینه، API صفر.

Q04 span QA: 49577819688 FAIL preflight required/size بدون دانلود وزن. جایگزین تحقیقاتی با revision قابل مشاهده و همان کنترل؛ relevance مستقل از شکست candidate. 136/136 model-free PASS. نتیجه اجرای جدید را بخوان؛ پذیرش باز.

## Q04 نتیجه Span QA و مشاهده شاهد
49578383478: کاندید دوم با پین واقعی اجرا شد؛ holdout 13/22 relevance و 9/22 QA، خطای امتناع/پاسخ؛ هیچ مدل جدیدی منتشر نشد. رسید ثبت شد. [قابلیت مشاهده منشأ پین‌شده](../reports/execution/2026-12-15_Q04_PINNED_WITNESS_VIEW_FA.md) CI NOT_RUN. بعد از دریافت نتیجه Chromium و regression، ادامه مانع علمی با رویکرد متفاوت یا کار مستقل Q02/Q08؛ نه تنظیم روی holdout. دو PDF کامل هنوز تأیید نشده، API صفر.

## checkpoint پایان نوبت — شاهد نسخه‌دار و تصمیم علمی
HEAD اجرایی c35d94a9349496b445dc18fa3384e2f970efd2ee؛ رگرسیون نهایی 49580610964 SUCCESS (136/136)، artifact 16898729910؛ Chromium 49580169294 SUCCESS روی همان کد محصول، اجرای مجدد 49580610777 in_progress؛ lifecycle/restore 49579764120 SUCCESS. کنترل CSP، retirement و شناسه/بازه/سرستون حفظ شد. [گزارش](../reports/execution/2026-12-15_Q04_PINNED_WITNESS_VIEW_FA.md). QA 49578383478: relevance 13/22، QA 9/22 روی holdout تألیفی گروهی؛ هر دو رد، بدون تغییر پیش‌فرض. گام بعد: نتیجه مرورگر جاری را فقط بخوان؛ سپس مسیر مستقل Q02/Q08 با منبع کامل مجاز و داوری بصری واقعی، یا رویکرد علمی متمایز با DEV جدا و بدون تنظیم holdout؛ نه تکرار همین مدل‌ها. 2 PDF کامل هنوز تأیید نشده. API صفر، 0/8 گیت، Mac مالک و سه repo مرجع دست‌نخورده.

## Q08 ورود مقالات کامل
49580610777 Chromium نهایی SUCCESS. [گزارش](../reports/execution/2026-12-15_Q08_PUBLISHER_FULL_PDF_INTAKE_FA.md)؛ CI NOT_RUN، گروه دوره‌های مستقل، 10+10 هدف نمونه، inventory 24 شماره، license/DOI/range/SHA، Factory offline و review queue بدون تصویب/ایندکس، اندازه واقعی quota. بعد از دریافت نتیجه، مانع ظرفیت و review را طبق اندازه واقعی حل کن؛ 100+100 و داوری علمی باز. API صفر.

## Q02 بازخوانی افزایشی صفحات
[گزارش](../reports/execution/2026-12-15_Q02_INCREMENTAL_PAGE_REVIEW_FA.md)؛ CI NOT_RUN. رفع محدودیت صفحه خارج از repair list؛ اعتبارسنجی coverage پیشین و افزودن صفحات جدید، no automatic approval. Q08 49582854465 در حال تبدیل، 138/138 و Chromium قبلی PASS. نتیجه هر دو را بررسی کن؛ مقاله کامل بدون تأیید علمی، API صفر.

## نقطه ادامه — پایان نوبت ورود مقاله و بازخوانی افزایشی
HEAD اجرایی 4c4f8074bb65f54c01517a61151a254f529c87fe. [Q08 گزارش](../reports/execution/2026-12-15_Q08_PUBLISHER_FULL_PDF_INTAKE_FA.md) 49582854465 SUCCESS، 20 مقاله کامل ناشر 10+10/203 صفحه، 20/20 review_required و build denied، preview20، reopen PASS، 11 سند/51 صفحه نیازمند repair. A 70 نامزد، B108، حقوق/هویت فقط 20 نمونه احراز. private 36,588,764 bytes، برآورد 200=365,887,640 bytes حدود349MiB >256MiB بدون ایندکس/revision/backup. [Q02 بازخوانی افزایشی](../reports/execution/2026-12-15_Q02_INCREMENTAL_PAGE_REVIEW_FA.md) 49583786183 138/138، Chromium 49583786220 in_progress/pending. قدم بعد: ابتدا نتیجه مرورگر جاری را بخوان؛ طراحی quota صریح workspace با سقف پیش‌فرض حفظ شده و headroom دیسک/محدودیت موقت و نسخه‌بندی، آزمون fail-closed، سپس گسترش نامزدهای A با دوره جداگانه و batchهای قانونی، اصلاح نام خطای harness scan به ocr_page_transcription_required، بدون تکرار نمونه سالم. هیچ PDF کامل داوری انسانی نشده، گلوگاه G2 قبلی هم باز، هیچ model default تغییر نکرد. API صفر، 0/8 گیت، مالک Mac و repoهای مرجع دست‌نخورده.

## Q08 سهمیه صریح فضای کاری
[گزارش](../reports/execution/2026-12-15_Q08_WORKSPACE_STORAGE_FA.md)؛ CI NOT_RUN. حد پیش‌فرض256، گزینه 256..4096 MiB، storage admission و disk reserve 128MiB، UI، آزمون fail-closed. Chromium قبلی 49583786220 SUCCESS. بعد از نتیجه، گسترش نامزدهای A و مجموعه کامل قانونی؛ هنوز 20 مقاله بدون داوری و G2 باز. API صفر.

## checkpoint پایان نوبت — ظرفیت فضای کاری
HEAD اجرایی 6fd9ed48468546b1f1833024c0e77a260642ffbd. [گزارش](../reports/execution/2026-12-15_Q08_WORKSPACE_STORAGE_FA.md). رگرسیون 49586365191 SUCCESS 140/140؛ artifact source-only 16903070046. مرورگر اجرای اول 49586107766 cancelled به علت concurrency پس از ثبت همه PASSهای journey؛ اجرای نهایی 49586365223 completed/success. اجرای تکراری 20 مقاله 49586107762 in_progress/pending؛ نه نمونه جدید و نه پذیرش علمی. سقف 256MiB پیش‌فرض، انتخاب 256..4096MiB و حاشیه 128MiB سیاست مهندسی فعلی است نه اندازه تأییدشدهٔ میزبان؛ نوشتن همزمان Factory عمداً رد می‌شود، عملیات خواندنی پیشین برقرار. محدودیت‌های 16MiB فایل/32MiB دسته/2MiB متن و عدم حذف داده حفظ شدند. آزمون sparse fixture و disk mock برای quota، نه آزمون واقعی 200 مقاله/مک. قدم بعد: ابتدا فقط نتایج CI جاری را بخوان؛ سپس برای تکمیل Q08 دو گروه 100+100 مستقل، محدوده دوره A را افزایش بده و از مجموعه‌ای جدا از B انتخاب کن؛ acquisition با کنترل حقوق/هویت/range/SHA، batch و quota صریح به اندازه سنجیده و توقف 403/429. نمونه 20 مقاله قبلی را به عنوان نمونه جدید نشمار؛ بازخوانی علمی هنوز لازم است. G2 و همه گیت‌ها باز، API صفر، مک و repoهای مرجع دست‌نخورده.

## Q08 مسیر 100+100
[گزارش](../reports/execution/2026-12-15_Q08_FULL_CORPUS_INTAKE_FA.md)؛ 49586107762 SUCCESS، 20 PDF/203 صفحه همان نمونه، API صفر. اجرای scale تازه CI NOT_RUN؛ پین 20 قبلی و هدف 180 جدید، 2 DOI DEV حذف، دوره‌ها جدا، 1024MiB فقط CI، acquisition و conversion bounded، manifest فاقد attestation و build deny. بعد از دریافت نتیجه شمار واقعی، موارد رد و ظرفیت را ثبت کن؛ داوری واقعی و G2 باز.

## checkpoint پایان نوبت — اجرای واقعی 100+100

## checkpoint اجرایی
SHA 31e1e274bf6b660016dfb399a972214c358e3c6a. 49588138297 SUCCESS 141/141، artifact 16902916269. Chromium 49588138256 completed/success؛ [run اصلی 49588138161](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49588138161)، job 152697678011، in_progress/pending، مرحله Acquire two bounded disjoint groups up to 100 each؛ شمار واقعی 100+100 هنوز از لاگ کامل احراز نشده. هیچ اجرای اضافی/dispatch تکراری انجام نشد. دریافت لاگ job در حال اجرا 404 BlobNotFound داد؛ نه شکست acquisition و نه شاهد موفقیت. پیش‌فرض runtime و مدل عوض نشد.
قدم بعد: ابتدا وضعیت و نتیجه همان run اصلی 49588138161 و مرورگر 49588138256 را بخوان، در صورت پایان لاگ Q08_SCALE_ACQUIRE_CASE/ACQUISITION/CONVERT_CASE/BATCH/INTAKE را به رسید واقعی تبدیل کن و شمار/هش/مانع/فضا را ثبت کن. اگر هنوز جاری بود، همان را دوباره dispatch نکن؛ کار مستقل معنادار برای بازیابی پین‌شده و بازبینی واقعی/کیفیت علمی Q02/Q04 انجام بده. پس از نتیجه، کمبود احتمالی نامزد/تبدیل را با شواهد رفع کن، نه با تکرار کلی. هیچ تأیید علمی یا manifest جعلی، هیچ ادعای ایندکس 200. API صفر، 0/8 گیت، Mac و repoهای مرجع دست‌نخورده.

## Q08 — نتیجه واقعی و مسیر تکمیل کسری (17 دسامبر)
مبنا 25e7a92e6fafce8643b452a9b620e8ca1fbb7a3c. [Run 49588138161](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49588138161) completed/failure، job 152697678011، A65/B100 (35 کسری A)، 165/165 تبدیل، 1762 صفحه NOT_REVIEWED، 67 سند/401 صفحه repair، 165 build deny، صفر مدل/ایندکس/API، 323,282,641 bytes فضای خصوصی واقعی. 20 پین قبلی و 145 جدید؛ عدم موفقیت به دلیل فقدان نامزد، نه quota/تبدیل. artifact 16904279820 دانلود و هش مطابق، metadata پایدار در [رسید](../reports/execution/2026-12-17_Q08_SCALE_BASELINE.json). [گزارش](../reports/execution/2026-12-15_Q08_FULL_CORPUS_INTAKE_FA.md).
اقدام: فقط 35 کسری A از 90 نامزد ثابتِ شماره‌های استفاده‌نشده (48:1–5، ذخیرهٔ 47:2–6)، بدون تکرار 165. کنترل دوباره حقوق/هویت/صفحات/SHA/زبان و منع تکرار، build deny واقعی، 6/6 تست mock محلی + syntax/YAML PASS؛ push حالت supplement و اجرای full فقط دستی صریح. CI تکمیلی در این checkpoint هنوز NOT_RUN. قدم بعد: ابتدا Run تازه همین commit را بررسی و در صورت پایان Q08_SCALE_ACQUISITION/CONVERT_CASE/INTAKE/SUPPLEMENT_CUMULATIVE را استخراج کن؛ اگر کسری یا رد بود فقط همان علت را رفع کن. در صورت A100/B100 تجمعی، بازیابی پین‌شده و آزمون ظرفیت 200 در workspace مشترک به‌عنوان شاهد مستقل، و داوری واقعی صفحه‌ای؛ هیچ جمع جبری به عنوان آزمون همزمان، هیچ attestation ساختگی یا ادعای ایندکس 200. R1/R7 PARTIAL، 0/8 گیت، علمی باز، API صفر، Mac/مرجع دست‌نخورده.


## checkpoint CI تکمیلی
SHA اجرایی 4e35a6e86c0910036423123347b9c6f6ed079fdf روی main تأیید شد. [50099490698](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50099490698)، job 154466995039، in_progress: نصب و 6 آزمون mock موفق؛ acquisition در جریان و تبدیل هنوز pending. رگرسیون [50099490619](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50099490619) و Chromium [50099490490](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50099490490) جاری؛ نتیجه نهایی ادعا نشده. رسید پایدار 165 با blob محلی/remote منطبق. dispatch تکراری انجام نشد. قدم بعد: همین سه run را بررسی کن، نه تکرار کلی؛ شمار 35 تازه و 200 تجمعی هنوز احراز نشده. صفر API، 0/8 گیت.

به‌روزرسانی شاهد: 50099490619 completed/success، لاگ 147/147 OK، artifact 17137049535؛ 50099490490 completed/success، artifact 17136444113 (Chromium واقعی fixture). 50099490698 هنوز in_progress در acquisition، نتیجه 35 جدید احراز نشده. R1/R7 PARTIAL؛ صفر API و 0/8 گیت.


## نقطه ادامه — ۱۷ دسامبر، نتیجه تکمیلی و بازیابی انتخابی
HEAD مبنا `a830559e0c400d4476385a5a6ab4c7b69bb68d37`. [50099490698](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50099490698) completed/failure، 65 TimeoutError پیاپی پیش از metadata، A0/B0 تازه، acquisition_time_budget، exit2؛ مجموع واقعی A65/B100، 1762 صفحه، همه NOT_REVIEWED، artifact 17139112630. هیچ تکرار dispatch انجام نشد. [گزارش](../reports/execution/2026-12-17_Q08_PINNED_REVIEW_REPLAY_FA.md): بازیابی انتخابی DOI از رسید پین‌شده و workspace تازه، 5/5 تست هدفمند و 8/8 supplement (mock transport، fixture Factory واقعی، بدون PDF واقعی ناشر). CI push جدید NOT_RUN؛ workflow scale فقط دستی و توقف 2 خطای transport. اقدام بعد: ابتدا Runهای SHA جاری را بخوان؛ هنگام رفع دسترسی ناشر فقط کسری 35 را از scope ثابت با workflow_dispatch supplement و guard جدید دریافت کن؛ اگر هنوز خارج دسترس، مسیر منبع مستقل و مجاز یا PDFهای پین‌شده در cache را بدون تکرار 165 دنبال کن. سپس داوری واقعی صفحه و متن/عدد/جدول/فرمول و ساخت E5/GGUF روی فقط تأییدشده؛ کیفیت Q04 و ظرفیت 200 همزمان هنوز باز. API صفر، 0/8 گیت، بدون تغییر model/مالک Mac/مرجع.


### شاهد نهایی همین بسته
کد آزموده `01fe6bd822e6101d6f3b5648af9b3f501cf3ba02`، [50106392445](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50106392445) completed/success، job 154491375864، لاگ 154/154 OK (شامل هر 7 تست افزوده)، artifact 17141296972. [50106392731](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50106392731) completed/success، job 154491379158، 12 PASS ثبت شده مرورگر Chromium واقعی روی fixture (از PDF/اصلاح/پین تا فعال‌سازی/تاریخچه)، artifact 17141247569. هر دو خودکار در push، نه dispatch مجدد؛ Q08 publisher-scale به عمد NOT_RUN پس از guard جدید، outage واقعی 50099490698 هنوز مانع بیرونی است. شمار 165 و 0/8 گیت ثابت؛ API صفر. ادامه از بازسازی PDF واقعی در cache یا دسترسی ناشر/منبع مستقل، نه تکرار همین CI.


## Q08 — تکمیل کسری از ناشر مستقل (۱۸ دسامبر)
[گزارش](../reports/execution/2026-12-18_Q08_ALTERNATE_PUBLISHER_FA.md). مبنا `226d2d2bc6a39d590b8e55dcf52cb67bf55736fd`؛ به جای تکرار timeoutهای تبریز، 35 کسری با منبع پزشکی مستقل Ghalib، کنترل DOI/license/range/PDF و زبان و duplicate در برابر 165؛ 6/6 mock و 8/8 supplement پس از تغییر مشترک، AST/YAML PASS. CI جدید NOT_RUN در لحظه ثبت. قدم بعد: Run همین SHA و لاگ Q08_SCALE_ACQUISITION/CONVERT_CASE/INTAKE/SUPPLEMENT_CUMULATIVE، artifact metadata-only؛ شمار تازه و علل رد واقعی. اگر تکمیل شد 200 تجمعی نه workspace همزمان، سپس داوری واقعی و E5/Q04؛ کسری را فقط هدفمند حل کن. هیچ PDF واقعی تأیید نشده، 0/8 گیت، API صفر.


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


## اقدام جاری مصوب مالک — تمرکز بر تحویل، ۱۸ دسامبر ۲۰۲۶
بازبینی ناظر: main مبنا `25077e77440100c18e0a1d0ff172a785cac811be`؛ شواهد 191/191، 12 PASS fixture، شکست علمی مدل قبلی و A65/B100 از لاگ‌ها و رسید واقعی تأیید شدند. هیچ تغییر کد/پذیرش گیت یا اجرای مجدد در این بازبینی انجام نشد. **اقدام بعدی و اولویت جاری از بخش ۲ [صف اجرایی](EXECUTION_QUEUE_FA.md) خوانده شود، نه پیشنهاد پژوهشی انتهای checkpoint قبلی.** از مسیر نصب/Factory/UI واقعی و مجموعه کوچک مجاز و در دسترس تا ساخت دانش با مدل واقعی و پاسخ مستند/no-answer جلو برو؛ API baseline مصوب را با پیش‌شرط‌های واقعی بررسی و کار مستقل بستن فنی G1/G3/G4 و بسته نصب را پیش ببر. اگر دسترسی PDF یا API مانع است، شرط مفقود را دقیق و محدود ثبت کن و کار مستقل را ادامه بده. 8 گیت رسمی باز، حقوق/استقلال مدل PersianQA و بازخوانی کامل و مقیاس دست‌نخورده، هزینه این بازبینی صفر. این بند فقط اولویت ادامه را اصلاح می‌کند، نه نتیجه‌های گذشته.


### اجرای اولویت ۱ تحویل — در حال اجرا
مبنا `28f8a05c7aa06cdda5d86660998d9566bf6aa720`؛ دستور Supervisor-v3 خوانده شد. مسیر واقعی نصب پاک و مرورگر روی دو راهنمای عمومیِ واقعی و مجاز همین پروژه (QUICKSTART/REVIEWER، هش/بایت ثابت)، مقابلهٔ بایت‌به‌بایت Markdown (نه داوری انسانی)، E5 و Qwen قبلاً پین‌شده، Stage/Confirm، citation/no-answer/history و cold reopen؛ بدون بازدریافت ناشران یا تکرار PQuAD. فایل واقعی هر دو در محیط چت با مبدل native تطبیق یافت (16 و 13 بلوک، هش/بایت برابر و بدون هشدار). Python AST/YAML/bash syntax موفق؛ تست real model/browser این نسخه هنوز NOT_RUN در لحظه ثبت. API جدید: کلید/سیاست/دفتر تجمعی مورد اعتماد در محیط چت حاضر نیست؛ کلید درخواست یا در Git وارد نشود. اقدام بعد: نتیجه run همین push و receipt را بخوان، در صورت شکست فقط مسیر مؤثر را اصلاح کن؛ پایلوت تولید علمی/مقیاس باز است.


## تحویل اولویت ۱–۲ مطابق Supervisor-v3 — ۱۸ دسامبر
[گزارش و حدود نتیجه](../reports/execution/2026-12-18_DELIVERY_PRODUCT_FA.md)، [رسید واقعی](../reports/execution/2026-12-18_DELIVERY_PRODUCT_RECEIPT.json). کد eab4bdfe11ac631572d93e3c1f9251e1441b9efa، [Run 50219154730](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154730) completed/success: نصب پاک 35 wheel و بسته 71 فایل با پین‌ها، Chromium واقعی Linux CPU در namespace فقط lo/ENETUNREACH؛ 2 راهنمای واقعی و مجاز (29 بلوک با بایت/offset دقیق)، guard سند تأییدنشده، 43 chunk E5، Stage→Confirm، Hybrid شاهد رتبه 3 و 1، منشأ نمایشی معتبر، 4 پیام پس از cold reopen. Qwen: 0/2 مثبت صحیح و 2/2 امتناع درست (2/4 کیفیت FAIL)؛ مدل استخراجی پین‌شده به‌عنوان پاسخ صحیح یا مولد پذیرفته نشد. artifact 17193121268 و bundle SHA مستقل تطبیق یافت. [191/191](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154635)، [12 PASS fixture](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50219154597). R4-04 و R4-05 VERIFIED فنی تک‌کاربره loopback Linux؛ هیچ ACCEPTED. نقص مؤثر اصلاح: Factory اکنون انتخاب Gemini صریح با policy/hash/ledger موجود و canary تأییدشده، بدون fallback/ارث‌گیری مخفی؛ لینک مراجعه به شواهد همین پرسش، fragment مرورگر و بدون ارسال خودکار. 7 آزمون هدفمند محلی OK، اجرای واقعی API همین نصب NOT_RUN به دلیل نبود کلید .env و policy نسخه و ledger خصوصی در محیط چت، CI اصلاح جدید در لحظه ثبت NOT_RUN؛ workflow مدل واقعی به دستی برگشت تا replay نشود. R0-07/R2-04..07 PARTIAL؛ G4 ناقص (migration/ownership و retry/cancel چت و سایر شروط R4)، G1 ناقص (اصل PDF و داوری/OCR و دو پیکره نماینده)، G3 ناقص (چرخه واقعاً نماینده/restore کامل workspace Factory و مرجع اعتماد)، G0A/G2 شاهد قبلی آروان حفظ ولی کیفیت همین مسیر ناتمام، G5/G6/G7 مقصد/مقیاس باز. هزینه جدید صفر، A65/B100، 0/8 پذیرش. **ادامه:** تکمیل Q05/G3 بازیابی کامل workspace و کنترل اعتماد + Q06 نصب؛ اگر policy/کلید/ledger واقعی در محیط خصوصی مجاز حاضر شد API روی همان مسیر و پرسش/شاهد ثابت، نه تکرار شکست Qwen/PQuAD. هیچ ارسال کلید به چت/Git.


### شاهد نهایی اصلاح تحویل
کد `93b95b218eef2f6e22c0d9ec343aae5f1628da17` روی main و محتوای 14 فایل تغییرکرده تأیید شد. [CI 50220507676](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507676)، job 154886631591، 198/198 OK (7 آزمون جدید، 14.897s)؛ [CI مرورگر 50220507831](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507831)، job 154886631706، 12 PASS fixture شامل لینک جدید (پیش‌پر سؤال بدون درخواست retrieval یا dispatch). [بستهٔ جدید source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50220507676/artifacts/17192567706) با دریافت ZIP و اعتبارسنجی SHA بیرونی `604934ab896480fd91804178290f72c3856bbffa11acd94cbdeb051e680313e3`، ZIP داخلی 190,404 bytes SHA256 `544aea7f56070e59d6bd1dcfce33229618ae23b50cfd5a1ff66374d1cc9600fe` و 71 فایل مطابق manifest؛ 5 فایل کد/JS اصلاح‌شده داخل بسته با بایت محلی برابر. این بستهٔ اصلاح‌شده با رگرسیون model-free و مرورگر fixture آزموده شد؛ نصب مدل واقعی قبلی روی eab4bdfe شاهد مستقل است، عمداً تکرار نشد. Gemini واقعی هنوز NOT_RUN، کیفیت Qwen FAIL 2/4. R4-04/R4-05 VERIFIED فنی؛ 0/8 پذیرش. ادامه ثبت‌شده Q05/G3 بازیابی کامل workspace Factory و اعتماد؛ API واقعی فقط با policy/کلید/ledger خصوصی معتبر در محیط مجاز. هیچ هزینه یا PDF تازه.


### Q05/G3 — بازیابی کامل workspace Factory و کنترل اعتماد
[گزارش](../reports/execution/2026-12-18_Q05_FACTORY_WORKSPACE_RESTORE_FA.md). مبنا `ed9b81167e1764fa72bb889b67e9688982dfc21b`؛ `backup-factory` و `restore-factory` در بسته، پین مستقل authorization جاری، امضا و policy، manifest و head هر پیکره، snapshot SQLite/WAL، حفظ اصل/مشتق/تمام revisionها/job/cache/version/chat، rebasing store، marker نهایی، قفل و مقصد تازه. 3/3 آزمون هدفمند Linux OK (3.199s)، دو راهنمای واقعی پروژه با encoder/generator و review آزمایشی، دو corpus، A+B→B، witness و history برابر، rollback retired رد و rollback مجاز پس از نسخه تازه موفق، ZIP/WAL، امضا/دستکاری/لینک و فایل ناشناخته رد. R3-05 VERIFIED فنی تک‌کاربره Linux؛ R3-04 PARTIAL (retention تاریخچه خصوصی نه purge)؛ G3 هنوز مرجع عملیاتی و چرخه مقیاس نماینده ندارد. 0/8 ACCEPTED، هزینه صفر، Gemini واقعی/مک/مقیاس NOT_RUN. **گام بعد:** نتیجه CI جدید را بخوان، Q06 قابلیت backup/restore از bundle نصب پاک و راهنمای عملیاتی و سپس G4 خطا/مالکیت/migration و cancel/retry چت؛ در صورت آماده شدن policy/ledger/کلید مجاز، آزمون API روی محصول با همان سؤال/شاهد؛ هیچ replay Qwen/PQuAD یا fetch مجدد بدون تغییر مؤثر.


### شاهد نهایی همین بسته
کد `48334cda00ad8f025ef0e86952bc5fcc47a35579` روی main و محتوای همه 9 فایل تغییرکرده با GitHub تطبیق یافت. [Model-free regression 50243622123](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622123) completed/success، job 154961860422، 201/201 OK (سه آزمون تازه هر سه OK، 16.176s). [Factory browser regression 50243622137](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622137) completed/success، job 154961860546، 12 PASS مرورگر Chromium واقعی روی fixture، artifact 17203255622. [بستهٔ ساخته‌شده source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50243622123/artifacts/17202961919) 190703 bytes بیرونی، SHA256 ثبت‌شده GitHub `613a813891579f676dd8a5ca5fc7a75901fc6d43a29ccb6372be6e452905d8e1`؛ دانلود/اعتبارسنجی مستقل ZIP در این نوبت انجام نشد. CI نصب dependency و ساخت بسته/آزمون بستهٔ واقعی موفق، سه آزمون جدید خارج از بسته از checkout؛ اجرای backup/restore از bundle در نصب پاک مستقل Q06 باقی است. هیچ dispatch دوباره یا replay مدل/API؛ 0/8 ACCEPTED؛ Q05/R3-05 VERIFIED فنی Linux با اعتماد fixture و نه مرجع مالک، G3 ناقص. گام بعد: Q06 قابلیت backup/restore از نصب پاک بسته پین‌شده، سپس شروط باقیمانده G4؛ API واقعی فقط با policy/کلید/ledger مجاز موجود. هزینه صفر.
