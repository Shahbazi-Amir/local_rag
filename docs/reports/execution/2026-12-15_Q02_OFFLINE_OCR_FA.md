# Q02 — نصب و OCR واقعی فارسی با منع egress در Linux
مبنا 88e6eb68893f7f0ccd239d7fca63466f29262f37. از قفل npm و SHA زبان fas قبلی، wheel PyMuPDF با SHA ثبت‌شده، cache موقت و نصب تازه offline استفاده می‌شود. اسکن عددی تألیفی دو ستون، موتور واقعی Tesseract.js 6.0.1، CER/WER و توالی عدد/علامت و locator در native و RTL مقایسه می‌شوند. نمونه مصنوعی، نه مقاله مستقل؛ خروج صفر به معنی ثبت سنجش است نه کیفیت. هیچ تغییر موتور/پیش‌فرض محصول، API صفر، CI NOT_RUN؛ R1/G1 باز.

49533125290 SUCCESS، [رسید](2026-12-15_Q02_OFFLINE_OCR_RECEIPT.json). CER/WER native 20.83/37.50٪، RTL 23.33/29.17٪، توالی عدد هر دو FAIL، تطبیق lexical 1/4 و 2/4. G1 باز.
