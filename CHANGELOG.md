# Changelog

## 0.1.0

- First public release.
- Checks WooCommerce product export CSV files (Arabic and English column
  names) for missing price, image, SKU, description, or category, duplicate
  SKUs and names, out-of-stock published products, and missing weight or
  dimensions when those columns exist.
- Text, JSON, and CSV reports; exit codes 0 (clean), 1 (issues), 2 (unreadable).
