# Q03 — بازیابی صریح و ارزیابی سطح ردیف

مبنا `35f888a3cde7f879e6b03a1a7edfe5a7e4639ed2`، سه Run 49507317110/49507317086/49507317105 SUCCESS. گزارش‌های 025 و 026: Cross-Encoder mMARCO روی نامزدهای ذخیره‌شده DEV قبلاً nDCG 0.637→0.808 و 0.636→0.711 داشته و tokenizer واقعی Qwen در ظرفیت 256 آزموده شده؛ این آزمایش‌ها تکرار نمی‌شوند. F09/F10/F11/F12/K47/K48 از ماتریس موجود با knowledge_sparse/knowledge_hybrid/knowledge_rerank/generation_context بازاستفاده شده‌اند؛ هیچ کد جدید از سه مرجع کپی نشد.

## محصول
در /factory/evidence انتخاب واژگانی BM25 (پیش‌فرض سابق)، Dense E5 یا Hybrid E5+BM25، سقف 3/5/10، نمایش روش/نسخه فعال/نسخه E5 اضافه شد. API mode صریح و top_k محدود 1..10، مدل محلی lazy و پین موجود، lock در برابر شروع worker و resource guard؛ بدون fallback یا فراخوانی generator. چت و سیاست API قبلی دست‌نخورده. query با normalization همان manifest و prefix واقعی E5 و tokenizer واقعی بدون truncation کنترل می‌شود؛ پرسش غیرمجاز، مدل پیکربندی‌نشده، mismatch یا مشغول بودن به صراحت رد می‌شوند. حالت sparse بدون load مدل باقی می‌ماند. Snapshot و membership و locator تغییر نکرده‌اند. Dense/Hybrid صرفاً رتبه هستند نه اثبات پاسخ‌پذیری یا اعتماد به متن.

## آزمون
regression قرارداد و مرورگر صریح dense/hybrid و رد query طولانی، real E5 روی جدول تألیفی بلند با ردیف‌های هدف از قبل مشخص، distractor و 6 سؤال ثابت DEV؛ gold تطبیق تمام سلول‌های همان ردیف در quote است، نه صرفاً نام سند. top1/Recall@3/MRR و latency. Context با tokenizer واقعی E5 فقط probe قرارداد و نه tokenizer مولد؛ Cross-Encoder جدید اجرا نشده، rerank adapter با امتیاز fixture کنترل می‌شود. از چرخه 025/026 شواهد واقعی قبلی حفظ شده. CI تازه NOT_RUN. R2-01..03/R1-04..06 PARTIAL؛ G1/G2 باز، هزینه تازه صفر، سه مرجع/مک دست‌نخورده.

## نتایج واقعی CI — ۱۵ دسامبر ۲۰۲۶
کد آزموده `38f1e139fb085ebb4d68218cf75ba878aa3e16a9`. [رگرسیون 49508934523](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934523)، job 152418281112: 81/81 OK، 2.627s؛ بسته source-only 138610 بایت SHA256 6f6dfb5ce129a8fdb4fb7cac183844dd52770af823abd6245c111f00186b717c، [artifact 16862074221](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934523/artifacts/16862074221).
[مرورگر 49508934552](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934552)، job 152418280931، SUCCESS، دو journey Chromium شامل mode صریح Dense/Hybrid، نسخه encoder و نسخه فعال، خطاهای mode/limit/query، بدون فراخوانی generator در evidence و عدم تغییر تاریخچه چت. Encoder و مولد fixture؛ [artifact 16863751361](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934552/artifacts/16863751361).
[مدل واقعی 49508934724](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934724)، job 152418281374، SUCCESS. مدل MIT multilingual-e5-small revision c007d7ef6fd86656326059b28395a7a03a7c5846، 9 فایل و 492795290 بایت دانلود پین و hash verified. Ubuntu 24.04/Python 3.11 CPU و flags آفلاین HF/Transformers در inference؛ نه قطع شبکه سیستم. 7 قطعه، 6 سؤال ثابت تألیفی با distractor، یک gold chunk شامل تمام سه سلول ردیف؛ 6/6 gold قابل نگاشت. [رسید JSON پایدار](2026-12-15_Q03_RETRIEVAL_MODES_RECEIPT.json)، [artifact 16862953244](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49508934724/artifacts/16862953244).

| بازو | Top1 | Recall@3 | MRR@3 | p50 latency ms |
|---|---:|---:|---:|---:|
| Sparse | 4/6 | 6/6 | 0.8333 | 3.866 |
| Dense | 5/6 | 6/6 | 0.8889 | 19.349 |
| Hybrid | 5/6 | 6/6 | 0.8889 | 19.308 |

Dense/Hybrid سؤال پنجم (نمونه 80) gold را در رتبه 3 آوردند؛ Sparse رتبه 2. Sparse در سؤال دوم نیز رتبه 2 داشت. تعداد کم و fixture بودن نمونه مانع انتخاب علمی موتور است؛ تغییر پیش‌فرض ممنوع. طول واقعی query بیش از ظرفیت با E5 tokenizer رد شد. Context probe فقط با tokenizer E5: 34 توکن prompt، 8 خروجی رزرو، 2 نامزد حذف‌شده. receipt شناسه gold انتخاب‌شده را ثبت نکرده؛ لذا حفظ شاهد gold در context NOT_MEASURED. محدودیت واقعی: طول chunk سازگار با embedding لزوماً با بودجه prompt مولد سازگار نیست. بازرتبه‌بندی جدید تنها امتیاز fixture روی نامزد ثابت، نه cross-encoder جدید. شواهد واقعی 025 و 062 (PQuAD validation: 16 سؤال، MRR@10 Hybrid 0.96875→1.0 پس از mMARCO، p95≈1115ms روی مک تاریخی) حفظ می‌شوند؛ تکرار نشده‌اند. Context واقعی Qwen در 026 از پیش اجرا شده، اما جدول بلند و حالت ترکیبی جدید هنوز با tokenizer مولد سنجیده نشده‌اند.
کل زمان 8.493s، stage 6.882s، peak RSS لینوکس 1085484 KiB (تقریباً 1.04 GiB). زمان‌ها تک‌اجرا و محدود به fixture هستند. هزینه API تازه صفر؛ debit احتیاطی تاریخی 10420.80 IRR و قبض واقعی نامعلوم. هیچ تغییر مک/مراجع/Frozen V4، داده خصوصی یا وزن در Git.

### تصمیم و ادامه
Q03 هنوز PARTIAL: آماده‌سازی شاهد دقیق ردیف/سلول برای Context با حفظ quote/offset و رابطه header بدون جعل، سنجش با tokenizer مولد، انتخاب و اتصال اختیاری reranker واقعی با pin/license/اندازه و بدون truncation زوج، مرجع مستقل corpus نماینده. از نتایج 025/026/062 برای baseline استفاده شود؛ همین DEV به Test تبدیل نشود. R1-04..06/R2-01..03 PARTIAL؛ G1/G2 و همه 8 گیت باز. چت موجود و سیاست API دست‌نخورده، داوری انسانی صفر. 2 DOCUMENTED/39 PARTIAL/2 TODO. گام بعد اصلاح مسیر Context برای جدول و کنترل gold-retention سپس Q04 طبق صف. هیچ اقدام مالک اکنون لازم نیست.
