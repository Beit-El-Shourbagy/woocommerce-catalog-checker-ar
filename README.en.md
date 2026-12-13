# WooCommerce Catalog Checker (Arabic-friendly)

A free, open-source CLI that audits a WooCommerce product export CSV and finds catalog problems before your customers do:

- Products with no valid price
- Products with no image
- Missing or duplicate SKUs
- Missing or very short descriptions
- Products with no category
- Published products that are out of stock or have zero stock
- Missing weight or dimensions (when those columns exist in the export)
- Duplicate product names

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
