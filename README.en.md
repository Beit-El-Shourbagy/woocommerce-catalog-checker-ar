# WooCommerce Catalog Checker (Arabic-friendly)

A free, open-source CLI that audits a WooCommerce product export CSV and finds catalog problems before your customers do:

- Products with no valid price
- Products with no image, or with the same image listed twice in their gallery
- Missing or duplicate SKUs
- Missing or very short descriptions
- Products with no category
- Variation values the parent product does not offer at all (a dead combination customers cannot select), and attribute defaults that are none of the attribute's values — understanding the URL-encoded slug spelling variations carry versus the parent's display names
- Products with no brand when the store actually uses brands (a store that never brands anything is not flagged on every product), and GTIN/UPC/EAN/ISBN values that are malformed (wrong length or check digit) or duplicated across products
- Published products that are out of stock or have zero stock
- Published products hidden from both catalog and search (reachable only by direct link); partial visibility (catalog-only or search-only) is a deliberate choice and is not flagged
- Missing weight or dimensions (when those columns exist in the export)
- Duplicate product names (variations are exempt: they carry the parent product's name)
- The same attribute name listed more than once on a product and shown to customers twice (often a local attribute plus a global one with the same label and conflicting values), or the same value repeated inside one attribute
- External (ask-for-price) products with no external URL, whose buy button leads nowhere (they are exempt from the price check: their price is optional)
- Featured products customers cannot actually buy: a featured slot in the storefront promoting a product that is unpublished, hidden from catalog and search, out of stock, or unpriced (external products with their URL are fine; each reason is judged only from columns the file actually carries, so a partial file that only sets the featured flag is not flagged without evidence, and a variable parent with no direct price is fine)
- Partial-update import files (update-existing: an ID or SKU plus only the columns being changed, e.g. ID + Images) are checked on the columns they carry instead of being refused for having no Name column, and a repeated product ID in one file is flagged because the later row overwrites the earlier one on import; a file whose only recognised columns are the ID and SKU (e.g. an internal spec sheet with custom columns) is refused rather than reported clean, since there is nothing checkable in it; a partial file carrying only one price column (e.g. Sale price) does not flag its empty cells as unpriced products, because the other price already lives in the store, while a present but invalid price value is flagged

It understands Arabic and English headers from WooCommerce's built-in exporter and runs fully offline — no data leaves your machine.

## Install and run

```bash
pip install woocommerce-catalog-checker-ar
woocommerce-catalog-check products.csv
woocommerce-catalog-check products.csv --format json --output report.json
woocommerce-catalog-check products.csv --format csv --output report.csv
```

Export your products from WordPress admin → Products → Export.

Exit code `0` means no issues, `1` means issues were found, and `2` means the file could not be read.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Header aliases for other exporters and translations are welcome.

## License

MIT — see [LICENSE](LICENSE).
