"""Búsquedas con pastillas que arrancan y se cancelan seguido: la app no se cierra y no quedan hilos colgados."""
import sys, os, tempfile, time, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app=QApplication([])
from vfxexplorer.mainwindow import MainWindow
root=tempfile.mkdtemp()
for a in range(20):
    for b in range(10):
        d=os.path.join(root,f"cat{a:02d}",f"asset{b:02d}"); os.makedirs(d)
        for k in range(6): open(os.path.join(d,f"tex_{k}.{['exr','png','jpg'][k%3]}"),"w").close()
w=MainWindow(tempfile.mkdtemp()); w.resize(1200,800); w.show()
p=w.active; p.navigate(root)
def pump(t):
    e=time.time()+t
    while time.time()<e: app.processEvents(); time.sleep(0.002)
pump(1)
p.app.cfg["numbers"]=True if "numbers" in p.app.cfg.data else None
beats=[]; t=QTimer(); t.timeout.connect(lambda: beats.append(time.monotonic())); t.start(30)
random.seed(1)
for i in range(80):            # pastillas: búsquedas que arrancan y se cancelan seguido
    p.rec.setChecked(True)
    p.search.setText(random.choice(["tex","exr","asset0","cat1","png",""]))
    p._start_search()
    pump(random.choice([0.0,0.01,0.05,0.2]))
pump(3)
gaps=[b-a for a,b in zip(beats,beats[1:])]
print("searches 80 · alive · max UI gap %.0f ms · workers left %d" % (max(gaps)*1000, len(p.workers)))
assert len(p.workers) == 0, "search threads left running"
print("ok")
sys.stdout.flush()
os._exit(0)
