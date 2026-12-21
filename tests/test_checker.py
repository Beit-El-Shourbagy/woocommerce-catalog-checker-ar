import csv
import io
import tempfile
import unittest
from pathlib import Path

from woocommerce_catalog_checker_ar.checker import check_rows, load_rows
from woocommerce_catalog_checker_ar.cli import main

HEADER = ["ID", "Type", "SKU", "Name", "Published", "Short description", "Description",
          "In stock?", "Stock", "Weight (kg)", "Length (cm)", "Width (cm)", "Height (cm)",
          "Sale price", "Regular price", "Categories", "Images"]

GOOD = ["1", "simple", "A-1", "منتج جيد", "1",
        "وصف قصير كافٍ لشرح المنتج وفوائده للعميل بشكل واضح ومفيد", "",
        "1", "5", "1.5", "10", "10", "10", "", "100", "تصنيف", "https://example.com/a.jpg"]


def write_csv(rows, header=HEADER):
    handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8")
    writer = csv.writer(handle)
    writer.writerow(header)
    writer.writerows(rows)
    handle.close()
    return handle.name


def codes(rows):
    return [issue.code for issue in check_rows(load_rows(write_csv(rows)))]


class CheckerTests(unittest.TestCase):
    def test_good_product_has_no_issues(self):
        self.assertEqual(codes([GOOD]), [])

    def test_missing_everything(self):
        row = ["2", "simple", "", "منتج ناقص", "1", "", "", "0", "0", "", "", "", "", "", "", "", ""]
        found = codes([row])
        for expected in ("missing_sku", "missing_price", "missing_image", "missing_category",
                         "missing_description", "out_of_stock", "missing_weight", "missing_dimensions"):
            self.assertIn(expected, found)

    def test_duplicate_sku_and_name(self):
        found = codes([GOOD, GOOD])
        self.assertIn("duplicate_sku", found)
        self.assertIn("duplicate_name", found)

    def test_short_description_and_decimal_comma_price(self):
        row = list(GOOD)
        row[5] = "قصير"
        row[14] = "450,00"
        found = codes([row])
        self.assertIn("short_description", found)
        self.assertNotIn("missing_price", found)

    def test_variable_parent_needs_no_price(self):
        row = list(GOOD)
        row[1] = "variable"
        row[14] = ""
        self.assertNotIn("missing_price", codes([row]))

    def test_arabic_headers(self):
        header = ["المعرف", "النوع", "SKU", "الاسم", "منشور", "الوصف القصير", "الوصف",
                  "متوفر في المخزون؟", "المخزون", "الوزن (كجم)", "الطول (سم)", "العرض (سم)",
                  "الارتفاع (سم)", "سعر التخفيض", "السعر العادي", "التصنيفات", "الصور"]
        rows = load_rows(write_csv([GOOD], header=header))
        self.assertEqual(check_rows(rows), [])

    def test_real_woocommerce_arabic_export_headers(self):
        # Header names exactly as WooCommerce's Arabic exporter writes them
        # (found by running the tool on a real store export: the regular
        # price, SKU, published, stock, weight and dimension columns were
        # silently ignored, producing false missing-price issues).
        header = ["المعرف", "النوع", "رمز المنتج (SKU)", "الاسم", "تم النشر",
                  "وصف قصير", "الوصف", "متوفر؟", "المخزون", "الوزن (كيلوجرام)",
                  "الطول (سنتيميتر)", "العرض (سنتيميتر)", "الارتفاع (سنتيميتر)",
                  "سعر التخفيض", "السعر الافتراضي", "التصنيفات", "الصور"]
        rows = load_rows(write_csv([GOOD], header=header))
        self.assertEqual(rows[0]["sku"], "A-1")
        self.assertEqual(rows[0]["regular_price"], "100")
        self.assertEqual(check_rows(rows), [])
        # A published, out-of-stock product with no SKU is now caught.
        bad = list(GOOD)
        bad[2] = ""
        bad[7] = "0"
        found = [i.code for i in check_rows(load_rows(write_csv([bad], header=header)))]
        self.assertIn("missing_sku", found)
        self.assertIn("out_of_stock", found)

    def test_variation_sharing_parent_name_is_not_duplicate(self):
        # Found by running the tool on a real merged catalog: variations
        # legitimately carry the parent product's name in the export, so
        # flagging them as duplicate names is a false positive (11 of the
        # 20 duplicate-name issues on that catalog were variations).
        variation = list(GOOD)
        variation[0] = "2"
        variation[1] = "variation"
        variation[2] = "A-1-RED"
        self.assertNotIn("duplicate_name", codes([GOOD, variation]))
        self.assertNotIn("duplicate_name", codes([variation, GOOD]))

    def test_compound_type_values(self):
        # WooCommerce writes compound types such as "simple, virtual";
        # the base type must still be recognised.
        variable = list(GOOD)
        variable[1] = "variable, virtual"
        variable[14] = ""
        self.assertNotIn("missing_price", codes([variable]))
        simple = list(GOOD)
        simple[1] = "simple, virtual"
        simple[14] = ""
        self.assertIn("missing_price", codes([simple]))

    def test_external_product_needs_url_not_price(self):
        # Found by running the tool on a real catalog: external
        # ask-for-price products (buy button links to WhatsApp) carry no
        # price on purpose, so 138 of 139 were falsely flagged
        # missing_price, while the 4 with no external URL at all — the
        # genuinely broken ones — were not distinguished.
        header = HEADER + ["External URL"]
        ask_price = list(GOOD) + ["https://wa.me/201000000000"]
        ask_price[1] = "external"
        ask_price[14] = ""
        found = [i.code for i in check_rows(load_rows(write_csv([ask_price], header=header)))]
        self.assertNotIn("missing_price", found)
        self.assertNotIn("missing_external_url", found)
        broken = list(ask_price)
        broken[-1] = ""
        found = [i.code for i in check_rows(load_rows(write_csv([broken], header=header)))]
        self.assertIn("missing_external_url", found)
        self.assertNotIn("missing_price", found)
        # Arabic exporter header for the same column.
        arabic = list(header)
        arabic[-1] = "رابط خارجي"
        rows = load_rows(write_csv([ask_price], header=arabic))
        self.assertEqual(rows[0]["external_url"], "https://wa.me/201000000000")

    def test_duplicate_image_in_product(self):
        # Found by running the tool on a real catalog: 3 published,
        # visible products listed the same image URL twice in their
        # gallery (4 images, 3 unique), which the missing-image check
        # alone cannot see.
        row = list(GOOD)
        row[16] = ("https://example.com/a.jpg, https://example.com/b.jpg, "
                   "https://example.com/a.jpg")
        self.assertIn("duplicate_image", codes([row]))
        row[16] = "https://example.com/a.jpg, https://example.com/b.jpg"
        self.assertNotIn("duplicate_image", codes([row]))

    def test_duplicate_attribute_name_and_value(self):
        # Found by running the tool on a real catalog: 72 published,
        # visible products carried the same attribute name twice (a local
        # attribute plus a global one with the same label), both shown to
        # customers and often with conflicting values, and 4 products
        # repeated the same value inside one attribute. Attribute columns
        # were not read at all, so neither was visible to the checker.
        header = HEADER + ["Attribute 1 name", "Attribute 1 value(s)",
                           "Attribute 1 visible", "Attribute 1 global",
                           "Attribute 2 name", "Attribute 2 value(s)",
                           "Attribute 2 visible", "Attribute 2 global"]
        row = list(GOOD) + ["اللون", "بني", "1", "0",
                            "اللون", "بني, بني", "1", "1"]
        found = [i.code for i in check_rows(load_rows(write_csv([row], header=header)))]
        self.assertIn("duplicate_attribute", found)
        self.assertIn("duplicate_attribute_value", found)
        # Arabic exporter headers for the same columns, with the second
        # occurrence hidden from customers: no duplicate is shown, so no
        # duplicate_attribute issue.
        arabic = HEADER + ["اسم السمة 1", "قيمة/قيم السمة 1", "عرض السمة 1",
                           "سمة عالمية 1", "اسم السمة 2", "قيمة/قيم السمة 2",
                           "عرض السمة 2", "سمة عالمية 2"]
        hidden = list(GOOD) + ["اللون", "بني", "1", "0",
                               "اللون", "أسود", "0", "1"]
        found = [i.code for i in check_rows(load_rows(write_csv([hidden], header=arabic)))]
        self.assertNotIn("duplicate_attribute", found)
        self.assertNotIn("duplicate_attribute_value", found)


    def test_partial_update_file_without_name_column(self):
        # Found by running the tool on real update-existing import files
        # (ID + Images only, used to refresh product galleries in bulk):
        # the checker refused the whole file for having no Name column,
        # so even the checks that do apply (duplicate gallery image,
        # duplicate ID overwriting an earlier row) never ran.
        header = ["ID", "Images"]
        rows = [["10", "https://example.com/a.jpg, https://example.com/a.jpg"],
                ["10", "https://example.com/b.jpg"],
                ["11", "https://example.com/c.jpg"]]
        found = [i.code for i in check_rows(load_rows(write_csv(rows, header=header)))]
        self.assertIn("duplicate_image", found)
        self.assertIn("duplicate_id", found)
        self.assertNotIn("missing_name", found)
        self.assertNotIn("missing_sku", found)
        self.assertNotIn("missing_price", found)
        # A file with neither a name nor an ID/SKU is still unreadable.
        with self.assertRaises(ValueError):
            load_rows(write_csv([["x"]], header=["Images"]))

    def test_missing_brand_and_invalid_gtin(self):
        # Found by running the tool on a real 4,751-product catalog: the
        # Brands column was not read at all, so 307 published, visible
        # products with no brand (in a store that brands most of its
        # catalog, which Google Merchant relies on) were invisible, and
        # the catalog's only GTIN was "5800" — not a valid GTIN/UPC/EAN
        # length — which no check caught either.
        header = HEADER + ["Brands", "GTIN, UPC, EAN, or ISBN"]
        branded = list(GOOD) + ["لومينا", "4006381333931"]
        found = [i.code for i in check_rows(load_rows(write_csv([branded], header=header)))]
        self.assertNotIn("missing_brand", found)
        self.assertNotIn("invalid_gtin", found)
        unbranded = list(GOOD) + ["", "5800"]
        unbranded[0] = "2"
        unbranded[2] = "A-2"
        unbranded[3] = "منتج آخر"
        found = [i.code for i in check_rows(
            load_rows(write_csv([branded, unbranded], header=header)))]
        self.assertIn("missing_brand", found)
        self.assertIn("invalid_gtin", found)
        # The same GTIN on two products is a duplicate identifier.
        twin = list(branded)
        twin[0] = "3"
        twin[2] = "A-3"
        twin[3] = "منتج ثالث"
        found = [i.code for i in check_rows(
            load_rows(write_csv([branded, twin], header=header)))]
        self.assertIn("duplicate_gtin", found)
        # A store that does not use brands at all (column present in
        # every modern export, but empty on every row) is not flagged
        # on every product.
        found = [i.code for i in check_rows(
            load_rows(write_csv([unbranded], header=header)))]
        self.assertNotIn("missing_brand", found)
        # Arabic exporter headers for the same columns.
        arabic = HEADER + ["العلامات التجارية", "GTIN، أو UPC، أو EAN، أو ISBN"]
        rows = load_rows(write_csv([branded], header=arabic))
        self.assertEqual(rows[0]["brands"], "لومينا")
        self.assertEqual(rows[0]["gtin"], "4006381333931")

    def test_unreadable_file_raises(self):
        path = write_csv([["x"]], header=["foo"])
        with self.assertRaises(ValueError):
            load_rows(path)

    def test_cli_exit_codes(self):
        good = write_csv([GOOD])
        bad = write_csv([["2", "simple", "", "ناقص", "1", "", "", "0", "0",
                          "", "", "", "", "", "", "", ""]])
        self.assertEqual(main([good]), 0)
        self.assertEqual(main([bad]), 1)
        self.assertEqual(main(["/nonexistent/products.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
