# بستهٔ اجرای مستقل هستهٔ snapshot روی macOS Intel

این پروفایل برای Python 3.11 روی macOS Intel پین شده است. bundle کد و lock را حمل می‌کند. wheel NumPy و artifactها خارج Git می‌مانند. ingestion با E5، OCR و تولید Qwen وابستگی‌های اختیاری جدا دارند.

۱. با python3 -B packaging/build_core.py --output <new.zip> بسته را بسازید و در مسیر تازه باز کنید.
۲. با python3 -m venv .venv محیط تازه ایجاد کنید.
۳. با .venv/bin/python -m pip --no-index --find-links <wheelhouse> --require-hashes -r packaging/core-macos-intel-py311.txt نصب کنید.
۴. packaging/smoke_core.py را با --artifacts <snapshot-folder> و --receipt <pin-json> تحت پروفایل deny network سیستم‌عامل اجرا کنید.

برای راه‌اندازی snapshot، registry_api.py --db <local-db> stage فایل‌های Dense و Sparse و revision و SHA آن‌ها را می‌پذیرد. serve به loopback وصل می‌شود. /api/v1/readiness وضعیت وجود نسخهٔ فعال و پیکربندی backendها را نشان می‌دهد. Stage به معنی تأیید انتشار نیست. SHAها از رسید مورد اعتماد گرفته شوند. وزن مدل، تاریخچه، فایل زبان OCR و دفتر آروان نباید همراه کد منتشر شوند.

پروفایل کامل با E5 و Qwen محلی روی محیط موجود شواهد ۰۴۴ تا ۰۴۷ دارد. نسخهٔ E5 و هش فایل‌های آن در docs/m00/e5-snapshot.sha256، مدل Qwen و SHA آن در docs/m00/MAC_ASSETS.md و آماده‌سازی OCR در گزارش ۰۴۲ ثبت شده‌اند. نصب تازهٔ پروفایل کامل و نقش سرور R6 جداگانه ارزیابی می‌شوند.

## نصب کامل Intel Mac با wheelhouse و مدل‌های پین‌شده

برای نصب کامل، در مرحلهٔ ۳ از `packaging/full-macos-intel-py311.txt` استفاده کنید. lock شامل wheel بومی `llama-cpp-python` نسخهٔ ۰٫۲٫۹۰ برای macOS 12 Intel است و SHA آن را کنترل می‌کند. wheelها و مدل‌ها جدا نگه داشته شوند. در مسیر `ocr-runtime` با cache معتبر npm، `npm ci --offline --ignore-scripts --no-audit` را اجرا کنید. فایل زبان و وزن‌ها با `packaging/model-manifest.json` و `docs/m00/e5-snapshot.sha256` تطبیق داده می‌شوند. سپس `packaging/smoke_full.py` را با `--e5`، `--gguf` و `--ocr-runtime` در محیطی که شبکهٔ payload مسدود است اجرا کنید. سرپرست سبک را بیرون از سیاست مسدودکنندهٔ شبکه برای ثبت CPU/RSS نگه دارید.

## پیکربندی Gemini در نصب تازه

`.env.example` الگوی کلید محلی، نام مدل و URL است. `.env` را فقط در مسیر نصب خصوصی بسازید. `LOCAL_RAG_ARVAN_POLICY` و `LOCAL_RAG_ARVAN_POLICY_SHA` به سیاست بررسی‌شده اشاره می‌کنند. در نصب مستقل، `LOCAL_RAG_ARVAN_LEDGER` را به همان فایل موجود دفتر تجمعی پروژه تنظیم کنید تا canary و سابقهٔ هزینه حفظ شوند. دفتر را reset یا برای اجرای موازی کپی نکنید. `smoke_core.py` با `--arvan-policy`، `--arvan-policy-sha` و `--arvan-ledger` می‌تواند بارگذاری پیکربندی را در محیط بدون شبکه احراز کند. تولید پاسخ Gemini به شبکه نیاز دارد.

برای بازیابی مورد اعتماد، API `release_trust.verified_restore_source` سند مستقل active-restore-authorization.v1 با امضای OpenSSH در namespace `local-rag-restore-v1` و پین‌های corpus/active/manifest/retirement/identity و review انتشار جداگانه را می‌پذیرد. پین جاری و signer policy باید از مرجع مستقل گرفته شوند؛ پین استخراج‌شده از backup اعتماد مستقل نیست. کلید و پذیرش واقعی مالک هنوز لازم‌اند.

پروفایل قابل انتقال Linux مدل‌-آزاد: `packaging/factory-linux-py311.txt` پنج نسخه صریح دارد. CI در q06-offline-factory ابتدا wheelهای باینری را می‌گیرد و SHA ثبت می‌کند؛ سپس نصب تازه در network namespace فقط loopback با `--no-index --require-hashes --no-deps` و `pip check` و آزمون بسته واقعی اجرا می‌شود. هش‌ها رسید دریافت‌اند، نه مرجع تأیید مستقل. این پروفایل جایگزین lock macOS Intel یا آزمون کامل مدل‌ها نیست.

مسیر آزمایشی کامل Linux CPU: workflow q06-full-offline از index جدا برای Torch CPU 2.5.1+cpu و llama-cpp 0.3.29 و نسخه‌های صریح full-linux-py311.txt استفاده می‌کند. ابتدا دریافت و receipt و سپس نصب تازه از wheelhouse در namespace فقط loopback؛ E5 و Qwen پین‌شده، HTTP Factory و history واقعی. آزمون جدید هنوز نتیجه ندارد؛ فایل OCR و reranker در این پروفایل نصب نمی‌شوند؛ wheel/model بازتوزیع نمی‌شوند.

## پیش‌بررسی یک نوبت Mac هدف

روی checkout متفاوت یا محیط موجود نصب نکنید. ZIP source-only را با SHA کل آرشیو از شاهد CI همان commit تطبیق دهید و در پوشه تازه باز کنید. SHA فایل SOURCE_SHA256.json را از آرشیو مورد اعتماد ثبت کنید؛ پین را از فایل مشکوک دوباره تولید نکنید. بعد از آماده بودن wheelhouse و runtime OCR طبق lock قبلی، با Python سیستم 3.11 و مسیرهای واقعی خواندنی:

```bash
python3 -B packaging/mac_target_preflight.py \
  --wheelhouse /path/to/wheels --e5 /path/to/pinned/revision \
  --gguf /path/to/pinned.gguf --ocr-runtime /path/to/ocr-runtime \
  --source-manifest-sha PIN_FROM_TRUSTED_BUNDLE \
  --receipt /path/to/new-receipts/mac-preflight.json
```

این فقط کنترل ورودی است؛ PASS نصب نیست. در پوشه تازه venv بسازید، با --no-index --only-binary=:all: --require-hashes از lock کامل نصب و pip check کنید. آزمون smoke_full.py در deny-network سیستم‌عامل، سپس smoke_factory_local.py در محیط فقط loopback با منع اتصال خارجی مستقل، تحت محدودیت سبک. آزمون دوم در محیط فاقد اثبات منع egress به عنوان air-gap ثبت نشود. TTFT، نرخ توکن، p50/p95، RSS، Swap، حرارت و UI روی مک واقعی هنوز لازم‌اند. فایل‌های خصوصی، مرجع‌ها و دفتر هزینه تغییر نکنند.
