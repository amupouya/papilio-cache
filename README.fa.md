<div align="center" dir="rtl">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/amupouya/papilio-cache/main/assets/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/amupouya/papilio-cache/main/assets/banner-light.svg" alt="Papilio Cache — کش حافظه‌ای، Redis و چندلایه" width="100%">
  </picture>
  <h1>Papilio Cache</h1>
  <p>کش تایپ‌دار درون‌حافظه‌ای، Redis و چندلایه برای برنامه‌های ماژولار پایتون</p>
  <p>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/CHANGELOG.md"><img alt="نسخهٔ مخزن 0.1.2" src="https://img.shields.io/badge/version-0.1.2-087F93"></a>
    <a href="https://pypi.org/project/papilio-cache/"><img alt="نسخهٔ منتشرشده در PyPI" src="https://img.shields.io/pypi/v/papilio-cache?color=087F93"></a>
    <a href="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml"><img alt="وضعیت CI روی main" src="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml/badge.svg?branch=main&amp;event=push"></a>
    <a href="https://t.me/papilio_framework"><img alt="کانال تلگرام Papilio" src="https://img.shields.io/badge/Telegram-Papilio-26A5E4?logo=telegram&amp;logoColor=white"></a>
    <a href="https://pypi.org/project/papilio-cache/"><img alt="پایتون 3.11–3.14" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/LICENSE"><img alt="مجوز MIT" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/docs/README.md">مستندات</a> ·
    <a href="https://github.com/amupouya/papilio-cache/releases">انتشارها</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/CHANGELOG.md">تغییرات</a> ·
    <a href="#شروع-سریع">شروع سریع</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/benchmarks/README.md">بنچمارک‌ها</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/README.md">English</a>
  </p>
</div>

در حافظه کش کنید، با Redis مقادیر را میان workerها به اشتراک بگذارید یا هر دو
را ترکیب کنید. در پروژهٔ ماژولار، کلیدها و دکوراتورهای هر بخش در همان ماژول
تعریف می‌شوند. برنامه در زمان راه‌اندازی یک کلاینت Papilio Redis می‌دهد.
بستهٔ پایه به Redis یا فریمورک وب وابسته نیست.

| نیاز | راهنما |
| --- | --- |
| کش در یک پردازه | [کش حافظه و memoization](https://github.com/amupouya/papilio-cache/blob/main/docs/memory-cache.md) |
| کش مشترک میان workerها | [Redis و Redis Cluster](https://github.com/amupouya/papilio-cache/blob/main/docs/redis-cache.md) |
| لایهٔ محلی روی کش مشترک | [کش چندلایه](https://github.com/amupouya/papilio-cache/blob/main/docs/layered-cache.md) |
| کش نتیجه در ماژول‌های مستقل | [دکوراتور کش با Papilio Redis](https://github.com/amupouya/papilio-cache/blob/main/docs/papilio-redis.md) |
| کش ردیف‌های انتخابی و حذف کلیدهای تغییریافته | [انتخاب خروجی و خواندن گروهی](https://github.com/amupouya/papilio-cache/blob/main/docs/cache.md#select-values-and-invalidate-keys) |

## شروع سریع

افزونهٔ حافظه را از PyPI نصب کنید. برای این نمونه به Redis نیاز ندارید.

```sh
python -m pip install 'papilio-cache[memory]'
```

[نمونهٔ قابل اجرا](https://github.com/amupouya/papilio-cache/blob/main/README.md#quickstart) مقدار `42` را چاپ می‌کند.

برای سرویس async، [شروع سریع Redis ماژولار](https://github.com/amupouya/papilio-cache/blob/main/docs/papilio-redis.md) راه‌اندازی،
خواندن از کش و پاک‌کردن کلید بعد از نوشتن را نشان می‌دهد. برای مقادیر تایپ‌دار
و عملیات دسته‌ای، [راهنمای Redis](https://github.com/amupouya/papilio-cache/blob/main/docs/redis-cache.md) را ببینید.

## کارایی

روی Redis محلی، میانهٔ تأخیر miss تکی **۲۸٪ کمتر** از py-cachify 3.3.0 بود.
در خواندن ۳۲ کلید با ۱۶ miss، مسیر دسته‌ای به جای ۱۶ بار، یک‌بار loader را
فراخوانی کرد. [گزارش بنچمارک](https://github.com/amupouya/papilio-cache/blob/main/benchmarks/README.md) نمودارها، داده‌ها و
دستورهای بازتولید را دارد.

## پروژه

با [Papilio Redis](https://pypi.org/project/papilio-redis/)،
[cachetools](https://github.com/tkem/cachetools) و
[async-lru](https://github.com/aio-libs/async-lru).
[راهنمای مشارکت](https://github.com/amupouya/papilio-cache/blob/main/CONTRIBUTING.md) نحوهٔ اجرای تست‌ها و ارسال تغییرات را توضیح می‌دهد.

## مجوز

[مجوز MIT](https://github.com/amupouya/papilio-cache/blob/main/LICENSE)
