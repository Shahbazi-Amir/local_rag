# ممیزی اولیه کویر راگ و دارایی‌های اپ مالی — ۱۴ دسامبر ۲۰۲۶

## دامنه و شواهد
این ممیزی خواندنی GitHub است، نه بازاجرای پروژه. کد، درخت فایل‌ها و خروجی‌های ذخیره‌شده نوت‌بوک بررسی شدند. هیچ تغییری در مخازن مرجع اعمال نشده است.
- [Kavir_RAG/main](https://github.com/Shahbazi-Amir/Kavir_RAG/tree/9d089fc598567fb637e590a1b5e665aa37ece28a) — 9d089fc598567fb637e590a1b5e665aa37ece28a
- [feature/local-rag-final](https://github.com/Shahbazi-Amir/Kavir_RAG/tree/2dc88f112af7429b305cecfb6f719ea5a96a578c) — 2dc88f112af7429b305cecfb6f719ea5a96a578c. شاخه‌ها diverged (۱۰ جلو و ۹ عقب نسبت به main)؛ ancestor مشترک 304bcae34d2ec41ca7b3350b6ae0c9e17bd21823. درخت‌های مشاهده‌شده در فایل‌های اجرایی مشابه‌اند، اما نباید از اندازه یکسان فایل، برابری بایتی یا تأیید اجرایی نتیجه گرفت.
- منبع اصلی بررسی کد این گزارش main پین‌شده است. برای انتقال از شاخه دیگر، diff مستقیم دو tree و blob بررسی شود.
- مخزن عمومی است؛ داده و مدل‌های سنگین در gitignore قرار دارند؛ llama.cpp یک gitlink است. فایل‌های واقعی GGUF، corpus و index مشاهده نشده‌اند.

## ۱. سرمایه فنی کویر
| مسیر | رفتار مشاهده‌شده | تصمیم پیشنهادی برای Local RAG |
|---|---|---|
| src/loaders.py | TXT، PDF (PyMuPDF سپس pypdf، OCR اختیاری fas+eng)، DOCX با جدول، CSV با pandas | اقتباس loader چندفرمتی؛ خروجی ساختاری و locator، خطاهای صریح، وابستگی آفلاین و آزمون فارسی اضافه شوند |
| src/schema_defs.py | DocumentManifest و TextChunk، SHA1، offset، کنترل شناسه تکراری و متن خالی | الگوی مفید؛ قرارداد بالغ NB07 را مرجع قرار بده؛ شناسه پایدار، SHA256، نسخه و provenance |
| src/chunking.py | chunk کاراکتری تطبیقی و overlap بر اساس پسوند، اندازه و چگالی نشانه پایان جمله | baseline آزمایش؛ آزمون عدم تکرار حلقه، پوشش متن و offset؛ رقابت با chunking مالی |
| src/ingestion.py / ingestion_legacy.py / ingestion_stream.py / ingest_stream_cli.py | پردازش فایل، JSONL و manifest؛ نسخه legacy ورود گروهی | عمومی‌سازی و یک مسیر canonical؛ staging، idempotency و checkpoint |
| src/embeddings.py / embedding_withgpu.py | multilingual-e5-small، 384 بعد در خروجی‌های تاریخی، CPU/CUDA، بردار نرمال، vectors.npy و meta.jsonl | بازوی سبک baseline و ابزار سنجش؛ نه جایگزین پیش‌فرض retrieval مالی |
| src/search_numpy.py / search.py | cosine با NumPy یا FAISS و top-k | بازوهای مقایسه مستقل؛ fail-closed روی mismatch، bounds و شکل آرایه |
| src/generate_local.py | llama_cpp.Llama با Qwen2-1.5B Q4_K_M، context 1024، چهار thread، max_tokens=256، temperature=.2 | ارزش اصلی برای adapter تولید آفلاین؛ انتخاب مدل نهایی بعد از benchmark فارسی و سخت‌افزار |
| src/main.py | FastAPI: ping/query/reindex/upload/chat؛ مسیر chat از HTTP localhost:8080/completion استفاده می‌کند | الگوی host-native llama-server و HTTP adapter؛ از API و قرارداد بالغ مالی برای محصول استفاده شود |
| src/rag_cli.py | CLI جستجو و generation محلی | smoke مستقل پس از اصلاح شکل context و قرارداد |
| Dockerfile / requirements.* / run_docker.sh / entrypoint.sh | Python 3.11-slim و محیط CPU تعاملی با mount data | ارزش آزمایشگاهی؛ نه بسته نصب کامل یا اثبات air-gap |
| docs/*.ipynb / docs/notebooks/* / RAG_test_in_colab.ipynb | تاریخچه طراحی، نمونه‌های اجرای محلی و آزمایش GPU | نگهداری به‌عنوان پژوهش؛ عدم اجرای کورکورانه سلول‌ها |

### شواهد ذخیره‌شده
[نوت‌بوک Colab](https://github.com/Shahbazi-Amir/Kavir_RAG/blob/9d089fc598567fb637e590a1b5e665aa37ece28a/RAG_test_in_colab.ipynb) شامل ۳۰ سلول و ۱۷ سلول کد دارای execution_count است. سلول‌ها شماره‌گذاری صفرمبنا شده‌اند.
| سلول | تعداد chunk | نتیجه | زمان wall ثبت‌شده |
|---|---:|---|---:|
| 12 | 2154 | (2154,384) CUDA | 33.422s |
| 14 | 6453 | (6453,384) CUDA | 109.154s |
| 17 | 4264 | (4264,384) CUDA | 49.563s |
| 21 | 1031 | (1031,384) CUDA | 19.153s |
| 23 | 66141 | فقط ingestion، embedding کامل نشده | 2.115s |
سلول‌های 9 و 11 خطای ModuleNotFoundError در stdout دارند (نبود output_type=error معادل موفقیت نیست). نام فایل‌های 2m/5m/100m/500m حجم واقعی را اثبات نمی‌کند؛ پارامتر chunk، داده و دستگاه باید احراز شوند. گزارش متن نوت‌بوک قطع runtime در آزمایش ۶۶ هزار chunk را ذکر کرده است. اعداد برای ظرفیت Mac یا کیفیت retrieval معتبر نیستند.
[نوت‌بوک MVP](https://github.com/Shahbazi-Amir/Kavir_RAG/blob/9d089fc598567fb637e590a1b5e665aa37ece28a/docs/Kavir_RAG_MVP.ipynb) دارای ۲۸ سلول و ۱۳ سلول کد دارای execution_count و دو خطای ذخیره‌شده TypeError و FileNotFoundError است. [doc.ipynb](https://github.com/Shahbazi-Amir/Kavir_RAG/blob/9d089fc598567fb637e590a1b5e665aa37ece28a/docs/doc.ipynb) گزارش می‌دهد LLM به دلیل عملکرد Docker Desktop روی Mac به صورت native اجرا شده. این تجربه دلیل آزمون جداگانه backend native و container است؛ مشخصات Mac کنونی معلوم نیست.

## ۲. نقص‌های قابل مشاهده و آزمون لازم
- API فایل faiss.index می‌خواند، اما فرمان reindex همان embeddings.py را اجرا می‌کند که vectors.npy می‌سازد. اتصال producer/consumer باید با index واقعی و reload آزمون شود.
- embeddings.py دو پیاده‌سازی تکراری و دو نقطه ورود دارد؛ باید یک مسیر canonical و قرارداد model/index مشخص شود.
- rag_cli.py metadata خام را به build_prompt می‌دهد، اما generate_local.py به text_preview نگاه می‌کند؛ احتمال context خالی. تست payload با متن واقعی و یک رکورد الزامی است.
- ingestion_stream.py در عمل کل بایت‌های سند را buffer و chunkها را در list جمع می‌کند؛ streaming محدود به خواندن فایل است. ادعای حافظه ثابت درست نیست. UUID تازه و append JSONL مانع idempotency؛ offset و page locator کامل نیست.
- search_numpy.py و search.py mismatch تعداد metadata و بردار را فقط هشدار می‌دهند. حالت یک بردار، k نامعتبر و mismatch باید fail-closed شود.
- requirements مشاهده‌شده FastAPI، uvicorn، faiss، requests، pexpect و llama-cpp-python را صریحاً پین نکرده‌اند؛ PyMuPDF/OCR هم به provisioning نیاز دارد. Dockerfile CMD bash است و سرویس مدل نمی‌سازد.
- main.py chat از requests همگام در handler async، localhost ثابت و timeout 120 استفاده می‌کند. topology native/container، concurrency و cancellation باید آزمون شوند. default های Qwen2-7B در main.py و 1.5B در generate_local.py متفاوت‌اند؛ HTTP server مدل واقعی را تعیین می‌کند.
- مدل embedding با نام HF بارگذاری می‌شود، نه مسیر محلی/هش الزام‌شده؛ صرف localhost بودن generation اثبات اجرای آفلاین کامل نیست.
- در درخت main پوشه تست خودکار، CI، DB نسخه‌دار، Golden/qrels، rerank/hybrid، claim citation، کنترل دسترسی، چرخه انتشار اتمیک و rollback کامل مشاهده نشد. نبودن در این درخت اثبات نبودن در تمام محیط‌های قبلی نیست.

## ۳. بازخوانی اپ مالی
سه گزارش مستقیم خوانده شدند:
- [Phase 3 closure and bug ledger](https://github.com/Shahbazi-Amir/RAG_finance_app/blob/phase3/completion/docs/PHASE3_CLOSURE_AND_BUG_LEDGER.md) — blob a266ecf8c5209428d8955ec185b10fbdb58a83fa. checkpoint اجرایی گزارش‌شده 4bfe7601eb7018c344681ad8c69282f6f21c6c2e، prompt-v20، grounded-cache-v29؛ UI/history/folder/stop/error handling و نمایش استناد قابل استفاده؛ پذیرش رسمی جداست.
- [Phase 3 engine snapshot](https://github.com/Shahbazi-Amir/RAG_finance_app/blob/phase3/completion/docs/PHASE3_ENGINE_SNAPSHOT.md) — blob 3aa144dff87aecc9df325363216b8af2b2eb4aa1. snapshot ۸ دسامبر: 3488 بردار Qdrant با cosine و 384 بعد، E5 + sparse + ONNX rerank، generation Gemini-2.5-Flash-lite خارجی. انتقال pipeline باید وابستگی corpus ثابت را رفع کند. اعداد و استقرار تاریخی‌اند نه وضعیت زنده امروز.
- [Phase 4 closure](https://github.com/Shahbazi-Amir/RAG_finance_app/blob/phase4/main/docs/phase4/PHASE4_CLOSURE_AND_HANDOFF_REPORT.md) — blob ade16c043f890b5011d7cbe3ba856db319cf52c5. ۱۳ slice، نقطه کد گزارش‌شده 20aaf9a، ingestion Stage/Confirm و مالکیت، migration ledger و RLS قابل بررسی برای reuse؛ امکانات تخصصی مالی الزامی نیستند. پذیرش علمی و میزبان مقصد باز.
- [Portable NB23](https://github.com/Shahbazi-Amir/RAG_finance_app/blob/phase3/completion/infra/nb23-v4/portable/README.md) — blob b161d027764b4056b97c4c78075de9a9f504e9c9. الگوی offline build، wheelhouse، hash manifest و --check/--smoke عالی برای reuse، ولی Linux/amd64 AVX2 و assets خارجی پین‌شده دارد؛ Mac یا ARM هنوز احراز نشده.

## ۴. تصمیم پیشنهادی معماری (غیرمصوب)
ترکیب سه سرمایه: مهندسی دانش، ارزیابی، retrieval و citation از RAG_finance؛ UI، API، DB و امنیت از RAG_finance_app؛ تولید محلی، loader چندفرمت و baseline سبک از Kavir_RAG. ادغام مستقیم سه checkout ممنوع؛ استخراج در local_rag با provenance، تست و adapters انجام شود.
M00 ابتدا: فهرست source commit/path/symbol/blob، تعیین direct/adapt/reference/blocked، بازیابی asset های مجاز، مشخصات Mac واقعی و baseline مستقل. اولین pilot: سند فارسی متنی کوچک، loader→chunk→local embeddings→retrieval→local LLM→citation با شبکه قطع، بدون تغییر منبع. سپس همان مسیر روی corpus دوم، نسخه‌بندی و حذف، و مقایسه علمی با موتور مالی. تا اجرای تست‌ها هیچ کیفیت، سرعت، مدل برنده، درصد reuse یا تکمیل M00 اعلام نشود.
