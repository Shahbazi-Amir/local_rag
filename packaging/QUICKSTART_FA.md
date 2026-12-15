# بستهٔ اجرای مستقل هستهٔ snapshot روی macOS Intel

این پروفایل برای Python 3.11 روی macOS Intel پین شده است. bundle کد و lock را حمل می‌کند. wheel NumPy و artifactها خارج Git می‌مانند. ingestion با E5، OCR و تولید Qwen وابستگی‌های اختیاری جدا دارند.

۱. با python3 -B packaging/build_core.py --output <new.zip> بسته را بسازید و در مسیر تازه باز کنید.
۲. با python3 -m venv .venv محیط تازه ایجاد کنید.
۳. با .venv/bin/python -m pip --no-index --find-links <wheelhouse> --require-hashes -r packaging/core-macos-intel-py311.txt نصب کنید.
۴. packaging/smoke_core.py را با --artifacts <snapshot-folder> و --receipt <pin-json> تحت پروفایل deny network سیستم‌عامل اجرا کنید.

برای راه‌اندازی snapshot، registry_api.py --db <local-db> stage فایل‌های Dense و Sparse و revision و SHA آن‌ها را می‌پذیرد. serve به loopback وصل می‌شود. /api/v1/readiness وضعیت وجود نسخهٔ فعال و پیکربندی backendها را نشان می‌دهد. Stage به معنی تأیید انتشار نیست. SHAها از رسید مورد اعتماد گرفته شوند. وزن مدل، تاریخچه، فایل زبان OCR و دفتر آروان نباید همراه کد منتشر شوند.

پروفایل کامل با E5 و Qwen محلی روی محیط موجود شواهد ۰۴۴ تا ۰۴۷ دارد. نسخهٔ E5 و هش فایل‌های آن در docs/m00/e5-snapshot.sha256، مدل Qwen و SHA آن در docs/m00/MAC_ASSETS.md و آماده‌سازی OCR در گزارش ۰۴۲ ثبت شده‌اند. نصب تازهٔ پروفایل کامل و نقش سرور R6 جداگانه ارزیابی می‌شوند.
