"""
app.py — DMS Document Classifier Desktop Application v2
=========================================================
Run: python app.py

Changes v2:
  - Auto-detects WIDE/TALL master format
  - "NA" instead of "nan" for unmatched cells
  - Wider path column (full path visible)
  - Master Rules page: tabbed per category (not mixed)
  - Edit/Override dialog: right-click any result row to fix its values
  - Inline path tooltip on hover
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import sys

try:
    import pandas as pd
    import openpyxl
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pandas", "openpyxl"])
    import pandas as pd
    import openpyxl

from classifier import Classifier, load_master_rules_from_excel, detect_input_columns
from chat_assistant import ChatAssistant

# ─── Palette ──────────────────────────────────────────────────────────────────
C = {
    "bg":         "#F0F4F8",
    "sidebar":    "#1A3A7C",
    "panel":      "#FFFFFF",
    "accent":     "#254BA0",
    "accent2":    "#F5A623",
    "text":       "#1A202C",
    "text2":      "#4A5568",
    "muted":      "#A0AEC0",
    "success":    "#2F855A",
    "error":      "#C53030",
    "warn":       "#D97706",
    "border":     "#E2E8F0",
    "row_even":   "#F7FAFC",
    "row_odd":    "#FFFFFF",
    "mapped_bg":  "#E6FFFA",
    "unmapped_bg":"#FFF5F5",
    "na_fg":      "#A0AEC0",
    "hdr_bg":     "#2D3748",
    "hdr_fg":     "#FFFFFF",
    "tab_active": "#254BA0",
    "tab_text":   "#FFFFFF",
}

FT = ("Segoe UI", 22, "bold")
FH2 = ("Segoe UI", 12, "bold")
FH3 = ("Segoe UI", 10, "bold")
FB  = ("Segoe UI", 10)
FSM = ("Segoe UI", 9)
FM  = ("Consolas", 9)
FBTN = ("Segoe UI", 10, "bold")

NA_VALUE = "NA"


class DMSApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("DMS Document Classifier")
        self.geometry("1440x820")
        self.minsize(1100, 660)
        self.configure(bg=C["bg"])

        self.master_file_path = ""
        self.master_file_lbl  = tk.StringVar(value="No file loaded")
        self.input_file_lbl   = tk.StringVar(value="No file loaded")
        self.status_text      = tk.StringVar(value="Ready. Load Master Rules → Load Input Excel → Run.")

        self.rules_list    = []
        self.rules_by_cat  = {}
        self.master_format = "?"
        self.output_cols   = []
        self.path_col      = ""
        self.input_df      = None
        self.result_df     = None
        self.overrides     = {}   # idx → {col: val}  manual edits
        self.stats         = {}
        self._classifier   = None  # current Classifier instance

        self._build_ui()

        # AI Assistant — init after UI is built
        self.assistant = ChatAssistant(
            get_classifier_fn   = lambda: self._classifier,
            get_result_df_fn    = lambda: self.result_df,
            get_rules_by_cat_fn = lambda: self.rules_by_cat,
            reclassify_fn       = self._reclassify_with_learned,
        )
        # Merge persisted learned rules into sidebar info
        if self.assistant.learned_rules:
            self.after(200, self._update_assistant_badge)

        self._show_page("setup")

    # ══════════════════════════════════════════════════════════════════════════
    # UI BUILD
    # ══════════════════════════════════════════════════════════════════════════
    def _build_ui(self):
        self._build_sidebar()
        self._build_main()

    def _build_sidebar(self):
        sb = tk.Frame(self, bg=C["sidebar"], width=220)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        self.sidebar = sb

        # Logo
        lf = tk.Frame(sb, bg=C["sidebar"])
        lf.pack(fill="x", padx=14, pady=(18, 8))
        tk.Label(lf, text="⚙", font=("Segoe UI", 26), bg=C["sidebar"],
                 fg=C["accent2"]).pack(side="left")
        tk.Label(lf, text="  DMS\nClassifier", font=("Segoe UI", 11, "bold"),
                 bg=C["sidebar"], fg="white", justify="left").pack(side="left", padx=4)

        ttk.Separator(sb, orient="horizontal").pack(fill="x", padx=10, pady=8)

        self.nav_btns = {}
        nav = [
            ("setup",   "🔧", "Setup & Files"),
            ("rules",   "📋", "Master Rules"),
            ("columns", "📑", "Input Columns"),
            ("results", "📊", "Results Preview"),
            ("chat",    "🤖", "AI Assistant"),
        ]
        for page, icon, label in nav:
            b = tk.Button(sb, text=f"  {icon}  {label}", font=FB, bd=0,
                          pady=9, anchor="w", cursor="hand2",
                          command=lambda p=page: self._show_page(p))
            b.pack(fill="x", padx=4, pady=1)
            self.nav_btns[page] = b

        ttk.Separator(sb, orient="horizontal").pack(fill="x", padx=10, pady=(18, 6))

        self.lbl_rules     = tk.Label(sb, text="Rules: —",         font=FSM, bg=C["sidebar"], fg=C["muted"])
        self.lbl_cols      = tk.Label(sb, text="Columns: —",       font=FSM, bg=C["sidebar"], fg=C["muted"])
        self.lbl_run       = tk.Label(sb, text="Last run: —",      font=FSM, bg=C["sidebar"], fg=C["muted"])
        self.lbl_fmt       = tk.Label(sb, text="Master format: —", font=FSM, bg=C["sidebar"], fg=C["muted"])
        self.lbl_ai_rules  = tk.Label(sb, text="AI rules: 0",      font=FSM, bg=C["sidebar"], fg=C["accent2"])
        for lbl in (self.lbl_rules, self.lbl_cols, self.lbl_run, self.lbl_fmt, self.lbl_ai_rules):
            lbl.pack(anchor="w", padx=14, pady=1)

    def _build_main(self):
        ma = tk.Frame(self, bg=C["bg"])
        ma.pack(side="left", fill="both", expand=True)

        # Header
        hdr = tk.Frame(ma, bg=C["panel"], height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        self.title_lbl = tk.Label(hdr, text="Setup & Files", font=FT,
                                   bg=C["panel"], fg=C["text"])
        self.title_lbl.pack(side="left", padx=20, pady=8)

        # Status bar
        sbar = tk.Frame(ma, bg=C["accent"], height=28)
        sbar.pack(fill="x", side="bottom")
        sbar.pack_propagate(False)
        tk.Label(sbar, textvariable=self.status_text, font=FSM,
                 bg=C["accent"], fg="white", anchor="w").pack(side="left", padx=10, pady=4)

        self.page_frame = tk.Frame(ma, bg=C["bg"])
        self.page_frame.pack(fill="both", expand=True)

        self._build_page_setup()
        self._build_page_rules()
        self._build_page_columns()
        self._build_page_results()
        self._build_page_chat()

    # ──────────────────────────────────────────────────────────────────────────
    # PAGE: SETUP
    # ──────────────────────────────────────────────────────────────────────────
    def _build_page_setup(self):
        self.pg_setup = tk.Frame(self.page_frame, bg=C["bg"])
        c = tk.Frame(self.pg_setup, bg=C["bg"])
        c.pack(fill="both", expand=True, padx=24, pady=16)

        # File picker row
        row1 = tk.Frame(c, bg=C["bg"])
        row1.pack(fill="x", pady=(0, 14))
        row1.columnconfigure(0, weight=1)
        row1.columnconfigure(1, weight=1)

        self._file_picker(row1, 0,
            "📋 Step 1 — Master Rules Excel",
            "WIDE format (cols = categories) OR TALL format (Category|Value|Keywords)\n"
            "Auto-detected. Existing unit masters work as-is.",
            self.master_file_lbl, self._browse_master)

        self._file_picker(row1, 1,
            "📂 Step 2 — Input Excel File",
            "Sheet1 Row 1 = output column names.\n"
            "Remaining rows = file paths to classify.",
            self.input_file_lbl, self._browse_input)

        # Format guide
        gf = tk.LabelFrame(c, text="  📖 Supported Master Sheet Formats  ",
                            font=FH3, bg=C["panel"], fg=C["accent"],
                            padx=14, pady=10, bd=1, relief="solid")
        gf.pack(fill="x", pady=(0, 12))

        guide = (
            "WIDE FORMAT  (your existing unit masters — automatically detected)\n"
            "  ┌──────────────────┬──────────────────────┬──────────────────┐\n"
            "  │  Section         │  Document Type       │  Line Name       │\n"
            "  ├──────────────────┼──────────────────────┼──────────────────┤\n"
            "  │  Machine Shop    │  Achievement note    │  BAL             │\n"
            "  │  BTMC assy       │  Cell management     │  CAL             │\n"
            "  │  THC assy        │  Calibration Record  │  THC             │\n"
            "  └──────────────────┴──────────────────────┴──────────────────┘\n\n"
            "TALL FORMAT  (new flexible format — also auto-detected)\n"
            "  │  Category        │  Value               │  Keywords (opt.) │\n"
            "  │  Section         │  Machine Shop        │  machine, shop   │\n"
            "  │  Document Type   │  Calibration Record  │  cal record, CR  │"
        )
        tk.Label(gf, text=guide, font=FM, bg=C["panel"],
                 fg=C["text2"], justify="left").pack(anchor="w")

        # Action buttons
        bf = tk.Frame(c, bg=C["bg"])
        bf.pack(fill="x", pady=(2, 0))

        self.run_btn = tk.Button(bf, text="▶   Run Classification",
            font=FBTN, bg=C["accent"], fg="white",
            activebackground=C["sidebar"], activeforeground="white",
            pady=11, padx=28, bd=0, cursor="hand2",
            command=self._run_classification)
        self.run_btn.pack(side="left", padx=(0, 10))

        self.save_btn = tk.Button(bf, text="💾   Save Output Excel",
            font=FBTN, bg=C["success"], fg="white",
            activebackground="#276749", activeforeground="white",
            pady=11, padx=28, bd=0, cursor="hand2",
            state="disabled", command=self._save_output)
        self.save_btn.pack(side="left", padx=(0, 10))

        tk.Button(bf, text="🧪  Generate Sample Master",
            font=FBTN, bg=C["accent2"], fg="#7B4A00",
            activebackground="#D97706", activeforeground="white",
            pady=11, padx=18, bd=0, cursor="hand2",
            command=self._create_sample).pack(side="left")

        self.prog_var = tk.DoubleVar()
        self.prog_bar = ttk.Progressbar(c, variable=self.prog_var,
                                         maximum=100, mode="determinate")
        self.prog_bar.pack(fill="x", pady=(12, 0))

    def _file_picker(self, parent, col, title, subtitle, var, cmd):
        card = tk.LabelFrame(parent, text=f"  {title}  ",
                              font=FH3, bg=C["panel"], fg=C["accent"],
                              padx=12, pady=8, bd=1, relief="solid")
        card.grid(row=0, column=col, sticky="nsew",
                  padx=(0 if col == 0 else 10, 0))
        tk.Label(card, text=subtitle, font=FSM, bg=C["panel"],
                 fg=C["muted"], wraplength=440, justify="left").pack(anchor="w", pady=(0, 6))
        row = tk.Frame(card, bg=C["panel"])
        row.pack(fill="x")
        tk.Button(row, text="📁 Browse...", font=FBTN, bg=C["accent"], fg="white",
                  bd=0, pady=5, padx=12, cursor="hand2", command=cmd).pack(side="left")
        tk.Label(row, textvariable=var, font=FM, bg=C["panel"],
                 fg=C["text2"], anchor="w", wraplength=340).pack(side="left", padx=8)

    # ──────────────────────────────────────────────────────────────────────────
    # PAGE: MASTER RULES (tabbed per category)
    # ──────────────────────────────────────────────────────────────────────────
    def _build_page_rules(self):
        self.pg_rules = tk.Frame(self.page_frame, bg=C["bg"])

        # Top info + search + action buttons
        top = tk.Frame(self.pg_rules, bg=C["bg"])
        top.pack(fill="x", padx=18, pady=(10, 4))
        self.lbl_rules_info = tk.Label(top, text="No master rules loaded.",
                                        font=FB, bg=C["bg"], fg=C["muted"])
        self.lbl_rules_info.pack(side="left")

        # Right-side action buttons
        tk.Button(top, text="➕  New Category", font=FBTN,
                  bg=C["success"], fg="white", bd=0, padx=12, pady=4,
                  cursor="hand2", command=self._add_new_category).pack(side="right", padx=(6, 0))

        tk.Label(top, text="  Search:", font=FB, bg=C["bg"], fg=C["text2"]).pack(side="left")
        self.rules_search = tk.StringVar()
        self.rules_search.trace_add("write", lambda *a: self._refresh_rules_tabs())
        ttk.Entry(top, textvariable=self.rules_search, width=22, font=FB).pack(side="left", padx=4)

        # Notebook for tabs
        self.rules_nb = ttk.Notebook(self.pg_rules)
        self.rules_nb.pack(fill="both", expand=True, padx=18, pady=(4, 12))

        # Placeholder tab
        ph = tk.Frame(self.rules_nb, bg=C["bg"])
        tk.Label(ph, text="Load a Master Rules Excel to see rules here.",
                 font=FB, bg=C["bg"], fg=C["muted"]).pack(pady=30)
        tk.Button(ph, text="➕  Create a New Category from Scratch", font=FBTN,
                  bg=C["success"], fg="white", bd=0, padx=16, pady=8,
                  cursor="hand2", command=self._add_new_category).pack()
        self.rules_nb.add(ph, text="  (no rules)  ")

    def _populate_rules_tabs(self):
        """Rebuild the notebook — one tab per category."""
        # Remove old tabs
        for tab in self.rules_nb.tabs():
            self.rules_nb.forget(tab)

        self.rules_tab_trees = {}   # cat → Treeview

        for cat, entries in sorted(self.rules_by_cat.items()):
            frame = tk.Frame(self.rules_nb, bg=C["bg"])
            self.rules_nb.add(frame, text=f"  {cat}  ({len(entries)})  ")
            frame.rowconfigure(1, weight=1)
            frame.columnconfigure(0, weight=1)

            # Per-tab toolbar
            tb = tk.Frame(frame, bg=C["bg"], pady=4)
            tb.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4)
            tk.Label(tb, text=f"Category: {cat}", font=FH3,
                     bg=C["bg"], fg=C["accent"]).pack(side="left", padx=6)
            tk.Button(tb, text="➕  Add New Value", font=FBTN,
                      bg=C["success"], fg="white", bd=0, padx=10, pady=3,
                      cursor="hand2",
                      command=lambda c=cat: self._add_new_value(c)).pack(side="right", padx=6)

            # Column headers
            cols = ("Value / Mapped Output", "Alternative Keywords", "Match Type")
            tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
            tree.heading("Value / Mapped Output", text="Value / Mapped Output", anchor="w")
            tree.heading("Alternative Keywords",  text="Alternative Keywords",  anchor="w")
            tree.heading("Match Type",            text="Match",                 anchor="w")
            tree.column("Value / Mapped Output",  width=280, anchor="w")
            tree.column("Alternative Keywords",   width=500, anchor="w")
            tree.column("Match Type",             width=80,  anchor="w")

            vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
            tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
            tree.grid(row=1, column=0, sticky="nsew")
            vsb.grid(row=1, column=1, sticky="ns")
            hsb.grid(row=2, column=0, sticky="ew")
            frame.rowconfigure(1, weight=1)
            frame.columnconfigure(0, weight=1)

            tree.tag_configure("even", background=C["row_even"])
            tree.tag_configure("odd",  background=C["row_odd"])
            tree.tag_configure("strict", foreground=C["error"])
            tree.tag_configure("fuzzy",  foreground=C["accent"])

            self.rules_tab_trees[cat] = (tree, entries)

            # Double click → edit keywords
            def on_tree_double_click(event, t=tree, c=cat):
                iid = t.identify_row(event.y)
                if iid:
                    self._edit_rule_keywords(c, t, iid)
            tree.bind("<Double-Button-1>", on_tree_double_click)

            # Right-click context menu
            menu = tk.Menu(frame, tearoff=0)
            def _edit_action(t=tree, c=cat):
                sel = t.selection()
                if sel: self._edit_rule_keywords(c, t, sel[0])
            def _del_action(t=tree, c=cat):
                sel = t.selection()
                if sel: self._delete_rule_value(c, t, sel[0])
            def _add_action(c=cat):
                self._add_new_value(c)

            menu.add_command(label="✏  Edit Keywords for this Rule", command=_edit_action)
            menu.add_command(label="➕  Add New Value to this Category", command=_add_action)
            menu.add_separator()
            menu.add_command(label="🗑  Delete this Value", command=_del_action)

            def on_tree_right_click(event, t=tree, m=menu):
                iid = t.identify_row(event.y)
                if iid:
                    t.selection_set(iid)
                    m.tk_popup(event.x_root, event.y_root)
            tree.bind("<Button-3>", on_tree_right_click)

        self._refresh_rules_tabs()

    # ══════════════════════════════════════════════════════════════════════════
    # ADD NEW CATEGORY (Column)
    # ══════════════════════════════════════════════════════════════════════════
    def _add_new_category(self):
        d = tk.Toplevel(self)
        d.title("Add New Category")
        d.geometry("500x320")
        d.resizable(False, False)
        d.configure(bg=C["bg"])
        d.transient(self)
        d.grab_set()

        # Header
        hdr = tk.Frame(d, bg=C["success"], height=42)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="➕  Add New Category (Column)",
                 font=FH2, bg=C["success"], fg="white").pack(side="left", padx=14, pady=8)

        body = tk.Frame(d, bg=C["bg"], padx=20, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Category Name  (e.g. Document Type, Section, Line Name):",
                 font=FB, bg=C["bg"], fg=C["text"]).pack(anchor="w")
        cat_var = tk.StringVar()
        cat_ent = ttk.Entry(body, textvariable=cat_var, font=FB)
        cat_ent.pack(fill="x", ipady=4, pady=(4, 12))
        cat_ent.focus_set()

        tk.Label(body,
                 text="First value for this category  (you can add more values after):",
                 font=FB, bg=C["bg"], fg=C["text"]).pack(anchor="w")
        val_var = tk.StringVar()
        val_ent = ttk.Entry(body, textvariable=val_var, font=FB)
        val_ent.pack(fill="x", ipady=4, pady=(4, 4))

        tk.Label(body,
                 text="Keywords (comma-separated, optional):",
                 font=FSM, bg=C["bg"], fg=C["text2"]).pack(anchor="w", pady=(6, 0))
        kw_var = tk.StringVar()
        kw_ent = ttk.Entry(body, textvariable=kw_var, font=FB)
        kw_ent.pack(fill="x", ipady=3, pady=(2, 0))

        def save():
            cat = cat_var.get().strip()
            val = val_var.get().strip()
            if not cat:
                messagebox.showwarning("Missing", "Category name is required.", parent=d)
                return
            if cat in self.rules_by_cat:
                messagebox.showwarning("Exists",
                    f"Category '{cat}' already exists. Use '+ Add New Value' inside that tab.", parent=d)
                return
            kws = [k.strip() for k in kw_var.get().split(",") if k.strip()]
            entry = {"value": val, "keywords": kws} if val else None
            self.rules_by_cat[cat] = [entry] if entry else []
            if val:
                self.rules_list.append({"category": cat, "value": val, "keywords": kws})
            n = len(self.rules_list)
            cats = len(self.rules_by_cat)
            self.lbl_rules_info.config(
                text=f"Loaded {n} rules across {cats} categories  |  Format: {self.master_format}",
                fg=C["success"])
            self.lbl_rules.config(text=f"Rules: {n} ({cats} cats)", fg=C["accent2"])
            self._populate_rules_tabs()
            # Switch to the new tab
            for idx, tab in enumerate(self.rules_nb.tabs()):
                if cat in self.rules_nb.tab(tab, "text"):
                    self.rules_nb.select(idx)
                    break
            self.status_text.set(f"✅ New category '{cat}' added" +
                                  (f" with value '{val}'." if val else "."))
            d.destroy()

        cat_ent.bind("<Return>", lambda e: val_ent.focus_set())
        val_ent.bind("<Return>", lambda e: kw_ent.focus_set())
        kw_ent.bind("<Return>",  lambda e: save())
        d.bind("<Escape>", lambda e: d.destroy())

        bf = tk.Frame(d, bg=C["bg"], padx=20, pady=10)
        bf.pack(fill="x")
        tk.Button(bf, text="Cancel", font=FBTN, command=d.destroy,
                  bg=C["muted"], fg="white", bd=0, padx=14, pady=6, cursor="hand2").pack(side="right")
        tk.Button(bf, text="✅  Create Category", font=FBTN, command=save,
                  bg=C["success"], fg="white", bd=0, padx=16, pady=6, cursor="hand2").pack(side="right", padx=10)

    # ══════════════════════════════════════════════════════════════════════════
    # ADD NEW VALUE to an existing category
    # ══════════════════════════════════════════════════════════════════════════
    def _add_new_value(self, cat):
        d = tk.Toplevel(self)
        d.title(f"Add New Value — {cat}")
        d.geometry("520x280")
        d.resizable(False, False)
        d.configure(bg=C["bg"])
        d.transient(self)
        d.grab_set()

        # Header
        hdr = tk.Frame(d, bg=C["accent"], height=42)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"➕  Add New Value  │  Category: {cat}",
                 font=FH2, bg=C["accent"], fg="white").pack(side="left", padx=14, pady=8)

        body = tk.Frame(d, bg=C["bg"], padx=20, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Value (mapped output name):",
                 font=FB, bg=C["bg"], fg=C["text"]).pack(anchor="w")
        val_var = tk.StringVar()
        val_ent = ttk.Entry(body, textvariable=val_var, font=FB)
        val_ent.pack(fill="x", ipady=4, pady=(4, 12))
        val_ent.focus_set()

        tk.Label(body,
                 text="Keywords (comma-separated, optional — codes that appear in file paths):",
                 font=FSM, bg=C["bg"], fg=C["text2"]).pack(anchor="w")
        kw_var = tk.StringVar()
        kw_ent = ttk.Entry(body, textvariable=kw_var, font=FB)
        kw_ent.pack(fill="x", ipady=3, pady=(4, 0))

        tk.Label(body,
                 text="Example: for 'Process Check Sheet' → keywords: pcs, pc, process chk",
                 font=FSM, bg=C["bg"], fg=C["muted"]).pack(anchor="w", pady=(4, 0))

        def save():
            val = val_var.get().strip()
            if not val:
                messagebox.showwarning("Missing", "Value cannot be empty.", parent=d)
                return
            existing_vals = [e["value"] for e in self.rules_by_cat.get(cat, [])]
            if val in existing_vals:
                messagebox.showwarning("Duplicate",
                    f"Value '{val}' already exists in category '{cat}'.", parent=d)
                return
            kws = [k.strip() for k in kw_var.get().split(",") if k.strip()]
            new_entry = {"value": val, "keywords": kws}
            self.rules_by_cat.setdefault(cat, []).append(new_entry)
            self.rules_list.append({"category": cat, "value": val, "keywords": kws})
            # Update tree directly
            if cat in self.rules_tab_trees:
                tree, entries = self.rules_tab_trees[cat]
                entries.append(new_entry)
                n = len(entries)
                kws_str = ", ".join(kws) if kws else "—"
                mt = "Strict" if len(val.replace(" ", "")) <= 3 else "Fuzzy"
                tag = "even" if (n - 1) % 2 == 0 else "odd"
                tag2 = "strict" if mt == "Strict" else "fuzzy"
                tree.insert("", "end", values=(val, kws_str, mt), tags=(tag, tag2))
                # Update tab title count
                for idx, tab in enumerate(self.rules_nb.tabs()):
                    if cat in self.rules_nb.tab(tab, "text"):
                        self.rules_nb.tab(tab, text=f"  {cat}  ({n})  ")
                        break
            n_total = len(self.rules_list)
            cats = len(self.rules_by_cat)
            self.lbl_rules_info.config(
                text=f"Loaded {n_total} rules across {cats} categories  |  Format: {self.master_format}",
                fg=C["success"])
            self.lbl_rules.config(text=f"Rules: {n_total} ({cats} cats)", fg=C["accent2"])
            self.status_text.set(f"✅ Added value '{val}' to category '{cat}'.")
            d.destroy()

        val_ent.bind("<Return>", lambda e: kw_ent.focus_set())
        kw_ent.bind("<Return>",  lambda e: save())
        d.bind("<Escape>", lambda e: d.destroy())

        bf = tk.Frame(d, bg=C["bg"], padx=20, pady=10)
        bf.pack(fill="x")
        tk.Button(bf, text="Cancel", font=FBTN, command=d.destroy,
                  bg=C["muted"], fg="white", bd=0, padx=14, pady=6, cursor="hand2").pack(side="right")
        tk.Button(bf, text="✅  Add Value", font=FBTN, command=save,
                  bg=C["accent"], fg="white", bd=0, padx=16, pady=6, cursor="hand2").pack(side="right", padx=10)

    # ══════════════════════════════════════════════════════════════════════════
    # DELETE VALUE from a category
    # ══════════════════════════════════════════════════════════════════════════
    def _delete_rule_value(self, cat, tree, iid):
        values = tree.item(iid, "values")
        if not values:
            return
        val = values[0]
        if not messagebox.askyesno("Confirm Delete",
                f"Delete value '{val}' from category '{cat}'?\n\nThis cannot be undone.",
                icon="warning"):
            return
        # Remove from data
        self.rules_by_cat[cat] = [e for e in self.rules_by_cat.get(cat, []) if e["value"] != val]
        self.rules_list = [r for r in self.rules_list if not (r["category"] == cat and r["value"] == val)]
        tree.delete(iid)
        # Update tab title
        n = len(self.rules_by_cat.get(cat, []))
        for idx, tab in enumerate(self.rules_nb.tabs()):
            if cat in self.rules_nb.tab(tab, "text"):
                self.rules_nb.tab(tab, text=f"  {cat}  ({n})  ")
                break
        n_total = len(self.rules_list)
        cats = len(self.rules_by_cat)
        self.lbl_rules_info.config(
            text=f"Loaded {n_total} rules across {cats} categories  |  Format: {self.master_format}",
            fg=C["success"])
        self.lbl_rules.config(text=f"Rules: {n_total} ({cats} cats)", fg=C["accent2"])
        self.status_text.set(f"🗑 Deleted value '{val}' from category '{cat}'.")
        # Rebuild alternating row colours
        self._refresh_rules_tabs()

    def _edit_rule_keywords(self, cat, tree, iid):

        values = tree.item(iid, "values")
        if not values:
            return
        val = values[0]

        entry = next((e for e in self.rules_by_cat.get(cat, []) if e["value"] == val), None)
        if not entry:
            return

        current_kws = ", ".join(entry["keywords"]) if entry["keywords"] else ""

        d = tk.Toplevel(self)
        d.title(f"Edit Keywords — {val}")
        d.geometry("560x290")
        d.resizable(True, False)
        d.configure(bg=C["bg"])
        d.transient(self)
        d.grab_set()

        # Header
        hdr = tk.Frame(d, bg=C["accent"], height=42)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"✏  Edit Alternative Keywords",
                 font=FH2, bg=C["accent"], fg="white").pack(side="left", padx=14, pady=8)

        body = tk.Frame(d, bg=C["bg"], padx=20, pady=12)
        body.pack(fill="both", expand=True)

        # Value label
        tk.Label(body,
                 text=f"Rule value:  \"{val}\"   │   Category: {cat}",
                 font=FB, bg=C["bg"], fg=C["text2"]).pack(anchor="w", pady=(0, 8))

        # Instruction
        tk.Label(body,
                 text="Type keywords separated by commas. Only keywords you enter here will be used.\n"
                      "Example:  l9, line9, l9irc  (use short exact codes that appear in your file paths)",
                 font=FSM, bg=C["bg"], fg=C["muted"], justify="left", wraplength=500).pack(anchor="w", pady=(0, 6))

        # Entry
        kw_var = tk.StringVar(value=current_kws)
        ent = ttk.Entry(body, textvariable=kw_var, font=FB)
        ent.pack(fill="x", ipady=4)
        ent.focus_set()
        ent.icursor("end")

        def save():
            new_kws = [k.strip() for k in kw_var.get().split(",") if k.strip()]
            entry["keywords"] = new_kws
            for r in self.rules_list:
                if r["category"] == cat and r["value"] == val:
                    r["keywords"] = new_kws

            if getattr(self, '_classifier', None):
                from classifier import Classifier
                combined = self.rules_list + getattr(self.assistant, 'learned_rules', [])
                self._classifier = Classifier(combined)

            kws_str = ", ".join(new_kws) if new_kws else "—"
            mt = "Strict" if len(val.replace(" ", "")) <= 3 else "Fuzzy"
            tags = tree.item(iid, "tags")
            tag1 = tags[0] if tags else "even"
            tag2 = "strict" if mt == "Strict" else "fuzzy"
            tree.item(iid, values=(val, kws_str, mt), tags=(tag1, tag2))
            self.status_text.set(f"✅ Keywords saved for \"{val}\": {kws_str}")
            d.destroy()

        def clear_all():
            kw_var.set("")
            ent.focus_set()

        ent.bind("<Return>", lambda e: save())
        ent.bind("<Escape>", lambda e: d.destroy())

        bf = tk.Frame(d, bg=C["bg"], padx=20, pady=12)
        bf.pack(fill="x")
        tk.Button(bf, text="🗑  Clear All", font=FBTN, command=clear_all,
                  bg=C["error"], fg="white", bd=0, padx=12, pady=6, cursor="hand2").pack(side="left")
        tk.Button(bf, text="Cancel", font=FBTN, command=d.destroy,
                  bg=C["muted"], fg="white", bd=0, padx=15, pady=6, cursor="hand2").pack(side="right")
        tk.Button(bf, text="💾  Save Keywords", font=FBTN, command=save,
                  bg=C["accent"], fg="white", bd=0, padx=18, pady=6, cursor="hand2").pack(side="right", padx=10)



    def _refresh_rules_tabs(self):
        search = self.rules_search.get().strip().lower()
        for cat, (tree, entries) in self.rules_tab_trees.items():
            tree.delete(*tree.get_children())
            i = 0
            for e in entries:
                val = e["value"]
                kws = ", ".join(e["keywords"]) if e["keywords"] else "—"
                mt  = "Strict" if len(val.replace(" ", "")) <= 3 else "Fuzzy"
                if search and search not in val.lower() and search not in kws.lower():
                    continue
                tag  = "even" if i % 2 == 0 else "odd"
                tag2 = "strict" if mt == "Strict" else "fuzzy"
                tree.insert("", "end", values=(val, kws, mt), tags=(tag, tag2))
                i += 1

    # ──────────────────────────────────────────────────────────────────────────
    # PAGE: INPUT COLUMNS
    # ──────────────────────────────────────────────────────────────────────────
    def _build_page_columns(self):
        self.pg_columns = tk.Frame(self.page_frame, bg=C["bg"])

        top = tk.Frame(self.pg_columns, bg=C["bg"])
        top.pack(fill="x", padx=18, pady=(10, 4))
        self.lbl_cols_info = tk.Label(top, text="No input file loaded.",
                                       font=FB, bg=C["bg"], fg=C["muted"])
        self.lbl_cols_info.pack(side="left")

        pf = tk.Frame(self.pg_columns, bg=C["bg"])
        pf.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        # Left: column list
        left = tk.LabelFrame(pf, text="  📑 Output Columns (Sheet1 row 1)  ",
                              font=FH3, bg=C["panel"], fg=C["accent"],
                              padx=8, pady=8, bd=1, relief="solid", width=280)
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)
        self.col_lb = tk.Listbox(left, font=FM, bd=0, bg=C["panel"],
                                  selectbackground=C["accent"], selectforeground="white",
                                  height=30, activestyle="none")
        lsb = ttk.Scrollbar(left, command=self.col_lb.yview)
        self.col_lb.configure(yscrollcommand=lsb.set)
        self.col_lb.pack(side="left", fill="both", expand=True)
        lsb.pack(side="right", fill="y")

        # Right: data preview
        right = tk.LabelFrame(pf, text="  🔍 Input Data Preview (first 50 rows)  ",
                               font=FH3, bg=C["panel"], fg=C["accent"],
                               padx=8, pady=8, bd=1, relief="solid")
        right.pack(side="left", fill="both", expand=True)
        self.preview_frame = tk.Frame(right, bg=C["panel"])
        self.preview_frame.pack(fill="both", expand=True)
        self.preview_tree = None

    # ──────────────────────────────────────────────────────────────────────────
    # PAGE: RESULTS
    # ──────────────────────────────────────────────────────────────────────────
    def _build_page_results(self):
        self.pg_results = tk.Frame(self.page_frame, bg=C["bg"])

        # Stats row
        self.stats_frame = tk.Frame(self.pg_results, bg=C["bg"])
        self.stats_frame.pack(fill="x", padx=18, pady=(10, 4))

        # Filter tabs
        ff = tk.Frame(self.pg_results, bg=C["bg"])
        ff.pack(fill="x", padx=18, pady=(0, 3))
        self.result_filter = tk.StringVar(value="all")
        for val, txt in [("all", "All Rows"), ("unmapped", "⚠  Unmapped Only"),
                          ("mapped", "✅  Mapped Only")]:
            tk.Radiobutton(ff, text=txt, variable=self.result_filter, value=val,
                           font=FB, bg=C["bg"], fg=C["text"], activebackground=C["bg"],
                           command=self._refresh_results).pack(side="left", padx=(0, 18))

        # Add Missing filter
        ttk.Separator(ff, orient="vertical").pack(side="left", fill="y", padx=8, pady=4)
        tk.Label(ff, text="🔍 Find Missing:", font=FB, bg=C["bg"], fg=C["text2"]).pack(side="left", padx=(6, 4))
        self.missing_col_var = tk.StringVar(value="-- None --")
        self.missing_cb = ttk.Combobox(ff, textvariable=self.missing_col_var, state="readonly", width=16, font=FB)
        self.missing_cb.pack(side="left")
        self.missing_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_results())

        # Hint label
        tk.Label(ff, text="  Right-click any row to edit its values",
                 font=FSM, bg=C["bg"], fg=C["muted"]).pack(side="right")

        # Results table container
        self.results_frame = tk.Frame(self.pg_results, bg=C["bg"])
        self.results_frame.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        self.res_tree = None

        # Bottom detail pane for full path view
        self.detail_frame = tk.Frame(self.pg_results, bg=C["panel"], bd=1, relief="solid")
        self.detail_frame.pack(fill="x", side="bottom", padx=18, pady=(0, 12))
        self.detail_frame.pack_propagate(False)
        tk.Label(self.detail_frame, text="  📄 Selected File Path:", font=FH3, bg=C["panel"], fg=C["accent"]).pack(anchor="w", padx=4, pady=(6, 0))
        self.detail_path_var = tk.StringVar()
        self.detail_entry = tk.Entry(self.detail_frame, textvariable=self.detail_path_var, font=FB, bg=C["row_even"], fg=C["text"], bd=0, state="readonly", readonlybackground=C["row_even"])
        self.detail_entry.pack(fill="x", padx=10, pady=(2, 6), ipady=4)

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE SWITCHING
    # ══════════════════════════════════════════════════════════════════════════
    def _show_page(self, page):
        pages = {"setup": self.pg_setup, "rules": self.pg_rules,
                 "columns": self.pg_columns, "results": self.pg_results,
                 "chat": self.pg_chat}
        titles = {"setup": "⚙  Setup & Files", "rules": "📋  Master Rules Viewer",
                   "columns": "📑  Input Columns & Preview",
                   "results": "📊  Classification Results",
                   "chat": "🤖  AI Assistant — Teach New Rules"}
        for f in pages.values():
            f.pack_forget()
        pages[page].pack(fill="both", expand=True)
        self.title_lbl.config(text=titles.get(page, page))
        for p, b in self.nav_btns.items():
            if p == page:
                b.config(bg=C["accent2"], fg="white", font=("Segoe UI", 10, "bold"))
            else:
                b.config(bg=C["sidebar"], fg="#BEE3F8", font=FB)

    # ══════════════════════════════════════════════════════════════════════════
    # BROWSE — MASTER
    # ══════════════════════════════════════════════════════════════════════════
    def _browse_master(self):
        path = filedialog.askopenfilename(
            title="Select Master Rules Excel",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")])
        if not path:
            return
        self.master_file_path = path
        self.status_text.set(f"Loading master rules from: {os.path.basename(path)} …")
        self.update()
        try:
            rules_list, rules_by_cat, fmt, warnings = load_master_rules_from_excel(path)
            self.rules_list    = rules_list
            self.rules_by_cat  = rules_by_cat
            self.master_format = fmt
            n   = len(rules_list)
            cats = len(rules_by_cat)

            self.master_file_lbl.set(f"✅  {os.path.basename(path)}")
            self.lbl_rules.config(text=f"Rules: {n} ({cats} cats)", fg=C["accent2"])
            self.lbl_fmt.config(text=f"Master format: {fmt}", fg=C["accent2"])
            self.lbl_rules_info.config(
                text=f"Loaded {n} rules across {cats} categories  |  Format: {fmt}",
                fg=C["success"])

            msg = f"✅ {n} rules loaded from '{os.path.basename(path)}'  [{fmt} format]"
            if warnings:
                msg += f"  ⚠ {warnings[0]}"
            self.status_text.set(msg)
            self._populate_rules_tabs()

        except Exception as e:
            messagebox.showerror("Error Loading Master Rules", str(e))
            self.status_text.set(f"❌ {e}")

    # ══════════════════════════════════════════════════════════════════════════
    # BROWSE — INPUT
    # ══════════════════════════════════════════════════════════════════════════
    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Select Input Excel File",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")])
        if not path:
            return
        self._input_path = path
        self.status_text.set(f"Reading input file …")
        self.update()
        try:
            path_col, output_cols, df, _ = detect_input_columns(path)
            self.path_col    = path_col
            self.output_cols = output_cols
            self.input_df    = df

            short = " | ".join(output_cols[:6])
            if len(output_cols) > 6:
                short += f" … (+{len(output_cols)-6})"

            self.input_file_lbl.set(f"✅  {os.path.basename(path)}")
            self.lbl_cols.config(text=f"Columns: {len(output_cols)}", fg=C["accent2"])
            self.lbl_cols_info.config(
                text=f"Path col: '{path_col}'  |  {len(df)} rows  |  Cols: {short}",
                fg=C["success"])
            self.status_text.set(
                f"✅ Input loaded — {len(df)} rows, {len(output_cols)} output columns.")
            self._populate_columns_page(output_cols, df)

        except Exception as e:
            messagebox.showerror("Error Loading Input File", str(e))
            self.status_text.set(f"❌ {e}")

    # ══════════════════════════════════════════════════════════════════════════
    # COLUMNS PAGE
    # ══════════════════════════════════════════════════════════════════════════
    def _populate_columns_page(self, output_cols, df):
        self.col_lb.delete(0, "end")
        for i, col in enumerate(output_cols, 1):
            self.col_lb.insert("end", f"  {i:2d}.  {col}")
        self.col_lb.itemconfig(0, bg=C["accent"], fg="white")

        if self.preview_tree:
            self.preview_tree.destroy()
            for w in self.preview_frame.winfo_children():
                w.destroy()

        show = list(df.columns)[:14]
        self.preview_tree = ttk.Treeview(self.preview_frame, columns=show,
                                          show="headings", height=28)
        for col in show:
            is_path = str(col) == self.path_col
            self.preview_tree.heading(col, text=col, anchor="w")
            self.preview_tree.column(col, width=420 if is_path else 150,
                                     minwidth=80, anchor="w")

        vsb = ttk.Scrollbar(self.preview_frame, orient="vertical",
                             command=self.preview_tree.yview)
        hsb = ttk.Scrollbar(self.preview_frame, orient="horizontal",
                             command=self.preview_tree.xview)
        self.preview_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.preview_tree.tag_configure("even", background=C["row_even"])
        self.preview_tree.tag_configure("odd",  background=C["row_odd"])

        for i, (_, row) in enumerate(df.head(50).iterrows()):
            vals = [str(row[c])[:200] if c in df.columns else "" for c in show]
            self.preview_tree.insert("", "end", values=vals,
                                      tags=("even" if i % 2 == 0 else "odd",))

        self.preview_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.preview_frame.rowconfigure(0, weight=1)
        self.preview_frame.columnconfigure(0, weight=1)

    # ══════════════════════════════════════════════════════════════════════════
    # CLASSIFICATION
    # ══════════════════════════════════════════════════════════════════════════
    def _run_classification(self):
        if not self.rules_list:
            messagebox.showwarning("No Rules", "Load a Master Rules Excel first.")
            return
        if self.input_df is None:
            messagebox.showwarning("No Input", "Load an Input Excel file first.")
            return

        self.overrides = {}
        self.run_btn.config(state="disabled", text="⏳ Processing…")
        self.save_btn.config(state="disabled")
        self.prog_var.set(0)
        self.update()
        threading.Thread(target=self._classify_thread, daemon=True).start()

    def _classify_thread(self):
        try:
            combined = self.rules_list + getattr(self, 'assistant', type('', (), {'learned_rules': []})()).learned_rules
            clf   = Classifier(combined)
            self._classifier = clf   # store reference for AI assistant
            df    = self.input_df.copy()
            total = len(df)

            for col in self.output_cols:
                if col not in df.columns:
                    df[col] = ""
                df[col] = df[col].astype(object)

            mapped_count = 0
            date_cols = {"year","month","from date","to date",
                         "from_date","to_date","fromdate","todate"}

            # Columns we should actually fill (not the path/file column)
            fill_cols = [c for c in self.output_cols if c != self.path_col]

            for i, idx in enumerate(df.index):
                path = str(df.at[idx, self.path_col] or "")
                if path.strip() and path.lower() not in ("nan", "none"):
                    result = clf.classify_path(path, fill_cols, path_col=self.path_col)
                    any_mapped = False
                    for col, val in result.items():
                        if col == self.path_col:
                            continue  # never touch the source path
                        if val:   # classifier returned something
                            df.at[idx, col] = val
                            if val != NA_VALUE and col.strip().lower() not in date_cols:
                                any_mapped = True
                        # If val is empty string, classifier found no category for this col
                        # — leave it blank (don't mark as NA for pure data columns)
                    if any_mapped:
                        mapped_count += 1
                else:
                    # Path is blank/nan — mark output cols (not path col) as NA
                    for col in fill_cols:
                        df.at[idx, col] = NA_VALUE

                if i % 100 == 0 or i == total - 1:
                    pct = round((i + 1) / max(total, 1) * 100, 1)
                    self.after(0, self._upd_progress, pct, i + 1, total)

            self.result_df = df
            unmapped = total - mapped_count
            self.stats = {"total": total, "mapped": mapped_count,
                          "unmapped": unmapped,
                          "pct": round(mapped_count / max(total, 1) * 100, 1)}
            self.after(0, self._on_done)

        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
            self.after(0, lambda: self.run_btn.config(
                state="normal", text="▶   Run Classification"))

    def _upd_progress(self, pct, done, total):
        self.prog_var.set(pct)
        self.status_text.set(f"Processing… {done}/{total} rows ({pct}%)")

    def _on_done(self):
        s = self.stats
        self.status_text.set(
            f"✅ Done! {s['total']} rows.  "
            f"Mapped: {s['mapped']} ({s['pct']}%)   Unmapped: {s['unmapped']}   "
            f"| Right-click any row in Results to edit values.")
        self.lbl_run.config(
            text=f"Last run: {s['mapped']}/{s['total']} ({s['pct']}%)",
            fg=C["accent2"])
        self.run_btn.config(state="normal", text="▶   Run Classification")
        self.save_btn.config(state="normal")
        self.prog_var.set(100)
        self._build_stats()
        self._refresh_results()
        self._show_page("results")

    # ══════════════════════════════════════════════════════════════════════════
    # RESULTS
    # ══════════════════════════════════════════════════════════════════════════
    def _build_stats(self):
        for w in self.stats_frame.winfo_children():
            w.destroy()
        s = self.stats
        for txt, val, bg in [
            ("Total Rows",   s["total"],        C["accent"]),
            ("Mapped",       f"{s['mapped']} ({s['pct']}%)", C["success"]),
            ("Unmapped",     s["unmapped"],      C["error"]),
        ]:
            f = tk.Frame(self.stats_frame, bg=bg, padx=18, pady=8)
            f.pack(side="left", padx=(0, 8))
            tk.Label(f, text=str(val), font=("Segoe UI", 17, "bold"),
                     bg=bg, fg="white").pack()
            tk.Label(f, text=txt, font=FSM, bg=bg, fg="white").pack()

        tk.Label(self.stats_frame,
                 text="• Green rows = mapped  • Red rows = unmapped\n"
                      "• Right-click any row to edit/override values.",
                 font=FSM, bg=C["bg"], fg=C["text2"],
                 justify="left").pack(side="left", padx=14)

    def _refresh_results(self):
        if self.result_df is None:
            return
            
        # Update combobox values
        cols = [c for c in self.output_cols if c != self.path_col]
        self.missing_cb["values"] = ["-- None --"] + cols
            
        for w in self.results_frame.winfo_children():
            w.destroy()

        df   = self.result_df.copy()
        filt = self.result_filter.get()
        date_cols_set = {"year", "month", "from date", "to date",
                         "from_date", "to_date", "fromdate", "todate"}
        check_cols = [c for c in self.output_cols
                      if c in df.columns and c.strip().lower() not in date_cols_set]

        def is_mapped(row):
            return any(
                str(row[c]).strip() not in ("", "nan", "None", NA_VALUE)
                for c in check_cols
            ) if check_cols else False

        if filt == "unmapped":
            df = df[~df.apply(is_mapped, axis=1)]
        elif filt == "mapped":
            df = df[df.apply(is_mapped, axis=1)]

        # Apply specific missing column filter
        missing_cb_val = self.missing_col_var.get()
        if missing_cb_val and missing_cb_val != "-- None --":
            # df filtering for rows where this specific column is NA/empty
            def is_missing(row):
                val = str(row.get(missing_cb_val, "")).strip()
                return val in ("", "nan", "None", NA_VALUE)
            df = df[df.apply(is_missing, axis=1)]

        # Store index mapping for edits
        self._res_df_filtered = df
        show_cols = list(df.columns)

        self.res_tree = ttk.Treeview(self.results_frame, columns=show_cols,
                                      show="headings", selectmode="browse")

        for col in show_cols:
            is_path = (col == self.path_col)
            is_out  = (col in self.output_cols)
            label   = ("★ " if is_out else "") + col
            self.res_tree.heading(col, text=label, anchor="w")
            # Path column is wide; output columns medium; others narrower
            if is_path:
                w = 450
            elif is_out:
                w = 160
            else:
                w = 130
            self.res_tree.column(col, width=w, minwidth=80, anchor="w")

        vsb = ttk.Scrollbar(self.results_frame, orient="vertical",
                             command=self.res_tree.yview)
        hsb = ttk.Scrollbar(self.results_frame, orient="horizontal",
                             command=self.res_tree.xview)
        self.res_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.res_tree.tag_configure("mapped",   background=C["mapped_bg"])
        self.res_tree.tag_configure("unmapped", background=C["unmapped_bg"])
        self.res_tree.tag_configure("na_fg",    foreground=C["na_fg"])

        # Store iid → original df index for edit lookup
        self._iid_to_idx = {}

        for i, (orig_idx, row) in enumerate(df.head(500).iterrows()):
            vals = []
            for c in show_cols:
                v = str(row[c]) if c in df.columns else ""
                if v in ("nan", "None"):
                    v = NA_VALUE
                vals.append(v[:300])

            tag = "mapped" if is_mapped(row) else "unmapped"
            iid = self.res_tree.insert("", "end", values=vals, tags=(tag,))
            self._iid_to_idx[iid] = orig_idx

        self.res_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.results_frame.rowconfigure(0, weight=1)
        self.results_frame.columnconfigure(0, weight=1)

        # Right-click context menu
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="✏  Edit / Override values for this row",
                         command=self._open_edit_dialog)
        menu.add_separator()
        menu.add_command(label="📋  Copy file path",
                         command=self._copy_path)

        def on_right_click(event):
            row = self.res_tree.identify_row(event.y)
            if row:
                self.res_tree.selection_set(row)
                menu.tk_popup(event.x_root, event.y_root)

        def on_select(event):
            selected = self.res_tree.selection()
            if selected:
                iid = selected[0]
                idx = self._iid_to_idx.get(iid)
                if idx is not None and idx in self.result_df.index:
                    path = str(self.result_df.at[idx, self.path_col])
                    self.detail_path_var.set(path)

        self.res_tree.bind("<Button-3>", on_right_click)
        self.res_tree.bind("<Double-Button-1>", lambda e: self._open_edit_dialog())
        self.res_tree.bind("<<TreeviewSelect>>", on_select)

        # Tooltip (shows full path on hover)
        self._tooltip = None
        self.res_tree.bind("<Motion>", self._on_hover)
        self.res_tree.bind("<Leave>",  self._hide_tooltip)

    # ══════════════════════════════════════════════════════════════════════════
    # TOOLTIP
    # ══════════════════════════════════════════════════════════════════════════
    def _on_hover(self, event):
        iid = self.res_tree.identify_row(event.y)
        if not iid:
            self._hide_tooltip(event); return
        col_id = self.res_tree.identify_column(event.x)
        try:
            col_num = int(col_id.replace("#", "")) - 1
            cols    = list(self._res_df_filtered.columns)
            col_nm  = cols[col_num] if col_num < len(cols) else ""
            val     = self.res_tree.set(iid, col_nm)
        except Exception:
            val = ""

        if not val or len(val) < 40:
            self._hide_tooltip(event); return

        if self._tooltip:
            self._tooltip.destroy()
        tw = tk.Toplevel(self)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{event.x_root+14}+{event.y_root+14}")
        tk.Label(tw, text=val, font=FM, bg="#FFFDE7", fg=C["text"],
                 relief="solid", bd=1, padx=6, pady=4, wraplength=700).pack()
        self._tooltip = tw

    def _hide_tooltip(self, event=None):
        if self._tooltip:
            self._tooltip.destroy()
            self._tooltip = None

    # ══════════════════════════════════════════════════════════════════════════
    # COPY PATH
    # ══════════════════════════════════════════════════════════════════════════
    def _copy_path(self):
        sel = self.res_tree.selection()
        if not sel:
            return
        try:
            val = self.res_tree.set(sel[0], self.path_col)
            self.clipboard_clear()
            self.clipboard_append(val)
            self.status_text.set(f"Copied: {val}")
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # EDIT DIALOG
    # ══════════════════════════════════════════════════════════════════════════
    def _open_edit_dialog(self):
        sel = self.res_tree.selection()
        if not sel:
            messagebox.showinfo("Select a Row", "Click a row first, then right-click → Edit.")
            return
        iid     = sel[0]
        orig_idx = self._iid_to_idx.get(iid)
        if orig_idx is None:
            return

        row = self.result_df.loc[orig_idx]
        path_val = str(row.get(self.path_col, ""))

        dlg = tk.Toplevel(self)
        dlg.title("Edit / Override Mapping")
        dlg.geometry("680x520")
        dlg.resizable(True, True)
        dlg.configure(bg=C["bg"])
        dlg.grab_set()

        # Header
        tk.Label(dlg, text="✏  Edit Mapped Values", font=FH2,
                 bg=C["bg"], fg=C["text"]).pack(padx=18, pady=(14, 4), anchor="w")
        tk.Label(dlg, text="File Path:", font=FSM, bg=C["bg"], fg=C["muted"]).pack(padx=18, anchor="w")
        tk.Label(dlg, text=path_val, font=FM, bg=C["panel"], fg=C["text"],
                 wraplength=640, justify="left", anchor="w",
                 relief="solid", padx=8, pady=6).pack(fill="x", padx=18, pady=(0, 10))

        # Scrollable form
        canvas = tk.Canvas(dlg, bg=C["bg"], highlightthickness=0)
        scroll = ttk.Scrollbar(dlg, orient="vertical", command=canvas.yview)
        form   = tk.Frame(canvas, bg=C["bg"])
        form.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=form, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True, padx=18)
        scroll.pack(side="right", fill="y", pady=4)

        # One row per output column
        edit_vars = {}
        date_cols_set = {"year","month","from date","to date","from_date","to_date"}

        for i, col in enumerate(self.output_cols):
            cur_val = str(row.get(col, "") or "")
            if cur_val in ("nan", "None"):
                cur_val = NA_VALUE

            fr = tk.Frame(form, bg=C["bg"])
            fr.pack(fill="x", pady=3, padx=4)

            is_date = col.strip().lower() in date_cols_set
            lbl_color = C["muted"] if is_date else C["text"]

            tk.Label(fr, text=f"{col}:", font=FH3, bg=C["bg"],
                     fg=lbl_color, width=18, anchor="e").pack(side="left")

            var = tk.StringVar(value=cur_val if cur_val != NA_VALUE else "")
            edit_vars[col] = var

            # Dropdown with known values for this category
            known = []
            for cat, entries in self.rules_by_cat.items():
                if cat.strip().lower() == col.strip().lower():
                    known = [e["value"] for e in entries]
                    break
            known = [""] + known + [NA_VALUE]

            if known and len(known) > 2:
                cb = ttk.Combobox(fr, textvariable=var, values=known,
                                  width=36, font=FB)
                cb.pack(side="left", padx=8)
            else:
                ttk.Entry(fr, textvariable=var, width=38, font=FB).pack(side="left", padx=8)

            # Show what the auto classifier found
            tk.Label(fr, text=f"(auto: {cur_val})", font=FSM,
                     bg=C["bg"], fg=C["muted"]).pack(side="left")

        # Save button
        def save_edits():
            for col, var in edit_vars.items():
                new_val = var.get().strip()
                if not new_val:
                    new_val = NA_VALUE
                self.result_df.at[orig_idx, col] = new_val
                # Update tree cell
                try:
                    self.res_tree.set(iid, col, new_val)
                except Exception:
                    pass

            # Update row color
            check_cols = [c for c in self.output_cols if c.strip().lower() not in date_cols_set]
            any_mapped = any(
                self.result_df.at[orig_idx, c] not in ("", "NA", "nan")
                for c in check_cols if c in self.result_df.columns
            )
            self.res_tree.item(iid, tags=("mapped" if any_mapped else "unmapped",))
            self.status_text.set(f"✅ Row updated. Save the output Excel when done.")
            dlg.destroy()

        tk.Button(dlg, text="✅  Save Changes", font=FBTN,
                  bg=C["success"], fg="white", bd=0, pady=9, padx=20,
                  cursor="hand2", command=save_edits).pack(pady=12)

    # ══════════════════════════════════════════════════════════════════════════
    # SAVE OUTPUT
    # ══════════════════════════════════════════════════════════════════════════
    def _save_output(self):
        if self.result_df is None:
            return
        default = "DMS_Output.xlsx"
        if hasattr(self, "_input_path"):
            base = os.path.splitext(os.path.basename(self._input_path))[0]
            default = f"{base}_classified.xlsx"

        save_path = filedialog.asksaveasfilename(
            title="Save Output Excel",
            defaultextension=".xlsx",
            initialfile=default,
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")])
        if not save_path:
            return

        try:
            self.status_text.set("Saving…"); self.update()
            df = self.result_df.copy()

            # Replace blank/"nan" in output cols with "NA"
            for col in self.output_cols:
                if col in df.columns:
                    df[col] = df[col].apply(
                        lambda v: NA_VALUE if str(v).strip() in ("", "nan", "None") else str(v))

            # Build exceptions sheet
            date_cols_set = {"year","month","from date","to date","from_date","to_date"}
            check_cols    = [c for c in self.output_cols
                             if c in df.columns and c.strip().lower() not in date_cols_set]
            if check_cols:
                mask = df[check_cols].apply(
                    lambda row: all(v in ("", NA_VALUE, "nan", "None")
                                    for v in row), axis=1)
                df_exc = df[mask].copy()
            else:
                df_exc = pd.DataFrame()

            with pd.ExcelWriter(save_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False, sheet_name="Classified Output")
                if len(df_exc) > 0:
                    df_exc.to_excel(writer, index=False, sheet_name="Unmapped Rows")

                # Style the output sheet
                from openpyxl.styles import PatternFill, Font, Alignment
                ws = writer.sheets["Classified Output"]
                hdr_fill = PatternFill(start_color="2D3748", end_color="2D3748", fill_type="solid")
                out_fill = PatternFill(start_color="254BA0", end_color="254BA0", fill_type="solid")
                hdr_font = Font(color="FFFFFF", bold=True, name="Segoe UI", size=10)

                for cell in ws[1]:
                    col_nm = cell.value or ""
                    cell.fill = out_fill if col_nm in self.output_cols else hdr_fill
                    cell.font = hdr_font
                    cell.alignment = Alignment(horizontal="left")

                # Auto column widths
                for col_cells in ws.columns:
                    mx = max((len(str(c.value or "")) for c in col_cells), default=10)
                    ws.column_dimensions[col_cells[0].column_letter].width = min(mx + 4, 60)

            s = self.stats
            self.status_text.set(
                f"✅ Saved: {save_path}  |  "
                f"{s['mapped']} mapped, {s['unmapped']} unmapped rows.")
            messagebox.showinfo("Saved!", f"Output saved:\n{save_path}")

        except Exception as e:
            messagebox.showerror("Save Error", str(e))

    # ══════════════════════════════════════════════════════════════════════════
    # AI ASSISTANT — RECLASSIFY WITH LEARNED RULES
    # ══════════════════════════════════════════════════════════════════════════
    def _reclassify_with_learned(self, learned_rules: list):
        """
        Called by ChatAssistant after adding a new rule.
        Re-runs classification on the existing input_df and returns
        the delta (new_mapped - old_mapped). Returns None if no data loaded.
        """
        if self.input_df is None or not self.rules_list:
            return None

        old_mapped = self.stats.get("mapped", 0)

        # Rebuild classifier with master + learned rules
        combined = self.rules_list + learned_rules
        clf = Classifier(combined)
        self._classifier = clf

        df    = self.input_df.copy()
        total = len(df)
        date_cols = {"year", "month", "from date", "to date",
                     "from_date", "to_date", "fromdate", "todate"}
        fill_cols = [c for c in self.output_cols if c != self.path_col]

        for col in self.output_cols:
            if col not in df.columns:
                df[col] = ""
            df[col] = df[col].astype(object)

        mapped_count = 0
        for i, idx in enumerate(df.index):
            path = str(df.at[idx, self.path_col] or "")
            if path.strip() and path.lower() not in ("nan", "none"):
                result = clf.classify_path(path, fill_cols, path_col=self.path_col)
                any_mapped = False
                for col, val in result.items():
                    if col == self.path_col:
                        continue
                    if val:
                        df.at[idx, col] = val
                        if val != NA_VALUE and col.strip().lower() not in date_cols:
                            any_mapped = True
                if any_mapped:
                    mapped_count += 1
            else:
                for col in fill_cols:
                    df.at[idx, col] = NA_VALUE

        self.result_df = df
        pct = round(mapped_count / max(total, 1) * 100, 1)
        self.stats = {"total": total, "mapped": mapped_count,
                      "unmapped": total - mapped_count, "pct": pct}

        # Refresh UI on main thread
        self.after(0, self._on_reclassify_done)
        return mapped_count - old_mapped

    def _on_reclassify_done(self):
        s = self.stats
        self.status_text.set(
            f"🤖 AI Re-classified: {s['mapped']}/{s['total']} ({s['pct']}%) mapped")
        self.lbl_run.config(
            text=f"Last run: {s['mapped']}/{s['total']} ({s['pct']}%)",
            fg=C["accent2"])
        self._build_stats()
        self._refresh_results()
        self._update_assistant_badge()
        self.save_btn.config(state="normal")

    def _update_assistant_badge(self):
        n = len(self.assistant.learned_rules) if hasattr(self, 'assistant') else 0
        self.lbl_ai_rules.config(text=f"AI rules: {n}",
                                  fg=C["accent2"] if n > 0 else C["muted"])

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE: AI CHAT ASSISTANT
    # ══════════════════════════════════════════════════════════════════════════
    def _build_page_chat(self):
        self.pg_chat = tk.Frame(self.page_frame, bg=C["bg"])

        # ── Quick action bar ─────────────────────────────────────────────────
        qbar = tk.Frame(self.pg_chat, bg=C["bg"])
        qbar.pack(fill="x", padx=18, pady=(10, 2))
        tk.Label(qbar, text="Quick:", font=FSM, bg=C["bg"],
                 fg=C["muted"]).pack(side="left", padx=(0, 6))
        quick_cmds = [
            ("💡 Suggest Rules",   "suggest rules"),
            ("🔴 Show Unmapped",   "show unmapped"),
            ("🔄 Reclassify",      "reclassify"),
            ("↩️ Undo Last",       "undo"),
            ("📋 List My Rules",   "list rules"),
            ("❓ Help",            "help"),
        ]
        for label, cmd in quick_cmds:
            tk.Button(qbar, text=label, font=FSM,
                      bg=C["accent"], fg="white", bd=0,
                      pady=4, padx=10, cursor="hand2",
                      command=lambda c=cmd: self._chat_send(c)
                      ).pack(side="left", padx=(0, 6))

        # ── Chat history ─────────────────────────────────────────────────────
        chat_outer = tk.Frame(self.pg_chat, bg=C["bg"])
        chat_outer.pack(fill="both", expand=True, padx=18, pady=(4, 0))

        self._chat_canvas = tk.Canvas(chat_outer, bg=C["panel"],
                                       highlightthickness=1,
                                       highlightbackground=C["border"])
        chat_vsb = ttk.Scrollbar(chat_outer, orient="vertical",
                                  command=self._chat_canvas.yview)
        self._chat_canvas.configure(yscrollcommand=chat_vsb.set)

        self._chat_canvas.pack(side="left", fill="both", expand=True)
        chat_vsb.pack(side="right", fill="y")

        self._chat_inner = tk.Frame(self._chat_canvas, bg=C["panel"])
        self._chat_window = self._chat_canvas.create_window(
            (0, 0), window=self._chat_inner, anchor="nw")

        self._chat_inner.bind("<Configure>", self._on_chat_resize)
        self._chat_canvas.bind("<Configure>", self._on_canvas_resize)

        # Mouse-wheel scrolling
        self._chat_canvas.bind_all("<MouseWheel>",
            lambda e: self._chat_canvas.yview_scroll(-1 * (e.delta // 120), "units"))

        # ── Input bar ────────────────────────────────────────────────────────
        inp_frame = tk.Frame(self.pg_chat, bg=C["bg"])
        inp_frame.pack(fill="x", padx=18, pady=(6, 12))

        self._chat_var = tk.StringVar()
        self._chat_entry = ttk.Entry(inp_frame, textvariable=self._chat_var,
                                      font=("Segoe UI", 11), width=70)
        self._chat_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self._chat_entry.bind("<Return>", lambda e: self._chat_send())
        self._chat_entry.bind("<KP_Enter>", lambda e: self._chat_send())

        tk.Button(inp_frame, text="  Send  ", font=FBTN,
                  bg=C["accent"], fg="white", bd=0, pady=6, padx=16,
                  cursor="hand2",
                  command=self._chat_send
                  ).pack(side="left", padx=(8, 0))

        # Welcome message
        self.after(300, self._chat_welcome)

    def _on_chat_resize(self, event):
        self._chat_canvas.configure(
            scrollregion=self._chat_canvas.bbox("all"))

    def _on_canvas_resize(self, event):
        self._chat_canvas.itemconfig(
            self._chat_window, width=event.width - 4)

    def _chat_welcome(self):
        n = len(self.assistant.learned_rules)
        persist_msg = (f"\n📂 Loaded {n} previously learned rule(s) from disk."
                       if n > 0 else "")
        self._add_chat_message(
            "bot",
            f"👋 Hi! I'm your DMS AI Assistant.{persist_msg}\n\n"
            "Just talk to me in normal English — no special syntax needed!\n\n"
            "📌  Add a rule:\n"
            "  • BOOSTER means BTMC assy\n"
            "  • LINE-06 = Line 6\n"
            "  • NA in section give value as OTHERS\n"
            "  • map HOUSING to Machine Shop in Section\n\n"
            "📅  Months & dates are automatic!\n"
            "  OCT, OCTOBER, SEP … are detected from file paths.\n"
            "  From Date & To Date are auto-filled. Just type:\n"
            "    fix dates   ← if you still see NA in Month/Dates\n\n"
            "Type  help  to see all commands."
        )

    def _chat_send(self, text: str = None):
        if text is None:
            text = self._chat_var.get().strip()
        if not text:
            return

        self._chat_var.set("")
        self._chat_entry.focus()

        # Show user bubble
        self._add_chat_message("user", text)

        # Process in thread to avoid freezing UI
        import threading
        threading.Thread(
            target=self._chat_process_thread,
            args=(text,), daemon=True
        ).start()

    def _chat_process_thread(self, text: str):
        responses = self.assistant.process(text)
        for r in responses:
            self.after(0, self._add_chat_message, r["role"], r["text"])
        self.after(0, self._update_assistant_badge)

    def _add_chat_message(self, role: str, text: str):
        """
        Add a message bubble to the chat history.
        role: 'user' | 'bot' | 'success' | 'info' | 'error'
        """
        role_styles = {
            "user":    {"bg": C["accent"],   "fg": "white",      "anchor": "e", "justify": "right"},
            "bot":     {"bg": "#F0F4F8",     "fg": C["text"],    "anchor": "w", "justify": "left"},
            "success": {"bg": "#C6F6D5",     "fg": C["success"], "anchor": "w", "justify": "left"},
            "info":    {"bg": "#EBF8FF",     "fg": C["accent"],  "anchor": "w", "justify": "left"},
            "error":   {"bg": "#FED7D7",     "fg": C["error"],   "anchor": "w", "justify": "left"},
        }
        st = role_styles.get(role, role_styles["bot"])

        row_frame = tk.Frame(self._chat_inner, bg=C["panel"])
        row_frame.pack(fill="x", padx=10, pady=3,
                       anchor=st["anchor"])

        # Bubble
        bubble = tk.Label(
            row_frame,
            text=text,
            font=FB,
            bg=st["bg"],
            fg=st["fg"],
            justify=st["justify"],
            wraplength=700,
            anchor=st["anchor"],
            padx=12, pady=8,
            relief="flat",
            bd=0,
        )
        bubble.pack(side="right" if role == "user" else "left",
                    padx=(60 if role == "user" else 0, 0 if role == "user" else 60))

        # Scroll to bottom
        self._chat_canvas.update_idletasks()
        self._chat_canvas.yview_moveto(1.0)

    # ══════════════════════════════════════════════════════════════════════════
    # SAMPLE MASTER GENERATOR
    # ══════════════════════════════════════════════════════════════════════════
    def _create_sample(self):
        save_path = filedialog.asksaveasfilename(
            title="Save Sample Master Rules",
            defaultextension=".xlsx",
            initialfile="sample_master_rules.xlsx",
            filetypes=[("Excel files", "*.xlsx")])
        if not save_path:
            return

        # Sample in WIDE format (like user's existing unit masters)
        data = {
            "Section":       ["Machine Shop", "BTMC assy", "THC assy", "Assembly", "Quality"],
            "Document Type": ["Achievement note", "Cell management", "CLRT",
                              "Calibration Record", "Inspection Report",
                              "Work Instruction", "SOP", "Control Plan",
                              "Training Record", "Risk Assessment"],
            "Line Name":     ["BAL", "CAL", "ECA", "THC", "ALL"],
            "Module":        ["MAINTENANCE", "QUALITY", "MANUFACTURING", "SUPPLY", "TECHNICAL"],
        }
        # Pad shorter lists with empty
        max_len = max(len(v) for v in data.values())
        for k in data:
            data[k] += [""] * (max_len - len(data[k]))

        df = pd.DataFrame(data)
        with pd.ExcelWriter(save_path, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Master Rules")
            ws = writer.sheets["Master Rules"]
            from openpyxl.styles import PatternFill, Font, Alignment
            cat_colors = ["1A3A7C", "2F855A", "744210", "702459"]
            for j, cell in enumerate(ws[1]):
                fill = PatternFill(start_color=cat_colors[j % len(cat_colors)],
                                   end_color=cat_colors[j % len(cat_colors)],
                                   fill_type="solid")
                cell.fill = fill
                cell.font = Font(color="FFFFFF", bold=True, name="Segoe UI", size=11)
                cell.alignment = Alignment(horizontal="left")
            for col_cells in ws.columns:
                mx = max((len(str(c.value or "")) for c in col_cells), default=10)
                ws.column_dimensions[col_cells[0].column_letter].width = min(mx + 6, 40)

        messagebox.showinfo("Done!",
            f"Sample master created:\n{save_path}\n\n"
            "Each column = one category (WIDE format).\n"
            "Edit the values and load it into the app!")


# ─── Run ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = DMSApp()
    style = ttk.Style(app)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Treeview",
        background=C["panel"], foreground=C["text"],
        rowheight=24, fieldbackground=C["panel"],
        font=FM, borderwidth=0)
    style.configure("Treeview.Heading",
        background=C["hdr_bg"], foreground=C["hdr_fg"],
        font=FH3, relief="flat", padding=(6, 5))
    style.map("Treeview",
        background=[("selected", C["accent"])],
        foreground=[("selected", "white")])
    style.configure("TProgressbar",
        troughcolor=C["border"], background=C["accent"], thickness=7)
    style.configure("TNotebook", background=C["bg"], tabmargins=[2, 4, 0, 0])
    style.configure("TNotebook.Tab",
        background="#D8E4F0", foreground=C["text"],
        font=("Segoe UI", 9, "bold"), padding=[10, 5])
    style.map("TNotebook.Tab",
        background=[("selected", C["accent"])],
        foreground=[("selected", "white")])
    app.mainloop()
