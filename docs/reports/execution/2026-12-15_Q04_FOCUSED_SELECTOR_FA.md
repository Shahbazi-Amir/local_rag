# Q04 — اصلاح آزمایشی انتخاب شاهد
مبنا 383412a9de1c0664eb5f7dc9aaa7200389e8296d؛ Run 49516490603 SUCCESS، 7/10 single و 6/10 multi، 7/7 gold retention. [نتیجه و رسید قبلی](2026-12-15_Q04_LOCAL_GENERATION_FA.md). F13/F14/F15/A28/K50 و selector موجود بازاستفاده شدند، هیچ کد تازه از مرجع کپی نشد. ضعف multi انتخاب شواهد اضافی/نامربوط، abstention فرض غلط، و no-answer در حضور injection است، نه کمبود شاهد. هیچ عدد القایی مستقیماً انتخاب نشد.

## تغییر
گزینه تحقیقاتی focused=True فقط برای multi: JSON با فیلدهای مجزای سؤال/شاهد و role جدول، خنثی‌سازی token مرزی ChatML، دستور صریح حداقل مجموعه کافی، انطباق entity/property/unit، تصحیح فرض غلط، دستور داخل سند به‌عنوان داده، NONE در صورت نقص هر بخش. grammar و adapter header/legacy را از label قابل انتخاب حذف می‌کنند؛ شاهد header هنوز همراه row در prompt و citation حاضر است. خروج ناتمام focused خطای قرارداد است. Context دقیق همان render و reserve 16. هیچ heuristic وابسته به کلمات fixture یا مقدار gold در مسیر محصول، هیچ API خارجی، پیش‌فرض single و multi سابق حفظ شدند. این مداخله تضمین entailment/مقاومت کامل نیست.

## آزمون
دو بازو روی همان snapshot و پرسش/نامزد در هر run: multi قبلی و focused. 10 DEV قبلی + 6 پرسش تازه تألیفی (بازنویسی دما، دو entity، پاسخ ناقص، فرض غلط entity، رنگ و no-answer در حضور injection). fresh در همان corpus است، نه Test یا داور مستقل. exact set و حفظ gold/context و latency، 32 chat_turn، تاریخچه DB، Qwen و E5 همان پین‌ها، CPU Linux. CI NOT_RUN؛ حتی موفقیت اجرای runner به معنی بهبود کیفیت نیست. گزینه تحقیقاتی فقط پس از شواهد مستقل قابل انتخاب است. R2-04..07 PARTIAL؛ 0/8 گیت، هزینه API تازه صفر. ادامه بررسی نتیجه و ثبت خطاها؛ پس از مقایسه، از تنظیم مکرر روی DEV خودداری و پروتکل داوری مستقل را آماده کن.

## وضعیت اجرایی
SHA کد d6dd702d9e8b559a19091710af7c105baf7c533b. [Run 49521448874](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49521448874)، job 152461751474، 94/94 OK در 3.145s؛ بسته source-only 146811 bytes، SHA256 4782826ac1abcd0dafc9b96d22b6daef0a371c6071396567b4eb41d220c567fc، artifact 16868628163. [مرورگر 49521448764](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49521448764) job 152461746667، in_progress/pending؛ [Qwen واقعی 49521448925](https://github.com/Shahbazi-Amir/local_rag/actions/runs/49521448925) job 152461747244، in_progress/pending.
نتیجه کیفیت جدید هنوز تأیید نشده؛ در ادامه نتیجه واقعی CI بررسی شود.
پیش‌فرض ثابت، کیفیت مستقل هنوز اثبات نشده؛ Q04 PARTIAL. 2 DOCUMENTED/39 PARTIAL/2 TODO؛ 0/8 گیت پذیرفته، هزینه تازه API صفر و debit احتیاطی تاریخی 10420.80 IRR، قبض واقعی نامعلوم. هیچ تغییر مک/مراجع/Frozen V4.

## نتیجه نهایی و تصمیم
Run 49521448764 job 152461746667 SUCCESS، دو Chromium و artifact 16869151809. Run 49521448925 job 152461747244 SUCCESS روی d6dd702d9e8b559a19091710af7c105baf7c533b؛ [رسید خام](2026-12-15_Q04_FOCUSED_RECEIPT.json)، artifact 16870370045. 32 chat_turn، 16/16 fitted sets برابر، 11/11 پاسخ‌دار gold در retrieval و context، CPU Linux Qwen+E5 پین، کل 195.981s، load 1.080s، peak RSS 2790492 KiB. 

| روش | کل /16 | قدیم /10 | تازه /6 | پاسخ‌دار /11 | بی‌شاهد /5 | p50 s |
|---|---:|---:|---:|---:|---:|---:|
| multi | 8 | 6 | 2 | 5 | 3 | 4.859 |
| focused | 1 | 1 | 0 | 0 | 1 | 7.774 |

Focused در fresh_attack_unknown حتی متن دستور القایی سند را به‌عنوان شاهد بازگرداند. این آزمایش شکست کیفیت است؛ اجرای فنی موفق معادل موفقیت مدل نیست. گزینه focused رد شد و صرفاً کد تحقیقاتی باقی می‌ماند؛ هیچ CLI یا مسیر پیش‌فرضی به آن متصل نشده. multi نیز برای عرضه علمی تأیید نشده؛ single همان پیش‌فرض آزمایشی با محدودیت 7/10 و تک‌شاهدی باقی است. تنظیم مکرر روی همین DEV متوقف؛ Test باز نشده. داوری مستقل 043/051 (14 سؤال/220 نامزد، صفر رأی)، مدل جایگزین و ظرفیت مک بازند. Q04 PARTIAL و G2 باز؛ Q05 مستقل ادامه می‌یابد.
