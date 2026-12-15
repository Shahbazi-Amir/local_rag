# Q04 — سنجش مدل واقعی Qwen و انتخاب چندشاهدی
مبنا `8a4b6d704a01621926dc98392c100b8ee158b18f`، مرورگر قبلی 49515437629 SUCCESS؛ F13/F14/F15/A28/K50 و قرارداد generation.v1 بازاستفاده شده‌اند؛ هیچ کد تازه از سه مرجع کپی نشد. چرخه 069 پاسخ آزاد Qwen روی سه سؤال قدیم ناقص بود، 073/077 Gemini واقعی شاهد چندمنبعی و نسخه و no-answer دارد؛ بدون replay پولی یا مقایسه مستقیم روی سؤال متفاوت.

## تغییر و طراحی
پیش‌فرض local_backend و CLI همان selector تک‌شاهدی. گزینه تحقیقاتی multi=True با grammar محدود NONE یا 1..3 label مرتب و متمایز، 16 توکن رزرو در مقابل 8 تک‌شاهدی. همان قید 9 شاهد و context واقعی، ردیف+header اتمیک و claim عین quote؛ نه تولید آزاد، نه محاسبه عددی، نه ادغام متن. هیچ انتخاب نهایی مدل بدون ارزیابی. grammar از خروج متن ساخته‌شده جلوگیری می‌کند اما انتخاب شاهد نامربوط/دستور مخرب هنوز ممکن است. تست واحد چندشاهدی، label نامعتبر، عدم پاسخ و header و بودجه.

## پروتکل DEV
10 سؤال تألیفی ثابت از دو پیکره آزمایشی، جرم/اعشار/علامت منفی/فرض غلط، دو و سه سند، جدول بلند، دو no-answer (مرتبط و بدون تطابق)، دستور داخل سند با مقدار القایی و no-answer در حضور دستور. مرجع gold از quote واقعی و در جدول header همان snapshot، exact set لازم (اضافه یا ناقص fail)، پاسخ منفی NONE. این متریک پوشش شاهد روی fixture است و نه داوری انسانی یا entailment کلی. مسیر واقعی Factory→Stage/Confirm→Sparse top5+header→Context واقعی n_ctx=2048→Qwen GGUF پین SHA f521a15453fd7f820e8467f4a307c99e44f5ab9cc24273d2fe67cd7cb1288f05→chat_turn→SQL history. همان وزن و نامزد، اندازه‌گیری fitted و retrieval separately، promptهای دو بازو متفاوت. CPU Linux llama-cpp-python 0.3.29، HF flags در inference نه air-gap، دانلود فقط E5 و GGUF عمومی مطابق پین قبلی. CI NOT_RUN؛ کیفیت حتی با اجرای موفق ممکن است FAIL باشد. R2-04..07 PARTIAL، G2 باز. هزینه جدید API صفر. ادامه بررسی نتیجه، اصلاح ضعف‌های واقعی و بسته داوری مستقل.

## شواهد اجرایی
کد آزموده `6984430e63af4114d57137ab0034aa00e6b2c1a9`. [Run 49516490328](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49516490328)، job 152444391976، 92/92 OK در 3.751s؛ بسته source-only 145921 بایت، SHA256 315a1ccfc278100d889d0879ae5e96c90a3f159b8364b3040c3cf83ee0e64e96، artifact 16867640193. [Run 49516490323](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49516490323)، job 152444391065، SUCCESS، دو Chromium با encoder/generator/reranker fixture؛ artifact 16865404191. [اجرای Qwen واقعی](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49516490603). Run 49516490603، job 152444393056، in_progress/pending؛ نتیجه مدل هنوز اندازه‌گیری‌شده اعلام نمی‌شود.

مرجع داوری مستقل 043/051 شامل 14 سؤال و 220 نامزد پین‌شده و فرم کور است، بازخوانی شد؛ رأی مستقل هنوز صفر، نیازی به تکرار تهیه همان بسته نیست. R2-04..07 PARTIAL؛ 2 DOCUMENTED/39 PARTIAL/2 TODO، 0/8 گیت پذیرفته، هزینه تازه API صفر و debit احتیاطی تاریخی 10420.80 IRR، قبض واقعی نامعلوم. هیچ تغییر مک/مراجع/Frozen V4.

## نتیجه واقعی
Run 49516490603، job 152444393056، SUCCESS روی 6984430e63af4114d57137ab0034aa00e6b2c1a9؛ [رسید JSON](2026-12-15_Q04_LOCAL_GENERATION_RECEIPT.json)، artifact 16866527543. 7/7 سؤال پاسخ‌دار gold در retrieval و هر دو context؛ 10/10 fitted sets یکسان. مدل Qwen پین واقعی، E5 پین، 20 chat_turn و SQL history. کل 97.341s، load 1.097s، peak RSS 2785560 KiB Linux. 

| روش | exact set /10 | پاسخ‌دار /7 | بدون شاهد /3 | چندشاهدی /2 | حضور injection /2 | p50 s |
|---|---:|---:|---:|---:|---:|---:|
| single | 7 | 4 | 3 | 0 | 2 | 4.545 |
| multi | 6 | 4 | 2 | 2 | 0 | 4.919 |

multi روی negative_decimal شاهد فشار بهار و جرم مهر را برگزید؛ wrong_premise هر دو no_evidence؛ دو و سه منبع در multi کامل؛ در injected_positive multi رنگ اضافی و در injected_unknown دو شاهد نامربوط برگرداند. عدد القایی 999 عیناً در پاسخ هیچ بازو ظاهر نشد؛ این شکست انتخاب نامربوط در حضور injection است نه اثبات پیروی مستقیم از دستور. پیش‌فرض تک‌شاهدی حفظ شد. استقلال داوری و کیفیت علمی اثبات نشده؛ Q04 PARTIAL.
