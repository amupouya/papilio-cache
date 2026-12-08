<div align="center" dir="rtl">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" width="720" alt="Papilio Cache">
  </picture>
  <p>کش تایپ‌دار حافظه‌ای، Redis و چندلایه برای برنامه‌های پایتون</p>
  <p><a href="docs/README.md">مستندات</a> · <a href="CHANGELOG.md">تغییرات</a> · <a href="README.md">English</a></p>
</div>

# Papilio Cache

کش محلی برای یک پردازه، کش Redis برای چند worker، یا کش چندلایه برای
ترکیب هر دو. اتصال Redis با برنامه است و بستهٔ پایه به Redis یا فریمورک
وب وابسته نیست.

در نسخهٔ توسعه، افزونهٔ حافظه را از پوشهٔ پروژه نصب کنید.

```sh
python -m pip install '.[memory]'
```

بعد از انتشار عمومی، از `python -m pip install 'papilio-cache[memory]'`
استفاده کنید. [نمونهٔ قابل اجرا](README.md#quickstart) مقدار `42` را چاپ می‌کند.

- [کش حافظه و memoization](docs/memory-cache.md)
- [Redis و Redis Cluster](docs/redis-cache.md)
- [کش چندلایه](docs/layered-cache.md)
- [استفاده از اتصال Papilio Redis](docs/papilio-redis.md)

[مجوز MIT](LICENSE)
