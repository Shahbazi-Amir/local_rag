# تطبیق دارایی‌های مک با مخازن مرجع

ثبت در ۱۴ دسامبر ۲۰۲۶. مقایسهٔ commit سمت GitHub از ممیزی پیشین گرفته شده و برای کاندیداهای ماتریس، blob محلی با HEAD تطبیق داده شده است. وجود مدل، cache یا Artifact خارج از Git از روی دیسک ثبت شده و برای آن‌ها برابری با بستهٔ تاریخی فقط در صورت داشتن شاهد هش اعلام می‌شود.

| مرجع | مبنا و وضعیت مک | نتیجه برای استخراج |
|---|---|---|
| [RAG_finance Track 5](https://github.com/Shahbazi-Amir/RAG_finance/commit/808ca7e059e1013e0e296c90ed6e67840182032d) | HEAD محلی 46ec5a4، نوک GitHub 808ca7e، جد مشترک cb5c1509. سه commit محلی و یک commit روی GitHub، پنج فایل untracked. | منطق ممیزی Golden محلی و گزارش ناظر GitHub هر دو در provenance ثبت شوند. آزمایش‌های محلی BGE-M3 شاهد جایگزینی Frozen V4 نیستند. |
| [اپ مالی phase4/main](https://github.com/Shahbazi-Amir/RAG_finance_app/commit/392248b26a966f7ab5460a3e98a5424753f8f470) | HEAD دو سمت یکسان. ۲۵ فایل tracked تغییرکرده و ۲۰ فایل untracked. Brief محلی تا Slice 15 است. | مبنای استخراج UI ابتدا tree ثبت‌شده است. اختلاف محلی ProductChat در ماتریس هش دارد. قابلیت آموزش و میگریشن‌های 027/028 برای هسته لازم نیستند. |
| [Kavir_RAG main](https://github.com/Shahbazi-Amir/Kavir_RAG/commit/9d089fc598567fb637e590a1b5e665aa37ece28a) | HEAD دو سمت یکسان. داده و TAR محلی ignored. gitlink llama.cpp روی ace6a545…، پوشهٔ محلی خالی. | کد baseline از main؛ وزن و ایندکس در ثبت جدا. شاخهٔ feature/local-rag-final ده commit جلو و نه عقب است و برای pilot انتخاب نشده است. |

## مدل‌ها و خروجی‌های خارج از Git

| شناسه | محل و موجودی | تطبیق و تصمیم | وابستگی و گیت |
|---|---|---|---|
| M01 | Kavir_RAG/data/models و LLM_qwen2-1_5b/models، هر دو qwen2-1_5b-instruct-q4_k_m.gguf، حدود ۹۴۰ MiB | کپی‌های بایت‌برابر با SHA-256 برابر f521a15453fd7f820e8467f4a307c99e44f5ab9cc24273d2fe67cd7cb1288f05. نگهداری بیرون Git، استفاده از یک کپی مجاز در pilot. | قرارداد GGUF با backend بومی، حقوق استفاده، زمان تولید، peak RSS، آزمون context و قطع شبکه |
| M02 | cache محلی HF، intfloat/multilingual-e5-small حدود ۴۷۰ MiB | خانوادهٔ مدل با کد کویر و گزارش Worker مالی منطبق است. snapshot دقیق و hash contract Worker هنوز باید تطبیق داده شوند. | sentence-transformers، torch، NumPy؛ پین revision، وزن و tokenizer، کنترل ۳۸۴ بعد و prefix پرسش و متن |
| M03 | cache محلی mmarco-mMiniLMv2-L12-H384-v1، حدود ۵۷۸ MiB، شامل model_quint8_avx2.onnx | کاندیدای مقایسه با reranker مالی. برابری با فایل Worker و اجرای ONNX روی Mac تأیید نشده. | onnxruntime، tokenizer، revision و CPU flags محیط واقعی |
| M04 | cache محلی bge-reranker-v2-m3 حدود ۲٫۱ GiB و all-MiniLM-L6-v2 حدود ۸۷ MiB، ONNX مدل BGE-M3 در RAG_finance/tmp حدود ۲٫۱ GiB | بازوهای پژوهشی پس از baseline. cache مربوط به Qwen3-30B-A3B در snapshot وزن قابل مشاهده ندارد. | RAM و latency CPU، manifest و حقوق مدل، ارزیابی کنترل‌شده |
| D01 | Kavir_RAG/data/index و کپی legacy | vectors.npy فعلی 8066×384، metadata و chunks هر کدام ۸٬۰۶۶ سطر. legacy برابر 200×384. خارج از Git و مناسب کنترل سازگاری پس از احراز منشأ و حقوق. | تطبیق شناسهٔ هر سطر، مدل سازنده و ترتیب، reject در mismatch. ایندکس پیکرهٔ pilot از fixture مجاز خودش ساخته می‌شود. |
| D02 | RAG_finance/artifacts/phase2، حدود ۱۴ GiB؛ golden_dataset_v2/golden_dataset_v2_manifest.json موجود | مستندات با خانوادهٔ Artifact محلی همخوانند. عضویت، نسخه و hash همهٔ فایل‌ها هنوز احراز نشده است. | حقوق، منشأ، split، qrels، کنترل نشت و جداسازی دادهٔ ارزیابی مالی |
| D03 | پوشه‌های همسایهٔ _RAG_finance_golden_audit، _RAG_finance_Arvan_C012_backups، _RAG_finance_NB22E_v4_outputs و _RAG_finance_NB23_speed_quality_outputs | نام و وجود مشاهده شد. تطبیق Runner C018، receiptهای C011، manifest و snapshot ۳٬۴۸۸ نقطهٔ Frozen V4 باز است. | بررسی خواندنی با hash فیزیکی و منطقی مورد انتظار؛ restore فقط مقصد مستقل با اختیار لازم |
| D04 | Kavir_RAG/kavir_rag_cpu.tar حدود ۵۴۶ MiB و آرشیو اپ ragfinance-phase4-39035d8f8e90.tar.gz حدود ۶۶۴ KiB | خروجی‌های محلی بسته‌بندی؛ تطبیق tag، digest، معماری و منشأ باز. | daemon در دسترس نبود. قبل از import و اجرا، منشأ و محتوا بررسی شود. |
| D05 | Kavir_RAG/data/raw حدود ۱۰۸ MiB، شامل TXT/PDF/CSV/DOCX | نمونه‌های موجود برای regression کویر پس از احراز حقوق. fixture عمومی pilot از متن مصنوعی یا دارای مجوز روشن ساخته می‌شود. | locator صفحه و جدول، محدودیت اندازه و رفتار فایل معیوب |

## محیط و وابستگی

- مک MacBookPro11,4، Intel Core i7-4870HQ، چهار هسته و هشت thread، ۱۶ GiB RAM، Iris Pro با Metal و حداکثر ۱۵۳۶ MB حافظهٔ گرافیکی پویا. macOS 12.7.6، حدود ۱۰۱ GiB فضای در دسترس. Metal یا AVX2 در backend هدف هنوز آزموده نشده‌اند.
- Python 3.11.3 میزبان با torch 2.2.2، sentence-transformers 5.0.0، transformers 4.53.2، NumPy 1.24.3، ONNX Runtime 1.16.3، qdrant-client 1.18.0، PyMuPDF و python-docx. این inventory برای طراحی lock مقصد است. نصب بودن بسته، سازگاری مدل و runtime را تضمین نمی‌کند.
- محیط موجود /tmp/p4-local-python حدود ۱۲۱ MiB شامل pytest، psycopg، FastAPI، PyPDF و openpyxl است. cacheهای /tmp/p4-pip و /tmp/p4-npm حدود ۲۹ و ۳۲۷ MiB هستند. Node 24.19.0، npm 11.17.0 و node_modules اپ حاضرند. باینری postgres در /tmp/slice10-pg/package/native/bin مشاهده شد. مسیرهای موقت باید پیش از استفادهٔ بعدی دوباره احراز شوند و مبنای تحویل پایدار نباشند.
- Docker CLI 28.0.4 و Compose 2.34.0 نصب‌اند. daemon context فعلی در دسترس نبود. برای Portable NB23 باید Linux/amd64، CPU flags داخل container، مدل‌های پین‌شده، wheelhouse و C011/Qdrant مستقل احراز شوند. pilot به Docker وابسته نیست.
- llama-server، llama-cli و Ollama در PATH مشاهده نشدند. تا احراز backend بومی سازگار و مجوز هر نصب احتمالی، گیت تولید آفلاین باز است. مسیر OCR نیز به ابزار، دادهٔ زبان فارسی و آزمون جدا نیاز دارد.
