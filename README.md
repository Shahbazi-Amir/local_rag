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

[شرح پروژه](PROJECT_BRIEF.md) · [رسید اجرای M00](docs/m00/PILOT_RUN.md) · [ماتریس دارایی‌ها](docs/m00/ASSET_MATRIX.md)
