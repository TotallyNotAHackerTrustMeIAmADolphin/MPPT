"""3D picture for the README. Usage: python hardware/scripts/render.py [out.png]  (needs Pillow)
Stops if a 3D model file is missing: KiCad then quietly takes another model of the same name or none, and parts sit in the wrong place."""
import os, re, shutil, subprocess, sys, tempfile
from PIL import Image
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PRJ = os.path.join(ROOT, "hardware", "KiCad"); PCB = os.path.join(PRJ, "openMPPT.kicad_pcb")
K = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
LIB = os.environ.get("KICAD10_3DMODEL_DIR") or os.path.join(os.path.dirname(K), "..", "share", "kicad", "3dmodels")
models = set(re.findall(r'\(model "([^"]+)"', open(PCB, encoding="utf-8").read()))
missing = [m for m in sorted(models) if not os.path.isfile(m.replace("${KIPRJMOD}", PRJ).replace("${KICAD10_3DMODEL_DIR}", LIB))]
if missing or not models: sys.exit("3D models missing:\n" + "\n".join(missing or ["all of them"]))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "images", "openmppt_v1.4_render.png")
with tempfile.TemporaryDirectory() as t:
    raw = os.path.join(t, "raw.png")
    subprocess.run([K, "pcb", "render", "--side", "top", "--background", "transparent", "--quality", "high", "--perspective", "--rotate", "-35,0,20",
                    "--zoom", "0.9", "-w", "1800", "--height", "1200", "-o", raw, PCB], check=True, stdout=subprocess.DEVNULL)
    with Image.open(raw) as im: im = im.convert("RGBA")
im = im.crop(im.getbbox()); im.thumbnail((1300, 1300))
bg = Image.new("RGB", (im.width + 100, im.height + 100), "#eef1f4"); bg.paste(im, (50, 50), im); bg.save(out)
print(len(models), "models found,", out, bg.size)
