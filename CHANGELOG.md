# Changelog

## 0.1.3

- The Featured column («هل هي مميزة؟» / "Is featured?") is now read,
  with a new `featured_not_purchasable` check: a featured product is
  promoted in the storefront's featured spots, so it must actually be
  buyable — published, visible, in stock and priced (or, for an
  external product, carrying its external URL). Each reason is judged
  only from columns the file actually carries, so a partial-update
  file that merely sets the featured flag is not flagged on no
  evidence, and a variable parent with no direct price is fine.
  Found by running the tool on a real 4,751-product catalog: only 3
  products were featured, and one of them was out of stock, so a
  featured spot promoted a product nobody could buy; another
  featured product is an external ask-for-price item with its
  WhatsApp link and is correctly not flagged for having no price.
- A partial-update file carrying only one price column no longer
  flags every empty cell as a missing price. Found by running the
  tool on a real 16-row partial import (ID + SKU + dimensions + Sale
  price, setting one product's sale price): the 15 rows with an empty
  Sale price were all reported as having no valid price, although the
  file carries no Regular price column and those products' prices
  live in the store. An empty cell in the single price column now
  means no price is being set; a value that is present but invalid is
  flagged as the new `invalid_price`, and a partial file carrying
  both price columns empty still reports `missing_price`.
- A file whose only recognised columns are the ID and SKU is now
  refused instead of reported clean. Found by running the tool on a
  real 9-row internal spec sheet (ID + SKU plus custom columns such
  as «سقوط النجفة» and «ريموت كنترول»): nothing in it was checkable,
  yet the tool said "checked 9 products, no problems" — a false clean
  verdict on a file that is not a WooCommerce import at all. A
  partial-update file must now carry at least one recognised column
  beyond the identifiers; real partial imports (ID + SKU + height,
  9 rows, and ID + SKU + width + height, 2 rows) still check cleanly.
- The missing-dimensions check now only checks the dimension columns
  the file actually carries. Found by running the tool on a real
  21-row partial-update import file correcting width and height only
  (ID + SKU + «العرض (سنتيميتر)» + «الارتفاع (سنتيميتر)»): every row
  was flagged "missing dimensions: length" although the file never
  claimed to carry a length column, burying any real problem in the
  columns being updated. An empty or invalid value in a dimension
  column that is present is still flagged, and a full export carrying
  all three columns is checked exactly as before.
- The Visibility column («إمكانية العرض في الكاتلوج») is now read,
  with a new `published_hidden` check: a published product set to
  "hidden" visibility is absent from both the shop catalog and
  search, reachable only by direct link. Partial visibility
  ("catalog" or "search" only) is a deliberate merchandising choice
  and is not flagged, and neither is a draft or private product
  being hidden. Found by running the tool on a real 4,751-product
  catalog: 210 published, in-stock, priced products were hidden this
  way and looked exactly like visible ones to the checker.
- The Parent column («الأب») is now read, with two new checks:
  `variation_value_not_in_parent` flags a variation whose attribute
  value its parent product does not offer (a dead combination
  customers cannot select), and `invalid_attribute_default` flags an
  attribute default that is none of the attribute's values.
  Variations name global attributes by taxonomy ("pa_اللون") and carry
  values as URL-encoded term slugs ("دهبي-شامبين", "120-سم") while
  parents list display names ("دهبي شامبين", "120 سم"), so values are
  compared after decoding and folding slug separators; parents are
  resolved by SKU or by the exporter's "id:NNN" reference, an empty
  variation value ("any") stays legitimate, and a variation whose
  parent row is not in the file is not flagged. Found by running the
  tool on a real 4,751-product catalog: 3 variations sell a colour
  their parent does not offer, hidden among 29 slug-spelled values
  that do match once decoded.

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
