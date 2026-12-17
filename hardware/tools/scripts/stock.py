"""Catalogue stock and tier of every BOM part. Usage: python stock.py <jlcparts cache.sqlite3>"""
import csv, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
ext = 0
for name in ('bom', 'hand_solder'):
    print('==', name)
    for r in csv.DictReader(open('hardware/KiCad/fab/openMPPT_v1.4_%s.csv' % name, encoding='utf-8')):
        c = r['LCSC Part #'].strip()
        q = db.execute('select library_type, preferred, stock, mfr from jlc_components where lcsc=?', (int(c[1:]),)).fetchone()
        n = len(r['Designator'].split(','))
        if not q:
            print(c, r['Comment'], 'NOT IN CATALOGUE', r['Designator']); continue
        lt, pref, stock, mfr = q
        if name == 'bom' and lt != 'base' and not pref:
            ext += 1
        if stock < 20 * n:
            print('LOW', c, mfr, 'stock', stock, 'need', n, r['Designator'])
print('extended (fee) part types to assemble:', ext)
