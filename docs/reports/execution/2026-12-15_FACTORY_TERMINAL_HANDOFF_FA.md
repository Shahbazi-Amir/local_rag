# رفع race پایان کار Factory
مبنا b6d1bb3af4b2aa0e2cc4c45459ae0c45e5f84619. شاهد پیشین: HTTP 400 ساخت دانش در Run 49530093040 و retry صریح factory_busy در smoke. مسیر واقعی _convert/_index قبل از خروج resource context وضعیت terminal می‌نوشت؛ UI terminal را به معنی آمادگی می‌دید. اصلاح: نتیجه نهایی پس از خروج context، انتشار زیر lock و آزادسازی slot منطقی همان‌جا؛ خطای خروج context موفقیت نمی‌شود. تست با توقف قطعی در خروج context و submit بدون retry، و خطای خروج. متن فارسی guard صفحه اسکن نیز افزوده شد. CI NOT_RUN در لحظه commit. Q04 نتیجه معوق ثبت و مدل محصول ثابت. R3/R4 PARTIAL، API صفر.

49545679045: 126 tests, 1 failure در mock قدیمی busy؛ دو تست terminal موفق. mock برای slot منطقی current اصلاح شد، assertion قبلی حفظ شد.
