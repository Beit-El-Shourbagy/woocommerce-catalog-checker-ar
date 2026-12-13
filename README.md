# فاحص كتالوج WooCommerce بالعربي

أداة مجانية مفتوحة المصدر تراجع ملف تصدير منتجات متجر WooCommerce (CSV) وتكتشف المشاكل التي تضعف المتجر قبل أن يراها العميل:

- منتجات بلا سعر صالح
- منتجات بلا صورة
- منتجات بلا SKU أو SKU مكرر
- منتجات بلا وصف أو بوصف قصير جدًا
- منتجات بلا تصنيف
- منتجات منشورة لكنها غير متوفرة أو مخزونها صفر
- وزن أو مقاسات ناقصة (إن وجدت الأعمدة في التصدير)
- أسماء منتجات مكررة

تدعم الأداة أسماء الأعمدة العربية والإنجليزية في تصدير WooCommerce المدمج، وتعمل محليًا بالكامل دون إرسال أي بيانات.

## التثبيت والتشغيل

```bash
pip install woocommerce-catalog-checker-ar
woocommerce-catalog-check products.csv
woocommerce-catalog-check products.csv --format json --output report.json
woocommerce-catalog-check products.csv --format csv --output report.csv
```

لتصدير المنتجات من متجرك: لوحة تحكم ووردبريس ← المنتجات ← تصدير.

رمز الخروج `0` يعني عدم وجود ملاحظات، و`1` يعني وجود ملاحظات، و`2` يعني تعذر قراءة الملف.

## English

An open-source, Arabic-friendly command-line tool that checks WooCommerce product export CSV files for missing prices, images, SKUs, descriptions, or categories, duplicate SKUs and product names, published-but-out-of-stock products, and missing weight or dimensions. It understands Arabic and English WooCommerce export headers and runs fully offline. See [README.en.md](README.en.md).

## الترخيص

MIT — راجع [LICENSE](LICENSE).
