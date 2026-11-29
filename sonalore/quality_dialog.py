"""Native quality panel. References remain on the user's device."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog
from .quality import diagnostics, evaluate
from .targeted_review import uncertain_words


def quality_dialog(app, data):
    root = app.root
    window = tk.Toplevel(root); window.title('SonaLore · Kalite ölçümü'); window.transient(root)
    window.geometry(f'{min(730,int(root.winfo_screenwidth()*.9))}x{min(600,int(root.winfo_screenheight()*.85))}')
    frame = ttk.Frame(window, padding=20); frame.pack(fill='both', expand=True)
    ttk.Label(frame,text='Kalite ve performans',font=(app.family,18,'bold')).pack(anchor='w')
    stats=diagnostics(data)
    ttk.Label(frame,text=f"{stats['segments']} bölüm  ·  {stats['low']} düşük güven  ·  {stats['edited']} düzeltilmiş",font=(app.family,12,'bold')).pack(anchor='w',pady=(12,4))
    ttk.Label(frame,text=f"{stats['unknown']} bölümde güven puanı yok. Model güveni doğruluk yüzdesi değildir.",wraplength=540).pack(anchor='w')
    flagged=uncertain_words(data)
    if flagged: ttk.Label(frame,text=f'{len(flagged)} bölümde düşük güvenli kelimeler var; bunlar kesin hata değildir.',wraplength=540).pack(anchor='w')
    ttk.Separator(frame).pack(fill='x',pady=12)
    timing=data.get('analysis_metrics') or {}
    if timing:
        elapsed=timing.get('asr_seconds',0)
        speed='Önbellekten alındı' if timing.get('asr_cache_hit') else 'Ses hazırlama ve çözümleme dahil'
        text=f"Model: {timing.get('model','—')} / {timing.get('device','—')} / {timing.get('quality','—')}\nASR aşaması: {elapsed:.2f} sn · {speed}"
        if timing.get('diar_seconds') is not None:
            text+=f"\nKonuşmacı aşaması: {timing['diar_seconds']:.2f} sn" + (' · Önbellek' if timing.get('diar_cache_hit') else '')
        ttk.Label(frame,text=text,wraplength=540).pack(anchor='w')
    else:
        ttk.Label(frame,text='Bu eski kayıtta süre ölçümü yok. Yeni analizlerde otomatik kaydedilir.',wraplength=540).pack(anchor='w')
    review=data.get('review_metrics')
    if isinstance(review,dict):
        ttk.Label(frame,text=f"İkinci analiz: {review['attempted']} bölüm · {review['suggestions']} öneri · {review['seconds']:.2f} sn",wraplength=540).pack(anchor='w')
    audio=data.get('audio_quality')
    if isinstance(audio,dict):
        result='Hafif temizlik uygulandı' if audio.get('profile')=='mild' else 'Orijinal ses korundu'
        if audio.get('reason')=='filter_fallback': result+=' · filtre doğrulanamadı'
        ttk.Label(frame,text='Ses: '+result,wraplength=540).pack(anchor='w',pady=(5,0))
    ttk.Separator(frame).pack(fill='x',pady=12)
    ttk.Label(frame,text='Bağımsız referans ile doğruluk',font=(app.family,13,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Elle doğrulanmış, zaman damgası ve konuşmacı etiketi içermeyen UTF-8 TXT seç. WER ve CER düşükse daha iyi. Noktalama ve büyük/küçük harfler dikkate alınmaz; CER boşlukları içermez.',wraplength=540).pack(anchor='w',pady=(5,8))
    result=tk.StringVar(master=window,value='Henüz referans seçilmedi.')
    ttk.Label(frame,textvariable=result,wraplength=540,justify='left').pack(anchor='w',pady=6)
    events=queue.Queue()
    pending = [None]
    def poll():
        pending[0]=None
        try: kind,value=events.get_nowait()
        except queue.Empty:
            pending[0]=window.after(100,poll); return
        button.configure(state='normal')
        if kind=='error':
            result.set('Ölçüm yapılamadı: '+value); return
        a,b=value['original'],value['reviewed']
        result.set(f"İlk transkript — WER %{100*a['wer']:.1f} · CER %{100*a['cer']:.1f}\n"
                   f"Güncel transkript — WER %{100*b['wer']:.1f} · CER %{100*b['cer']:.1f}\n"
                   f"Referans: {a['reference_words']} kelime. Sonuç yalnızca bu referans için geçerlidir.")
    def choose():
        filename=filedialog.askopenfilename(parent=window,filetypes=[('UTF-8 metin','*.txt')])
        if not filename: return
        button.configure(state='disabled'); result.set('Yerel karşılaştırma yapılıyor…')
        def worker():
            try:
                path=Path(filename)
                if path.stat().st_size>400000: raise ValueError('Referans dosyası çok büyük.')
                events.put(('ok',evaluate(data,path.read_text(encoding='utf-8-sig'))))
            except (OSError,ValueError,TypeError,KeyError) as exc: events.put(('error',str(exc)))
        threading.Thread(target=worker,daemon=True).start(); pending[0]=window.after(100,poll)
    def close(event=None):
        if pending[0] is not None:
            window.after_cancel(pending[0]); pending[0]=None
        window.destroy()
    button=ttk.Button(frame,text='Referans TXT seç',command=choose); button.pack(anchor='w',pady=8)
    turns=data.get('speaker_turns')
    if isinstance(turns,list) and turns:
        def speaker_reference():
            from .speaker_score import score_turns
            import json
            filename=filedialog.askopenfilename(parent=window,filetypes=[('Anonim konuşmacı referansı','*.json')])
            if not filename: return
            try:
                path=Path(filename)
                if path.stat().st_size>2*1024**2: raise ValueError('Referans dosyası çok büyük.')
                ref=json.loads(path.read_text(encoding='utf-8-sig'))
                if isinstance(ref,dict): ref=ref.get('speaker_turns')
                scores=score_turns(ref,turns)
                result.set(f"Konuşmacı DER %{100*scores['der']:.1f} · kaçırılan {scores['miss_seconds']:.2f} sn · "
                           f"fazladan {scores['false_alarm_seconds']:.2f} sn · yanlış etiket {scores['confusion_seconds']:.2f} sn. "
                           "Sıfır tolerans aralığı, çakışma dahil; yalnız bu referans.")
            except (OSError,ValueError,TypeError,KeyError) as exc:
                result.set('Konuşmacı ölçümü yapılamadı: '+str(exc))
        ttk.Button(frame,text='Konuşmacı referans JSON seç',command=speaker_reference).pack(anchor='w',pady=4)
    ttk.Button(frame,text='Kapat',command=close).pack(side='bottom',anchor='e')
    window.protocol('WM_DELETE_WINDOW',close); window.bind('<Escape>',close)
    return window
