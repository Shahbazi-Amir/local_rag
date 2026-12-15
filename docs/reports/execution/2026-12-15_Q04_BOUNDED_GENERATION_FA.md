# Q04 — مداخله آزمایشی در تولید آزاد
مبنا 1169e80266b50e2113054aa0ce23920e2d216310. 10/12 و 12/12 invalid در آزمایش قبلی. بازوی free ثابت با بازوی free_bounded مقایسه می‌شود: enum شناسه‌های واقعی همان context، حداکثر سه claim و بودجه 256 در مقابل 192، مثال پاسخ خالی و درخواست کوتاه. سه تغییر همزمان است؛ اثر هر کدام جدا معلوم نیست. دسته‌بندی خطا incomplete/invalid_json/contract و رد duplicate key، مدل محصول تغییر نکرد. 12 مورد DEV ثابت، نه Test مستقل. CI NOT_RUN؛ R2-04..07 PARTIAL/G2 باز، API صفر.

رگرسیون 49532270860 SUCCESS؛ آزمون مدل 49532270927 in_progress/pending.

نتیجه 49532270927 SUCCESS اجرا: free→bounded invalid baseline 10→0، candidate 12→1؛ exact witness هر دو 3/12؛ false abstention 9 و 8. رد انتخاب برای محصول؛ تنها ساختار بهتر شد، نه کیفیت. [رسید](2026-12-15_Q04_BOUNDED_GENERATION_RECEIPT.json).
