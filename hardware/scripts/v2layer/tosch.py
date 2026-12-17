"""Bring a board in line with the schematic netlist (kicadxml). Usage: tosch.py board.kicad_pcb net.xml"""
import pcbnew, sys, shutil, xml.etree.ElementTree as ET
p, xml = sys.argv[1:3]
pro = p[:-10] + '.kicad_pro'; shutil.copy(pro, pro + '.bak')
STD = 'C:/Program Files/KiCad/10.0/share/kicad/footprints/'
b = pcbnew.LoadBoard(p)
r = ET.parse(xml).getroot()
fps = {f.GetReference(): f for f in b.GetFootprints()}
comps = {}
old = []
for c in r.find('components'):
    comps[c.get('ref')] = c
for ref, c in comps.items():
    fpid = c.findtext('footprint') or ''
    lib, _, name = fpid.partition(':')
    f = fps.get(ref)
    if f is None or (f.GetFPIDAsString() != fpid and name):
        new = pcbnew.FootprintLoad(STD + lib + '.pretty', name)
        assert new, (ref, fpid)
        new.SetFPID(pcbnew.LIB_ID(lib, name))
        new.SetReference(ref); b.Add(new)
        if f is not None:
            new.SetPosition(f.GetPosition()); new.SetOrientation(f.GetOrientation()); old.append(f)
        path = c.find('sheetpath').get('tstamps') + c.findtext('tstamps').split()[0]
        new.SetPath(pcbnew.KIID_PATH(path))
        new.SetSheetname(c.find('sheetpath').get('names'))
        print('new footprint', ref, fpid)
        f = fps[ref] = new
    f.SetValue(c.findtext('value'))
    props = {x.get('name') for x in c.findall('property')}
    f.SetExcludedFromBOM('exclude_from_bom' in props)
    f.SetDNP('dnp' in props)
    if ref.startswith('TP'):
        f.Value().SetVisible(False)
for f in old:          # removing before the last FootprintLoad upsets pcbnew's swig types
    b.Remove(f)
for n in r.find('nets'):
    name = n.get('name')
    net = b.FindNet(name)
    if net is None:
        net = pcbnew.NETINFO_ITEM(b, name); b.Add(net)
    for x in n.findall('node'):
        for pad in fps[x.get('ref')].Pads():
            if pad.GetNumber() == x.get('pin'):
                pad.SetNet(net)
for ref in set(fps) - set(comps):
    print('not in schematic:', ref)
pcbnew.SaveBoard(p, b); shutil.move(pro + '.bak', pro)
