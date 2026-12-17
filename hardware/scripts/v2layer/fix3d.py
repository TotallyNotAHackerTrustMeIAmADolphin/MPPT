"""Point dead 3D model paths at the project's easyeda files or KiCad's standard models."""
import pcbnew, os, sys, glob, re
LOCAL='${KIPRJMOD}/libraries/easyeda2kicad/easyeda2kicad.3dshapes/'
STD='${KICAD10_3DMODEL_DIR}/'
STDDIR='C:/Program Files/KiCad/10.0/share/kicad/3dmodels/'
ROOT='C:/Users/smeyerc/Documents/MPPT/hardware/KiCad/libraries/easyeda2kicad/easyeda2kicad.3dshapes/'
def std(pattern):
    hits=sorted(glob.glob(STDDIR+pattern), key=len)
    return STD+hits[0][len(STDDIR):].replace('\\','/') if hits else None
MAP={'C_0402':'Capacitor_SMD.3dshapes/C_0402_1005Metric.st*','C_0603':'Capacitor_SMD.3dshapes/C_0603_1608Metric.st*',
 'C_0805':'Capacitor_SMD.3dshapes/C_0805_2012Metric.st*','R_0402':'Resistor_SMD.3dshapes/R_0402_1005Metric.st*',
 'R_0603':'Resistor_SMD.3dshapes/R_0603_1608Metric.st*','R_0805':'Resistor_SMD.3dshapes/R_0805_2012Metric.st*',
 'D_SMA':'Diode_SMD.3dshapes/D_SMA.st*','D_SMC':'Diode_SMD.3dshapes/D_SMC.st*',
 'SW_TS-1088-AR02016':'Button_Switch_SMD.3dshapes/*TS-1088*.st*','DFN2020-3_L2.0-W2.0-P0.65-BR-1':'Package_SON.3dshapes/WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm.st*',
 'USB-C-SMD_TYPE-C-16PIN-2MD-073':'Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.st*'}
def fix(board):
    left=[]
    for f in board.GetFootprints():
        name=str(f.GetFPIDAsString()).split(':')[-1]
        models=f.Models()
        new=None
        if name in MAP: new=std(MAP[name])
        elif models.size():
            base=os.path.splitext(os.path.basename(models[0].m_Filename))[0]
            if os.path.exists(ROOT+base+'.wrl'): new=LOCAL+base+'.wrl'
        if new:
            om=pcbnew.FP_3DMODEL()
            om.m_Filename=new
            if models.size() and name not in MAP:     # keep the vendor model's placement
                src=models[0]
                for attr in ('m_Offset','m_Rotation','m_Scale'):
                    s,d=getattr(src,attr),getattr(om,attr)
                    d.x,d.y,d.z=s.x,s.y,s.z
            f.Models().clear()
            f.Add3DModel(om)
        elif name in MAP: left.append(f.GetReference())
    for f in board.GetFootprints():       # USB-C stand-in model: its holes sit 1.3 mm behind this footprint's
        if str(f.GetFPIDAsString()).endswith('16PIN-2MD-073'):
            om=pcbnew.FP_3DMODEL(); om.m_Filename=f.Models()[0].m_Filename; om.m_Offset.y=-1.3
            f.Models().clear(); f.Add3DModel(om)
    for f in board.GetFootprints():       # XF-509P: take outline and model from the corrected library part
        if str(f.GetFPIDAsString()).endswith('XF-509P'):
            m=f.Models()[0]; om=pcbnew.FP_3DMODEL(); om.m_Filename=m.m_Filename; om.m_Offset.y=1.5
            f.Models().clear(); f.Add3DModel(om)
    return left
