import pymupdf, re
from pathlib import Path
base = Path(pymupdf.__file__).parent
for p in [base/'__init__.py', base/'table.py']:
    text = p.read_text(encoding='utf-8', errors='ignore')
    lines = text.splitlines()
    for i,l in enumerate(lines):
        if 'def find_tables' in l or 'def extract' in l and 'Table' in l:
            print('====', p.name, i+1, l.strip())
            for j in range(i, min(i+45, len(lines))):
                print(f'{j+1:5}', lines[j][:160])
            print()
