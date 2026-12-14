# Changelog

## 0.1.1

- Recognise the Arabic column names WooCommerce's own exporter actually
  writes — «رمز المنتج (SKU)», «تم النشر», «وصف قصير», «متوفر؟»,
  «الوزن (كيلوجرام)», «الطول/العرض/الارتفاع (سنتيميتر)» and
  «السعر الافتراضي» (regular price). Found by running the tool on a real
  store export, where those columns were silently ignored: SKU, published,
  stock, weight and dimension checks never ran, and products with only a
  regular price were falsely reported as having no price.

## 0.1.0

- First public release.
- Checks WooCommerce product export CSV files (Arabic and English column
  names) for missing price, image, SKU, description, or category, duplicate
  SKUs and names, out-of-stock published products, and missing weight or
  dimensions when those columns exist.
- Text, JSON, and CSV reports; exit codes 0 (clean), 1 (issues), 2 (unreadable).
