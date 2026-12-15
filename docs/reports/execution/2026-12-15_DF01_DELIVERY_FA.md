# DF-01 — اصلاح علمی و بسته مستقل پایلوت

مبنا: `070505b1d2354e28b6725e8bdc30cf35bfc968ae`. نتیجه واقعی CI: [رگرسیون 49499803224](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499803224)، job 152387076443، ۷۰ تست با یک شکست در DOCX؛ کسر/توان صحیح ولی جداکننده LaTeX یک دلار به‌جای دو دلار بود. اصلاح جداکننده انجام شد. تست PDF واقعی/جدول/توان و سایر تست‌ها موفق بودند. [مرورگر 49499803283](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49499803283)، job 152387077302، هر دو journey PASS و artifact 16859163503. ساخت staged، Confirm، شواهد BM25 و چت/تاریخچه با fixture تأیید شد.

## تغییرات محصول و تحویل
- صفحه چت بدون مدل پاسخ اکنون مسیر روشن جست‌وجوی شواهد محلی دارد؛ ساخت دانش بدون E5 در UI غیرفعال است.
- workspace نامرتبط پیش از گرفتن lock رد می‌شود.
- راهنمای فارسی بسته، اجرای مستقل model-free و گزینه‌های E5/GGUF، بدون اتصال API محیط، افزوده شد.
- CI بسته source-only قابل دانلود تولید می‌کند. تست مستقل، بسته را دوبار می‌سازد، هش تک‌تک فایل‌ها را می‌سنجد، در پوشه تازه باز می‌کند، CLI واقعی را راه‌اندازی و از HTTP ورود/تبدیل/دانلود Markdown، عدم load مدل/DB و رد workspace نامرتبط را آزمایش می‌کند.

نتیجه اجرای تغییرات این commit باید از CI همان SHA خوانده شود؛ در زمان ثبت این گزارش NOT_RUN است. مدل واقعی ابری، کیفیت علمی نمونه‌های نماینده، OCR کامل، فرمول پیچیده و آزمون نهایی سخت‌افزار هنوز احراز نشده‌اند. مدل‌های fixture جایگزین مدل واقعی نیستند. هیچ پذیرش مالک یا گیت جدید ثبت نشد. هزینه API تازه صفر. وضعیت مرکزی حفظ شد؛ دسترسی GitHub از connector با کنترل SHA، بدون force push.

## شاهد قطعی بسته
SHA `982836d62dba58cc127a8533226ec767a6e6330d`: [رگرسیون 49500591427](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49500591427)، job 152389739803، ۷۱ تست OK در 2.218s؛ DOCX و اجرای واقعی از ZIP تازه PASS. بسته 128925 بایت، SHA256 3f5652ef5dee2320cde87e13d5ded313dca3ad455e235a6de385c526f275fdb8؛ [artifact 16858979511](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49500591427/artifacts/16858979511). [مرورگر 49500591528](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49500591528)، job 152389739918، هر دو journey PASS؛ [artifact 16859877444](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49500591528/artifacts/16859877444).

## بسته به‌روزشده
`b26523fbc0573ae1ff367f590fee30a23431e34b`، هر سه Run 49501049768/49501049484/49501049409 SUCCESS. [بسته نهایی کد](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49501049768/artifacts/16859996587)، 129419 بایت، SHA256 0eac920453edf0de4adde1608419119d0ce0bad9800c10e9f87f9a97b093705a. راهنما در packaging/FACTORY_PILOT_FA.md. [جزئیات اجرای مدل واقعی](2026-12-15_DF01_E5_CLOUD_FA.md). این بسته weights/deps ندارد. چت مولد واقعی در این SHA و پذیرش سخت‌افزار هنوز احراز نشده‌اند.
