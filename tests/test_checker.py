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
