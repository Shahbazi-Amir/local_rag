# Q02 — ابزار مقابله اصل صفحه در خود محصول
مبنا f3c5ca0b8c7c70965320f1f62ebaffb3f6fc43aa. نیاز واقعی دو مقاله: بازبینی عدد و جدول/فرمول از تصویر اصل؛ screenshot خارجی در دسترس نبود. قابلیت محلی جدید: انتخاب شماره صفحه، PNG از PDF hash-verified در subprocess با سقف 15s و 2000px/12MiB، منع غیر PDF/صفحه نامعتبر/کار همزمان، بدون ذخیره cache و مدل، CSP فقط img-src self. نمایش کنار متن و بخش‌های excluded و glyph در همان صفحه، شماره صفحه از progress واقعی، عدم ادعای نگاشت در اصلاح عمومی. تست واقعی PyMuPDF دو صفحه و هندسه بزرگ، مرورگر upload/review/نمایش دو صفحه، رد نامعتبر و cross-site و عدم تغییر revision/DB. CI NOT_RUN، API صفر. بازبینی مستقل 26 صفحه هنوز کامل نیست؛ G1 باز.

49550078274 SUCCESS 129/129؛ 49550078354 مرورگر تا تصویر و صفحه و محدودیت درست، سپس assertion Origin شکست: harness قدیمی make_server را بدون local_http_boundary واقعی registry_api.py اجرا می‌کرد. هر دو harness با همان wrapper محصول اصلاح شدند؛ هیچ کاهش کنترل یا تغییر سرور عملیاتی.

49550409800: سناریوی raster کامل PASS با wrapper واقعی، سپس فعال‌سازی فرم بومی /versions HTTP 403 (نقص محصول که harness قدیمی پوشش نمی‌داد). اصلاح در گزارش فرم محلی؛ UI تصویر و منع cross-site موفق بودند.

## نتیجه
[CI 49551082782](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49551082782) SUCCESS، تصویر واقعی PDF و sidecar صفحه خاص، رد درخواست نامعتبر/cross-site، اصل بدون تغییر. harness اولیه مرز امنیتی production را نداشت؛ اصلاح harness خطای واقعی فرم Origin را آشکار کرد؛ رفع در fc2919b. 131/131 regression 49551082896.
