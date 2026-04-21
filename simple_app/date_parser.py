"""
date_parser.py — Robust Date Extraction from Industrial File Paths
===================================================================
Detection Priority (highest → lowest):
  1. Full date ranges  (MAY-01-2015_SEP-30-2018, 01-05-2015TO30-09-2018, …)
  2. Single full date  (01-05-2015)
  3. Month + Year      (_OCT-22, OCT-2022, OCT 2022, OCTOBER 2022, …)
  4. Month name only   (standalone OCT, OCTOBER anywhere in path)
  5. Year range        (2018-2022)
  6. Standalone year   (2022)            ← LOWEST — only if nothing else found

When a month is detected, from_date and to_date are auto-filled with the
first and last day of that month → user never has to teach months manually.
"""
import re
import calendar
from datetime import datetime

# ── Month lookup table (short + full English names) ────────────────────────────
MONTH_MAP = {
    'JAN': 1, 'JANUARY': 1,
    'FEB': 2, 'FEBRUARY': 2,
    'MAR': 3, 'MARCH': 3,
    'APR': 4, 'APRIL': 4,
    'MAY': 5,
    'JUN': 6, 'JUNE': 6,
    'JUL': 7, 'JULY': 7,
    'AUG': 8, 'AUGUST': 8,
    'SEP': 9, 'SEPTEMBER': 9,
    'OCT': 10, 'OCTOBER': 10, 'OCI': 10, 'OCY': 10,
    'NOV': 11, 'NOVEMBER': 11,
    'DEC': 12, 'DECEMBER': 12,
}

# Sorted longest-first so SEPTEMBER matches before SEP, OCTOBER before OCT etc.
_MONTH_KEYS_SORTED = sorted(MONTH_MAP, key=len, reverse=True)


def _get_year(y_str: str) -> int:
    y = int(y_str)
    if y >= 2000:
        return y
    if y < 100:
        return 2000 + y
    return y


def _last_day(y: int, m: int) -> int:
    try:
        return calendar.monthrange(y, m)[1]
    except Exception:
        return 30


def _mname(m_int) -> str:
    try:
        return calendar.month_name[int(m_int)]
    except Exception:
        return ""


def _find_month(s: str):
    """
    Scan the uppercased string for the longest matching month name.
    Returns (month_number, match_object) or (None, None).
    """
    for name in _MONTH_KEYS_SORTED:
        m = re.search(rf'\b{name}\b', s)
        if m:
            return MONTH_MAP[name], m
    return None, None


def _fill_month_dates(y_int: int, m_num: int):
    """Return (year_str, month_name, from_date, to_date) for a month boundary."""
    last_d = _last_day(y_int, m_num)
    return (
        str(y_int),
        _mname(m_num),
        f"01/{m_num:02d}/{y_int}",
        f"{last_d:02d}/{m_num:02d}/{y_int}",
    )


def parse_dates(file_path: str):
    """
    Returns (year_str, month_str, from_date_str, to_date_str).
    Any field may be an empty string if not found.
    """
    s = str(file_path).upper().replace("\\", "/")

    try:
        # ── 1. Full date RANGES ───────────────────────────────────────────────

        # MAY-01-2015_SEP-30-2018
        m = re.search(r'([A-Z]{3,9})-(\d{2})-(\d{4})_([A-Z]{3,9})-(\d{2})-(\d{4})', s)
        if m:
            m1, d1, y1, m2, d2, y2 = m.groups()
            mn1, mn2 = MONTH_MAP.get(m1), MONTH_MAP.get(m2)
            if mn1 and mn2:
                y1i, y2i = _get_year(y1), _get_year(y2)
                return str(y1i), _mname(mn1), f"{int(d1):02d}/{mn1:02d}/{y1i}", f"{int(d2):02d}/{mn2:02d}/{y2i}"

        # MAY-01-2015-TO-SEP-30-2018
        m = re.search(r'([A-Z]{3,9})-(\d{2})-(\d{4})-?TO-?([A-Z]{3,9})-(\d{2})-(\d{4})', s)
        if m:
            m1, d1, y1, m2, d2, y2 = m.groups()
            mn1, mn2 = MONTH_MAP.get(m1), MONTH_MAP.get(m2)
            if mn1 and mn2:
                y1i, y2i = _get_year(y1), _get_year(y2)
                return str(y1i), _mname(mn1), f"{int(d1):02d}/{mn1:02d}/{y1i}", f"{int(d2):02d}/{mn2:02d}/{y2i}"

        # 01052015 TO 30092018
        m = re.search(r'(\d{2})(\d{2})(\d{4})\s*TO\s*(\d{2})(\d{2})(\d{4})', s)
        if m:
            d1, mn1, y1, d2, mn2, y2 = m.groups()
            y1i, y2i = _get_year(y1), _get_year(y2)
            mn1i, mn2i = int(mn1), int(mn2)
            if 1 <= mn1i <= 12 and 1 <= mn2i <= 12:
                return str(y1i), _mname(mn1i), f"{d1}/{mn1}/{y1i}", f"{d2}/{mn2}/{y2i}"

        # 01-05-2015TO30-09-2018  or  01-05-2015_30-09-2018
        m = re.search(r'(\d{2})-(\d{2})-(\d{2,4})(?:TO|_|-TO-)(\d{2})-(\d{2})-(\d{2,4})', s)
        if m:
            d1, mn1, y1, d2, mn2, y2 = m.groups()
            y1i, y2i = _get_year(y1), _get_year(y2)
            mn1i, mn2i = int(mn1), int(mn2)
            if 2000 <= y1i <= 2099 and 1 <= mn1i <= 12 and 1 <= int(d1) <= 31:
                return str(y1i), _mname(mn1i), f"{int(d1):02d}/{mn1i:02d}/{y1i}", f"{int(d2):02d}/{mn2i:02d}/{y2i}"

        # ── 2. Single full date   DD-MM-YYYY ────────────────────────────────
        m = re.search(r'(\d{2})-(\d{2})-(\d{4})(?:[^-\d]|$)', s)
        if m:
            d1, mn1, y1 = m.groups()
            y1i = _get_year(y1)
            mn1i = int(mn1)
            if 2000 <= y1i <= 2099 and 1 <= mn1i <= 12 and 1 <= int(d1) <= 31:
                return str(y1i), _mname(mn1i), f"{int(d1):02d}/{mn1i:02d}/{y1i}", f"{int(d1):02d}/{mn1i:02d}/{y1i}"

        # ── 3. Month name RANGE   MAY-15-TO-SEP-18 ──────────────────────────
        m = re.search(r'([A-Z]{3,9})-?(\d{2,4})-?(?:TO|-)-?([A-Z]{3,9})-?(\d{2,4})', s)
        if m:
            m1, y1, m2, y2 = m.groups()
            mn1, mn2 = MONTH_MAP.get(m1), MONTH_MAP.get(m2)
            if mn1 and mn2:
                y1i, y2i = _get_year(y1), _get_year(y2)
                if 2000 <= y1i <= 2099:
                    return str(y1i), _mname(mn1), *_fill_month_dates(y1i, mn1)[2:]

        # ── 4. Month name + adjacent Year (various separators incl. space) ──
        # Covers: OCT-2022, OCT_2022, OCT2022, OCT 2022, OCTOBER 2022, 2022-OCT, etc.
        mn_num, mn_match = _find_month(s)
        if mn_num:
            # Look for a 20XX year nearby (up to 15 chars either side)
            start = max(0, mn_match.start() - 15)
            end   = min(len(s), mn_match.end() + 15)
            nearby = s[start:end]
            yr_m = re.search(r'\b(20\d{2})\b', nearby)
            if yr_m:
                y_int = int(yr_m.group(1))
            else:
                # Year anywhere in the full path
                yr_m2 = re.search(r'\b(20\d{2})\b', s)
                y_int = int(yr_m2.group(1)) if yr_m2 else datetime.now().year

            return _fill_month_dates(y_int, mn_num)

        # ── 5. Year range   2018-2022 ────────────────────────────────────────
        m = re.search(r'(20\d{2})[-_](20\d{2})', s)
        if m:
            y1, y2 = m.groups()
            return f"{y1}-{y2}", "", "", ""

        # ── 6. Standalone year (LAST RESORT) ────────────────────────────────
        m = re.search(r'\b(20\d{2})\b', s)
        if m:
            return m.group(1), "", "", ""

    except Exception as e:
        print(f"[DateParser] Error on '{s}': {e}")

    return "", "", "", ""
