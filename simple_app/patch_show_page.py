"""patch_show_page.py — one-time patch to add chat page to _show_page"""
content = open('e:/DMS/simple_app/app.py', encoding='utf-8').read()

# Find the _show_page method by line and replace it precisely
lines = content.splitlines(keepends=True)

start_ln = None
end_ln   = None
for i, ln in enumerate(lines):
    stripped = ln.strip()
    if stripped.startswith('def _show_page(self, page):') and start_ln is None:
        start_ln = i
    elif start_ln is not None and stripped.startswith('# ═') and i > start_ln + 3:
        end_ln = i
        break

if start_ln is None:
    print("ERROR: could not find _show_page")
else:
    # Build replacement block
    indent = '    '
    replacement = (
        f"{indent}def _show_page(self, page):\n"
        f"{indent}    pages = {{\"setup\": self.pg_setup, \"rules\": self.pg_rules,\n"
        f"{indent}             \"columns\": self.pg_columns, \"results\": self.pg_results,\n"
        f"{indent}             \"chat\": self.pg_chat}}\n"
        f"{indent}    titles = {{\"setup\": \"\u2699  Setup & Files\", \"rules\": \"\U0001f4cb  Master Rules Viewer\",\n"
        f"{indent}               \"columns\": \"\U0001f4d1  Input Columns & Preview\",\n"
        f"{indent}               \"results\": \"\U0001f4ca  Classification Results\",\n"
        f"{indent}               \"chat\": \"\U0001f916  AI Assistant \u2014 Teach New Rules\"}}\n"
        f"{indent}    for f in pages.values():\n"
        f"{indent}        f.pack_forget()\n"
        f"{indent}    pages[page].pack(fill=\"both\", expand=True)\n"
        f"{indent}    self.title_lbl.config(text=titles.get(page, page))\n"
        f"{indent}    for p, b in self.nav_btns.items():\n"
        f"{indent}        if p == page:\n"
        f"{indent}            b.config(bg=C[\"accent2\"], fg=\"white\", font=(\"Segoe UI\", 10, \"bold\"))\n"
        f"{indent}        else:\n"
        f"{indent}            b.config(bg=C[\"sidebar\"], fg=\"#BEE3F8\", font=FB)\n"
        f"\n"
    )
    new_lines = lines[:start_ln] + [replacement] + lines[end_ln:]
    open('e:/DMS/simple_app/app.py', 'w', encoding='utf-8').writelines(new_lines)
    print(f"DONE: replaced lines {start_ln+1}–{end_ln} with updated _show_page")
