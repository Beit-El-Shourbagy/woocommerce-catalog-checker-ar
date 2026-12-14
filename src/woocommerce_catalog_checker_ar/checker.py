"""Checks for WooCommerce product export CSV files.

The checker understands the column names used by WooCommerce's built-in
product exporter in English and Arabic, plus common normalized headers
produced by other export tools.
"""
from __future__ import annotations

import csv
import html
import re
from dataclasses import asdict, dataclass
from pathlib import Path

# Canonical field -> accepted header names (compared after normalization).
ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("id", "المعرف", "رقم المنتج"),
    "type": ("type", "النوع"),
    "sku": ("sku", "رمز المنتج", "رمز المنتج (sku)", "كود المنتج"),
    "name": ("name", "product name", "title", "الاسم", "اسم المنتج", "العنوان"),
    "published": ("published", "منشور", "تم النشر"),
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
            field = _HEADER_TO_FIELD.get(_normalize_header(header))
            if field and field not in field_map.values():
                field_map[header] = field
        if "name" not in field_map.values():
            raise ValueError(
                "لم نجد عمود اسم المنتج (Name/الاسم)؛ تأكد أن الملف تصدير منتجات WooCommerce"
                " / No product name column found; is this a WooCommerce product export?"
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


def _is_published(row: dict[str, str]) -> bool:
    value = (row.get("published") or "").strip().lower()
    if not value:
        return True
    return value in _TRUE


def check_rows(rows: list[dict[str, str]]) -> list[Issue]:
    issues: list[Issue] = []
    seen_sku: dict[str, int] = {}
    seen_name: dict[str, int] = {}
    present = set().union(*(row.keys() for row in rows)) if rows else set()
    has_weight = "weight" in present
    has_dimensions = bool(present & {"length", "width", "height"})

    def add(row_no: int, sku: str, field: str, code: str, ar: str, en: str) -> None:
        issues.append(Issue(row_no, sku, field, code, ar, en))

    for index, row in enumerate(rows, start=2):  # row 1 is the header
        sku = (row.get("sku") or "").strip()
        name = (row.get("name") or "").strip()
        ptype = (row.get("type") or "").strip().lower()
        is_variation = ptype == "variation"

        if not name:
            add(index, sku, "name", "missing_name", "اسم المنتج مفقود", "Product name is missing")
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

        # Variable/grouped parents legitimately have no direct price.
        if ptype not in ("variable", "grouped") and present & {"regular_price", "sale_price"}:
            regular = _parse_number(row.get("regular_price", ""))
            sale = _parse_number(row.get("sale_price", ""))
            price = sale if sale is not None else regular
            if price is None or price <= 0:
                add(index, sku, "price", "missing_price",
                    "لا يوجد سعر صالح للمنتج", "Product has no valid price")

        if not is_variation:
            if "images" in present and not (row.get("images") or "").strip():
                add(index, sku, "images", "missing_image",
                    "لا توجد صورة للمنتج", "Product has no image")
            if "categories" in present and not (row.get("categories") or "").strip():
                add(index, sku, "categories", "missing_category",
                    "المنتج بلا تصنيف", "Product has no category")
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
        if has_dimensions and not is_variation:
            dims = {k: _parse_number(row.get(k, "")) for k in ("length", "width", "height")}
            missing = [k for k, v in dims.items() if v is None or v <= 0]
            if missing:
                add(index, sku, "dimensions", "missing_dimensions",
                    "مقاسات ناقصة: " + "، ".join(missing),
                    "Missing dimensions: " + ", ".join(missing))

    return issues
