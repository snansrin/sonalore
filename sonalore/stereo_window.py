"""Native stereo channel inspector; decode worker owns no Tk references."""
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .stereo_audio import stereo_pcm, channel_levels, validate_gains, validate_mix, RATE
from .report import stamp
from .stereo_preview import stereo_preview_worker
from .stereo_phase import stereo_phase, phase_summary, draw_phase
from .stereo_visuals import stereo_visuals, open_visuals


def open_stereo(parent,path,start,end,ordinal,signature,lock,export,*,preview_lock=None,before_preview=None):
    if not lock.acquire(blocking=False):
        return
    events=queue.Queue(maxsize=1)

    def worker():
        try:
            samples=stereo_pcm(path,start,end,ordinal,signature)
            events.put(((channel_levels(samples),start+len(samples)/(2*RATE),stereo_phase(samples),stereo_visuals(samples)),None))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            events.put((None,str(error)))
        finally:
            lock.release()

    try:
        window=tk.Toplevel(parent)
        window.title('SonaLore · Stereo mikser')
        window.geometry(f'{min(820,int(window.winfo_screenwidth()*.92))}x{min(750,int(window.winfo_screenheight()*.88))}')
        window.transient(parent)
        frame=ttk.Frame(window,padding=10)
        frame.pack(fill='both',expand=True)
        status=ttk.Label(frame,text='Stereo kanallar okunuyor…',wraplength=580)
        status.pack(anchor='w')
        wave_mode=tk.StringVar(master=window,value='Kaynak L/R')
        wave_choice=ttk.Combobox(frame,textvariable=wave_mode,values=('Kaynak L/R',),state='readonly',width=25)
        wave_choice.pack(anchor='w',pady=(4,0))
        canvas=tk.Canvas(frame,width=580,height=145,bg='#17212b',highlightthickness=0)
        canvas.pack(fill='both',expand=True,pady=6)
        phase_meter=tk.Canvas(frame,height=34,bg='#17212b',highlightthickness=0)
        phase_meter.pack(fill='x')
        phase_text=ttk.Label(frame,text='Mono uyumluluk analizi hazırlanıyor…',wraplength=580)
        phase_text.pack(anchor='w')
        gains=[]
        mutes=[]
        inversions=[]
        solo=tk.StringVar(master=window,value='none')
        balance=tk.DoubleVar(master=window,value=0)
        mixer=ttk.Frame(frame)
        mixer.pack(fill='x',pady=3)
        for i,label in enumerate(('Sol L','Sağ R')):
            mixer.columnconfigure(i,weight=1,uniform='channel')
            channel=ttk.LabelFrame(mixer,text=label,padding=5)
            channel.grid(row=0,column=i,sticky='nsew',padx=3)
            gain=tk.DoubleVar(master=window,value=0)
            gains.append(gain)
            gain_text=ttk.Label(channel,text='Kazanç +0.0 dB')
            gain_text.pack(anchor='w')
            def show_gain(value,var=gain,caption=gain_text):
                caption.configure(text=f'Kazanç {float(value):+.1f} dB')
            ttk.Scale(channel,from_=-24,to=12,variable=gain,command=show_gain).pack(fill='x')
            gain.trace_add('write',lambda *_,var=gain,caption=gain_text:show_gain(var.get(),var,caption))
            options=ttk.Frame(channel); options.pack(fill='x')
            inversion=tk.BooleanVar(master=window,value=False)
            inversions.append(inversion)
            ttk.Checkbutton(options,text='Ø',variable=inversion).pack(side='left')
            mute=tk.BooleanVar(master=window,value=False)
            mutes.append(mute)
            ttk.Checkbutton(options,text='Mute',variable=mute).pack(side='left',padx=3)
            ttk.Radiobutton(options,text='Solo',variable=solo,value=('left','right')[i]).pack(side='left',padx=3)
            ttk.Button(options,text='0 dB',command=lambda var=gain:var.set(0)).pack(side='right')
        balance_row=ttk.Frame(frame)
        balance_row.pack(fill='x',pady=3)
        ttk.Label(balance_row,text='L').pack(side='left')
        ttk.Scale(balance_row,from_=-100,to=100,variable=balance).pack(side='left',fill='x',expand=True,padx=5)
        ttk.Label(balance_row,text='R').pack(side='left')
        ttk.Button(balance_row,text='Merkez',command=lambda:balance.set(0)).pack(side='right',padx=4)
        ttk.Radiobutton(balance_row,text='Solo kapalı',variable=solo,value='none').pack(side='right')
        spatial=ttk.LabelFrame(frame,text='Stereo genişlik / Mid–Side',padding=4)
        spatial_toggle=tk.BooleanVar(master=window,value=False)
        def show_spatial():
            if spatial_toggle.get():
                spatial.pack(fill='x',pady=3,after=spatial_control)
            else:
                spatial.pack_forget()
        spatial_control=ttk.Checkbutton(frame,text='Gelişmiş stereo genişlik / Mid–Side',variable=spatial_toggle,command=show_spatial)
        spatial_control.pack(anchor='w')
        spatial_values=[]
        for label,low,high,default in (('Genişlik %',0,200,100),
                                       ('Mid dB',-24,12,0),('Side dB',-24,12,0)):
            row=ttk.Frame(spatial)
            row.pack(fill='x')
            ttk.Label(row,text=label).pack(side='left')
            entry=ttk.Spinbox(row,from_=low,to=high,increment=1,width=7)
            entry.set(str(default))
            entry.pack(side='right')
            spatial_values.append(entry)
        ttk.Label(spatial,text='0% mono, 100% doğal genişlik · Ø: giriş polaritesini ters çevirir.',
                  wraplength=560).pack(anchor='w')
        ttk.Label(frame,text='16 kHz stereo FLAC · pozitif kazanç tepeye göre sınırlandırılır. '
                  'Son B dalgası, o önizlemenin ayarlarına aittir.',wraplength=580).pack(anchor='w',pady=4)
        controls=ttk.Frame(frame)
        controls.pack(fill='x')
        state={'data':None,'timer':None,'preview_timer':None,'cancel':None,'after_levels':None,'processed':None,'pending_mix':False}

        def draw(event=None):
            if state['data'] is None:
                return
            canvas.delete('all')
            rows,actual_end,phase,visuals=state['data']
            if wave_mode.get()=='Son B önizlemesi' and state['after_levels'] is not None:
                rows=state['after_levels']
            width=max(1,canvas.winfo_width())
            height=max(1,canvas.winfo_height())
            left,right=100,max(101,width-10)
            lane=max(1,(height-22)/2)
            for i,(label,color,row) in enumerate(zip(('L · Sol','R · Sağ'),('#85c4f7','#60a987'),rows)):
                center=(i+.5)*lane
                canvas.create_text(6,center-10,text=label,fill=color,anchor='w')
                canvas.create_text(6,center+7,text=f'{row["peak_dbfs"]:.1f} dBFS',fill='#cbd5e1',anchor='w')
                canvas.create_line(left,center,right,center,fill='#344359')
                for j,peak in enumerate(row['peaks']):
                    x=left+(j+.5)*(right-left)/len(row['peaks'])
                    h=peak*lane*.43
                    canvas.create_line(x,center-h,x,center+h,fill=color)
            canvas.create_text(left,height-10,text=stamp(start),fill='#cbd5e1',anchor='w')
            canvas.create_text(right,height-10,text=stamp(actual_end),fill='#cbd5e1',anchor='e')

        def update_phase(data):
            state['phase']=data
            phase_text.configure(text=phase_summary(data))
            draw_phase(phase_meter,data)

        phase_meter.bind('<Configure>',lambda event:draw_phase(phase_meter,state.get('phase')))

        def settings():
            left,right=validate_gains(*(round(e.get(),1) for e in gains))
            mix=validate_mix(dict(balance=balance.get(),solo=solo.get(),
                                  mute_left=mutes[0].get(),mute_right=mutes[1].get(),
                                  width=float(spatial_values[0].get().replace(',','.')),
                                  mid_gain=float(spatial_values[1].get().replace(',','.')),
                                  side_gain=float(spatial_values[2].get().replace(',','.')),
                                  invert_left=inversions[0].get(),invert_right=inversions[1].get()))
            return left,right,mix

        preview_events=queue.Queue()
        compare=ttk.Label(frame,text='A/B: ilk 10 saniye dinlenir; ölçüm tüm pencereye aittir.',
                          wraplength=580)
        compare.pack(anchor='w',pady=3)
        preview_bar=ttk.Frame(frame)
        preview_bar.pack(fill='x')
        before=ttk.Button(preview_bar,text='A · Kaynak',state='disabled')
        after=ttk.Button(preview_bar,text='B · Mikser',state='disabled')
        stop=ttk.Button(preview_bar,text='Durdur',state='disabled')
        for control in (before,after,stop):
            control.pack(side='left',padx=(0,4))
        preview_status=ttk.Label(frame,text='',wraplength=580)
        preview_status.pack(anchor='w')

        def poll_preview():
            state['preview_timer']=None
            while True:
                try:
                    kind,value=preview_events.get_nowait()
                except queue.Empty:
                    break
                if kind=='levels':
                    original=state['data'][0]
                    if state['pending_mix']:
                        state['after_levels']=value
                        wave_choice.configure(values=('Kaynak L/R','Son B önizlemesi'))
                        wave_mode.set('Son B önizlemesi')
                    else:
                        wave_mode.set('Kaynak L/R')
                    draw()
                    compare.configure(text='RMS (kaynak → önizleme) · '
                        f'L {original[0]["rms_dbfs"]:.1f} → {value[0]["rms_dbfs"]:.1f} · '
                        f'R {original[1]["rms_dbfs"]:.1f} → {value[1]["rms_dbfs"]:.1f} dBFS')
                elif kind=='phase':
                    update_phase(value)
                elif kind=='visuals':
                    processed,visuals=value
                    if processed:
                        state['processed_visuals']=visuals
                elif kind=='done':
                    state['cancel']=None
                    before.configure(state='normal')
                    after.configure(state='normal')
                    stop.configure(state='disabled')
                    button.configure(state='normal')
                    if not preview_status.cget('text').startswith('Önizleme hatası:'):
                        preview_status.configure(text='Önizleme sona erdi.')
                    return
                else:
                    preview_status.configure(text=('Önizleme hatası: ' if kind=='error' else '')+value)
            state['preview_timer']=window.after(80,poll_preview)

        def preview(processed):
            if state['data'] is None or state['cancel'] is not None or preview_lock is None:
                return
            try:
                options=settings() if processed else None
            except ValueError as error:
                messagebox.showwarning('Stereo kanallar',str(error),parent=window)
                return
            if not preview_lock.acquire(blocking=False):
                preview_status.configure(text='Başka bir ses önizlemesi sürüyor.')
                return
            try:
                volume=before_preview() if before_preview else 80
                if volume is None:
                    preview_lock.release()
                    return
                state['cancel']=threading.Event()
                state['pending_mix']=processed
                context=(path,start,min(end,state['data'][1]),ordinal,signature,volume)
                threading.Thread(target=stereo_preview_worker,
                    args=(context,options,state['cancel'],preview_events,preview_lock),daemon=True).start()
            except BaseException:
                state['cancel']=None
                preview_lock.release()
                raise
            before.configure(state='disabled')
            after.configure(state='disabled')
            stop.configure(state='normal')
            button.configure(state='disabled')
            preview_status.configure(text='Stereo örneği hazırlanıyor…')
            state['preview_timer']=window.after(80,poll_preview)

        def stop_preview():
            if state['cancel'] is not None:
                state['cancel'].set()
                preview_status.configure(text='Önizleme durduruluyor…')

        before.configure(command=lambda:preview(False))
        after.configure(command=lambda:preview(True))
        stop.configure(command=stop_preview)

        def save():
            if state['data'] is None:
                return
            try:
                left,right,mix=settings()
                if all((mix['mute_left'] or mix['solo']=='right' or mix['balance']==100,
                        mix['mute_right'] or mix['solo']=='left' or mix['balance']==-100)):
                    if not messagebox.askyesno('Stereo kanallar','Her iki kanal sessiz olacak. Aktarılsın mı?',parent=window):
                        return
                export(window,path,start,min(end,state['data'][1]),ordinal,signature,left,right,mix)
            except (OSError,ValueError) as error:
                messagebox.showwarning('Stereo kanallar',str(error),parent=window)

        button=ttk.Button(controls,text='Stereo FLAC aktar',command=save,state='disabled')
        button.pack(side='left')
        analyzer=ttk.Button(controls,text='Stereo analizör',state='disabled',
            command=lambda:open_visuals(window,state['data'][3],state.get('processed_visuals')))
        analyzer.pack(side='left',padx=4)
        def reset():
            for gain in gains: gain.set(0)
            for flag in mutes+inversions: flag.set(False)
            solo.set('none'); balance.set(0)
            for entry,default in zip(spatial_values,('100','0','0')): entry.set(default)
        ttk.Button(controls,text='Mikseri sıfırla',command=reset).pack(side='left',padx=4)
        ttk.Button(controls,text='Kapat',command=window.destroy).pack(side='right')

        def poll():
            state['timer']=None
            try:
                data,error=events.get_nowait()
            except queue.Empty:
                state['timer']=window.after(80,poll)
                return
            if error:
                status.configure(text=error)
                return
            state['data']=data
            rows,actual_end,phase,visuals=data
            analyzer.configure(state='normal')
            update_phase(phase)
            status.configure(text=f'İz {ordinal+1} · {stamp(start)} – {stamp(actual_end)} · '
                             f'RMS L {rows[0]["rms_dbfs"]:.1f} / R {rows[1]["rms_dbfs"]:.1f} dBFS')
            button.configure(state='normal')
            if preview_lock is not None:
                before.configure(state='normal')
                after.configure(state='normal')
            draw()

        def close(event):
            if event.widget is window:
                if state['cancel'] is not None:
                    state['cancel'].set()
                for key in ('timer','preview_timer'):
                    if state[key] is not None:
                        window.after_cancel(state[key])
                        state[key]=None

        canvas.bind('<Configure>',draw)
        wave_choice.bind('<<ComboboxSelected>>',draw)
        window.bind('<Destroy>',close,add='+')
        threading.Thread(target=worker,daemon=True).start()
    except BaseException:
        lock.release()
        raise
    state['timer']=window.after(80,poll)
