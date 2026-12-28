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

    def test_partial_update_dimensions_only_check_columns_present(self):
        # Found by running the tool on a real partial-update import
        # file carrying only ID, SKU, width and height (21 rows
        # correcting two dimensions): every row was flagged
        # "missing dimensions: length" although the file never claimed
        # to carry a length column. Only the dimension columns present
        # in the file may be checked, and an empty value in one of
        # those is still flagged.
        header = ["ID", "SKU", "العرض (سنتيميتر)", "الارتفاع (سنتيميتر)"]
        rows = [["10", "A-10", "40", "60"],
                ["11", "A-11", "", "60"]]
        issues = check_rows(load_rows(write_csv(rows, header=header)))
        found = [i.code for i in issues]
        self.assertEqual(found, ["missing_dimensions"])
        self.assertIn("width", issues[0].message_en)
        self.assertNotIn("length", issues[0].message_en)

    def test_partial_update_single_price_column_empty_is_not_missing_price(self):
        # Found by running the tool on a real 16-row partial-update
        # import (ID + SKU + dimensions + Sale price, where only one
        # product's sale price was being set): the 15 rows with an
        # empty Sale price were all flagged "no valid price", although
        # the file carries no Regular price column at all — the
        # products' prices live in the store, and an empty sale price
        # means no sale price is being set, not that the product is
        # unpriced. A value that is present but invalid is still
        # flagged, and a partial file carrying both price columns
        # empty still reports a missing price.
        header = ["ID", "SKU", "Length (cm)", "Width (cm)", "Height (cm)",
                  "Sale price"]
        rows = [["10", "A-10", "60", "60", "100", ""],
                ["11", "A-11", "60", "60", "100", "4950"],
                ["12", "A-12", "60", "60", "100", "abc"],
                ["13", "A-13", "60", "60", "100", "0"]]
        found = [i.code for i in check_rows(load_rows(write_csv(rows, header=header)))]
        self.assertEqual(found, ["invalid_price", "invalid_price"])
        both = ["ID", "SKU", "Regular price", "Sale price"]
        found = [i.code for i in check_rows(
            load_rows(write_csv([["10", "A-10", "", ""]], header=both)))]
        self.assertEqual(found, ["missing_price"])

    def test_id_sku_with_only_unknown_columns_is_not_a_clean_check(self):
        # Found by running the tool on a real 9-row internal spec sheet
        # (ID + SKU + custom Arabic columns such as «سقوط النجفة» and
        # «ريموت كنترول»): the only recognised columns were the ID and
        # SKU, yet the tool reported "checked 9 products, no problems"
        # although there was nothing checkable in the file — a false
        # clean verdict on a file that is not a WooCommerce import at
        # all. A partial-update file must carry at least one recognised
        # column beyond the identifiers.
        header = ["ID", "SKU", "سقوط النجفة", "ريموت كنترول"]
        rows = [["10", "A-10", "قابل للتحكم حتى 100 سم", "لا"]]
        with self.assertRaises(ValueError):
            load_rows(write_csv(rows, header=header))
        with self.assertRaises(ValueError):
            load_rows(write_csv([["10", "A-10"]], header=["ID", "SKU"]))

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

    def test_variation_value_not_in_parent_and_bad_default(self):
        # Found by running the tool on a real catalog: variation rows
        # name global attributes by taxonomy ("pa_اللون") and carry the
        # value as a URL-encoded slug ("دهبي-شامبين") while the parent
        # lists display names ("دهبي شامبين, ذهبي"), so a variation
        # whose colour the parent does not offer at all was invisible.
        header = HEADER + ["Parent", "Attribute 1 name",
                           "Attribute 1 value(s)", "Attribute 1 default"]
        parent = list(GOOD) + ["", "اللون", "دهبي شامبين, ذهبي", "دهبي-شامبين"]
        parent[1] = "variable"
        parent[14] = ""
        ok = list(GOOD) + ["A-1", "pa_اللون", "دهبي-شامبين", ""]
        ok[0], ok[1], ok[2] = "2", "variation", "A-1-C1"
        bad = list(GOOD) + ["id:1", "pa_اللون", "%d8%a3%d8%b3%d9%88%d8%af", ""]
        bad[0], bad[1], bad[2] = "3", "variation", "A-1-C2"
        found = [i.code for i in check_rows(
            load_rows(write_csv([parent, ok], header=header)))]
        self.assertNotIn("variation_value_not_in_parent", found)
        self.assertNotIn("invalid_attribute_default", found)
        found = [i.code for i in check_rows(
            load_rows(write_csv([parent, ok, bad], header=header)))]
        self.assertEqual(found.count("variation_value_not_in_parent"), 1)
        # A default that is none of the attribute's values preselects
        # nothing in the storefront.
        parent[20] = "فضي"
        found = [i.code for i in check_rows(
            load_rows(write_csv([parent, ok], header=header)))]
        self.assertIn("invalid_attribute_default", found)

    def test_published_but_hidden_from_catalog(self):
        # Found by running the tool on a real 4,751-product catalog: the
        # Visibility column was not read at all, so 210 published,
        # in-stock, priced products set to "hidden" — absent from both
        # the shop catalog and search, reachable only by direct link —
        # looked exactly like visible ones to the checker.
        header = HEADER + ["Visibility in catalog"]
        hidden = list(GOOD) + ["hidden"]
        found = [i.code for i in check_rows(load_rows(write_csv([hidden], header=header)))]
        self.assertIn("published_hidden", found)
        # Partial visibility is a deliberate merchandising choice.
        for visibility in ("visible", "catalog", "search"):
            row = list(GOOD) + [visibility]
            found = [i.code for i in check_rows(load_rows(write_csv([row], header=header)))]
            self.assertNotIn("published_hidden", found)
        # A draft/private product being hidden is expected, not an issue.
        draft = list(hidden)
        draft[4] = "0"
        found = [i.code for i in check_rows(load_rows(write_csv([draft], header=header)))]
        self.assertNotIn("published_hidden", found)
        # Arabic exporter header for the same column.
        arabic = HEADER + ["إمكانية العرض في الكاتلوج"]
        rows = load_rows(write_csv([hidden], header=arabic))
        self.assertEqual(rows[0]["visibility"], "hidden")

    def test_featured_product_must_be_purchasable(self):
        # Found by running the tool on a real 4,751-product catalog: only
        # 3 products were featured, and one of them was out of stock, so
        # a featured spot promoted a product nobody could buy; another
        # featured product is an external ask-for-price item with its
        # WhatsApp link, correctly not flagged for having no price. The
        # featured column was not read at all.
        header = HEADER + ["Visibility in catalog", "Is featured?"]
        good = list(GOOD) + ["visible", "1"]
        found = [i.code for i in check_rows(load_rows(write_csv([good], header=header)))]
        self.assertNotIn("featured_not_purchasable", found)
        for mutate in (
                lambda r: r.__setitem__(14, ""),          # no price
                lambda r: r.__setitem__(7, "0"),          # out of stock
                lambda r: r.__setitem__(17, "hidden"),    # hidden
                lambda r: r.__setitem__(4, "0")):         # unpublished
            row = list(good)
            mutate(row)
            found = [i.code for i in check_rows(load_rows(write_csv([row], header=header)))]
            self.assertIn("featured_not_purchasable", found)
        # A variable parent legitimately has no direct price; featured
        # and in stock is fine. A non-featured broken product is only
        # flagged by its own checks, not this one.
        variable = list(good)
        variable[1] = "variable"
        variable[14] = ""
        found = [i.code for i in check_rows(load_rows(write_csv([variable], header=header)))]
        self.assertNotIn("featured_not_purchasable", found)
        plain = list(good)
        plain[18] = "0"
        plain[14] = ""
        found = [i.code for i in check_rows(load_rows(write_csv([plain], header=header)))]
        self.assertNotIn("featured_not_purchasable", found)
        # A partial-update file that only sets the featured flag carries
        # no evidence the product is broken, so it is not flagged.
        partial = [["10", "A-10", "1"]]
        found = [i.code for i in check_rows(load_rows(
            write_csv(partial, header=["ID", "SKU", "Is featured?"])))]
        self.assertNotIn("featured_not_purchasable", found)
        # Arabic exporter header for the same column.
        arabic = HEADER + ["إمكانية العرض في الكاتلوج", "هل هي مميزة؟"]
        rows = load_rows(write_csv([good], header=arabic))
        self.assertEqual(rows[0]["featured"], "1")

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
