# DF-01 — بسته ابری مرورگر، ۱۵ دسامبر ۲۰۲۶

مبنا: `f631bfa8ce28ffc462cdf0df6cc525c852418905`.
[اجرای CI مبنا](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49496027099)، job 152374150355: بررسی لاگ واقعی، ۶۶ تست در ۰٫۶۹۵ ثانیه، OK؛ Python 3.11.18، Node 24.22.3. scope مدل‌-آزاد است؛ پذیرش محصول نیست.

بسته جدید: workflow جداگانه headless Chromium و آزمون مسیر واقعی Factory HTTP/worker روی داده کاملاً مصنوعی و موقت. آزمون شامل ZIP معتبر و خراب، PDF دو صفحه‌ای متن‌دار/بدون متن، Markdown فرمول و جدول، refresh، دانلود و تطبیق byte/hash، بازبینی و کنترل token، و عدم ایجاد registry/index و load مدل است. تصویرهای fixture در artifact کوتاه‌مدت ذخیره می‌شوند. اجرای جدید در لحظه ثبت این Commit هنوز مشاهده نشده (NOT_RUN). از نتیجه CI مبنا برای ادعای موفقیت آن استفاده نشود.

محیط shell چت در git ls-remote با خطای DNS مواجه شد؛ هیچ checkout محلی وجود ندارد. نوشتن مستقیم فقط با API GitHub روی local_rag و کنترل expected SHA بدون force انجام می‌شود. هیچ API پولی، مدل واقعی، داده مالک، سرور عملیاتی یا مخزن مرجع تغییر نکرد. هزینه جدید API صفر. انتخاب Chromium و fixture مصنوعی تصمیم فنی اجرایی است. همچنان ساخت index واقعی، cancel/retry/restart مرورگری، چت نسخه پین‌شده، صحت علمی PDF و OCR، نصب نهایی مک و پذیرش بازند.

ادامه: نتیجه job جدید را روی SHA دقیق بخوان؛ شکست را از لاگ اصلاح کن؛ سپس مسیر model-free cancel/retry و شواهد علمی و build/confirm را پیش ببر. هیچ Gate بسته نشد.

نتیجه نخست: Run 49496840293، job 152376893159، شکست در نصب Playwright: ubuntu-latest به Ubuntu 26.04 نگاشت شد که نسخه پین‌شده Playwright پشتیبانی نمی‌کند؛ journey اجرا نشد. Run 49496840936 مدل‌-آزاد موفق بود. runner مرورگر به ubuntu-24.04 پین شد؛ اجرای تازه باید جداگانه بررسی شود.
