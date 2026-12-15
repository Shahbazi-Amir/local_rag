# Q06 — قفل کامل ۳۵ wheel از اجرای واقعی

مبنای a4972e04e6b899feb899281492b1f8e725c85ad2. ۳۵ hash از log 49530895195/job 152494599374 استخراج و مستقل از acquisition بعدی تثبیت شد. هر سه index با lock مجزا و require-hashes، سپس equality کل lock. [رسید اجرا](2026-12-15_Q06_FULL_OFFLINE_REAL_RECEIPT.json). قفل جدید داخل ZIP. آزمون replay جدید NOT_RUN. فقط Linux x86_64/CPython 3.11 CPU و smoke دو سند مصنوعی، نه کیفیت علمی، مک، مجوز بازتوزیع یا پذیرش. هیچ API پولی جدید.

Replay واقعی 49531384887/job 152496301282 SUCCESS؛ هر ۳۵ hash، pip check و E5/Qwen در منع egress، stage 5.293s، پاسخ 10.579s، history=2، peak child RSS 2548976KiB، SHA ZIP ca182a585853b2a2bb7ce3c469d3abb48a05e2b7044c9a82aafd3c1be01cfb8a؛ [رسید](2026-12-15_Q06_FULL_LOCK_REPLAY_RECEIPT.json)، artifact 16875730038. رگرسیون همان SHA 112/112 و مرورگر SUCCESS. Mac و OCR/reranker/علمی باز.
