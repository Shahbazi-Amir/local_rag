# Q02 / DF-01 — استخراج علمی محافظه‌کارانه (۱۵ دسامبر ۲۰۲۶)

## شاهد پیش‌نیاز Q01
روی `a9178a59a122f502d83f6f0705a623631f5bfa48`، [Run 49499266015](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499266015)، job 152385256941: ۶۷ تست، OK در ۰٫۶۸۳ ثانیه؛ [Run 49499266077](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499266077)، job 152385257509: هر دو journey PASS، Factory index terminal: staged publishing_draft None، چرخه واقعی مرورگر از لغو/ادامه تا Confirm، جست‌وجو، چت fixture و SQL. artifact 16859692020. encoder/generator ساختگی‌اند؛ مدل واقعی و کیفیت علمی چت از این تست نتیجه نمی‌شود.

## آزمایش واقعی سبک، محیط محاسباتی چت
Python 3.13.5، PyMuPDF 1.26.7، pdfplumber 0.11.9، pypdf 5.9.0، Tesseract 5.5.0 fas. PDF مصنوعی تولیدشده با Noto Sans Arabic نصب‌شده و متن مرجع «سلام جهان فارسی ۱۲۳ و دقت علمی ۴۲»، جدول ۳×۳ با 42 و 1.25 و فرمول E=mc^2 با superscript واقعی. تصویر صفحه فارسی با چشم بررسی شد. CER/WER پس از NFKC و فشرده‌سازی whitespace، نه تغییر اصل سند. کد هم‌ارز بازتولید: tests/scientific_probe.py؛ نیاز به font/deps محلی، بدون دانلود. نتیجه مشاهده‌شده:
| موتور | CER | WER | جدول | زمان همان probe (ms) |
|---|---:|---:|---|---:|
| PyMuPDF | 0 | 0 | 9/9 cell | 13.8 |
| pdfplumber | .7879 | 1 | 9/9 cell | 47.1 |
| pypdf | .8485 | 1 | ساختاری سنجیده نشد | 23.5 |
| Tesseract fas (رستر، PSM6) | 1 | 1 | سنجیده نشد | 109.7 |

PyMuPDF raw: «ﺳﻼم ﺟﻬﺎن ﻓﺎرﺳﯽ ۱۲۳\n و دﻗﺖ ﻋﻠﻤﯽ ۴۲»؛ pdfplumber normalized: «۴۲ یملع تقد و ۱۲۳ یسراف ناهج ملاس»؛ pypdf normalized: «۲۴ یملع تقد و ۳۲۱ یسراف ناهج ملاس». OCR خروجی خالی داد؛ علت در این نمونه قطعی نیست و اجرای تکراری انجام نشد. هر سه PDF parser در plain text فرمول E = mc2 دادند؛ PyMuPDF span صریح 2 با flags=5، origin y=198.8 در مقابل 202.8 و size=9.96 در مقابل 12 را حفظ کرده بود. زمان‌ها تک‌اجرا و صرفاً توصیفی، workload و RAM اندازه‌گیری نشدند. هیچ نمونه واقعی مقاله، چندستونی یا داوری مستقل این probe نیست؛ Test قفل‌شده باز نشد. نسخه محصول 1.26.4 در CI با تست جدا سنجیده می‌شود.

## انتخاب و پیاده‌سازی
- PyMuPDF موجود، انتخاب موقت native PDF متن و جدول؛ نسخه محصول پین‌شده حفظ شد. مقایسه مستقل PDFPlumber/pypdf فقط در محیط تحقیق، بدون افزودن وابستگی محصول.
- علمی ساختاری: scientific_conversion.py، parser df-native.v2. فرمول PDF فقط در زیرمجموعه سخت‌گیرانه توان با پرچم صریح هندسی بازسازی می‌شود؛ اصل متن/اسپن/صفحه/مختصات و روش ذخیره، بازبینی اجباری. کسر/ریشه/اندیس PDF پیچیده حل نشده. Office Math ساختار صریح محدود کسر/توان/اندیس/رادیکال را به LaTeX می‌برد؛ ناشناخته raw و نیاز به تصحیح، نه حدس. 
- جدول PDF: سلول خالی دارای geometry حفظ می‌شود. بلوک متن تکراری تنها با تطبیق دقیق شمار توکن و containment حذف از Markdown و در sidecar نگهداری می‌شود؛ همپوشانی مبهم نگه داشته و هشدار. نویسه unmapped/PUA نیاز به اصلاح قبل از تأیید دارد. UI منشأ فرمول و سلول‌ها را نمایش می‌دهد.
- Docling کاندیدای فرمول/جدول پیچیده، [مستند enrichment](https://docling-project.github.io/docling/usage/enrichments/) و [pipeline](https://docling-project.github.io/docling/reference/pipeline_options/). به مدل و منابع نیاز دارد؛ دانلود یا آزمون نکردیم، فارسی/Intel Mac/حقوق مدل هنوز احراز نشده. [PyMuPDF native text/table](https://pymupdf.readthedocs.io/en/latest/recipes-text.html)؛ [Tesseract fas](https://tesseract-ocr.github.io/tessdoc/Data-Files.html) فقط پشتیبانی زبان، نه شاهد کیفیت. حقوق PyMuPDF و بسته‌های مدل برای انتشار تجاری باید طبق مجوز upstream بررسی شوند.
- تست‌های واقعی fixture PDF دارای جدول و توان، DOCX دارای OMML واقعی و زیرساخت رگرسیون اضافه شد؛ در لحظه commit نتیجه جدید NOT_RUN. در صورت شکست CI از اولین خطا اصلاح کن. گیت G1 و R1-01/02/03/04 PARTIAL؛ Q02 هنوز فاقد نمونه پژوهشی نماینده و مرجع مستقل است. هزینه API تازه صفر؛ آخرین debit احتیاطی 10420.80 IRR، صورتحساب پنل تازه مشاهده نشده. فقط local_rag نوشته شده است.

### نتیجه CI اولیه
070505b: PDF/table/superscript PASS؛ DOCX یک نقص جداکننده LaTeX در Run 49499803224 (۷۰ تست) داشت. مرورگر Run 49499803283 هر دو مسیر PASS. [اصلاح و بسته](2026-12-15_DF01_DELIVERY_FA.md).
