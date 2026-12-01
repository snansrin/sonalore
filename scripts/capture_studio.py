"""Capture real Tk widgets using synthetic QA-only fixtures. Pillow is CI-only."""
import sys
import tempfile
import time
from pathlib import Path
from PIL import ImageGrab
from sonalore.core import save
from sonalore.desktop import Studio
from sonalore.ui_theme import create_root

def main():
    output=Path(sys.argv[1]); output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)
        folder=home/'reports'/'Örnek toplantı'; folder.mkdir(parents=True)
        (folder/'report.html').touch()
        rows=[dict(id='S1',start=0,end=5,speaker='A',text='Toplantıda proje hedefleri değerlendirildi.'),
              dict(id='S2',start=5,end=9,speaker='B',text='Rapor taslağını ekip inceleyecek.')]
        save(folder/'transcript.json',dict(rows=rows,duration=9))
        save(folder/'notes.json',dict(mode='extractive',sections={
            'decisions':[dict(text='Proje hedefleri değerlendirildi.',refs=['S1'])],
            'actions':[dict(text='Rapor taslağını incele.',refs=['S2'])]}))
        root=create_root()
        try:
            app=Studio(root,home)
            root.geometry('1360x840+0+0')
            app.refresh(select=folder)
            app.status.set('Örnek veri · görsel kabul testi')
            for label in ('light','dark'):
                root.update_idletasks(); root.update(); time.sleep(.15); root.update()
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output/f'studio-{label}.png')
                if label=='light': app.toggle_theme()
            app.navigation.switch('home')
            deadline=time.monotonic()+5
            while app.navigation.metric_values['records'].get()=='—' and time.monotonic()<deadline:
                root.update(); time.sleep(.02)
            assert app.navigation.metric_values['records'].get()=='1'
            for label in ('dark','light'):
                root.update_idletasks(); root.update(); time.sleep(.15); root.update()
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output/f'home-{label}.png')
                if label=='dark': app.toggle_theme()
        finally:
            root.destroy()

if __name__=='__main__':
    main()
