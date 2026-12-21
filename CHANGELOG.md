# Changelog

## 0.1.2

- The Brands and GTIN columns are now read, with three new checks:
  `missing_brand` flags a product with no brand when the store
  demonstrably brands its catalog (some row has a brand — a store that
  never uses brands, whose export still carries the empty column, is
  not flagged on every product), `invalid_gtin` flags a GTIN/UPC/EAN/
  ISBN value that is not a real identifier (wrong length or check
  digit; ISBN-10 accepted), and `duplicate_gtin` flags the same GTIN
  on two products. Found by running the tool on a real 4,751-product
  catalog: 307 published, visible products had no brand although most
  of the catalog is branded (which Google Merchant relies on), and the
  catalog's only GTIN was a 4-digit internal code that identifies
  nothing. The Arabic exporter headers («العلامات التجارية» and
  «GTIN، أو UPC، أو EAN، أو ISBN») are recognised.
- Partial-update import files (update-existing) are now checked instead
  of refused: a file carrying only an ID or SKU plus the columns being
  changed — e.g. ID + Images to refresh galleries in bulk — has no Name
  column, and the checker used to reject it outright, so none of the
  checks that do apply ever ran. Found by running the tool on 31 real
  gallery-refresh import files (1,249 rows): all were refused; after
  the fix they check cleanly except 28 rows whose gallery lists the
  same image twice. A new `duplicate_id` check flags the same product
  ID twice in one file, where the later row would silently overwrite
  the earlier one on import. A file with neither a name nor an ID/SKU
  is still rejected as unreadable.
- Attribute columns («Attribute N name/value(s)/visible/global/default»
  and «اسم السمة N» / «قيمة/قيم السمة N» / «عرض السمة N» /
  «سمة عالمية N» / «سمة افتراضية N») are now read, and two new checks
  use them: `duplicate_attribute` flags a product that lists the same
  attribute name more than once with both occurrences shown to
  customers, and `duplicate_attribute_value` flags the same value
  repeated inside one attribute. Found by running the tool on a real
  4,751-product catalog: 72 published, visible products carried a local
  attribute plus a global one with the same label, both visible and
  often with conflicting values, and 4 products repeated a value such
  as "مودرن, مودرن". A hidden occurrence is not shown to customers, so
  it does not count towards the duplicate.
- A new check flags products whose gallery lists the same image URL
  more than once (`duplicate_image`). Found by running the tool on a
  real 4,751-product catalog: 3 published, visible products each had
  4 gallery images with only 3 unique URLs, invisible to the
  missing-image check alone.
- Variations are no longer flagged as duplicate product names: they
  legitimately carry the parent product's name in the export. Found by
  running the tool on a real merged catalog of 4,751 products, where 11
  of the 20 duplicate-name issues were variations.
- Compound product types such as "simple, virtual" are now parsed by
  their base type, so a "variable, virtual" parent is no longer falsely
  reported as having no price.
- External (affiliate / ask-for-price) products are no longer flagged
  for a missing price — their buy button links out, so the price is
  optional — and a new check flags external products with no external
  URL, whose buy button leads nowhere. Found by running the tool on
  the raw exports of a real 4,751-product catalog: 138 of its 139
  external products were ask-for-price items falsely flagged
  missing_price, while 4 published ones had no external URL at all.
  The «رابط خارجي» / "External URL" column is now recognised.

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
