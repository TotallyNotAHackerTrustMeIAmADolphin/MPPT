import pcbnew,sys,os,re,shutil
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sexp import netlist
proj,net=sys.argv[1],sys.argv[2]
os.chdir(proj)
p='openMPPT_v1.3.kicad_pcb'
shutil.copy('openMPPT_v1.3.kicad_pro','pro.bak')
comps,nets=netlist(net)
libs={n:u.replace('${KIPRJMOD}',os.getcwd()) for n,u in re.findall(r'\(name "([^"]+)"\)\s*\(type "[^"]+"\)\s*\(uri "([^"]+)"\)',open('fp-lib-table',encoding='utf8').read())}
sysd='C:/Program Files/KiCad/10.0/share/kicad/footprints'
b=pcbnew.LoadBoard(p)
have={f.GetReference():f for f in b.GetFootprints()}
keep=[]; x=y=0; added=swapped=0
for ref,c in comps.items():
    lib,name=c['fp'].split(':')
    old=have.get(ref)
    f=old
    if old is None or old.GetFPIDAsString()!=c['fp']:
        f=pcbnew.FootprintLoad(libs.get(lib,sysd+'/'+lib+'.pretty'),name)
        assert f is not None,(ref,c['fp'])
        f.SetFPID(pcbnew.LIB_ID(lib,name)); f.SetReference(ref)
        b.Add(f)
        if old is not None:
            f.SetPosition(old.GetPosition()); f.SetOrientation(old.GetOrientation()); b.Remove(old); keep.append(old); swapped+=1
        else:
            f.SetPosition(pcbnew.VECTOR2I_MM(200+(added%8)*14,30+(added//8)*14)); added+=1
    f.SetValue(c['value'])
    f.SetPath(pcbnew.KIID_PATH(c['path']))
    f.SetSheetname(c['sheetname']); f.SetSheetfile(c['sheetfile'])
    for k,v in c['fields'].items():
        if k in ('Reference','Value','Footprint'): continue
        if f.HasField(k): f.SetField(k,v)
        else:
            fl=pcbnew.PCB_FIELD(f,pcbnew.FIELD_T_USER,k); fl.SetText(v); fl.SetVisible(False); fl.SetLayer(pcbnew.F_Fab); fl.SetPosition(f.GetPosition()); f.Add(fl)
    a=f.GetAttributes()
    for flag,bit in (('exclude_from_bom',pcbnew.FP_EXCLUDE_FROM_BOM),('dnp',pcbnew.FP_DNP)):
        a=a|bit if flag in c['flags'] else a&~bit
    f.SetAttributes(a)
    have[ref]=f
extra=[r for r in have if r not in comps]
for f in b.GetFootprints():
    for pad in f.Pads(): pad.SetNetCode(0)
netmap={}
for name,nodes in nets.items():
    n=b.FindNet(name)
    if n is None:
        n=pcbnew.NETINFO_ITEM(b,name); b.Add(n)
    for ref,pin,fn,pt in nodes:
        pads=[pd for pd in have[ref].Pads() if pd.GetNumber()==pin]
        assert pads,(ref,pin,comps[ref]['fp'])
        for pd in pads: pd.SetNet(n); pd.SetPinFunction(fn); pd.SetPinType(pt)
b.BuildListOfNets() if hasattr(b,'BuildListOfNets') else None
pcbnew.SaveBoard(p,b)
shutil.copy('pro.bak','openMPPT_v1.3.kicad_pro')
print('added',added,'swapped',swapped,'extra',extra,'footprints',len(list(b.GetFootprints())))
