# فروش عطر (ParfumSales)

برنامه‌ی دسکتاپ ویندوز برای ثبت و تحلیل فروش روزانه‌ی فروشگاه‌های عطر، با تقویم شمسی، داشبورد و نمودار، ورود از اکسل فعلی شما و خروجی اکسل/PDF/CSV. کاملاً آفلاین است و هیچ داده‌ای ارسال نمی‌کند.

## ساختار پروژه
```
app/
  version.py              ← تنها جای تعریف نسخه (About، نام exe، Setup)
  core/   jalali.py numbers.py          تقویم شمسی (jdatetime) و اعداد فارسی
  db/     database.py                   SQLite + ایندکس + پشتیبان‌گیری/Restore
  services/ calculations.py validation.py repository.py analytics.py insights.py
            excel_import.py excel_export.py          (بدون وابستگی به UI و تست‌پذیر)
  ui/     main_window.py theme.py widgets.py daily_model.py pages_*.py charts.py pdf_report.py
  assets/ icon.ico fonts/ (Vazirmatn)
tests/    test_core.py test_ui_smoke.py data/sample_azar_1405.xlsx
ParfumSales.spec  installer/setup.iss  .github/workflows/build.yml  tools/make_version_info.py
```
داده‌ها: `%APPDATA%\ParfumSales\sales.db` ، پشتیبان‌ها در `backups\` ، لاگ در `logs\app.log`.

## اجرا برای توسعه
```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-build.txt
python main.py
python -m unittest discover -s tests -v
```
فونت Vazirmatn (فایل‌های Regular/Medium/Bold با پسوند ttf) را در `app/assets/fonts/` بگذارید. اگر کامیت نکنید، GitHub Actions خودش دانلود می‌کند. بدون فونت، برنامه با Tahoma اجرا می‌شود.

## ساخت exe با یک تگ
1. نسخه را در `app/version.py` عوض کنید (مثلاً `1.0.1`) و کامیت کنید.
2. تگ بزنید و push کنید:
   ```
   git tag v1.0.1
   git push origin v1.0.1
   ```
   تگ باید با `version.py` یکی باشد، وگرنه build متوقف می‌شود.
3. Actions تست‌ها را اجرا و `ParfumSales-1.0.1.exe` (تک‌فایل) و `ParfumSales-Setup-1.0.1.exe` (نصب‌کننده) را می‌سازد و در بخش Releases می‌گذارد.
4. ساخت بدون تگ: Actions ← Build Windows exe ← Run workflow (فقط artifact می‌سازد).

نصب‌کننده هنگام Uninstall فقط پوشه‌ی برنامه را پاک می‌کند؛ `%APPDATA%\ParfumSales` (داده، تنظیمات، پشتیبان) دست‌نخورده می‌ماند.

## هشدار SmartScreen / Windows Defender
exe‌های پایتونی (PyInstaller) چون امضای دیجیتال ندارند و تازه‌اند، اغلب با «Windows protected your PC» یا هشدار اشتباه آنتی‌ویروس روبه‌رو می‌شوند.
- SmartScreen: روی **More info** و بعد **Run anyway** بزنید.
- Defender: اگر فایل قرنطینه شد، در Protection history آن را Restore و پوشه را Exclusion کنید، یا فایل را در https://www.microsoft.com/wdsi/filesubmission به‌عنوان False positive گزارش کنید.
- نسخه‌ی Setup (onedir) معمولاً کمتر از onefile هشدار می‌گیرد، چون در هر اجرا خودش را در Temp باز نمی‌کند.
- راه ریشه‌ای: گواهی Code Signing (یا Azure Trusted Signing) و امضای exe در workflow.

## انتخاب کتابخانه‌ی نمودار: Qt Charts
- همراه PySide6 است؛ matplotlib و numpy (حدود ۶۰ تا ۱۰۰ مگابایت) به exe اضافه نمی‌شود.
- متن فارسی را خود Qt با فونت embed‌شده درست شکل می‌دهد؛ به arabic-reshaper و python-bidi نیازی نیست.
- انیمیشن، tooltip هنگام hover، و تم تیره/روشن داخلش هست و PNG با `grab()` ذخیره می‌شود.
- محدودیت: اعداد روی محورها انگلیسی هستند (برچسب‌های متنی و tooltip فارسی‌اند).

## ورود از اکسل
هر شیت یک شعبه؛ ردیف ۲ هدر؛ ستون‌های «تعداد/مبلغ» جفتی؛ فرمول اجرا نمی‌شود. برنامه این موارد را گزارش می‌کند: تاریخ نامعتبر (مثل ۳۱ آذر)، عدد ثابت جایگزین فرمول، ستون‌های placeholder (مثل Column1)، مقدار یکسان برای چند فروشنده، مبلغ بدون مشتری و برعکس، مبلغ چند برابر میانگین. فایل رمزدار → رمز پرسیده می‌شود.
