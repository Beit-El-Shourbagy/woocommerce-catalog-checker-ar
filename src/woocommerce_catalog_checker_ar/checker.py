"""Checks for WooCommerce product export CSV files.

The checker understands the column names used by WooCommerce's built-in
product exporter in English and Arabic, plus common normalized headers
produced by other export tools.
"""
from __future__ import annotations

import csv
import html
import re
from urllib.parse import unquote
from dataclasses import asdict, dataclass
from pathlib import Path

# Canonical field -> accepted header names (compared after normalization).
ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("id", "المعرف", "رقم المنتج"),
    "type": ("type", "النوع"),
    "sku": ("sku", "رمز المنتج", "رمز المنتج (sku)", "كود المنتج"),
    "name": ("name", "product name", "title", "الاسم", "اسم المنتج", "العنوان"),
    "published": ("published", "منشور", "تم النشر"),
    "visibility": ("visibility in catalog", "visibility", "إمكانية العرض في الكاتلوج"),
    "featured": ("is featured?", "featured", "هل هي مميزة؟", "مميز"),
    "short_description": ("short description", "الوصف القصير", "وصف قصير"),
    "description": ("description", "الوصف"),
    "in_stock": ("in stock?", "in stock", "in_stock", "متوفر في المخزون؟", "متوفر في المخزون", "حالة المخزون", "متوفر؟"),
    "stock": ("stock", "stock qty", "stock_qty", "stock quantity", "المخزون", "كمية المخزون"),
    "weight": ("weight (kg)", "weight_kg", "weight", "الوزن (كجم)", "الوزن (كيلوجرام)", "الوزن"),
    "length": ("length (cm)", "length_cm", "length", "الطول (سم)", "الطول (سنتيميتر)", "الطول"),
    "width": ("width (cm)", "width_cm", "width", "العرض (سم)", "العرض (سنتيميتر)", "العرض"),
    "height": ("height (cm)", "height_cm", "height", "الارتفاع (سم)", "الارتفاع (سنتيميتر)", "الارتفاع"),
    "sale_price": ("sale price", "sale_price", "سعر التخفيض", "سعر البيع"),
    "regular_price": ("regular price", "regular_price", "price", "السعر العادي", "السعر الافتراضي", "السعر"),
    "categories": ("categories", "category", "التصنيفات", "التصنيف", "الفئات"),
    "images": ("images", "image", "الصور", "الصورة"),
    "external_url": ("external url", "رابط خارجي"),
    "parent": ("parent", "الأب"),
    "brands": ("brands", "brand", "العلامات التجارية", "العلامة التجارية"),
    "gtin": ("gtin, upc, ean, or isbn", "gtin, upc, ean or isbn",
             "gtin، أو upc، أو ean، أو isbn", "gtin", "upc", "ean", "isbn"),
}

MIN_DESCRIPTION_CHARS = 40

_TRUE = {"1", "yes", "true", "y", "نعم"}
_FALSE = {"0", "no", "false", "n", "لا", "-1"}


def _normalize_header(header: str) -> str:
    return re.sub(r"\s+", " ", (header or "").strip().lower().lstrip("\ufeff"))


_HEADER_TO_FIELD: dict[str, str] = {}
for _field, _names in ALIASES.items():
    for _name in _names:
        _HEADER_TO_FIELD[_normalize_header(_name)] = _field

# Attribute columns are numbered ("Attribute 1 name", «اسم السمة 1», ...),
# so they are matched by pattern rather than by exact alias. Each becomes
# a canonical field such as "attribute_1_name" / "attribute_1_values".
_ATTRIBUTE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^attribute (\d+) name$"), "name"),
    (re.compile(r"^اسم السمة (\d+)$"), "name"),
    (re.compile(r"^attribute (\d+) value\(s\)$"), "values"),
    (re.compile(r"^قيمة/قيم السمة (\d+)$"), "values"),
    (re.compile(r"^attribute (\d+) visible$"), "visible"),
    (re.compile(r"^عرض السمة (\d+)$"), "visible"),
    (re.compile(r"^attribute (\d+) global$"), "global"),
    (re.compile(r"^سمة عالمية (\d+)$"), "global"),
    (re.compile(r"^attribute (\d+) default$"), "default"),
    (re.compile(r"^سمة افتراضية (\d+)$"), "default"),
)


def _attribute_field(header: str) -> str | None:
    normalized = _normalize_header(header)
    for pattern, kind in _ATTRIBUTE_PATTERNS:
        match = pattern.match(normalized)
        if match:
            return f"attribute_{match.group(1)}_{kind}"
    return None


@dataclass
class Issue:
    row: int
    sku: str
    field: str
    code: str
    message_ar: str
    message_en: str

    def to_dict(self) -> dict:
        return asdict(self)


def load_rows(path: str | Path) -> list[dict[str, str]]:
    """Read a WooCommerce export CSV into canonical-field dictionaries.

    Raises ValueError/OSError for unreadable files or files without a
    recognisable product-name column.
    """
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(8192)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(handle, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("الملف فارغ أو بلا عناوين أعمدة / Empty file or no header row")
        field_map: dict[str, str] = {}
        for header in reader.fieldnames:
            field = _HEADER_TO_FIELD.get(_normalize_header(header)) or _attribute_field(header)
            if field and field not in field_map.values():
                field_map[header] = field
        fields = set(field_map.values())
        # Partial-update import files (update-existing) legitimately carry
        # only an ID or SKU plus the columns being changed — e.g. ID +
        # Images to refresh galleries in bulk — and no Name column. Those
        # are checkable for the columns they do carry; a file with neither
        # a name nor an ID/SKU is not a product file at all. The columns
        # beyond the identifiers must also be recognised: an internal
        # spec sheet carrying ID + SKU plus only custom columns the
        # checker does not know has nothing checkable in it, and calling
        # it "checked, no problems" would be a false clean verdict.
        if "name" not in fields and not (
                fields & {"id", "sku"} and fields - {"id", "sku"}):
            raise ValueError(
                "لم نجد عمود اسم المنتج (Name/الاسم) ولا معرفًا (ID/SKU) مع أعمدة قابلة للفحص؛ "
                "تأكد أن الملف تصدير أو استيراد منتجات WooCommerce"
                " / No product name column, and no ID/SKU with checkable columns; "
                "is this a WooCommerce product export or import file?"
            )
        rows: list[dict[str, str]] = []
        for raw in reader:
            row = {field: (raw.get(header) or "").strip() for header, field in field_map.items()}
            if any(row.values()):
                rows.append(row)
    return rows


def _parse_number(value: str) -> float | None:
    text = (value or "").strip().replace("\u00a0", "")
    if not text:
        return None
    # WooCommerce exports may use a decimal comma (e.g. "450,00").
    if re.fullmatch(r"-?\d+,\d+", text):
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _plain_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _valid_gtin(value: str) -> bool:
    """True for a plausible GTIN/UPC/EAN/ISBN identifier.

    GTIN-8/12/13/14 are all digits with a check digit; ISBN-10 is nine
    digits plus a digit or X. Anything else (such as a 4-digit internal
    code typed into the GTIN field) is rejected by marketplaces and
    Google Merchant, so it is worth flagging rather than trusting.
    """
    text = re.sub(r"[\s-]", "", (value or "").strip()).upper()
    if re.fullmatch(r"\d{9}[\dX]", text):
        return True
    if not text.isdigit() or len(text) not in (8, 12, 13, 14):
        return False
    digits = [int(char) for char in text]
    total = sum(digit * (3 if index % 2 == 0 else 1)
                for index, digit in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == digits[-1]


def _is_published(row: dict[str, str]) -> bool:
    value = (row.get("published") or "").strip().lower()
    if not value:
        return True
    return value in _TRUE


def _attribute_key(name: str) -> str:
    """Attribute identity across spellings.

    Variations name global attributes by taxonomy ("pa_color",
    "pa_اللون") where other rows use the label ("Color", "اللون").
    """
    key = re.sub(r"\s+", " ", (name or "").strip().lower())
    return key[3:] if key.startswith("pa_") else key


def _value_key(value: str) -> str:
    """Attribute value identity across slug and display spellings.

    A parent lists display names ("دهبي شامبين", "أسود × ذهبي",
    "120 سم") while variation values and defaults carry the term
    slug, URL-encoded when non-ASCII ("دهبي-شامبين",
    "أسود-x-ذهبي", "120-سم"). Compare after decoding and folding
    slug separators back to spaces so the two spellings match.
    """
    text = unquote((value or "").strip()).lower().replace("×", "x")
    return re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", text)).strip()


def _row_attributes(row: dict[str, str]) -> dict[str, tuple[str, list[str], str]]:
    """This row's attributes: key -> (display name, values, default)."""
    attributes: dict[str, tuple[str, list[str], str]] = {}
    for key in row:
        match = re.fullmatch(r"attribute_(\d+)_name", key)
        if not match:
            continue
        number = match.group(1)
        name = (row.get(key) or "").strip()
        if not name:
            continue
        values = [value.strip() for value in
                  (row.get(f"attribute_{number}_values") or "").split(",")
                  if value.strip()]
        default = (row.get(f"attribute_{number}_default") or "").strip()
        attributes.setdefault(_attribute_key(name), (name, values, default))
    return attributes


def check_rows(rows: list[dict[str, str]]) -> list[Issue]:
    issues: list[Issue] = []
    seen_sku: dict[str, int] = {}
    seen_name: dict[str, int] = {}
    seen_id: dict[str, int] = {}
    seen_gtin: dict[str, int] = {}
    present = set().union(*(row.keys() for row in rows)) if rows else set()
    has_weight = "weight" in present
    # Only the dimension columns the file actually carries may be
    # checked: a partial-update import correcting width and height
    # alone must not flag every row for a length column it never had.
    dimension_fields = [field for field in ("length", "width", "height")
                        if field in present]
    # The Brands column exists in every modern WooCommerce export, even
    # for stores that never use brands. Only flag a missing brand when
    # the store demonstrably brands its catalog (some row has one), so
    # a brandless store is not flagged on every single product.
    store_uses_brands = any((row.get("brands") or "").strip() for row in rows)

    # Variations reference their parent by SKU, or by "id:NNN" when the
    # parent has no SKU. Index both so a variation can be checked
    # against the attribute values its parent actually offers.
    by_sku: dict[str, dict[str, str]] = {}
    by_id: dict[str, dict[str, str]] = {}
    for row in rows:
        if (row.get("sku") or "").strip():
            by_sku.setdefault(row["sku"].strip().lower(), row)
        if (row.get("id") or "").strip():
            by_id.setdefault(row["id"].strip(), row)

    def add(row_no: int, sku: str, field: str, code: str, ar: str, en: str) -> None:
        issues.append(Issue(row_no, sku, field, code, ar, en))

    for index, row in enumerate(rows, start=2):  # row 1 is the header
        sku = (row.get("sku") or "").strip()
        name = (row.get("name") or "").strip()
        # WooCommerce writes compound types such as "simple, virtual".
        ptypes = {part.strip() for part in (row.get("type") or "").lower().split(",") if part.strip()}
        is_variation = "variation" in ptypes

        # A repeated ID in one file means the later row silently
        # overwrites the earlier one on import.
        product_id = (row.get("id") or "").strip()
        if product_id:
            if product_id in seen_id:
                add(index, sku, "id", "duplicate_id",
                    f"معرف منتج مكرر في الملف (ظهر أول مرة في صف {seen_id[product_id]})؛ الصف اللاحق سيكتب فوق السابق عند الاستيراد",
                    f"Duplicate product ID in the file (first seen on row {seen_id[product_id]}); "
                    "the later row overwrites the earlier one on import")
            else:
                seen_id[product_id] = index

        if "name" not in present:
            # Partial-update file: no name column to check.
            pass
        elif not name:
            add(index, sku, "name", "missing_name", "اسم المنتج مفقود", "Product name is missing")
        elif is_variation:
            # Variations legitimately carry the parent product's name.
            pass
        else:
            key = re.sub(r"\s+", " ", name.lower())
            if key in seen_name:
                add(index, sku, "name", "duplicate_name",
                    f"اسم منتج مكرر (ظهر أول مرة في صف {seen_name[key]})",
                    f"Duplicate product name (first seen on row {seen_name[key]})")
            else:
                seen_name[key] = index

        if not sku:
            if not is_variation and "sku" in present:
                add(index, sku, "sku", "missing_sku", "لا يوجد SKU للمنتج", "Product has no SKU")
        else:
            key = sku.lower()
            if key in seen_sku:
                add(index, sku, "sku", "duplicate_sku",
                    f"SKU مكرر (ظهر أول مرة في صف {seen_sku[key]})",
                    f"Duplicate SKU (first seen on row {seen_sku[key]})")
            else:
                seen_sku[key] = index

        # Variable/grouped parents legitimately have no direct price, and
        # external (affiliate / ask-for-price) products may omit the price
        # because their buy button links out instead.
        if not ptypes & {"variable", "grouped", "external"} and present & {"regular_price", "sale_price"}:
            regular = _parse_number(row.get("regular_price", ""))
            sale = _parse_number(row.get("sale_price", ""))
            price_columns = present & {"regular_price", "sale_price"}
            if "name" not in present and len(price_columns) == 1:
                # Partial-update file carrying only one price column
                # (e.g. dimensions plus Sale price, setting one
                # product's sale price): the other price lives in the
                # store, so an empty cell means no price is being set
                # here — not that the product is unpriced. Only a value
                # that is present but invalid is a problem.
                field = next(iter(price_columns))
                raw = (row.get(field) or "").strip()
                value = _parse_number(raw)
                if raw and (value is None or value <= 0):
                    add(index, sku, "price", "invalid_price",
                        "قيمة السعر في الملف غير صالحة",
                        "Price value in the file is not valid")
            else:
                price = sale if sale is not None else regular
                if price is None or price <= 0:
                    add(index, sku, "price", "missing_price",
                        "لا يوجد سعر صالح للمنتج", "Product has no valid price")

        # An external product without its external URL is genuinely broken:
        # the buy button leads nowhere.
        if "external" in ptypes and "external_url" in present \
                and not (row.get("external_url") or "").strip():
            add(index, sku, "external_url", "missing_external_url",
                "منتج خارجي بلا رابط خارجي (زر الشراء لا يذهب لأي مكان)",
                "External product has no external URL (buy button leads nowhere)")

        if "images" in present:
            # WooCommerce packs the gallery into one comma-separated cell.
            image_urls = [url.strip() for url in (row.get("images") or "").split(",") if url.strip()]
            if not image_urls and not is_variation:
                add(index, sku, "images", "missing_image",
                    "لا توجد صورة للمنتج", "Product has no image")
            elif len(image_urls) != len(set(image_urls)):
                add(index, sku, "images", "duplicate_image",
                    "نفس الصورة مكررة في معرض المنتج",
                    "The same image is listed more than once in the product gallery")

        # Attribute columns are numbered, so collect this product's
        # attributes first. A product can carry a local attribute and a
        # global one with the same label (the exporter writes both names
        # identically, differing only in the global flag); when both are
        # visible the customer sees the same specification twice, often
        # with conflicting values. A hidden occurrence is not shown, so
        # it does not count towards the duplicate.
        attribute_numbers = sorted({
            int(match.group(1))
            for key in row
            if (match := re.fullmatch(r"attribute_(\d+)_name", key))
        })
        seen_attribute: dict[str, str] = {}
        duplicate_attributes: list[str] = []
        duplicate_value_attributes: list[str] = []
        for number in attribute_numbers:
            attr_name = (row.get(f"attribute_{number}_name") or "").strip()
            if not attr_name:
                continue
            values = [value.strip() for value in
                      (row.get(f"attribute_{number}_values") or "").split(",")
                      if value.strip()]
            value_keys = [re.sub(r"\s+", " ", value.lower()) for value in values]
            if len(value_keys) != len(set(value_keys)):
                duplicate_value_attributes.append(attr_name)
            visible = (row.get(f"attribute_{number}_visible") or "").strip().lower()
            if visible in _FALSE:
                continue
            # Variations name global attributes by taxonomy ("pa_color")
            # where other rows use the label ("Color"); compare without
            # the taxonomy prefix so the two spellings still match.
            key = re.sub(r"\s+", " ", attr_name.lower())
            if key.startswith("pa_"):
                key = key[3:]
            if key in seen_attribute:
                if seen_attribute[key] not in duplicate_attributes:
                    duplicate_attributes.append(seen_attribute[key])
            else:
                seen_attribute[key] = attr_name
        if duplicate_attributes:
            add(index, sku, "attributes", "duplicate_attribute",
                "نفس اسم السمة مكرر في المنتج وظاهر للعميل: " + "، ".join(duplicate_attributes),
                "The same attribute name is listed more than once and shown to customers: "
                + ", ".join(duplicate_attributes))
        if duplicate_value_attributes:
            add(index, sku, "attributes", "duplicate_attribute_value",
                "نفس القيمة مكررة داخل السمة: " + "، ".join(duplicate_value_attributes),
                "The same value is repeated inside an attribute: "
                + ", ".join(duplicate_value_attributes))

        # A default that is none of the attribute's values preselects
        # nothing in the storefront. Defaults carry the term slug
        # where the values list display names, hence _value_key.
        row_attributes = _row_attributes(row)
        bad_defaults = [
            name for name, values, default in row_attributes.values()
            if default and _value_key(default) not in {_value_key(v) for v in values}
        ]
        if bad_defaults:
            add(index, sku, "attributes", "invalid_attribute_default",
                "القيمة الافتراضية للسمة ليست من قيمها: " + "، ".join(bad_defaults),
                "Attribute default is not one of its values: "
                + ", ".join(bad_defaults))

        # A variation can only sell combinations its parent offers: a
        # variation value the parent does not list (or an attribute
        # the parent does not have) is a dead combination customers
        # cannot select. An empty variation value means "any" and is
        # legitimate. Only checked when the parent row is in the file,
        # so a filtered export of variations alone is not flagged.
        if is_variation:
            parent_ref = (row.get("parent") or "").strip()
            parent_row = None
            if parent_ref.lower().startswith("id:"):
                parent_row = by_id.get(parent_ref[3:].strip())
            elif parent_ref:
                parent_row = by_sku.get(parent_ref.lower()) or by_id.get(parent_ref)
            if parent_row is not None:
                parent_attributes = _row_attributes(parent_row)
                stray: list[str] = []
                for key, (name, values, _default) in row_attributes.items():
                    if not values:
                        continue
                    offered = parent_attributes.get(key)
                    offered_keys = ({_value_key(v) for v in offered[1]}
                                    if offered else set())
                    for value in values:
                        if _value_key(value) not in offered_keys:
                            stray.append(f"{name}: {unquote(value)}")
                if stray:
                    add(index, sku, "attributes", "variation_value_not_in_parent",
                        "قيمة متغير لا يعرضها المنتج الأب: " + "، ".join(stray),
                        "Variation value the parent product does not offer: "
                        + ", ".join(stray))

        # A GTIN is optional, but a value that is present must be a real
        # identifier: marketplaces and Google Merchant reject malformed
        # or duplicated GTINs, and a short internal code typed into the
        # field looks filled-in while identifying nothing.
        gtin = re.sub(r"[\s-]", "", (row.get("gtin") or "").strip()).upper()
        if gtin:
            if not _valid_gtin(gtin):
                add(index, sku, "gtin", "invalid_gtin",
                    "قيمة GTIN/UPC/EAN/ISBN غير صالحة (ليست بطول أو رقم تحقق صحيح)",
                    "GTIN/UPC/EAN/ISBN value is not valid (wrong length or check digit)")
            if gtin in seen_gtin:
                add(index, sku, "gtin", "duplicate_gtin",
                    f"GTIN مكرر على منتج آخر (ظهر أول مرة في صف {seen_gtin[gtin]})",
                    f"Duplicate GTIN on another product (first seen on row {seen_gtin[gtin]})")
            else:
                seen_gtin[gtin] = index

        if not is_variation:
            if "categories" in present and not (row.get("categories") or "").strip():
                add(index, sku, "categories", "missing_category",
                    "المنتج بلا تصنيف", "Product has no category")
            if store_uses_brands and not (row.get("brands") or "").strip():
                add(index, sku, "brands", "missing_brand",
                    "المنتج بلا علامة تجارية رغم أن المتجر يستخدم العلامات",
                    "Product has no brand although the store uses brands")
            description = _plain_text(row.get("description", "")) if present & {"description", "short_description"} else "x" * MIN_DESCRIPTION_CHARS
            short = _plain_text(row.get("short_description", ""))
            longest = max(len(description), len(short))
            if longest == 0:
                add(index, sku, "description", "missing_description",
                    "لا يوجد وصف للمنتج", "Product has no description")
            elif longest < MIN_DESCRIPTION_CHARS:
                add(index, sku, "description", "short_description",
                    f"وصف المنتج قصير جدًا ({longest} حرفًا)",
                    f"Product description is very short ({longest} characters)")

        # A published product set to "hidden" visibility is absent from
        # both the shop catalog and search — reachable only by direct
        # link — which is usually a leftover rather than a choice for a
        # priced, in-stock product. Partial visibility ("catalog" or
        # "search" only) is a deliberate merchandising choice and is not
        # flagged; neither is a draft/private product being hidden.
        if "published" in present and _is_published(row) and not is_variation \
                and (row.get("visibility") or "").strip().lower() == "hidden":
            add(index, sku, "visibility", "published_hidden",
                "المنتج منشور لكنه مخفي من الكاتلوج والبحث (لا يظهر إلا برابط مباشر)",
                "Product is published but hidden from catalog and search "
                "(reachable only by direct link)")

        # A featured product is promoted in the storefront's featured
        # spots, so it must actually be buyable: published, visible, in
        # stock and priced (or, for an external product, carrying its
        # external URL). Each reason is judged only from columns the
        # file actually carries, so a partial-update file that merely
        # sets the featured flag — with the rest of the product living
        # in the store — is not flagged on no evidence. The price
        # reason likewise needs a full catalog row (name column): in a
        # partial file an empty price cell means leave unchanged.
        if (row.get("featured") or "").strip().lower() in _TRUE and not is_variation:
            reasons_ar: list[str] = []
            reasons_en: list[str] = []
            if "published" in present and not _is_published(row):
                reasons_ar.append("غير منشور")
                reasons_en.append("unpublished")
            if (row.get("visibility") or "").strip().lower() == "hidden":
                reasons_ar.append("مخفي من الكاتلوج والبحث")
                reasons_en.append("hidden from catalog and search")
            in_stock_value = (row.get("in_stock") or "").strip().lower()
            stock_value = _parse_number(row.get("stock", ""))
            if in_stock_value in _FALSE or (
                    stock_value is not None and stock_value <= 0
                    and in_stock_value != "backorder"):
                reasons_ar.append("غير متوفر في المخزون")
                reasons_en.append("out of stock")
            if "external" in ptypes:
                if "external_url" in present and not (row.get("external_url") or "").strip():
                    reasons_ar.append("بلا رابط خارجي")
                    reasons_en.append("no external URL")
            elif not ptypes & {"variable", "grouped"} and "name" in present \
                    and present & {"regular_price", "sale_price"}:
                regular = _parse_number(row.get("regular_price", ""))
                sale = _parse_number(row.get("sale_price", ""))
                price = sale if sale is not None else regular
                if price is None or price <= 0:
                    reasons_ar.append("بلا سعر صالح")
                    reasons_en.append("no valid price")
            if reasons_ar:
                add(index, sku, "featured", "featured_not_purchasable",
                    "المنتج مميز لكنه لا يصلح للشراء: " + "، ".join(reasons_ar),
                    "Product is featured but not purchasable: " + ", ".join(reasons_en))

        if _is_published(row):
            in_stock = (row.get("in_stock") or "").strip().lower()
            stock = _parse_number(row.get("stock", ""))
            if in_stock in _FALSE:
                add(index, sku, "stock", "out_of_stock",
                    "المنتج منشور لكنه غير متوفر في المخزون",
                    "Product is published but out of stock")
            elif stock is not None and stock <= 0:
                add(index, sku, "stock", "zero_stock",
                    "كمية المخزون صفر أو أقل", "Stock quantity is zero or less")

        if has_weight and not is_variation:
            weight = _parse_number(row.get("weight", ""))
            if weight is None or weight <= 0:
                add(index, sku, "weight", "missing_weight",
                    "وزن المنتج مفقود أو غير صالح", "Product weight is missing or invalid")
        if dimension_fields and not is_variation:
            dims = {k: _parse_number(row.get(k, "")) for k in dimension_fields}
            missing = [k for k, v in dims.items() if v is None or v <= 0]
            if missing:
                add(index, sku, "dimensions", "missing_dimensions",
                    "مقاسات ناقصة: " + "، ".join(missing),
                    "Missing dimensions: " + ", ".join(missing))

    return issues
