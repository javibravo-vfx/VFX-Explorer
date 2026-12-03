"""Visor + NAS lento: buscar la imagen de preview de una carpeta no traba la ventana y solo se muestra la última selección."""
import sys, os, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
app=QApplication([])
from vfxexplorer.mainwindow import MainWindow
from vfxexplorer.core import Entry
from vfxexplorer import viewer as V, imaging, core
d=tempfile.mkdtemp()
ents=[]
for name,col in (("A","red"),("B","green"),("C","blue")):
    f=os.path.join(d,name); os.makedirs(f)
    im=QImage(64,64,QImage.Format_RGB32); im.fill(QColor(col)); im.save(os.path.join(f,"preview.jpg"))
    ents.append(Entry(kind="dir", dirpath=d, name=name, path=f))
w=MainWindow(tempfile.mkdtemp()); w.cfg["sidecar_previews"]=True
v=w.findChildren(V.Viewer)[0]
core.net_root=lambda p: "\\\\nas\\vfx"          # todo "es red"
DELAY=float(sys.argv[1]) if len(sys.argv)>1 else 3
orig=os.scandir
def slow(p,*a):
    if str(p).startswith(d): time.sleep(DELAY)  # NAS despertando
    return orig(p,*a)
imaging.os.scandir=slow
started=[]
o_start=v._start
v._start=lambda e,prep,*a: (started.append((e.name, prep.get("sidecar"))), o_start(e,prep,*a))
# latido: la ventana tiene que seguir respondiendo
beats=[]; from PySide6.QtCore import QTimer
t=QTimer(); t.timeout.connect(lambda: beats.append(time.monotonic())); t.start(50)
t0=time.monotonic()
for e in ents:                      # cambio rápido de carpeta con búsquedas pendientes
    v.load(e); 
    e2=time.monotonic()+0.2
    while time.monotonic()<e2: app.processEvents(); time.sleep(0.005)
end=time.monotonic()+DELAY*1.5+1
while time.monotonic()<end and len(started)<1: app.processEvents(); time.sleep(0.01)
e2=time.monotonic()+DELAY+1
while time.monotonic()<e2: app.processEvents(); time.sleep(0.01)
gaps=[b-a for a,b in zip(beats,beats[1:])]
print(f"scandir {DELAY:.0f}s · max UI gap {max(gaps)*1000:.0f} ms · started: {started}")
assert max(gaps)<0.5 and [s[0] for s in started]==["C"] and started[0][1].endswith(os.path.join("C","preview.jpg"))
print("ok: UI responsive, only the last selection shown")
sys.stdout.flush()
os._exit(0)
