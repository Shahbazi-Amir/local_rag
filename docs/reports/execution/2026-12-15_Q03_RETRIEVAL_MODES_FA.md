# Q03 — بازیابی صریح و ارزیابی سطح ردیف

مبنا `35f888a3cde7f879e6b03a1a7edfe5a7e4639ed2`، سه Run 49507317110/49507317086/49507317105 SUCCESS. گزارش‌های 025 و 026: Cross-Encoder mMARCO روی نامزدهای ذخیره‌شده DEV قبلاً nDCG 0.637→0.808 و 0.636→0.711 داشته و tokenizer واقعی Qwen در ظرفیت 256 آزموده شده؛ این آزمایش‌ها تکرار نمی‌شوند. F09/F10/F11/F12/K47/K48 از ماتریس موجود با knowledge_sparse/knowledge_hybrid/knowledge_rerank/generation_context بازاستفاده شده‌اند؛ هیچ کد جدید از سه مرجع کپی نشد.

## محصول
در /factory/evidence انتخاب واژگانی BM25 (پیش‌فرض سابق)، Dense E5 یا Hybrid E5+BM25، سقف 3/5/10، نمایش روش/نسخه فعال/نسخه E5 اضافه شد. API mode صریح و top_k محدود 1..10، مدل محلی lazy و پین موجود، lock در برابر شروع worker و resource guard؛ بدون fallback یا فراخوانی generator. چت و سیاست API قبلی دست‌نخورده. query با normalization همان manifest و prefix واقعی E5 و tokenizer واقعی بدون truncation کنترل می‌شود؛ پرسش غیرمجاز، مدل پیکربندی‌نشده، mismatch یا مشغول بودن به صراحت رد می‌شوند. حالت sparse بدون load مدل باقی می‌ماند. Snapshot و membership و locator تغییر نکرده‌اند. Dense/Hybrid صرفاً رتبه هستند نه اثبات پاسخ‌پذیری یا اعتماد به متن.

## آزمون
regression قرارداد و مرورگر صریح dense/hybrid و رد query طولانی، real E5 روی جدول تألیفی بلند با ردیف‌های هدف از قبل مشخص، distractor و 6 سؤال ثابت DEV؛ gold تطبیق تمام سلول‌های همان ردیف در quote است، نه صرفاً نام سند. top1/Recall@3/MRR و latency. Context با tokenizer واقعی E5 فقط probe قرارداد و نه tokenizer مولد؛ Cross-Encoder جدید اجرا نشده، rerank adapter با امتیاز fixture کنترل می‌شود. از چرخه 025/026 شواهد واقعی قبلی حفظ شده. CI تازه NOT_RUN. R2-01..03/R1-04..06 PARTIAL؛ G1/G2 باز، هزینه تازه صفر، سه مرجع/مک دست‌نخورده.
