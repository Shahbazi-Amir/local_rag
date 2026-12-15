# Q03 — شاهد سطر و سرستون در Context محلی

مبنا `16a1a3f1849d30b116496f89a7809513b6caf5dc`، سه CI قبلی 49508934523/49508934552/49508934724 SUCCESS. F05/F12/A28/K45/K50 و پیاده‌سازی موجود Context و snapshot بازاستفاده شده‌اند؛ هیچ کد جدید از مراجع خواندنی منتقل نشد. نقص: جدول بلند به گروه ردیف در حد E5 تقسیم می‌شد، ولی در بودجه مولد جا نمی‌شد و سرستون برای گروه بعدی همراه نبود.

## مداخله
جدول بلند از این پس به سرستون+separator مستقل و هر ردیف کامل با ID و بازه عینی تقسیم می‌شود. بدون تغییر quote، schema و کادر کل جدول؛ نه bbox سلول. جدول کوتاه و فرمول/کد بدون تغییر. ساختار مستطیلی و escape pipe بررسی، ردیف نامعتبر/بزرگ رد. snapshot اتصال هر ردیف به header همان source/hash/line/part/parser/bbox و پیوستگی بازه‌ها را می‌سنجد. گروه قدیمی قابل خواندن است؛ برای پاسخ محلی به گروه قدیمی بدون header اتکا نمی‌شود. جایگزینی صریح همان عضویت فعال فقط برای snapshot گروه قدیمی به‌منظور مهاجرت مجاز شد؛ Stage/Confirm جدا، بدون فعال‌سازی خودکار. Context محلی header را فقط از همان snapshot فعال و با row به‌صورت اتمیک انتخاب می‌کند؛ سقف ۹ شاهد و tokenizer واقعی، دو استناد دقیق در خروجی extractive یا no_evidence. header تنها پاسخ نیست. API خارجی و pinهای قبلی، سیاست sparse چت و سایر snapshotها بدون تغییر. جست‌وجوی شواهد خام همچنان top_k عادی دارد.

## آزمون تازه
آزمون واحد offset/escape/ساختار و header اشتباه/گم‌شده/overflow و دو citation. CI ابری مقایسه همان 6 سؤال DEV پیشین روی گروه‌های قدیم/ردیف جدید با E5 واقعی؛ token budget واقعی 256 و 8 رزرو با GGUF همان SHA پروژه. منبع رسمی https://huggingface.co/Qwen/Qwen2-1.5B-Instruct-GGUF/blob/d084dedd60884cec9c960aa48c95701366b0d71a/qwen2-1_5b-instruct-q4_k_m.gguf ، Apache-2.0، SHA256 f521a15453fd7f820e8467f4a307c99e44f5ab9cc24273d2fe67cd7cb1288f05. CI پیش از دانلود metadata/license/LFS hash/size و پس از دانلود هش فایل، فقط 9 فایل E5 و یک GGUF. llama-cpp-python Linux 0.3.29 (نه نسخه مک 0.2.90). این آزمون tokenizer و gold retention است، نه inference یا کیفیت مولد؛ داده همان DEV و نه holdout. نتیجه تازه NOT_RUN. R1-04/05/R2-01..03 PARTIAL، G1/G2 باز؛ هزینه API تازه صفر. reranker واقعی جدید و corpus نماینده و داوری مستقل باقی‌اند.

## نتایج واقعی اولیه
کد آزموده `f62538312154fb4fae75ed16a56e4cbb6ce76385`. [Run 49510947776](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49510947776)، job 152425234855: 84/84 OK، 2.428s. بسته source-only 141118 بایت، SHA256 e7f2cab2c197fddebdd54cf11ba1327943c71190b4ae4243845089a8c7314fb1، artifact 16863988173. [Run 49510947876](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49510947876)، job 152425235143: دو مسیر Chromium PASS؛ شامل اصلاح عدد/locator و modeهای صریح، encoder و generator fixture. artifact 16864617058.
[Run 49510947856](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49510947856)، job 152425234812: E5 واقعی SUCCESS. ۹ فایل مدل پین‌شده، 492795290 بایت، revision c007d7ef6fd86656326059b28395a7a03a7c5846. [رسید پایدار](2026-12-15_Q03_TABLE_CONTEXT_E5_RECEIPT.json)، artifact 16864692065. روی همان ۶ سؤال DEV و جدول مصنوعی، ۷ قطعه سابق → ۱۰۹ قطعه جدید.

| روش | Top1 قبل → بعد | Recall@3 قبل → بعد | MRR@3 قبل → بعد | p50 latency ms قبل → بعد |
|---|---:|---:|---:|---:|
| Sparse | 4/6→2/6 | 6/6→6/6 | .8333→.6111 | 3.866→8.480 |
| Dense | 5/6→4/6 | 6/6→6/6 | .8889→.8056 | 19.349→42.520 |
| Hybrid | 5/6→3/6 | 6/6→6/6 | .8889→.7222 | 19.308→41.021 |

Context probe با tokenizer E5 (نه مولد): 74 توکن، 8 رزرو، صفر نامزد حذف شد (پیشین 2 حذف). gold retention و header در این probe به‌تنهایی اثبات نمی‌شود. query overflow رد شد. stage 6.112s، زمان کل 7.799s، peak RSS 1061288 KiB، Linux؛ تک‌اجرا، نه benchmark Mac. افت rank و افزایش تعداد قطعه/latency صریح ثبت شد؛ این مداخله برای دقت locator و Context است و برتری علمی retrieval ندارد. ارزیابی reranker و header-aware retrieval روی DEV مستقل لازم است. هیچ API پولی جدید. [Run 49510947814](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49510947814) آزمون GGUF واقعی در حال اجرا؛ نتیجه نهایی از CI خوانده شود. آزمون مستقل مهاجرت در DB و مسیر local chat با ردیف/سرستون هنوز انجام نشده؛ تست‌های فعلی قرارداد و snapshot/model و مرورگر قبلی را پوشش می‌دهند.
