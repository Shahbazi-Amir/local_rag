# Q03 — ساخت دانش چندفرمتی، جدول بلند و delta/rebuild

مبنا `d7a48834cae69b4281be3ded5d509ff19b5ab0b7`، گزارش Q02 و چهار CI روی 6ad8a40 SUCCESS. بازخوانی چرخه 050: دو گروه اسناد واقعی پروژه (22/36 سند، 583/614 قطعه) و مقایسه E5 دلتا/rebuild قبلاً اجرا شد؛ تکرار آن کار نیست. F05/F07..F12 و K45/K47/K48 از ماتریس موجود، پیاده‌سازی فعلی knowledge_dense، knowledge_sparse، knowledge_hybrid، embedding_checkpoint و factory_jobs بازاستفاده شده‌اند؛ هیچ کد تازه از سه مرجع کپی نشد.

## تغییر محصول
جدول بلند قبلاً به‌صورت اتمیک و بدون truncation رد می‌شد. اکنون فقط اگر طول واقعی توکن E5 از سقف عبور کند، جدول Markdown معتبر به بازه‌های پیوسته شامل ردیف‌های کامل تقسیم می‌شود. سرستون و separator یک واحد، بدون تکرار مصنوعی؛ جدول کوتاه با ID قبلی باقی می‌ماند. offset واقعی، ID قطعه مشتق قطعی، متن عینی و bbox کل جدول حفظ می‌شود. ردیف بیش‌ازحد یا ساختار مبهم همچنان fail-closed. این bbox به معنی مختصات سلول یا ردیف نیست. فرمول/کد عمداً اتمیک باقی می‌ماند. سرستون در همه گروه‌ها تکرار نمی‌شود و رابطه معنایی عدد/واحد نیازمند ارزیابی است.

## آزمون تازه
workflow E5 موجود، دانلود فقط 9 فایل پین‌شده با بررسی MIT/سقف حجم و هش، سپس local-only flags. جایگزین smoke تکراری با مسیر دو پیکره تألیفی فیزیک و زیست، Markdown/CSV/TXT، جدول 99 ردیفی، تغییر سند، افزودن و حذف عضو، فعال‌سازی CAS، delta، full reencode مستقل از checkpoint، برابری manifest/vector/postings و رتبه Hybrid، کنترل slice و عدم اختلاط ID، بارگذاری مجدد Factory و مدل. پرسش‌های DEV ثابت 3 در هر پیکره، معیار top1 و source-level Recall@3؛ نه qrel مستقل انسانی و نه benchmark مقاله نماینده. زمان/RSS لینوکس ثبت می‌شود. تست واحد row span و failure، regression و مرورگر. فعلاً NOT_RUN؛ ابتدا CI همان SHA بررسی شود.
Q02 فرمول/سلول/OCR و Q03 reranker واقعی/Context/پیکره مقالات نماینده باز؛ R0-04/05/R1-05/06/R2-01..03 PARTIAL، G1/G2 باز. هزینه جدید API صفر. هیچ کار روی مک/مراجع انجام نشد.

## نتیجه واقعی CI
کد آزموده `96214d5306963d607561156b44c2f7e942fd863d`. [رگرسیون 49507317110](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49507317110)، job 152412715831: 79/79 OK، 2.466s؛ بسته source-only 137270 بایت، SHA256 d1ea0706751f334631de7224f26a9f58ba4bca68993b37865f04e794161740b5، [artifact 16863685169](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49507317110/artifacts/16863685169).
[مرورگر 49507317086](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49507317086)، job 152412715376، SUCCESS: دو journey واقعی، اصلاح موضعی و تأیید عدد، quote اصلاحی با bbox اصل، لغو/ادامه، index/generation fixture و history. artifact 16863465713.
[مدل واقعی 49507317105](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49507317105)، job 152412715239، SUCCESS: intfloat/multilingual-e5-small MIT، revision c007d7ef6fd86656326059b28395a7a03a7c5846، ۹ فایل hash-verified، 492795290 bytes، CPU runner استاندارد Ubuntu/Python 3.11 با flags آفلاین HF/Transformers در inference، نه air-gap سیستم. [رسید پایدار](2026-12-15_Q03_FACTORY_DELTA_RECEIPT.json) و [artifact 16863540703](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49507317105/artifacts/16863540703).

| پیکره تألیفی | قطعه نهایی | reuse / ورودی تازه | stage اولیه / stage دلتا (s) | full reencode (s) | max abs vector error |
|---|---:|---:|---:|---:|---:|
| فیزیک | 8 | 6 / 2 | 6.2655 / 0.1426 | 0.5934 | 1.006e-7 |
| زیست | 7 | 5 / 2 | 2.6094 / 0.4021 | 0.5615 | 6.333e-8 |

هر پیکره یک جدول ۹۹ ردیفی تقسیم‌شده دارد؛ اتصال مجدد قطعات با متن کامل sidecar دقیقاً برابر، هر ۱۵ locator با slice اصل/نسخه تبدیل‌شده تطبیق داده شد. manifest و chunkها و Sparse postings با full reencode برابر، رتبه Hybrid در ۶ پرسش و پس از بارگذاری مجدد Factory/DB و مدل برابر؛ هیچ ID مشترک بین دو پیکره. در هر سه بازو Dense/Sparse/Hybrid هر شش پرسش تألیفی source-level top1 و Recall@3 برابر 6/6 بود. این معیار در سطح سند و fixture است، نه داوری مستقل chunk/cell. full reencode روی prepared ثابت انجام شد، نه تکرار کل تبدیل/انتشار مستقل؛ زمان full reencode با stage شامل ذخیره/انتشار مستقیماً قابل مقایسه نیست. stage اولیه اول شامل بارگذاری مدل است. کل زمان 16.971s، peak RSS 1368256 KiB (حدود 1.30 GiB، شامل بارگذاری مجدد مدل). restart در سطح بازسازی شیء Factory، خواندن فایل‌ها و بارگذاری مجدد مدل داخل همان process؛ restart میزبان یا air-gap نیست.

### وضعیت و ادامه
جدول بلند از نظر قرارداد مهندسی مسیر عملیاتی دارد. یک ردیف بیش‌ازحد یا جدول مبهم همچنان رد می‌شود؛ header در همه قطعات تکرار نمی‌شود، bbox کل جدول و offset دقیق متن به‌معنی اثبات ارتباط عدد/واحد با سلول نیست. اندازه‌گیری relevance روی corpus مستقل مقاله، سؤال دقیق ردیف جدول، reranker واقعی و مسیر Context backend همچنان بازند؛ شواهد 050/025/026 و PQuAD موجود بازاستفاده شوند، نه تکرار کور. Q03 PARTIAL؛ R0-04/05/R1-04/05/06/R2-01..03 PARTIAL؛ G1/G2 و ۸ گیت باز. هزینه API تازه صفر؛ debit احتیاطی تاریخی 10420.80 IRR، قبض نهایی نامعلوم. هیچ تغییر مک/سه مرجع/Frozen V4 یا داده خصوصی. checkpoint مستندات پس از CI فقط docs را تغییر می‌دهد.
