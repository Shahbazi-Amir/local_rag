# Q04 — ممیزی منبع مستقل نامزد PersianQA و تثبیت split
۱۸ دسامبر ۲۰۲۶ | مبنای واقعی main: `c87c33fb72460611c85a819b49d24ef03a5598be`

## علت تغییر رویکرد
پس از شکست علمی مدل معنایی ثابت در holdout قبلی، کل 120 گروه Validation PQuAD مصرف/حذف شده‌اند. این بسته صرفاً ممیزی منبع تازه و ساخت مرجع نامزد است؛ هیچ replay، retune، inference یا ارزیابی دوباره PQuAD صورت نگرفت. PQuAD فقط برای رد هم‌پوشانی متن و سؤال خوانده شد. معیار پذیرش قبلی بدون تغییر باقی است.

## منشأ و حدود حقوق
- [مخزن ناشر و README در revision ثابت](https://github.com/sajjjadayobi/PersianQA/tree/ba4806eb7894b1e78e214e16e7e717840c129450) داده جمع‌سپاری فارسی و روش دانلود/استفاده را معرفی کرده؛ [README داده](https://github.com/sajjjadayobi/PersianQA/blob/ba4806eb7894b1e78e214e16e7e717840c129450/dataset/README.md) نیز بررسی شد. GitHub مجوز ریشه GPL-3.0 گزارش می‌کند؛ [LICENSE](https://github.com/sajjjadayobi/PersianQA/blob/ba4806eb7894b1e78e214e16e7e717840c129450/LICENSE)، blob `f288702d2fa16d3cdf0035b15a9fcbc552cd88e7`. README ریشه `8941865e873862c5907cc13e4b4300838f7162ea`؛ README داده `fec2bbf367e7f8f9c05d6d353cfd33ac3ce9ba9e`.
- مجوز مستقل ویژه corpus/زنجیره انتساب متن‌های ویکی‌پدیا احراز نشده؛ بنابراین بررسی خصوصی منبع منتشرشده، نه اثبات مجوز بازنشر، توزیع یا مصرف تولیدی. هیچ متن، سؤال، پاسخ یا کد ناشر وارد Git/artifact نمی‌شود. مجوز و provenance مدل آینده باید جداگانه بررسی شوند.
- فقط فایل رسمی train به‌صورت read-only از connector در فضای خصوصی دریافت شد: 5,269,074 bytes، Git blob `3a2554fe104bc536efae0571ac408a3a75e28e61` و SHA256 `bc46d666925a9bf3956f2330c06a069e7311e523feac22905191fa3d61bf4b48` مطابق pin. فایل رسمی test دانلود نشد؛ PQuAD Train/Test هم در این اجرا خوانده نشدند. هیچ دانلود وزن، API پولی یا اجرای دستگاه مالک انجام نشد.

## آزمایش واقعی
کد `tests/q04_persianqa_audit.py` فقط stdlib است. مقایسه با نسخه پین‌شده PQuAD Validation (120 مقاله، 1,103 پاراگراف و 7,976 سؤال؛ بدون خواندن label آن) با نرمال‌سازی NFKC، حروف/ارقام فارسی و فاصله، عنوان یکسان، متن نرمال‌شده یکسان، و 5-gram واژه (حداقل 12 مشترک و containment>=0.6 یا Jaccard>=0.3). گروه‌های عنوان یکسان یا متن هم‌پوشان در PersianQA به‌صورت مؤلفه متصل ادغام و هر مؤلفه آلوده کاملاً حذف شد. سؤال نرمال‌شده برابر PQuAD یا تکراری در منبع نیز حذف شد. داده تهی/نامعتبر سؤال حذف شد، ID تکراری fail-closed. اولین اجرا به دلیل یک سؤال نرمال‌شده تهی متوقف شد؛ اصلاح فقط حذف صریح همان نوع داده بدون تغییر معیار overlap.

| شاخص | نتیجه |
|---|---:|
| مقاله/پاراگراف اولیه | 901 / 901 |
| سؤال اولیه | 9,008 |
| عنوان نرمال‌شده / مؤلفه گروه | 898 / 894 |
| گروه حذف‌شده با عنوان یا context PQuAD | 23 |
| سؤال حذف‌شده به‌علت گروه آلوده | 239 |
| سؤال برابر PQuAD (بعد از حذف گروه) | 2 |
| سؤال تکراری در PersianQA (بعد از حذف‌های قبل) | 39 |
| سؤال نرمال‌شده تهی | 1 |
| **کل سؤال باقی‌مانده** | **8,727** |
| calibration (16 گروه) | 160 |
| holdout (16 گروه) | 159 |
| reserve (838 گروه) | 8,408 |

19 گروه با عنوان و 19 با context نزدیک PQuAD تطبیق داشتند (شمارش غیرانحصاری)؛ 1 متن دقیق و 4 متن نزدیک به متن پیشین درون PersianQA شناسایی و ادغام شدند. ممیزی فقط lexical است؛ عدم هم‌پوشانی معنایی یا با داده آموزشی مدل/تمام PQuAD را ثابت نمی‌کند.

عضویت بر اساس hash قطعی عنوان/متن/ID/سؤال بدون خواندن gold تعیین شد؛ SHA256 عضویت `3d7eb7a6cef1d53ace50ebd8029a0faefe4866f97694e106fa311f6896dd83fb`. سپس برچسب‌های calibration بررسی شد: 112 مثبت با بازه دقیق متن و 48 منفی با gold خالی؛ 0 برچسب ناسازگار در calibration. goldهای holdout و reserve توسط کد خوانده/ارزیابی نشدند (فایل JSON یکپارچه است و در حافظه parse شد). آزمون مدل هنوز NOT_RUN؛ این نتیجه سلامت مرجع calibration و split است، نه کیفیت پاسخ یا پذیرش محصول.

## بازتولید و بررسی
```bash
PYTHONPATH=tests python -B -m unittest discover -s tests -p 'test_q04_persianqa_audit.py' -v
python -B tests/q04_persianqa_audit.py --source .work/persianqa/train.json --prior .work/pquad-source/validation.json --output docs/reports/execution/2026-12-18_Q04_PERSIANQA_AUDIT_RECEIPT.json
```
اجرای واقعی Python 3.12: 8/8 آزمون هدفمند OK؛ شامل pin، نرمال‌سازی، حذف مؤلفه آلوده و سؤال تکراری، جلوگیری از split گروه مشترک، ممنوعیت دسترسی gold هنگام freeze، offset/امتناع و fail-closed. [رسید واقعی metadata-only](2026-12-18_Q04_PERSIANQA_AUDIT_RECEIPT.json). workspace shard بدون clone واقعی: ثبت از GitHub با CAS، نه ادعای git shell sync. CI پوششی جدید هنگام ثبت NOT_RUN؛ اجرای مجدد دستی آزمون‌های موفق قبلی انجام نشد.

## وضعیت و ادامه
R2-04..07 PARTIAL؛ Q08 بدون PDF جدید A65/B100، 1762 NOT_REVIEWED؛ 0/8 گیت؛ API صفر. مرجع PersianQA صرفاً نامزد ممیزی‌شده خصوصی؛ مجوز بازنشر و استقلال از آموزش مدل حل نشده‌اند. گام بعد: نتیجه CI همین push را بخوان؛ سپس preflight یک رویکرد واقعاً متفاوت فارسیِ no-answer با provenance مستقل و مجوز/pin/سقف محاسباتی معلوم (یا روش train از گروه‌های reserve با split مستقل و بدون دسترسی holdout)، freeze دقیق پیش از inference/label holdout. قبل از استفاده مدل یا corpus در محصول، حقوق و آلودگی آموزش را جداگانه مستند کن. اگر preflight مستقل ناموفق بود، بدون تکرار شکست PQuAD به بسته مستقل Q06/Q07 برو. پذیرش رسمی فقط مالک.


### شاهد نهایی CI همین بسته
کد `2e8c6e238ecd7984a59a93fcca42cbbb787d1b8b`؛ main و محتوای هر 7 فایل با GitHub تطبیق یافت. [Model-free regression 50216666500](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50216666500) completed/success، job 154873968308، 191/191 OK (8 آزمون جدید، 14.392s مجموع)، artifact 17189909957. [Factory browser regression 50216666568](https://github.com/Shahbazi-Amir/local_rag/actions/runs/50216666568) completed/success، job 154873968289، 12 PASS مرورگر Chromium واقعی روی fixture، artifact 17191921215. هر دو خودکار در push، بدون dispatch مجدد یا replay مدل/مرجع. نتیجه فقط سلامت مهندسی؛ gate علمی و حقوق بازنشر هنوز احراز نشده‌اند. نقطه ادامه: preflight روش فارسی مستقلِ no-answer یا آموزش فقط از reserve با تفکیک و حفظ holdout، نه تکرار PQuAD؛ در صورت انسداد به Q06/Q07 مستقل. هیچ پذیرش رسمی، API پولی، مدل اجراشده یا PDF جدید.
