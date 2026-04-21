from classifier import Classifier

rules = [
    {'category': 'Module',        'value': 'MANUFACTURING', 'keywords': []},
    {'category': 'Module',        'value': 'MAINTENANCE',   'keywords': []},
    {'category': 'Section',       'value': 'Machine Shop',  'keywords': []},
    {'category': 'Document Type', 'value': 'Achievement note', 'keywords': []},
    {'category': 'Line Name',     'value': 'BAL',           'keywords': []},
]

clf = Classifier(rules)

tests = [
    'D:\\Onedrive_MN\\Brakes Inc\\MFG\\Machine_Shop\\BAL\\Achievement_note_2024.pdf',
    'D:\\Onedrive_MN\\Brakes Inc\\MAINTENANCE\\2022\\Log_2022.xlsx',
    'D:\\Onedrive_MN\\Brakes Inc\\Manufacturing\\BTMC\\Log_note_Jan_2023.pdf',
]

out_cols = ['File List', 'Module', 'Section', 'Document Type', 'Line Name', 'Year', 'Month']
path_col = 'File List'

print('=== Test: mfg->MANUFACTURING + path column protection ===')
all_pass = True
for path in tests:
    print('Path:', path[:70])
    r = clf.classify_path(path, out_cols, path_col=path_col)
    only_mapped = {k: v for k, v in r.items() if k != path_col}
    print('  Results:', only_mapped)
    if 'File List' in r and r['File List'] not in ('', None):
        print('  FAIL: File List was overwritten!')
        all_pass = False
    if 'MFG' in path.upper() or 'MANUFACTURING' in path.upper():
        if r.get('Module') != 'MANUFACTURING':
            print('  WARN: Module not matched to MANUFACTURING for MFG path')
    print()

print('Path column protection:', 'PASS' if all_pass else 'FAIL')
