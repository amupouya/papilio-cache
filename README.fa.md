<div align="center" dir="rtl">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img src="assets/banner-light.svg" alt="Papilio Cache — کش حافظه‌ای، Redis و چندلایه" width="100%">
  </picture>
  <h1>Papilio Cache</h1>
  <p>
    <a href="CHANGELOG.md"><img alt="نسخهٔ توسعهٔ 0.1.0.dev0" src="https://img.shields.io/badge/version-0.1.0.dev0-087F93"></a>
    <a href="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml"><img alt="وضعیت CI روی main" src="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml/badge.svg?branch=main&amp;event=push"></a>
    <a href="docs/README.md"><img alt="Python 3.11–3.14" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p><a href="#شروع-سریع">شروع سریع</a> · <a href="docs/README.md">مستندات</a> · <a href="benchmarks/README.md">بنچمارک‌ها</a> · <a href="CHANGELOG.md">تغییرات</a> · <a href="README.md">English</a></p>
</div>

در حافظه کش کنید، با Redis مقادیر را میان workerها به اشتراک بگذارید یا هر دو
را ترکیب کنید. در پروژهٔ ماژولار، کلیدها و دکوراتورهای هر بخش در همان ماژول
تعریف می‌شوند. برنامه در زمان راه‌اندازی یک کلاینت Papilio Redis می‌دهد.
بستهٔ پایه به Redis یا فریمورک وب وابسته نیست.

| نیاز | راهنما |
| --- | --- |
| کش در یک پردازه | [کش حافظه و memoization](docs/memory-cache.md) |
| کش مشترک میان workerها | [Redis و Redis Cluster](docs/redis-cache.md) |
| لایهٔ محلی روی کش مشترک | [کش چندلایه](docs/layered-cache.md) |
| کش نتیجه در ماژول‌های مستقل | [دکوراتور کش با Papilio Redis](docs/papilio-redis.md) |

## شروع سریع

در نسخهٔ توسعه، از پوشهٔ پروژه `python -m pip install '.[memory]'` را اجرا کنید.
بعد از انتشار عمومی، دستور نصب `python -m pip install 'papilio-cache[memory]'` است.
[نمونهٔ قابل اجرا](README.md#quickstart) مقدار `42` را چاپ می‌کند.

برای سرویس async، [شروع سریع Redis ماژولار](docs/papilio-redis.md) راه‌اندازی،
خواندن از کش و پاک‌کردن کلید بعد از نوشتن را نشان می‌دهد. برای مقادیر تایپ‌دار
و عملیات دسته‌ای، [راهنمای Redis](docs/redis-cache.md) را ببینید.

## کارایی

روی Redis محلی، میانهٔ تأخیر miss تکی **۲۸٪ کمتر** از py-cachify 3.3.0 بود.
در خواندن ۳۲ کلید با ۱۶ miss، مسیر دسته‌ای به جای ۱۶ بار، یک‌بار loader را
فراخوانی کرد. [گزارش بنچمارک](benchmarks/README.md) نمودارها، داده‌ها و
دستورهای بازتولید را دارد.

## پروژه

با [Papilio Redis](https://github.com/amupouya/papilio-redis)،
[cachetools](https://github.com/tkem/cachetools) و
[async-lru](https://github.com/aio-libs/async-lru).
[راهنمای مشارکت](CONTRIBUTING.md) نحوهٔ اجرای تست‌ها و ارسال تغییرات را توضیح می‌دهد.

## مجوز

[مجوز MIT](LICENSE)
