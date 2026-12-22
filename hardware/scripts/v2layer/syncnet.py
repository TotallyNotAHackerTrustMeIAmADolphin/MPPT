"""Bring the board in line with the schematic netlist: new or changed footprints, fields, pad nets.
Usage (from hardware/KiCad): python3 ../scripts/v2layer/syncnet.py net.xml
New parts are parked above the outline; a changed footprint keeps its place. Saves in place."""
import pcbnew, sys, os, xml.etree.ElementTree as ET
P = 'openMPPT_v1.3.kicad_pcb'
STD = next(p for p in (os.environ.get('KICAD10_FOOTPRINT_DIR', ''), '/usr/share/kicad/footprints',
                       'C:/Program Files/KiCad/10.0/share/kicad/footprints') if p and os.path.isdir(p))
b = pcbnew.LoadBoard(P)
r = ET.parse(sys.argv[1]).getroot()
fps = {f.GetReference(): f for f in b.GetFootprints()}
comps = {c.get('ref'): c for c in r.find('components')}
old, n = [], 0
for ref, c in comps.items():
    fpid = c.findtext('footprint') or ''
    f = fps.get(ref)
    if f is None or f.GetFPIDAsString() != fpid:
        lib, name = fpid.split(':')
        new = pcbnew.FootprintLoad(STD + '/' + lib + '.pretty', name)
        assert new, (ref, fpid)
        new.SetFPID(pcbnew.LIB_ID(lib, name)); new.SetReference(ref); b.Add(new)
        if f is not None:
            new.SetPosition(f.GetPosition()); new.SetOrientation(f.GetOrientation()); old.append(f)
        else:
            new.SetPosition(pcbnew.VECTOR2I_MM(60 + 6 * n, 28)); n += 1
        sp = c.find('sheetpath')
        new.SetPath(pcbnew.KIID_PATH(sp.get('tstamps') + c.findtext('tstamps').split()[0]))
        new.SetSheetname(sp.get('names'))
        print('footprint', ref, fpid)
        fps[ref] = f = new
    f.SetValue(c.findtext('value'))
    props = {x.get('name') for x in c.findall('property')}
    f.SetExcludedFromBOM('exclude_from_bom' in props); f.SetDNP('dnp' in props)
    for x in c.findall('fields/field'):
        k, v = x.get('name'), x.text or ''
        if k in ('Reference', 'Value', 'Footprint') or not v:
            continue
        if f.HasField(k):
            f.SetField(k, v)
        else:
            fl = pcbnew.PCB_FIELD(f, pcbnew.FIELD_T_USER, k); fl.SetText(v); fl.SetVisible(False)
            fl.SetLayer(pcbnew.F_Fab); fl.SetPosition(f.GetPosition()); f.Add(fl)
want = {(x.get('ref'), x.get('pin')): net.get('name') for net in r.find('nets') for x in net.findall('node')}
for ref, f in fps.items():
    for pad in f.Pads():
        name = want.get((ref, pad.GetNumber()))
        if name is None or pad.GetNetname() == name:
            continue
        net = b.FindNet(name)
        if net is None:
            net = pcbnew.NETINFO_ITEM(b, name); b.Add(net)
        print('pad', ref, pad.GetNumber(), pad.GetNetname(), '->', name); pad.SetNet(net)
print('not in schematic:', sorted(set(fps) - set(comps)))
for f in old:      # last: pcbnew's swig types break after Remove
    b.Remove(f)
pcbnew.SaveBoard(P, b)
