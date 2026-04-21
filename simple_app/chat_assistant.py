"""
chat_assistant.py — Natural Language Rule Builder for DMS Classifier
=====================================================================
Parses user commands like:
  "BOOSTER means BTMC assy"
  "LINE-06 = Line 06"
  "tmc means BTMC assy"
  "line 02 means Line 2, line 07 means Line 7"
  "suggest rules"
  "undo"

Understands natural English — fully offline, no API keys.
Learned rules are persisted to learned_rules.json.
"""

import re
import json
import os
from collections import Counter

LEARNED_RULES_FILE = os.path.join(os.path.dirname(__file__), "learned_rules.json")

# Maximum words allowed in a keyword — more than this = garbage sentence, not a code
KEYWORD_MAX_WORDS = 4

# Stop VALUE parsing at these noise phrases so "line 2 same for all" → "line 2"
VALUE_STOP_RE = re.compile(
    r'\b(same\s+for|same|also\s+for|also|for\s+example|ex\.|e\.g\.?|'
    r'and\s+(?:also|map)|i\.e\.)\b',
    re.IGNORECASE
)

# Noise words that should NOT appear inside a keyword (reject garbage sentences)
KEYWORD_NOISE_RE = re.compile(
    r'\b(same|also|because|that|which|where|means?|called|known|'
    r'i\.e\.|e\.g\.|for\s+all|for\s+ex)\b',
    re.IGNORECASE
)

# Split multiple rules: "line 02 = line 2, line 07 = line 7"
MULTI_SPLIT_RE = re.compile(r'[,;]\s*(?=\w)', re.IGNORECASE)


# ── Parsing helpers ────────────────────────────────────────────────────────────

def _clean_token(text: str) -> str:
    """Strip quotes, extra spaces, trailing punctuation."""
    text = text.strip().strip('"\'').strip()
    return re.sub(r'[.,;:!?]+$', '', text).strip()


def _extract_value_cleanly(raw: str) -> str:
    """
    Extract only the first meaningful value — stop at noise phrases.
    'line 2 same for all'  →  'line 2'
    'BTMC assy in section' →  'BTMC assy'  (category handled separately)
    """
    m = VALUE_STOP_RE.search(raw)
    if m:
        raw = raw[:m.start()]
    return _clean_token(raw)


def _is_valid_keyword(kw: str) -> bool:
    """
    Reject keywords that look like full sentences rather than short codes.
    Good: 'BTMC', 'LINE-06', 'line 02', 'tmc'
    Bad:  'line 02 same for all ex line 07', '9'
    """
    if kw == "__NA__":
        return True
    words = kw.split()
    if len(words) > KEYWORD_MAX_WORDS:
        return False
    if KEYWORD_NOISE_RE.search(kw):
        return False
    # Reject pure single digits as keywords (too vague)
    if re.match(r'^\d{1,2}$', kw.strip()):
        return False
    return True


def _is_valid_value(val: str) -> bool:
    """Reject values that are clearly full sentences (> 6 words)."""
    return len(val.split()) <= 6


def _try_parse_rule(text: str):
    """
    Try to extract (keyword, value, category) from text.
    Returns None if it can't parse or if keyword/value fail validation.
    """
    text = text.strip()

    # "map X to Y [in CAT]"
    m = re.match(r'^map\s+(.+?)\s+to\s+(.+?)(?:\s+in\s+(.+))?$', text, re.IGNORECASE)
    if m:
        kw  = _clean_token(m.group(1))
        val = _extract_value_cleanly(m.group(2))
        cat = _clean_token(m.group(3)) if m.group(3) else None
        if kw and val and _is_valid_keyword(kw) and _is_valid_value(val):
            return kw, val, cat

    # "NA in CAT give value as Y" or "NA = Y in CAT"
    m = re.match(r'^(?:for\s+)?(?:na|missing|empty|blank)\s+(?:in\s+([a-zA-Z0-9_\-\s]+?)\s+)?(?:give\s*value\s*as|give|set\s*to|set|change\s*to|change|->|=)\s+(.+?)(?:\s+in\s+([a-zA-Z0-9_\-\s]+))?$', text, re.IGNORECASE)
    if m:
        cat = _clean_token(m.group(1) or m.group(3) or "")
        val = _extract_value_cleanly(m.group(2))
        if val and cat and _is_valid_value(val):
            return "__NA__", val, cat

    # "X in CAT give value as Y" or "for X in CAT set Y"
    m = re.match(r'^(?:for\s+)?(.+?)\s+in\s+([a-zA-Z0-9_\-\s]+?)\s+(?:give\s*value\s*as|give|set\s*to|set|change\s*to|change|->|=)\s+(.+)$', text, re.IGNORECASE)
    if m:
        kw  = _clean_token(m.group(1))
        if kw.lower() in ("na", "missing", "blank", "empty"):
            kw = "__NA__"
        cat = _clean_token(m.group(2))
        val = _extract_value_cleanly(m.group(3))
        if kw and val and _is_valid_keyword(kw) and _is_valid_value(val):
            return kw, val, cat

    # "X means/is/=/-> Y [in CAT]"
    m = re.match(
        r'^(.+?)\s+(?:means?|is called|is|=|-+>|=>)\s+(.+?)(?:\s+in\s+([a-zA-Z][^,;]+))?$',
        text, re.IGNORECASE
    )
    if m:
        kw  = _clean_token(m.group(1))
        if kw.lower() in ("na", "missing", "blank", "empty"):
            kw = "__NA__"
        val = _extract_value_cleanly(m.group(2))
        cat = _clean_token(m.group(3)) if m.group(3) else None
        if kw and val and _is_valid_keyword(kw) and _is_valid_value(val):
            return kw, val, cat

    return None


def _parse_all_rules(text: str):
    """
    Parse one or many rules from a single user message.
    'line 02 = line 2, line 07 = line 7' → two rules
    Returns list of (keyword, value, category).
    """
    # Try splitting at commas first (multi-rule sentence)
    parts = MULTI_SPLIT_RE.split(text)
    if len(parts) > 1:
        results = [r for part in parts for r in [_try_parse_rule(part.strip())] if r]
        if results:
            return results

    # Single rule
    r = _try_parse_rule(text)
    return [r] if r else []


# ── ChatAssistant ──────────────────────────────────────────────────────────────

class ChatAssistant:
    """
    Manages runtime rule injection for the DMS Classifier via natural language.
    """

    def __init__(self, get_classifier_fn, get_result_df_fn,
                 get_rules_by_cat_fn, reclassify_fn):
        self._get_clf    = get_classifier_fn
        self._get_result = get_result_df_fn
        self._get_rules  = get_rules_by_cat_fn
        self._reclassify = reclassify_fn

        self.learned_rules: list = []
        self._undo_stack:   list = []
        self._load_learned_rules()

    # ── Entry point ───────────────────────────────────────────────────────────

    def process(self, user_text: str) -> list:
        """Process a user message. Returns list of {role, text} dicts."""
        text = user_text.strip()
        if not text:
            return []
        tl = text.lower()

        if re.match(r'^(suggest|analyze|analyse|find miss|find unmap|what.*unmap)', tl):
            return self._cmd_suggest()

        if re.match(r'^(reclassify|rerun|re-?run|refresh|re-?classify)', tl):
            return self._cmd_reclassify()

        if re.match(r'^(undo|revert|remove last)', tl):
            return self._cmd_undo()

        if re.match(r'^(list rules?|show rules?|my rules?|learned|show learned)', tl):
            return self._cmd_list()

        if re.match(r'^(clear rules?|clear all|reset rules?)', tl):
            return self._cmd_clear()

        if re.match(r'^(show unmap|show fail|list unmap|unmapped)', tl):
            return self._cmd_show_unmapped()

        if re.match(r'^(help|\?|commands?|what can)', tl):
            return self._cmd_help()

        # Month/date related natural conversation → explain auto-handling
        is_month_chat = bool(re.search(
            r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|'
            r'january|february|march|april|june|july|august|september|'
            r'october|november|december)\b', tl))
        is_date_chat = bool(re.search(
            r'\b(month|from.?date|to.?date|from date|to date|date|year|'
            r'starting date|ending date|start.*end)\b', tl))
        if (is_month_chat or is_date_chat) and re.search(
                r'\b(na|missing|not found|not show|showing|blank|empty|'
                r'fill|auto|change|fix|set|add|give|how)\b', tl):
            return self._cmd_fix_dates()

        if re.match(r'^(fix.?dates?|fix.?months?|auto.?dates?|set.?months?)', tl):
            return self._cmd_fix_dates()

        # Try to parse as mapping rule(s)
        parsed = _parse_all_rules(text)
        if parsed:
            msgs = []
            for kw, val, cat in parsed:
                msgs += self._add_rule(kw, val, cat)
            return msgs

        return self._friendly_fallback(text)

    # ── Rule addition ─────────────────────────────────────────────────────────

    def _add_rule(self, keyword, value, category=None) -> list:
        msgs = []

        # Auto-detect category from master rules
        if not category:
            category = self._auto_detect_category(value)
            if category:
                msgs.append({"role": "info",
                             "text": f"📂 Category auto-detected: \"{category}\""})
            else:
                msgs.append({"role": "info",
                             "text": (
                                 f"⚠ Could not detect category for \"{value}\".\n"
                                 f"Tip: add the category at the end:\n"
                                 f"  {keyword} means {value} in Section\n"
                                 f"Adding to 'General' for now."
                             )})
                category = "General"

        # Special msg for NA defaults
        if keyword == "__NA__":
            display_kw = "Default Fallback (NA)"
            msgs.append({"role": "success",
                         "text": f"✅ Default fallback set: When column '{category}' is NA, it will be set to \"{value}\"."})
        else:
            display_kw = keyword
            msgs.append({"role": "success",
                         "text": f"✅ Rule added: \"{display_kw}\"  →  \"{value}\"  (Category: {category})"})

        # Save undo state
        self._undo_stack.append({"action": "add", "keyword": keyword,
                                  "value": value, "category": category})
        self._merge_rule(category, value, keyword)
        self._save_learned_rules()

        # Re-classify and report delta
        delta = self._reclassify(self.learned_rules)
        if delta is None:
            msgs.append({"role": "info",
                         "text": "ℹ Load files and run classification to see the effect."})
        elif delta > 0:
            msgs.append({"role": "success",
                         "text": f"🔄 Re-classified! {delta:+d} more rows now mapped."})
        else:
            msgs.append({"role": "info",
                         "text": (
                             f"🔄 Re-classified — no new rows matched.\n"
                             f"Possible reasons:\n"
                             f"  • \"{keyword}\" was not found in any file path\n"
                             f"  • Try  suggest rules  to see actual unknown tokens\n"
                             f"  • Try  show unmapped  to inspect sample unmapped paths"
                         )})
        return msgs

    # ── Commands ──────────────────────────────────────────────────────────────

    def _cmd_fix_dates(self) -> list:
        """Handle natural language about fixing month/date NA values."""
        msgs = [{"role": "bot", "text": (
            "📅  Good news — months and dates are fully automatic!\n\n"
            "The engine scans every file path and automatically reads month names like:\n"
            "  • OCT, OCTOBER, SEP, SEPTEMBER, JAN, JANUARY …\n"
            "  • Any 3-letter or full English month name\n\n"
            "When found, it fills ALL four date columns automatically:\n"
            "  ★  Month        → October\n"
            "  ★  Year         → 2022  (from the path)\n"
            "  ★  From Date    → 01/10/2022  (1st of that month)\n"
            "  ★  To Date      → 31/10/2022  (last day of that month)\n\n"
            "If you still see NA in Month/Year/Dates after running, just type:\n"
            "   reclassify\n"
            "and the engine will re-scan all paths with the latest settings.\n\n"
            "No need to teach each month separately — it is already built in! 🎉"
        )}]
        # Auto re-classify
        delta = self._reclassify(self.learned_rules)
        if delta is not None:
            if delta > 0:
                msgs.append({"role": "success",
                             "text": f"🔄 Re-classified! {delta:+d} more rows now have dates filled."})
            else:
                msgs.append({"role": "info",
                             "text": (
                                 "🔄 Re-classified. If dates are still NA, check that the\n"
                                 "file path actually contains a month name like OCT or OCTOBER."
                             )})
        return msgs

    def _cmd_suggest(self) -> list:
        result_df = self._get_result()
        if result_df is None:
            return [{"role": "info",
                     "text": "ℹ Run classification first so I can analyze the data."}]

        rules_by_cat = self._get_rules()
        date_cols = {"year", "month", "from date", "to date", "from_date", "to_date"}

        # Detect path column
        path_col = result_df.columns[0]
        for col in result_df.columns:
            if any(k in col.lower() for k in ["file", "path", "list"]):
                path_col = col
                break

        check_cols = [c for c in result_df.columns
                      if c.strip().lower() not in date_cols and c != path_col]

        try:
            mask = result_df[check_cols].apply(
                lambda row: all(str(v).strip() in ("", "NA", "nan", "None") for v in row),
                axis=1)
            unmapped = result_df.loc[mask, path_col].dropna().astype(str).tolist()
        except Exception:
            unmapped = []

        if not unmapped:
            return [{"role": "success",
                     "text": "🎉 No unmapped rows — everything is classified!"}]

        # Build set of known tokens
        known = set()
        for entries in rules_by_cat.values():
            for e in entries:
                known.add(re.sub(r'[^a-z0-9]', '', e["value"].lower()))
                for kw in e.get("keywords", []):
                    known.add(re.sub(r'[^a-z0-9]', '', kw.lower()))
        for r in self.learned_rules:
            known.add(re.sub(r'[^a-z0-9]', '', r["value"].lower()))
            for kw in r.get("keywords", []):
                known.add(re.sub(r'[^a-z0-9]', '', kw.lower()))

        # Count unknown tokens in unmapped paths
        counter = Counter()
        sep = re.compile(r'[/\\\s_\-]+')
        skip = {
            "unit", "documents", "document", "limited", "private", "india",
            "the", "and", "for", "na", "nan", "none", "lvbu", "onedrive",
            "pdf", "xlsx", "xls", "doc", "docx", "brakes", "mfg", "to", "from",
        }
        for path in unmapped[:300]:
            segs = re.split(r'[/\\]', path)
            for seg in segs[-5:]:
                for tok in sep.split(seg):
                    c = re.sub(r'[^a-z0-9]', '', tok.lower())
                    if (len(c) >= 2 and not c.isdigit()
                            and c not in known and c not in skip):
                        counter[c] += 1

        top = counter.most_common(8)
        if not top:
            n = len(unmapped)
            return [{"role": "info",
                     "text": f"Found {n} unmapped paths — no obvious missing tokens detected."}]

        lines = [f"📊 {len(unmapped)} unmapped paths. Top unknown tokens:\n"]
        for i, (tok, cnt) in enumerate(top, 1):
            lines.append(f"  {i}. \"{tok.upper()}\" — appears in {cnt} paths")
        lines.append(
            "\n💡 Tell me what they mean:\n"
            "  • BTMC means BTMC assy\n"
            "  • TMC means BTMC assy in Section\n"
            "  • LINE06 means Line 6 in Line Name"
        )
        return [{"role": "bot", "text": "\n".join(lines)}]

    def _cmd_reclassify(self) -> list:
        delta = self._reclassify(self.learned_rules)
        if delta is None:
            return [{"role": "info", "text": "ℹ Load files and run classification first."}]
        msg = "No change." if delta == 0 else f"{delta:+d} rows changed."
        return [{"role": "success",
                 "text": f"🔄 Re-classified with {len(self.learned_rules)} rule(s). {msg}"}]

    def _cmd_undo(self) -> list:
        if not self._undo_stack:
            return [{"role": "info", "text": "Nothing to undo."}]
        last = self._undo_stack.pop()
        if last["action"] == "add":
            self.learned_rules = [
                r for r in self.learned_rules
                if not (r["category"] == last["category"]
                        and r["value"] == last["value"]
                        and last["keyword"] in r.get("keywords", []))
            ]
            self._save_learned_rules()
            delta = self._reclassify(self.learned_rules)
            suffix = f"\nRe-classified: {delta:+d} rows changed." if delta else ""
            return [{"role": "info",
                     "text": f"↩️ Removed: \"{last['keyword']}\" → \"{last['value']}\"{suffix}"}]
        return [{"role": "info", "text": "↩️ Nothing more to undo."}]

    def _cmd_list(self) -> list:
        if not self.learned_rules:
            return [{"role": "info",
                     "text": "No rules learned yet.\nTry: BOOSTER means BTMC assy"}]
        lines = [f"📋 {len(self.learned_rules)} learned rule(s):\n"]
        for i, r in enumerate(self.learned_rules, 1):
            kws = ", ".join(r.get("keywords", []))
            lines.append(f"  {i}. [{r['category']}]  \"{r['value']}\"  ← {kws or '—'}")
        lines.append("\nType  undo  to remove the last rule.")
        return [{"role": "bot", "text": "\n".join(lines)}]

    def _cmd_clear(self) -> list:
        n = len(self.learned_rules)
        self.learned_rules = []
        self._undo_stack = []
        self._save_learned_rules()
        delta = self._reclassify(self.learned_rules)
        suffix = " Re-classified." if delta is not None else ""
        return [{"role": "info", "text": f"🗑️ Cleared {n} rule(s).{suffix}"}]

    def _cmd_show_unmapped(self) -> list:
        result_df = self._get_result()
        if result_df is None:
            return [{"role": "info", "text": "ℹ Run classification first."}]

        date_cols = {"year", "month", "from date", "to date", "from_date", "to_date"}
        path_col = result_df.columns[0]
        for col in result_df.columns:
            if any(k in col.lower() for k in ["file", "path", "list"]):
                path_col = col
                break

        check_cols = [c for c in result_df.columns
                      if c.strip().lower() not in date_cols and c != path_col]
        try:
            mask = result_df[check_cols].apply(
                lambda row: all(str(v).strip() in ("", "NA", "nan", "None") for v in row),
                axis=1)
            samples = (result_df.loc[mask, path_col]
                       .dropna().astype(str).head(6).tolist())
        except Exception:
            return [{"role": "error", "text": "Could not compute unmapped rows."}]

        if not samples:
            return [{"role": "success", "text": "🎉 No unmapped rows!"}]

        lines = ["🔴 Sample unmapped file paths:\n"]
        for p in samples:
            parts = re.split(r'[/\\]', p)
            short = "\\".join(parts[-3:]) if len(parts) >= 3 else p
            lines.append(f"  • {short}")
        lines.append("\nType  suggest rules  for a full token analysis.")
        return [{"role": "bot", "text": "\n".join(lines)}]

    def _cmd_help(self) -> list:
        return [{"role": "bot", "text": (
            "🤖 Just type naturally — I understand normal English!\n\n"
            "━━ Add a classification rule ━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "  BOOSTER means BTMC assy\n"
            "  TMC means BTMC assy in Section\n"
            "  LINE-06 = Line 6\n"
            "  line 02 = line 2, line 07 = line 7  (multiple at once)\n"
            "  map HOUSING to Machine Shop in Section\n"
            "  NA in section give value as OTHERS\n\n"
            "━━ Months & Dates (no teaching needed!) ━━━━━━━━━━━━━━━━━\n"
            "  Months (OCT, OCTOBER, SEP, …) are detected automatically.\n"
            "  From Date and To Date are auto-filled with the 1st and\n"
            "  last day of that month. Just type:\n"
            "    fix dates   ← re-scan and fix all month/date NAs\n\n"
            "━━ Analyze & fix problems ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "  suggest rules   ← find unknown tokens in paths\n"
            "  show unmapped   ← show sample unmapped paths\n"
            "  reclassify      ← re-run classification now\n\n"
            "━━ Manage rules ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "  undo            ← remove last rule added\n"
            "  list rules      ← see all learned rules\n"
            "  clear rules     ← remove all learned rules\n"
        )}]

    def _friendly_fallback(self, text: str) -> list:
        has_rule_word = bool(re.search(r'\b(means?|is|map|change|set|=|->)\b',
                                        text, re.IGNORECASE))
        if has_rule_word:
            return [{"role": "info",
                     "text": (
                         "🤔 I understood you want to map something, but couldn't parse it.\n\n"
                         "Try a simpler format:\n"
                         "  • TMC means BTMC assy\n"
                         "  • LINE-06 = Line 6\n"
                         "  • map TMC to BTMC assy in Section\n\n"
                         f"What I received: \"{text}\""
                     )}]
        return [{"role": "info",
                 "text": (
                     "🤔 I didn't understand that.\n"
                     "To add a rule: BOOSTER means BTMC assy\n"
                     "Type  help  for all commands.\n"
                     "Type  suggest rules  for automatic suggestions."
                 )}]

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _auto_detect_category(self, value: str):
        """Find which master category this value belongs to."""
        val_n = re.sub(r'[^a-z0-9]', '', value.lower())
        for cat, entries in self._get_rules().items():
            for e in entries:
                e_n = re.sub(r'[^a-z0-9]', '', e["value"].lower())
                if val_n == e_n or val_n in e_n or e_n in val_n:
                    return cat
        for r in self.learned_rules:
            r_n = re.sub(r'[^a-z0-9]', '', r["value"].lower())
            if val_n == r_n or val_n in r_n or r_n in val_n:
                return r["category"]
        return None

    def _merge_rule(self, category: str, value: str, keyword: str):
        """Add keyword to existing rule for this value, or create new."""
        cat_n = re.sub(r'[^a-z0-9]', '', category.lower())
        val_n = re.sub(r'[^a-z0-9]', '', value.lower())
        for r in self.learned_rules:
            if (re.sub(r'[^a-z0-9]', '', r["category"].lower()) == cat_n
                    and re.sub(r'[^a-z0-9]', '', r["value"].lower()) == val_n):
                if keyword not in r["keywords"]:
                    r["keywords"].append(keyword)
                return
        self.learned_rules.append({
            "category": category,
            "value":    value,
            "keywords": [keyword],
        })

    # ── Persistence ───────────────────────────────────────────────────────────

    def _save_learned_rules(self):
        try:
            with open(LEARNED_RULES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.learned_rules, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _load_learned_rules(self):
        try:
            if not os.path.exists(LEARNED_RULES_FILE):
                return
            with open(LEARNED_RULES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                return
            # Sanitize: strip out any rules with garbage keywords or values
            clean = []
            changed = False
            for r in data:
                if not isinstance(r, dict):
                    changed = True
                    continue
                good_kws = [kw for kw in r.get("keywords", [])
                            if _is_valid_keyword(str(kw))]
                val = str(r.get("value", ""))
                if good_kws and val and _is_valid_value(val):
                    r["keywords"] = good_kws
                    clean.append(r)
                else:
                    changed = True
            self.learned_rules = clean
            if changed:
                self._save_learned_rules()  # persist sanitized version
        except Exception:
            self.learned_rules = []
