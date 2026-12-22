# view.py pcb out.png layer(F|B|FB) x0 y0 x1 y1 px : 2D copper with fills
import sys,pcbnew
from PIL import Image,ImageDraw,ImageFont
pcb,out,ls,x0,y0,x1,y1,S=sys.argv[1:9]; x0,y0,x1,y1,S=map(float,(x0,y0,x1,y1,S))
b=pcbnew.LoadBoard(pcb); W,H=int((x1-x0)*S),int((y1-y0)*S)
img=Image.new("RGB",(W,H),(12,12,12)); font=ImageFont.load_default(size=max(9,int(S*0.55))); big=ImageFont.load_default(size=max(10,int(S*0.9)))
P=lambda p:((p.x/1e6-x0)*S,(p.y/1e6-y0)*S)
def poly(d,ps,col):
    for i in range(ps.OutlineCount()):
        o=ps.Outline(i); d.polygon([P(o.CPoint(k)) for k in range(o.PointCount())],fill=col)
        for h in range(ps.HoleCount(i)):
            o2=ps.Hole(i,h); d.polygon([P(o2.CPoint(k)) for k in range(o2.PointCount())],fill=(0,0,0,0))
HUE={"GND":(70,70,70),"VIN":(120,60,20),"VIN_PORT":(150,40,40),"OUT_CAP":(20,90,110),"VOUT":(30,60,140),"VOUT_PORT":(60,30,140),"VS_A":(130,110,0),"VS_B":(110,0,110),"VS_L":(0,110,60)}
sh=lambda n:n.split("/")[-1].replace("Net-(","").replace(")","")
for L,on,tc,pc in((pcbnew.B_Cu,"B" in ls,(60,150,255),(0,150,150)),(pcbnew.F_Cu,"F" in ls,(255,60,60),(0,170,0))):
    if not on: continue
    lay=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(lay)
    for z in sorted(b.Zones(),key=lambda z:z.GetAssignedPriority()):
        if z.IsOnLayer(L):
            t=Image.new("RGBA",(W,H),(0,0,0,0)); poly(ImageDraw.Draw(t),z.GetFilledPolysList(L),HUE.get(sh(z.GetNetname()),(90,90,90))+(255,)); lay.alpha_composite(t)
    d=ImageDraw.Draw(lay)
    for t in b.GetTracks():
        if t.Type()==pcbnew.PCB_VIA_T or t.GetLayer()!=L: continue
        a,c=P(t.GetStart()),P(t.GetEnd()); w=max(1,int(t.GetWidth()/1e6*S)); d.line([a,c],fill=tc+(255,),width=w)
        for q in(a,c): d.ellipse([q[0]-w/2,q[1]-w/2,q[0]+w/2,q[1]+w/2],fill=tc+(255,))
    for p in b.GetPads():
        if p.IsOnLayer(L):
            ps=pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps,L,0,5000,pcbnew.ERROR_INSIDE); poly(d,ps,pc+(255,))
    if ls=="FB" and L==pcbnew.F_Cu: lay.putalpha(lay.getchannel("A").point(lambda a:int(a*0.62)))
    img.paste(lay,(0,0),lay)
d=ImageDraw.Draw(img)
for t in b.GetTracks():
    if t.Type()==pcbnew.PCB_VIA_T:
        q=P(t.GetPosition()); r=t.GetWidth(pcbnew.F_Cu)/2e6*S; d.ellipse([q[0]-r,q[1]-r,q[0]+r,q[1]+r],fill=(240,220,0)); r=t.GetDrill()/2e6*S; d.ellipse([q[0]-r,q[1]-r,q[0]+r,q[1]+r],fill=(0,0,0))
for p in b.GetPads():
    if p.GetDrillSize().x: q=P(p.GetPosition()); r=p.GetDrillSize().x/2e6*S; d.ellipse([q[0]-r,q[1]-r,q[0]+r,q[1]+r],fill=(0,0,0))
    if S>=16 and any(p.IsOnLayer(l) for l in((pcbnew.F_Cu,) if ls!="B" else(pcbnew.B_Cu,))):
        q=P(p.GetPosition()); d.text(q,sh(p.GetNetname()) if not p.GetNetname().startswith("unconn") else "nc",fill=(255,255,255),font=font,anchor="mm")
if ls!="B":
    for f in b.GetFootprints(): 
        q=P(f.GetPosition()); d.text(q,f.GetReference(),fill=(255,230,120),font=big,anchor="ms" if S>=16 else "mm")
for g in range(int(x0),int(x1)+1):
    if g%5==0: d.line([((g-x0)*S,0),((g-x0)*S,H)],fill=(60,60,90)); d.text(((g-x0)*S+2,0),str(g),fill=(200,200,255),font=big)
for g in range(int(y0),int(y1)+1):
    if g%5==0: d.line([(0,(g-y0)*S),(W,(g-y0)*S)],fill=(60,60,90)); d.text((0,(g-y0)*S),str(g),fill=(200,200,255),font=big)
img.save(out)
