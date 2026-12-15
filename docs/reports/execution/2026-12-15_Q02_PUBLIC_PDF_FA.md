# Q02 — مقایسه مستقل PDF مقاله واقعی فارسی

مبنا `e987cc525a6ec82b925d9c2ec6bcc9984198d4b2`، ۷۵ تست و دو Chromium PASS. [گزارش اصلاح v4](2026-12-15_Q02_LAYOUT_QC_FA.md).
منبع انتخاب‌شده پیش از اجرا: Davtalab Esmaeili و همکاران، Medical Journal of Tabriz University of Medical Sciences، 2026;48(2):166–175، DOI 10.34172/mj.026.35318. صفحه فارسی ناشر https://mj.tbzmed.ac.ir/fa/Article/mj-35318 و PDF https://mj.tbzmed.ac.ir/PDF/mj-48-166.pdf هر دو مجوز CC BY 4.0 اعلام کرده‌اند. صفحه چهار PDF حاوی چکیده فارسی است. چکیده HTML مستقل از خروجی extractor به عنوان مرجع serialization، نه داوری انسانی. هیچ متن یا PDF/HTML/XML منبع در Git یا artifact منتشر نمی‌شود؛ فقط SHA، نسخه و آمار. PDF حداکثر 20 MiB، 30 صفحه؛ HTTPS و host ثابت، بدون کلید یا API مولد. 
آزمون tests/q02_public_pdf_benchmark.py: صفحه ۴ از قبل ثابت؛ CER/WER روی بهترین بازه پیوسته واژگانی در همین صفحه، شمار همه واژه‌های مرجع و توکن عددی، PyMuPDF native، Factory v4 قبل/بعد پیشنهاد، pdfplumber و pypdf. زمان و peak RSS لینوکس. locator تمام بلوک‌های دارای مختصات کنترل؛ XML در صورت دسترسی فقط موجودی جدول/فرمول تا mapping مستقل. هیچ ادعای CER کل مقاله، دقت سلول/فرمول، یا پذیرش محصول از این probe نتیجه نمی‌شود. آزمون تازه NOT_RUN. در صورت عدم دسترسی ناشر یا مرز نامطمئن مرجع، FAIL/BLOCKED صریح؛ منبع/نتیجه جایگزین حدسی ممنوع. PDF/HTML به دلیل DNS محیط shell مستقیم قابل دریافت نبودند؛ workflow محدود برای آزمون واقعی در runner استاندارد فعال شد. R0-03/R1-01..04 PARTIAL؛ G1 باز. هزینه API تازه صفر.

## نتیجه واقعی CI — ۱۵ دسامبر ۲۰۲۶
کد آزموده‌شده: `a222cab65e914dc1c4a955cbff8e9df0eb221c53`. [Run 49503724552](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503724552)، job 152400403215، SUCCESS (اجرای اندازه‌گیری، نه پذیرش کیفیت). [رسید JSON فقط آمار](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503724552/artifacts/16861881196)، SHA256 آرشیو artifact: befcab8656f706d7a78210fb5b2a5413247eff7769c5b069127aeda395c2ff4c. PDF: 706228 بایت، ۱۰ صفحه، SHA256 4972ee0de8c494188dfd88ca564a12f7bd9fe49d55021c59487b59e0fa3aae4f. HTML SHA256 be45546df053db382ada8a3edaa10f894c49668a89b4da7b5f5616ec24e0812e؛ متن مرجع نرمال‌شده SHA256 5d8d5edeb983bca8f8b043b7974ab922e700363da3bfffbe365477633943dea1، ۱۷۸۹ نویسه، ۳۰۳ واژه، ۳۲ توکن عددی. نسخه‌ها: PyMuPDF 1.26.4، pdfplumber 0.11.9، pypdf 5.9.0، BeautifulSoup 4.13.4. Python 3.11.18، Linux.

| روش | CER بازه هم‌تراز | WER کمینه بازه پیوسته | تطابق multiset اعداد | توالی دقیق |
|---|---:|---:|---:|---|
| PyMuPDF native | 13.8066% | 55.1155% | 32/32 (32 یافته) | FAIL |
| Factory v4 native/proposal | 13.8066% | 55.1155% | 32/32 (32 یافته) | FAIL |
| pdfplumber | 74.0637% | 95.7096% | 27/32 (38 یافته) | FAIL |
| pypdf | 6.4282% | 24.4224% | 32/32 (32 یافته) | FAIL |

Factory: ۳۸۷ بلوک، ۳۸۷ locator داخل حدود صفحه، ۲ بلوک جدول، صفر نامزد فرمول و ترتیب جایگزین، صفر excluded_parts. وضعیت review_required با هشدارهای layout/formula، table overlap و unmapped glyphs. عدم پیشنهاد ترتیب، به معنی ترتیب صحیح نیست. XML با ValueError به BLOCKED_OR_UNVERIFIED رسید؛ علت دقیق از رسید قابل تعیین نیست. دقت معنایی اعداد/سلول، دقت فرمول و ترتیب تمام صفحات NOT_MEASURED؛ تطابق multiset جایگزین حفظ ارتباط عدد با ادعا نیست. زمان کل 13.349s، Factory 5.893s، peak RSS کل benchmark 124220 KiB؛ نه benchmark Mac. هیچ هزینه API تازه، هیچ محتوای مقاله در Git/artifact منتشر نشد.

[Run 49503724512](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503724512) job 152400403473: 75/75 OK در 2.760s؛ [Run 49503724439](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503724439) job 152400403441: هر دو سناریوی Chromium PASS. [بسته source-only](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49503724512/artifacts/16861182211) SHA256 داخلی 37377d0d129526a7b7a35bfffaebc2dec78ab53001e190aa81f39fde1f9fb798.

### تصمیم و ادامه
این نمونه DEV تشخیصی است، نه holdout و نه داوری انسانی. pypdf در این نمونه CER/WER کمتر دارد، ولی بدون اثبات نگاشت قابل استناد به بلوک/مختصات، جایگزین Factory یا شاهد قطعی نمی‌شود. موتور فعلی و review_required حفظ می‌شوند. Q02 هنوز PARTIAL: آزمون روی چند منبع مستقل مجاز، مرجع مستقل سلول/فرمول و ترتیب چندستونی واقعی، و تحلیل خطای متن/عدد لازم است. پیش از هر بهینه‌سازی داده جداگانه برای ارزیابی انتخاب شود؛ نمونه حاضر به‌عنوان معیار پذیرش تکرار نشود. R0-03/R1-01..04 PARTIAL؛ G1 و تمام گیت‌ها باز. Q03 مستقل از بخش‌های نیازمند داور در ترتیب صف قابل بررسی است.
