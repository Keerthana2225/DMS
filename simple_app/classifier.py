"""
classifier.py — Universal Document Classification Engine
=========================================================
Supports TWO master sheet formats:

  WIDE FORMAT (original/existing masters):
    Row 1: Section | Document Type | Line Name | Module | ...
    Row 2+: values in each column
    → Column header = Category, Cell values = keywords to match

  TALL FORMAT (new format we created):
    Column A: Category | Column B: Value | Column C: Keywords
    → Category | Value | Optional synonyms

Auto-detects which format is used.
"""

import re
import calendar
from difflib import SequenceMatcher
from date_parser import parse_dates

# ─── Config ───────────────────────────────────────────────────────────────────
FUZZY_THRESHOLD = 0.85
SHORT_CODE_MAX  = 3
MIN_KEYWORD_LEN = 2
SEP_PAT = re.compile(r'[\s_\-]+')
ALNUM   = re.compile(r'[^a-z0-9]')

SINGLE_VALUE_COLS = {"module", "document type", "document_type", "product",
                     "customer", "section", "line", "line name", "linename"}

DATE_FIELD_MAP = {
    "year":      "year",
    "month":     "month",
    "from date": "from_date",
    "to date":   "to_date",
    "from_date": "from_date",
    "to_date":   "to_date",
    "fromdate":  "from_date",
    "todate":    "to_date",
}

# Known category-sounding words → WIDE format indicator
WIDE_FORMAT_HINTS = {
    "section", "document", "doc", "type", "line", "module",
    "zone", "customer", "product", "assembly", "model",
    "document type", "document_type", "line name", "line_name"
}

NA_VALUE = "NA"  # What to write when no match found

# ─── Built-in Industry Abbreviation Dictionary ────────────────────────────────
# Maps normalised value → list of known abbreviations / short forms.
# Applied automatically when building Rule keywords.
BUILTIN_ABBR = {
    # Modules
    "manufacturing":          ["mfg", "manuf", "manufactur", "mfg."],
    "5sauditreports":         ["5s", "5s audit reports"],
    "pokayokesheet":          ["py", "poka yoke", "pokayoke", "pk", "poka-yoke"],
    "processcontrolsheets":   ["pc", "pcs"],
    "processcontrolsheet":    ["pc", "pcs"],
    "maintenance":            ["maint", "maintainance", "maintenence"],
    "quality":                ["qa", "qc", "qlty"],
    "supplychain":            ["supply", "sc", "scm"],
    "supply":                 ["supply", "sc", "scm"],
    "technical":              ["tech", "technical"],
    "humanresource":          ["hr", "humanresource", "personnel"],
    # Document Types
    "calibrationrecord":      ["cal", "calrec", "calibration"],
    "inspectionreport":       ["insp", "inspreport", "inspection"],
    "workinstruction":        ["wi", "workinst"],
    "standardoperatingprocedure": ["sop", "std proc"],
    "controlplan":            ["cp", "ctrl plan"],
    "riskassessment":         ["ra", "risk"],
    "trainingrecord":         ["training", "trainrec"],
    "dailyoutput":            ["do", "daily out", "daily output"],
    "leakcheck":              ["leakcheck", "leak chk"],
    "processchecksheet":      ["pcs", "process chk", "pc"],
    "layeredprocessaudit":    ["lpa", "layered audit"],
    "pokayoke":               ["poka yoke", "poka-yoke", "pokayoke", "pk", "py"],
    "lognote":                ["log", "lognote"],
    "clrt":                   ["clrt"],
    "5szonechecklist":        ["5s", "5s zone"],
    # General
    "all":                    ["all", "common"],
    "assemblyline":           ["assy line", "assembly"],
}


def _norm(text: str) -> str:
    return ALNUM.sub('', text.lower())


def _similarity(a: str, b: str) -> float:
    if max(len(a), len(b)) == 0:
        return 0.0
    if min(len(a), len(b)) / max(len(a), len(b)) < 0.60:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _extract_path_tokens(file_path: str):
    """Split a file path into all segments + sub-tokens for matching."""
    lower_path = file_path.lower()
    m = re.search(r'\b(unit.*)', lower_path)
    active_path = m.group(1) if m else lower_path

    segments = [s for s in re.split(r'[/\\]', active_path) if s]
    all_tokens: set = set()
    for seg in segments:
        all_tokens.add(_norm(seg))
        for part in SEP_PAT.split(seg):
            cleaned = _norm(part)
            if cleaned and len(cleaned) >= MIN_KEYWORD_LEN:
                all_tokens.add(cleaned)

    norm_full = _norm(active_path)
    return segments, all_tokens, lower_path, norm_full


def _keyword_matches(keyword: str, is_short: bool, segments, all_tokens, full_lower, norm_path) -> bool:
    norm_kw = _norm(keyword)
    if not norm_kw or len(norm_kw) < MIN_KEYWORD_LEN:
        return False

    if is_short:
        return norm_kw in all_tokens

    parts = [_norm(p) for p in SEP_PAT.split(keyword.lower()) if _norm(p) and len(_norm(p)) >= MIN_KEYWORD_LEN]
    if len(parts) >= 2:
        all_present = all(
            p in norm_path or any(p in _norm(seg) for seg in segments)
            for p in parts
        )
        if all_present:
            flex_pat = r'[\s_\-]+'.join(re.escape(p) for p in parts)
            if re.search(flex_pat, full_lower):
                return True
            fused = ''.join(parts)
            if fused in norm_path:
                return True
            if len(parts) <= 4:
                return True
        return False

    if norm_kw in norm_path:
        return True

    for seg in segments:
        norm_seg = _norm(seg)
        if len(norm_seg) < MIN_KEYWORD_LEN:
            continue
        if _similarity(norm_kw, norm_seg) >= FUZZY_THRESHOLD:
            return True
        if len(norm_kw) >= 5 and norm_kw in norm_seg:
            return True

    return False


# ─── Rule ─────────────────────────────────────────────────────────────────────
class Rule:
    def __init__(self, category: str, value: str, keywords: list):
        self.category = category
        self.value    = value
        self.is_fallback = any(k.upper() == "__NA__" for k in keywords)

        # Start with value + user-provided keywords
        all_kws = [value] + [k for k in keywords if k.strip() and k.upper() != "__NA__"]

        # Add built-in abbreviations if known and auto-generated variants
        all_kws += get_auto_keywords(value)

        self.kw_pairs = []
        seen = set()
        for kw in all_kws:
            nk = _norm(kw)
            if nk and nk not in seen and len(nk) >= MIN_KEYWORD_LEN:
                seen.add(nk)
                self.kw_pairs.append((kw, len(nk) <= SHORT_CODE_MAX))

        self.kw_pairs.sort(key=lambda x: -len(_norm(x[0])))


# ─── Engine ───────────────────────────────────────────────────────────────────
class Classifier:
    def __init__(self, rules_list: list):
        self._by_category: dict = {}
        for r in rules_list:
            cat = r.get("category", "").strip()
            val = r.get("value", "").strip()
            kws = r.get("keywords", [])
            if not cat or not val:
                continue
            rule = Rule(cat, val, kws)
            self._by_category.setdefault(cat, []).append(rule)

        for cat in self._by_category:
            self._by_category[cat].sort(key=lambda r: -len(_norm(r.value)))

    def get_categories(self):
        return list(self._by_category.keys())

    def classify_path(self, file_path: str, output_columns: list,
                      path_col: str = "") -> dict:
        """
        Classify one file path. Returns {col: value_or_NA}.
        path_col: name of the source path column — never touched / always skipped.
        """
        result = {}
        if not file_path or str(file_path).lower() in ("nan", "none", ""):
            return {col: "" for col in output_columns}

        segments, all_tokens, full_lower, norm_path = _extract_path_tokens(file_path)

        for col in output_columns:
            # ── Never classify / overwrite the source path column ──────────
            if col == path_col:
                continue

            col_lower = col.strip().lower()
            if col_lower in DATE_FIELD_MAP:
                result[col] = ""
                continue

            matched_cat = self._find_category_for_column(col)
            if not matched_cat:
                # No rule for this column → leave it; don't mark as NA
                # (it might be a pure data column like "S.No.", "Remarks" etc.)
                result[col] = ""
                continue

            is_single = col_lower in SINGLE_VALUE_COLS
            rules = self._by_category.get(matched_cat, [])
            matched_val = ""
            fallback_val = ""

            for rule in rules:
                if rule.is_fallback:
                    fallback_val = rule.value
                    if not rule.kw_pairs:
                        continue  # Rule is purely a default fallback

                if is_single and matched_val:
                    break
                if any(_keyword_matches(kw, is_short, segments, all_tokens, full_lower, norm_path)
                       for kw, is_short in rule.kw_pairs):
                    if matched_val:
                        matched_val += ", " + rule.value
                    else:
                        matched_val = rule.value

            result[col] = matched_val if matched_val else (fallback_val if fallback_val else NA_VALUE)

        # ── Dates ────────────────────────────────────────────────────────
        year, month, from_date, to_date = parse_dates(file_path)
        for col in output_columns:
            col_lower = col.strip().lower()
            field = DATE_FIELD_MAP.get(col_lower)
            if   field == "year"      : result[col] = year      or NA_VALUE
            elif field == "month"     : result[col] = month     or NA_VALUE
            elif field == "from_date" : result[col] = from_date or NA_VALUE
            elif field == "to_date"   : result[col] = to_date   or NA_VALUE

        return result

    def add_rule(self, category: str, value: str, keywords: list):
        """Inject a new rule at runtime (for AI assistant live learning)."""
        rule = Rule(category, value, keywords)
        self._by_category.setdefault(category, []).append(rule)
        # Re-sort to maintain longest-match-first order
        self._by_category[category].sort(key=lambda r: -len(_norm(r.value)))

    def _find_category_for_column(self, col_name: str):
        col_clean = col_name.strip().lower()
        for cat in self._by_category:
            if cat.strip().lower() == col_clean:
                return cat
        for cat in self._by_category:
            cat_lower = cat.strip().lower()
            if cat_lower in col_clean or col_clean in cat_lower:
                return cat
        norm_col = re.sub(r'[\s_\-]+', '', col_clean)
        for cat in self._by_category:
            norm_cat = re.sub(r'[\s_\-]+', '', cat.strip().lower())
            if norm_col == norm_cat:
                return cat
        return None


# ─── Format Detection ─────────────────────────────────────────────────────────
def _is_wide_format(df) -> bool:
    """
    WIDE format: column HEADERS are category names (Section, Document Type, Line Name…).
    TALL format: column HEADERS are 'Category', 'Value', 'Keywords'.
    """
    headers_lower = [str(c).strip().lower() for c in df.columns]

    # Explicit TALL format indicators
    if any(h in ("category", "value", "keywords", "keyword") for h in headers_lower):
        return False

    # Count headers that look like category names
    hits = sum(1 for h in headers_lower
               if any(hint in h for hint in WIDE_FORMAT_HINTS))
    return hits >= 1   # If even one header looks like a category → WIDE


# ─── Master Loader ────────────────────────────────────────────────────────────
def load_master_rules_from_excel(file_path: str) -> tuple:
    """
    Load master rules. Auto-detects WIDE or TALL format.
    Returns (rules_list, categories_dict, format_name, warnings).
    """
    import pandas as pd
    import openpyxl

    warnings_out = []

    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    sheet_names = wb.sheetnames
    wb.close()

    target_sheet = None
    for name in sheet_names:
        if any(kw in name.lower() for kw in ["master", "rule", "mapping", "ref"]):
            target_sheet = name
            break
    if target_sheet is None:
        target_sheet = sheet_names[0]

    df = pd.read_excel(file_path, sheet_name=target_sheet, header=0)
    df = df.dropna(how='all')

    if _is_wide_format(df):
        rules_list, categories_dict, w = _parse_wide(df)
        warnings_out.extend(w)
        fmt = "WIDE"
    else:
        rules_list, categories_dict, w = _parse_tall(df)
        warnings_out.extend(w)
        fmt = "TALL"

    for r in rules_list:
        val = r.get("value", "")
        existing = [str(x).lower() for x in r.get("keywords", [])]
        for auto_kw in get_auto_keywords(val):
            if str(auto_kw).lower() not in existing:
                r["keywords"].append(auto_kw)
                existing.append(str(auto_kw).lower())

    for cat, rules in categories_dict.items():
        for r in rules:
            val = r.get("value", "")
            existing = [str(x).lower() for x in r.get("keywords", [])]
            for auto_kw in get_auto_keywords(val):
                if str(auto_kw).lower() not in existing:
                    r["keywords"].append(auto_kw)
                    existing.append(str(auto_kw).lower())

    return rules_list, categories_dict, fmt, warnings_out

def get_auto_keywords(value: str) -> list:
    """
    Return only explicitly known abbreviations from BUILTIN_ABBR.
    NO auto-generated acronyms or stem prefixes — those cause hallucinated
    wrong keywords (e.g. 'Line 9_Input Rod Crimping' → '19rc').
    Users can manually add keywords via the Edit Keywords dialog.
    """
    norm_val = _norm(value)
    builtin = BUILTIN_ABBR.get(norm_val, [])
    return list(set(builtin))


def _parse_wide(df) -> tuple:
    """
    WIDE format: each column header = category name, cells = values to match.
    Handles merged cells by forward-filling blanks within each column.
    """
    rules_list      = []
    categories_dict = {}
    warnings        = []

    for col in df.columns:
        col_str = str(col).strip()
        if col_str.lower().startswith("unnamed") or not col_str:
            continue

        category = col_str   # ← header IS the category

        # Get all non-null, non-empty values in this column
        values = (
            df[col]
            .dropna()
            .astype(str)
            .str.strip()
            .tolist()
        )

        seen_vals = set()
        for val in values:
            if not val or val.lower() in ("nan", "none", "", col_str.lower()):
                continue
            if val in seen_vals:
                continue
            seen_vals.add(val)

            rule = {"category": category, "value": val, "keywords": []}
            rules_list.append(rule)
            categories_dict.setdefault(category, []).append({"value": val, "keywords": []})

    return rules_list, categories_dict, warnings


def _parse_tall(df) -> tuple:
    """
    TALL format: Category | Value | Keywords (optional).
    """
    rules_list      = []
    categories_dict = {}
    warnings        = []

    cols = [str(c).strip().lower() for c in df.columns]

    # Find columns by name
    cat_col = None
    for i, c in enumerate(cols):
        if 'category' in c or i == 0:
            cat_col = df.columns[i]; break

    val_col = None
    for i, c in enumerate(cols):
        if 'value' in c or i == 1:
            val_col = df.columns[i]; break

    kw_col = None
    for i, c in enumerate(cols):
        if ('keyword' in c or 'synonym' in c or 'alternate' in c) and i >= 2:
            kw_col = df.columns[i]; break

    if cat_col is None or val_col is None:
        warnings.append("Could not detect Category/Value columns. Using columns 0 & 1.")
        cat_col = df.columns[0]
        val_col = df.columns[1]

    df = df.copy()
    df[cat_col] = df[cat_col].ffill()

    for _, row in df.iterrows():
        cat = str(row[cat_col]).strip() if str(row[cat_col]) != "nan" else ""
        val = str(row[val_col]).strip() if str(row[val_col]) != "nan" else ""
        if not cat or not val or cat.lower() == "category" or val.lower() == "value":
            continue
        if cat.lower() in ("nan", "none") or val.lower() in ("nan", "none"):
            continue

        keywords = []
        if kw_col is not None:
            raw = str(row.get(kw_col, "") or "").strip()
            if raw and raw.lower() not in ("nan", "none", ""):
                keywords = [k.strip() for k in raw.split(",") if k.strip()]

        rule = {"category": cat, "value": val, "keywords": keywords}
        rules_list.append(rule)
        categories_dict.setdefault(cat, []).append({"value": val, "keywords": keywords})

    return rules_list, categories_dict, warnings


# ─── Input Excel Reader ───────────────────────────────────────────────────────
def detect_input_columns(file_path: str) -> tuple:
    """
    Read Sheet1/Sheet 1 of the input Excel.
    Row 1 = output column names.
    Returns (path_col, output_columns, df, warnings).
    """
    import pandas as pd

    df = None
    for sheet in ["Sheet1", "Sheet 1", 0]:
        try:
            df = pd.read_excel(file_path, sheet_name=sheet, header=0)
            break
        except Exception:
            continue

    if df is None:
        raise ValueError("Could not read the input Excel file.")

    df = df.dropna(how='all')
    output_columns = [
        str(c).strip() for c in df.columns
        if str(c).strip() and not str(c).lower().startswith("unnamed")
    ]

    path_col = None
    for col in df.columns:
        col_lower = str(col).strip().lower()
        if any(kw in col_lower for kw in ["file", "path", "list", "name"]):
            path_col = col
            break
    if path_col is None:
        path_col = df.columns[0]

    return str(path_col), output_columns, df, []
