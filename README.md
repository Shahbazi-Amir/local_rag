# local_rag

پایلوت محلی M00 برای TXT فارسی. مسیر اجرا متن را برای embedding نرمال می‌کند، با E5 و NumPy شاهد بازیابی می‌کند و از Qwen2 محلی برای انتخاب شاهد یا اعلام نبود شاهد استفاده می‌کند. متن پاسخ عیناً از قطعهٔ منتخب می‌آید. استناد، نام و SHA-256 فایل، شمارهٔ خط و محدودهٔ کاراکتر در متن اصلی را برمی‌گرداند.

## اجرا با دارایی‌های موجود

Python 3.11 با بسته‌های موجود میزبان و snapshot محلی multilingual-e5-small لازم است. برای تولید، Qwen2-1.5B Instruct GGUF و llama-cpp-python سازگار با میزبان لازم‌اند. در مک ممیزی‌شده، wheel بومی llama-cpp-python و wheel خالص Python مربوط به diskcache از کش موجود به مسیر ignored زیر باز شدند. مسیرهای دو wheel را به‌عنوان ورودی تعیین کنید.

```bash
python3 -m zipfile -e "$LLAMA_WHEEL" .m00-runtime/deps
python3 -m zipfile -e "$DISKCACHE_WHEEL" .m00-runtime/deps
export PYTHONPATH="$PWD/.m00-runtime/deps${PYTHONPATH:+:$PYTHONPATH}"
export E5_SNAPSHOT="$HOME/.cache/huggingface/hub/models--intfloat--multilingual-e5-small/snapshots/c007d7ef6fd86656326059b28395a7a03a7c5846"
export QWEN_GGUF="../Kavir_RAG/data/models/qwen2-1_5b-instruct-q4_k_m.gguf"

sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  python3 -B local_rag.py --e5 "$E5_SNAPSHOT" --gguf "$QWEN_GGUF" \
  --question 'کتابخانهٔ خیالی سرو چه روز و ساعتی باز می‌شود؟' fixtures/m00/*.txt
```

برای اجرای فقط embedding و بازیابی، گزینهٔ `--gguf "$QWEN_GGUF"` را با `--retrieve-only` جایگزین کنید. خروجی این حالت وضعیت `retrieval_only` دارد. ورودی‌ها فایل TXT با UTF-8 و نام‌های یکتا هستند. offsetها کاراکتری، صفرمبنا و بازه‌ها نیمه‌بازند.

## بازاجرای آزمون

```bash
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  python3 -B tests/check_m00.py --e5 "$E5_SNAPSHOT" --gguf "$QWEN_GGUF"
```

آزمون ابتدا رد اتصال loopback را کنترل می‌کند. سپس در دو فرایند مستقل، صحت پاسخ و استناد، رفتار بی‌شاهد و برابری بایتی خروجی JSON را می‌سنجد. برای سنجش زمان و RSS از `/usr/bin/time -lp` استفاده می‌کند. تنظیمات offline کتابخانه‌ها هم داخل CLI اعمال می‌شوند. اجرای CLI بدون پروفایل سطح سیستم همان شاهد قطع شبکه را فراهم نمی‌کند.

## ذخیره و بازیابی ایندکس Dense

`save_dense_snapshot(index, path)` از ماژول `knowledge_snapshot` یک فایل ZIP نسخه‌دار منتشر می‌کند و SHA-256 کل فایل را برمی‌گرداند. پوشهٔ مقصد باید از قبل وجود داشته باشد. برای هر نسخه مسیر تازه‌ای در `.m00-runtime` انتخاب کنید و SHA بازگشتی را به‌عنوان checkpoint نگه دارید. snapshot متن قطعات و بردارها را هم دربر دارد و باید بیرون Git بماند.

`load_dense_snapshot(path, model_revision, expected_sha256)` فایل را با SHA ثبت‌شده و revision مورد انتظار باز می‌کند. خروجی برای جست‌وجو و به‌عنوان `previous` در `build_dense_index` قابل استفاده است. برای آزمون رفت‌وبرگشت، بدون اجرای تولید GGUF:

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 \
  python3 -B tests/check_r1_dense_snapshot.py --e5 "$E5_SNAPSHOT"
```

## ادامهٔ ساخت embedding و بازیابی Sparse

برای ساخت TXT با قابلیت ادامه پس از وقفه، مسیر پایگاه محلی را به صورت
`build_dense_index(..., checkpoint=Path(".m00-runtime/embedding.sqlite3"), batch_size=32)`
بدهید. batch کامل در تراکنش مستقل ذخیره می‌شود. برای ادامه، همان پیکره، revision، ترتیب ورودی رمزگذار و اندازهٔ batch را به کار ببرید. فایل checkpoint و snapshotها در مسیر محلی ignored قرار می‌گیرند.

`build_sparse_index(dense, previous=previous_sparse)` از همان manifest و locatorهای Dense استفاده می‌کند. در به‌روزرسانی، شمارش واژهٔ قطعه‌های مشترک بازاستفاده می‌شود و posting و آمار BM25 برای عضویت جدید ساخته می‌شوند. `save_sparse_index` هش فایل را برمی‌گرداند و `load_sparse_index(dense, path, expected_sha256)` پیش از بازیابی، فایل و SHA عضویت Dense را تطبیق می‌دهد.

برای بررسی قطع فرایند، ادامهٔ embedding و تطبیق Dense/Sparse روی fixtureهای DEV با checkpoint محلی ۰۱۴، مسیر تازه‌ای برای خروجی انتخاب کنید:

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 \
  python3 -B tests/check_r1_index_resume.py --e5 "$E5_SNAPSHOT" \
  --output .m00-runtime/r1-015
```

## بازیابی Hybrid و ارزیابی DEV

`HybridIndex(dense, sparse)` ایندکس‌های هم‌عضویت را با Reciprocal Rank Fusion ترکیب می‌کند. `candidate_k` سقف نامزد هر بازو و `top_k` سقف خروجی نهایی است. ادغام بر پایهٔ رتبه انجام می‌شود و در امتیاز برابر، شناسهٔ قطعه ترتیب را تعیین می‌کند.

ارزیابی زیر snapshotهای پین‌شدهٔ چرخهٔ ۰۱۵ و qrels مصنوعی DEV را می‌خواند. embedding سند دوباره ساخته نمی‌شود. گزارش JSON شامل رتبه، locator، امتیاز، معیارهای رتبه و زمان هر پرسش است.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 \
  python3 -B tests/evaluate_r1_hybrid.py --e5 "$E5_SNAPSHOT"
```

[شرح پروژه](PROJECT_BRIEF.md) · [رسید اجرای M00](docs/m00/PILOT_RUN.md) · [ماتریس دارایی‌ها](docs/m00/ASSET_MATRIX.md)
