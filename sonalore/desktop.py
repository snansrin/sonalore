"""SonaLore Studio: native desktop, no browser server or extra GUI packages."""
import os
import json
import math
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from importlib.resources import files
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser
from datetime import datetime

from .core import MEDIA, package, key, load, save, write
from .archive import archive_title, move_to_trash, report_index, restore, set_title
from .report import (LABELS, NOTE_WARNINGS, REPORT_ORDER, REVISION_DIRECTORY,
                     recover_report, restore_report_revision, list_report_revisions, stamp, template_report)
from .report_profiles import PROFILES
from .translation import LANG as TRANSLATION_LANG, read_glossary, remember_glossary
from .ui_theme import (ACTIVE_LINK, CONTROL_BORDER, DARK, INK, PAPER, SIDEBAR, WHITE, MUTED, ACCENT as TEAL,
                       LINE, SELECT, apply_theme, brand_drawing, configure, create_root, refresh_windows_shortcut)
from .privacy import private_home, local_model_name
from .runtime import cpu_retry, native_crash, failure_details
from .hardware import resolved_command
from .benchmark_gate import benchmark_busy
from .performance_presets import PRESETS,preset_settings,recommend_profile
from .model_setup import recommended_llm, MODEL_GB, WHISPER_GB, ram_gib, refresh_windows_path, preparation_summary
from . import open_speakers
from .speaker_evidence import STATUS_LABELS, overlap_windows
from .memory_ledger import ledger_entries
from .media_clock import track_index, audio_selector, probe_media
from .source_identity import relink as relink_recording, resolve_source
from .help_guide import LANGUAGES, QUALITIES, GUIDE
from .transcript_editor import TranscriptEditor
from .quality_dialog import quality_dialog
from .interaction import system_motion_enabled
from .motion_buttons import MotionButtons
from .isolation import environment as isolation_python,ready as isolation_ready,interval as isolation_interval
from .memory_window import open_memory
from .record_window import open_recorder, open_capture_recovery
from .playback_visual import PlaybackVisual
from .workspace import read_vocabulary_profiles, read_workspace, save_vocabulary_profile, valid_paths, write_workspace, SETTING_NAMES
from .review import citation_sources, playback_command, evidence_search, task_id, task_states, set_task, tasks_csv, verify_playback_source, playback_start, recording_playback_source, filter_citation_ids

TABS = {'Tek bakışta': 'overview.md', 'Tam özet': 'summary.md', 'Transkript': 'transcript.txt'}


def queue_presentation(count, failed=0, job_kind=None, completed=0, recording=False):
    """Return truthful queue and primary-action labels for the current job."""
    if job_kind == 'analysis':
        parts = ['Analiz sürüyor', f'{count} kuyrukta']
        if completed:
            parts.append(f'{completed} tamamlandı')
        if failed:
            parts.append(f'{failed} hata')
        return ' · '.join(parts), 'Analiz sürüyor…'
    if job_kind:
        return f'İşlem sürüyor · {count} kuyrukta', 'İşlem sürüyor…'
    if recording:
        return 'Toplantı kaydı sürüyor', 'Kayıt sürüyor…'
    if failed:
        return f'{count} öğe · {failed} hata', 'Analizi başlat'
    if count:
        return f'{count} öğe analize hazır', 'Analizi başlat'
    return 'Henüz kayıt eklenmedi', 'Dosya seç'


def progress_message(line):
    """Parse worker-reported stage-local progress."""
    if not line.startswith('@progress '):
        return None
    parts = line.strip().split(' ', 2)
    if len(parts) != 3 or not parts[2].strip():
        return None
    if parts[1] == '?':
        return parts[2], None
    try:
        value = float(parts[1])
    except ValueError:
        return None
    if not math.isfinite(value) or not 0 <= value <= 100:
        return None
    return parts[2], value


def report_candidate_counts(transcript, notes):
    if not isinstance(transcript, dict) or not isinstance(notes, dict):
        return 0, 0
    entries = ledger_entries(transcript.get('rows'), notes.get('sections'))
    return (sum(e['category'] == 'decisions' for e in entries),
            sum(e['category'] == 'actions' for e in entries))


def report_metadata(transcript, notes, batch=False):
    rows = transcript.get('rows', [])
    parts = [f'{len(rows)} konuşma bölümü']
    if batch:
        sources = transcript.get('sources', [])
        if sources:
            parts.insert(0, f'{len(sources)} kayıt')
    else:
        duration = transcript.get('duration')
        if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
            ends = (row.get('end') for row in rows if isinstance(row, dict))
            duration = max((end for end in ends if isinstance(end, (int, float)) and math.isfinite(end)), default=0)
        if duration > 0:
            parts.insert(0, stamp(duration)[:8])
    mode = notes.get('mode')
    if isinstance(mode, str) and mode in NOTE_WARNINGS:
        parts.append({'ollama':'Yerel özet','extractive':'Alıntı notları','mixed':'Yerel özet + alıntılar'}[mode])
    return ' · '.join(parts)


def command(paths, model, language, device, llm='', diarize=False, tracks=False, offline=False,
            quality='standard', vocabulary='', *, cleanup=False, auto_diarize=False, adaptive_cleanup=False, speakers=None, audio_index=0):
    language = LANGUAGES.get(language, language)
    quality = QUALITIES.get(quality, quality)
    args = [sys.executable, '-u', '-m', 'sonalore', 'run', *map(str, paths), '--model', model, '--language', language, '--device', device, '--compute-type', 'float16' if device == 'cuda' else 'int8']
    audio_selector(audio_index)
    if audio_index: args += ['--audio-index',str(audio_index)]
    args += ['--quality', quality]
    if vocabulary.strip(): args += ['--vocabulary', vocabulary.strip()]
    if llm.strip(): args += ['--llm', llm.strip()]
    if diarize: args += ['--diarize']
    elif auto_diarize: args += ['--auto-diarize']
    if tracks and diarize: args += ['--speaker-tracks']
    if speakers is not None and (diarize or auto_diarize): args += ['--speakers',str(speakers)]
    if offline: args += ['--offline']
    if adaptive_cleanup: args += ['--adaptive-cleanup']
    elif cleanup: args += ['--cleanup']
    return args


class Studio:
    def __init__(self, root, home):
        self.root, self.home = root, home
        self.paths, self.reports, self.events = [], [], queue.Queue()
        self.job = None
        self.recording_session = None
        self.speaker_setup_deferred=False
        self.model_setup_pending = None
        self.model_setup_marker = home / 'local-model-setup-v1.json'
        self.model_component_state = home / 'local-model-components-v1.json'
        self.resume_speaker_analysis=False
        self.resume_speaker_paths = None
        self.active_paths = ()
        self.failed_paths = set()
        self.audio_tracks = {}
        self.running_path = None
        self.completed_count = 0
        self.player = None
        self.playback_visual = PlaybackVisual(self)
        self.play_speed = tk.StringVar(master=root,value='1.0')
        self.play_volume = tk.IntVar(master=root,value=80)
        self.playback_state = tk.StringVar(master=root,value='Ses hazır')
        self.playback_start = tk.StringVar(master=root,value='00:00:00')
        self.playback_source_hint = tk.StringVar(master=root,value='')
        self.playback_available = False
        self.playback_window = None
        self.citations = {}
        self.batch_review = False
        self.dark = False
        self.in_trash = False
        self.quality = tk.StringVar(value="Standart"); self.vocabulary = tk.StringVar()
        self.motion = tk.BooleanVar(value=system_motion_enabled())
        self.setting_hint = tk.StringVar(); self.queue_hint = tk.StringVar(value="Henüz kayıt eklenmedi")
        self.model = tk.StringVar(value='auto'); self.language = tk.StringVar(value='TÜRKÇE (TR)'); self.device = tk.StringVar(value='cpu')
        self.llm = tk.StringVar(); self.diarize = tk.BooleanVar(value=True); self.tracks = tk.BooleanVar(); self.offline = tk.BooleanVar(); self.token = tk.StringVar()
        self.cleanup = tk.BooleanVar(value=True)
        self.speaker_count=tk.StringVar(value='Otomatik')
        self.status = tk.StringVar(value=os.environ.pop('SONALORE_UPDATE_NOTICE','Hazır')); self.filter = tk.StringVar(); self.find = tk.StringVar()
        self.family = configure(root)
        self.motion_buttons = MotionButtons(root,self.family,lambda:self.motion.get())
        from . import __version__
        root.title(f'SonaLore Studio · v{__version__}')
        # Geometry uses device pixels; keep the window within the current display.
        scale = max(1.0, root.winfo_fpixels('1i') / 96)
        width = min(round(1400 * scale), int(root.winfo_screenwidth() * .95))
        height = min(round(860 * scale), int(root.winfo_screenheight() * .88))
        root.geometry(f'{width}x{height}')
        root.minsize(min(width, max(820, round(690*scale))), min(height, 580))
        root.configure(bg=PAPER)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<F1>', lambda _: self.show_help())
        root.bind('<Control-o>', lambda _: self.add_files())
        root.bind('<Control-f>', lambda _: self.show_report_search())
        self.workspace_panes = tk.PanedWindow(root, orient='horizontal', bg=PAPER,
                                             sashwidth=7, sashpad=1, relief='flat')
        self.workspace_panes.pack(fill='both', expand=True)
        side = self.sidebar = tk.Frame(self.workspace_panes, bg=SIDEBAR,
                                       width=round(284 * scale), highlightbackground=LINE, highlightthickness=1)
        side.pack_propagate(False)
        self.sidebar_width = round(284 * scale)
        self.sidebar_minimum = round(224 * scale)
        self.workspace_panes.add(side, width=self.sidebar_width, minsize=self.sidebar_minimum, stretch='never')
        brand = tk.Frame(side, bg=SIDEBAR); brand.pack(fill='x', padx=16, pady=(20, 15))
        self.brand_source = tk.PhotoImage(master=root, data=files('sonalore').joinpath('logo.png').read_bytes())
        self.brand_drawings = {dark: brand_drawing(root, self.brand_source, dark) for dark in (False, True)}
        self.brand_logo = self.brand_drawings[False]
        self.brand_logo_label = tk.Label(brand, image=self.brand_logo, bg=SIDEBAR, bd=0, highlightthickness=0)
        self.brand_logo_label.pack(side='left', padx=(0, 7))
        self.brand_wordmark = tk.Label(brand, text='SonaLore', bg=SIDEBAR, fg=INK, font=(self.family, 20, 'bold'))
        self.brand_wordmark.pack(side='left')
        tk.Label(side, text='KAYIT EKLE', bg=SIDEBAR, fg=MUTED,
                 font=(self.family, 9, 'bold')).pack(anchor='w', padx=16, pady=(0, 5))
        entries = tk.Frame(side, bg=SIDEBAR)
        entries.pack(fill='x', padx=16)
        for index, (label, action) in enumerate((
            ('Dosya ekle', self.add_files), ('Klasör ekle', self.add_folder),
            ('Toplantı kaydı', self.record_meeting), ('Bilgi hafızası', self.show_memory)
        )):
            entries.columnconfigure(index%2, weight=1)
            self.button(entries, label, action).grid(row=index//2, column=index%2, sticky='ew', padx=2, pady=2)
        self.queue_label = tk.StringVar(value='İşlem kuyruğu · 0')
        tk.Label(side, textvariable=self.queue_label, bg=SIDEBAR, fg=INK, font=(self.family, 11, 'bold')).pack(anchor='w', padx=16, pady=(15, 5))
        queue_list = tk.Frame(side, bg=SIDEBAR); queue_list.pack(fill='x', padx=16)
        self.files = tk.Listbox(queue_list, bg=WHITE, fg=INK, selectbackground=SELECT, selectforeground=INK, relief='flat', highlightbackground=CONTROL_BORDER, highlightcolor=TEAL, highlightthickness=1, height=4, selectmode='extended', exportselection=False)
        queue_scroll = ttk.Scrollbar(queue_list, command=self.files.yview)
        self.files.configure(yscrollcommand=queue_scroll.set)
        queue_scroll.pack(side='right', fill='y')
        self.files.pack(side='left', fill='both', expand=True)
        self.files.bind('<<ListboxSelect>>', lambda _: self.update_queue_hint())
        actions = tk.Frame(side, bg=SIDEBAR); actions.pack(fill='x', padx=16, pady=4)
        self.queue_selected = self.button(actions, 'Seçileni işle', self.start_selected, primary=True)
        self.queue_selected.pack(side='left', fill='x', expand=True)
        self.queue_remove = self.button(actions, 'Kaldır', self.remove)
        self.queue_remove.pack(side='right', fill='x', expand=True, padx=(4, 0))
        tk.Frame(side, bg=LINE, height=1).pack(fill='x', padx=16, pady=9)
        self.archive_heading = tk.StringVar(value='Kayıt arşivi')
        self.archive_count = tk.StringVar(value='')
        heading = tk.Frame(side, bg=SIDEBAR); heading.pack(fill='x', padx=16, pady=(0, 5))
        tk.Label(heading, textvariable=self.archive_heading, bg=SIDEBAR, fg=INK, font=(self.family, 12, 'bold')).pack(side='left')
        self.button(heading,'Yenile',self.refresh).pack(side='right')
        archive_info = tk.Frame(side,bg=SIDEBAR)
        archive_info.pack(fill='x',padx=16)
        tk.Label(archive_info,text='Arşivde ara',bg=SIDEBAR,fg=MUTED,font=(self.family,9)).pack(side='left')
        tk.Label(archive_info,textvariable=self.archive_count,bg=SIDEBAR,fg=MUTED,font=(self.family,9)).pack(side='right')
        ttk.Entry(side, textvariable=self.filter).pack(fill='x', padx=16)
        footer = tk.Frame(side, bg=SIDEBAR); footer.pack(side='bottom', fill='x', padx=16, pady=(4, 12))
        self.button(footer, 'Tema değiştir', self.toggle_theme).pack(side='left', fill='x', expand=True)
        self.trash_button = self.button(footer, 'Çöp kutusu', self.toggle_trash)
        self.trash_button.pack(side='right', fill='x', expand=True, padx=(4, 0))
        actions = tk.Frame(side, bg=SIDEBAR); actions.pack(side='bottom', fill='x', padx=16)
        self.rename_button = self.button(actions, 'Başlığı değiştir', self.rename_report)
        self.rename_button.pack(side='left', fill='x', expand=True)
        self.remove_button = self.button(actions, 'Çöpe taşı', self.remove_report)
        self.remove_button.pack(side='right', fill='x', expand=True, padx=(4, 0))
        archive_list = tk.Frame(side, bg=SIDEBAR)
        archive_list.pack(fill='both', expand=True, padx=16, pady=6)
        self.archive = tk.Listbox(archive_list, bg=WHITE, fg=INK, selectbackground=SELECT, selectforeground=INK, relief='flat',
                                  highlightthickness=1, highlightbackground=CONTROL_BORDER, highlightcolor=TEAL, exportselection=False)
        archive_scroll = ttk.Scrollbar(archive_list, command=self.archive.yview)
        self.archive.configure(yscrollcommand=archive_scroll.set)
        archive_scroll.pack(side='right', fill='y')
        self.archive.pack(side='left', fill='both', expand=True)
        self.archive.bind('<<ListboxSelect>>', self.show_report)
        self.filter.trace_add('write', lambda *_: self.filter_archive())
        self.archive.bind('<F2>', lambda _: self.rename_report())
        self.archive.bind('<Delete>', lambda _: self.remove_report())
        self.archive.bind('<F5>', lambda _: self.refresh())
        body = tk.Frame(self.workspace_panes, bg=PAPER, padx=16, pady=12)
        self.workspace_panes.add(body, minsize=450, stretch='always')
        self.body=body; self.recorder_panel=None
        header = tk.Frame(body, bg=PAPER); header.pack(fill='x', pady=(0, 10))
        tk.Label(header, text='Kayıt çalışma alanı', bg=PAPER, fg=INK,
                 font=(self.family, 21, 'bold')).pack(side='left')
        self.help_button = self.button(header, 'Yardım (F1)', self.show_help)
        self.help_button.pack(side='right')
        self.sidebar_button = self.button(header, 'Arşivi gizle', self.toggle_sidebar)
        self.sidebar_button.pack(side='right', padx=(0, 5))
        root.bind('<Control-b>', lambda _: self.toggle_sidebar())
        self.capture_area = tk.Frame(body,bg=PAPER)
        self.capture_area.pack(fill='x')
        self.analysis_area = tk.Frame(body, bg=PAPER)
        self.analysis_area.pack(fill='x', after=self.capture_area)
        analysis_card = tk.Frame(self.analysis_area, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        analysis_card.pack(fill='x', pady=(0,6))
        self.analysis_card = analysis_card
        tk.Frame(analysis_card,bg=TEAL,height=3).pack(fill='x')
        hero = tk.Frame(analysis_card, bg=WHITE, padx=12, pady=7)
        hero.pack(fill='x')
        left = tk.Frame(hero,bg=WHITE); left.pack(side='left',fill='both',expand=True)
        tk.Label(left,text='Kayıt analizi',bg=WHITE,fg=INK,font=(self.family,15,'bold')).pack(anchor='w')
        tk.Label(left,textvariable=self.queue_hint,bg=WHITE,fg=MUTED,font=(self.family,10)).pack(anchor='w')
        self.start_button = self.button(hero,'Dosya seç',self.primary_action,primary=True)
        self.start_button.pack(side='right',padx=(8,0),ipady=4)
        self.cancel_button = self.button(hero,'İptal',self.cancel,light=True)
        self.cancel_button.configure(state='disabled')
        opts = tk.Frame(analysis_card, bg=WHITE, padx=12); opts.pack(fill='x')
        opts.columnconfigure(0,weight=1)
        self.profile_label = tk.Label(opts,textvariable=self.setting_hint,bg=WHITE,fg=MUTED,anchor='w',
                                      justify='left',width=1,font=(self.family,10))
        self.profile_label.grid(row=0,column=0,sticky='ew',padx=(0,5))
        self.profile_label.bind('<Configure>',lambda event:self.profile_label.configure(wraplength=max(80,event.width-4)))
        for variable in (self.model,self.language,self.device,self.quality,self.llm):
            variable.trace_add('write',lambda *_: self.update_setting_hint())
        self.update_setting_hint()
        self.settings_window = tk.Toplevel(root)
        self.settings_window.withdraw()
        self.settings_window.title('SonaLore Studio · Analiz ayarları')
        self.settings_window.transient(root)
        self.settings_window.protocol('WM_DELETE_WINDOW', self.toggle_advanced)
        self.settings_window.bind('<Escape>', lambda _: self.toggle_advanced())
        settings_width = min(880, max(300, int(root.winfo_screenwidth()*.85)))
        settings_height = min(520, max(220, int(root.winfo_screenheight()*.76)))
        self.settings_window.geometry(f'{settings_width}x{settings_height}')
        self.settings_window.minsize(300, 200)
        settings_shell = tk.Frame(self.settings_window, bg=PAPER)
        settings_shell.pack(fill='both', expand=True)
        settings_shell.rowconfigure(0, weight=1)
        settings_shell.columnconfigure(0, weight=1)
        self.settings_canvas = tk.Canvas(settings_shell, bg=PAPER, highlightthickness=0,
                                        takefocus=False, yscrollincrement=16, xscrollincrement=16)
        canvas = self.settings_canvas
        canvas.grid(row=0, column=0, sticky='nsew')
        vertical = ttk.Scrollbar(settings_shell, orient='vertical', command=canvas.yview)
        horizontal = ttk.Scrollbar(settings_shell, orient='horizontal', command=canvas.xview)
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.advanced = tk.Frame(canvas, bg=PAPER, padx=20, pady=16)
        interior = self.settings_interior = canvas.create_window(0, 0, anchor='nw', window=self.advanced, state='hidden')

        def resize_settings(event=None):
            width = max(canvas.winfo_width(), self.advanced.winfo_reqwidth())
            if int(float(canvas.itemcget(interior, 'width'))) != width:
                canvas.itemconfigure(interior, width=width)
            canvas.configure(scrollregion=(0, 0, width, self.advanced.winfo_reqheight()))

        canvas.bind('<Configure>', resize_settings)
        self.advanced.bind('<Configure>', resize_settings)
        self.settings_window.bind('<FocusIn>', self.reveal_setting, add='+')
        self.settings_window.bind('<MouseWheel>', self.scroll_settings, add='+')
        self.settings_window.bind('<Button-4>', self.scroll_settings, add='+')
        self.settings_window.bind('<Button-5>', self.scroll_settings, add='+')
        for i in range(3): self.advanced.columnconfigure(i, weight=1)
        advanced = self.advanced
        for i, (label,var,values) in enumerate([('Transkript modeli',self.model,('auto','tiny','base','small','medium','large-v3-turbo','large-v3')), ('Kayıt dili',self.language,tuple(LANGUAGES)), ('İşlemci',self.device,('cpu','cuda'))]):
            tk.Label(advanced,text=label,bg=PAPER,fg=MUTED).grid(row=7,column=i,sticky='w',pady=(8,0))
            ttk.Combobox(advanced,textvariable=var,values=values,state='readonly',width=12).grid(row=8,column=i,sticky='ew',padx=(0,6))
        tk.Label(advanced,text='Transkript profili',bg=PAPER,fg=MUTED).grid(row=9,column=0,sticky='w',pady=(8,0))
        ttk.Combobox(advanced,textvariable=self.quality,values=tuple(QUALITIES),state='readonly',width=12).grid(row=10,column=0,sticky='ew',padx=(0,6))
        self.button(advanced,'Hazır performans profilleri',self.show_performance_profiles).grid(row=9,column=1,columnspan=2,sticky='w',pady=(8,0))
        ttk.Checkbutton(advanced,text='Hafif arayüz animasyonları',variable=self.motion).grid(row=10,column=1,columnspan=2,sticky='w')
        tk.Label(advanced,text='Konuşmacı sayısı (isteğe bağlı)',bg=PAPER,fg=MUTED).grid(row=11,column=0,columnspan=2,sticky='w',pady=(5,0))
        ttk.Combobox(advanced,textvariable=self.speaker_count,values=('Otomatik',*map(str,range(1,13))),state='readonly',width=10).grid(row=11,column=2,sticky='ew',pady=(5,0))
        tk.Label(advanced, text='Yerel Ollama modeli (boş = alıntı modu)', bg=PAPER, fg=MUTED).grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Entry(advanced, textvariable=self.llm).grid(row=1, column=0, columnspan=2, sticky='ew', padx=(0, 12), pady=(2, 8))
        self.button(advanced, 'Yerel modelleri hazırla', self.prepare_llm, light=True).grid(row=1, column=2, sticky='ew', pady=(2,8))
        for i, (label, var) in enumerate([('Otomatik konuşmacı ayrımı', self.diarize), ('Ayrı sesler*', self.tracks), ('Çevrimdışı ASR', self.offline)]):
            ttk.Checkbutton(advanced, text=label, variable=var).grid(row=2, column=i, sticky='w')
        tk.Label(advanced, text='* Zaman aralıklarına göre, fiziksel ses izolasyonu değil.', bg=PAPER, fg=MUTED, font=(self.family, 9)).grid(row=3, column=0, columnspan=3, sticky='w')
        self.advanced_visible = False
        self.advanced_button = self.button(opts, 'Analiz ayarları', self.toggle_advanced)
        self.advanced_button.grid(row=0, column=1, sticky='e', pady=(0, 4),padx=4)
        self.speaker_setup_button=self.button(advanced, 'Konuşmacı kurulumu', self.setup)
        self.speaker_setup_button.grid(row=4, column=0, sticky='w', pady=(4, 0))
        self.button(advanced, 'Akıllı model seçimi', self.recommend).grid(row=4, column=1, sticky='w')
        ttk.Checkbutton(advanced, text='Akıllı ses temizleme', variable=self.cleanup).grid(row=4,column=2,sticky='w')
        tk.Label(advanced, text='Özel kelimeler / proje adları (isteğe bağlı)', bg=PAPER, fg=MUTED).grid(row=5,column=0,columnspan=3,sticky='w')
        ttk.Entry(advanced,textvariable=self.vocabulary).grid(row=6,column=0,columnspan=2,sticky='ew',padx=(0,6))
        self.vocabulary_button = self.button(advanced, 'Terim profilleri', self.open_vocabulary_profiles)
        self.vocabulary_button.grid(row=6,column=2,sticky='ew')
        tk.Label(advanced,text='Ses izi · varsayılan ilk iz',bg=PAPER,fg=MUTED).grid(row=12,column=0,columnspan=2,sticky='w',pady=(8,0))
        self.button(advanced,'Ses izini seç',self.choose_audio_track).grid(row=12,column=2,sticky='ew',pady=(8,0))
        self.button(advanced,'Son model hazırlığı',self.show_model_preparation).grid(row=13,column=0,columnspan=3,sticky='w',pady=(8,0))
        self.button(advanced,'Yerel AI kaynakları',self.show_ai_resources).grid(row=14,column=0,columnspan=3,sticky='w',pady=(8,0))
        self.button(advanced,'Performans geçmişi',self.show_performance).grid(row=15,column=0,columnspan=3,sticky='w',pady=(8,0))
        status_panel=tk.Frame(analysis_card,bg=WHITE,padx=12,pady=5)
        status_panel.pack(fill='x')
        status_row=tk.Frame(status_panel,bg=WHITE); status_row.pack(fill='x')
        self.status_label = tk.Label(status_row,textvariable=self.status,bg=WHITE,fg=TEAL,anchor='w',wraplength=480)
        self.progress_value = tk.StringVar(master=root, value='')
        tk.Label(status_row,textvariable=self.progress_value,bg=WHITE,fg=MUTED,
                 font=(self.family,9,'bold')).pack(side='right',padx=(6,0))
        self.status_label.pack(side='left',fill='x',expand=True)
        self.bar = ttk.Progressbar(status_panel, mode='determinate', maximum=100)
        report_card = self.report_card = tk.Frame(body, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        report_card.pack(fill='both', expand=True, pady=(6,0))
        top = tk.Frame(report_card, bg=WHITE, padx=12, pady=7); top.pack(fill='x')
        top.columnconfigure(0, weight=1)
        self.title = tk.StringVar(value='Kayıt ayrıntıları')
        self.title_label = tk.Label(top, textvariable=self.title, bg=WHITE, fg=INK,
                                   font=(self.family, 17, 'bold'), anchor='w', justify='left',
                                   width=1, height=1, takefocus=True, highlightthickness=1,
                                   highlightbackground=WHITE, highlightcolor=TEAL)
        self.title_label.grid(row=0, column=0, sticky='ew')
        self.title_label.bind('<Configure>', self.layout_report_title)
        self.title.trace_add('write', lambda *_: self.layout_report_title())
        self.title_label.bind('<Return>', self.show_full_title)
        self.title_label.bind('<space>', self.show_full_title)
        self.title_label.bind('<Button-1>', self.show_full_title)
        root.bind('<Control-Shift-T>', self.show_full_title)
        self.report_meta = tk.StringVar(master=root)
        tk.Label(top,textvariable=self.report_meta,bg=WHITE,fg=MUTED,font=(self.family,9),
                 anchor='w',width=1).grid(row=1,column=0,columnspan=3,sticky='ew')
        self.report_button = self.button(top,'Raporu aç',self.open_report)
        self.report_button.grid(row=0,column=1,padx=(4,0))
        self.more_button = ttk.Menubutton(top,text='Diğer işlemler')
        self.more_menu = tk.Menu(self.more_button,tearoff=False)
        self.more_menu.add_command(label='Kayıt başlığının tamamı', accelerator='Ctrl+Shift+T', command=self.show_full_title)
        self.more_menu.add_command(label='Kaynak bölümleri', accelerator='Alt+K', command=self.show_citations)
        self.more_menu.add_command(label='Ses oynatıcı', accelerator='Ctrl+Shift+P', command=self.open_recording_player)
        root.bind('<Control-Shift-P>',lambda _:self.open_recording_player())
        root.bind('<Alt-k>', lambda _: self.show_citations())
        for label,action in [('Kalite ölçümü',self.show_quality),('Klasörü aç',self.open_folder),('Sesi durdur',self.stop_player),('Görevler',self.tasks)]:
            self.more_menu.add_command(label=label,command=action)
        self.template_menu = tk.Menu(self.more_menu,tearoff=False)
        for profile,settings in PROFILES.items():
            self.template_menu.add_command(label=settings['label'],command=lambda p=profile:self.open_template(p))
        self.more_menu.add_cascade(label='Rapor görünümleri',menu=self.template_menu)
        self.ai_template_menu = tk.Menu(self.more_menu,tearoff=False)
        for profile,settings in PROFILES.items():
            self.ai_template_menu.add_command(label=settings['label'],command=lambda p=profile:self.start_ai_template(p))
        self.more_menu.add_cascade(label='AI ile yeniden özetle',menu=self.ai_template_menu)
        self.more_menu.add_command(label='Kaydı çevir',command=self.open_translation)
        self.more_menu.add_command(label='Rapor sürümleri', command=self.show_report_history)
        self.more_menu.add_command(label='Depolama ve modeller', command=self.show_storage)
        self.more_menu.add_command(label='Yedekle / geri yükle', command=self.show_backup)
        self.more_menu.add_command(label='Özet doğruluğunu denetle', command=self.show_summary_audit)
        self.more_menu.add_command(label='Yarım kalan kayıtları kurtar', command=lambda:open_capture_recovery(self))
        self.more_menu.add_command(label='Kaynağı yeniden bağla',command=self.relink_source)
        self.more_menu.add_command(label='İki sesi ayır (deneysel)',command=self.open_isolation)
        export_menu = tk.Menu(self.more_menu, tearoff=False)
        for label, filename in [('HTML raporu', 'report.html'), ('Metin', 'transcript.txt'),
                                ('SRT altyazı', 'transcript.srt'), ('VTT altyazı', 'transcript.vtt'),
                                ('Görev ve proje CSV', 'gorevler.csv')]:
            export_menu.add_command(label=label, command=lambda name=filename: self.export_report(name))
        self.more_menu.add_cascade(label='Dışa aktar', menu=export_menu)
        self.more_button.configure(menu=self.more_menu); self.more_button.grid(row=0,column=2,padx=(4,0))
        review = tk.Frame(report_card,bg=WHITE); review.pack(fill='x',padx=12)
        self.review_buttons = {}
        for text, fn in [('Dinle / düzelt',self.timeline),('Konuşmacılar',self.speaker_dialog),('Kayda sor',self.ask_recording)]:
            button = self.button(review,text,fn,primary=text=='Dinle / düzelt')
            button.pack(side='left',padx=(0,4))
            self.review_buttons[text]=button
        self.button(review, 'Ara', self.show_report_search).pack(side='right')
        search = self.report_search = tk.Frame(report_card, bg=WHITE)
        tk.Label(search,text='Raporda ara',bg=WHITE,fg=MUTED,font=(self.family,9)).pack(side='left',padx=(0,6))
        self.search_entry = ttk.Entry(search, textvariable=self.find); self.search_entry.pack(side='left', fill='x', expand=True)
        self.search_entry.bind('<Return>', lambda _: self.search_text())
        self.search_entry.bind('<Escape>', lambda _: self.hide_report_search())
        self.button(search, 'Kapat', self.hide_report_search).pack(side='right', padx=(5,0))
        self.button(search, 'Bul', self.search_text).pack(side='right', padx=(5,0))
        self.button(search, 'Metni kopyala', self.copy_text).pack(side='right', padx=(5,0))
        self.candidate_strip = tk.Frame(report_card,bg=PAPER,padx=8,pady=4)
        tk.Label(self.candidate_strip,text='Kaynaklı adaylar',bg=PAPER,fg=MUTED,
                 font=(self.family,9,'bold')).pack(side='left',padx=(0,6))
        self.decision_button = self.button(self.candidate_strip,'Karar: 0',self.show_decisions)
        self.decision_button.pack(side='left',padx=(0,4),fill='x',expand=True)
        self.task_summary_button = self.button(self.candidate_strip,'Görev: 0',self.tasks)
        self.task_summary_button.pack(side='left',fill='x',expand=True)
        self.report_content = tk.Frame(report_card,bg=WHITE)
        self.report_content.pack(fill='both',expand=True,padx=10,pady=(7,8))
        self.inspector = tk.Frame(self.report_content,bg=PAPER,highlightthickness=1,highlightbackground=LINE,width=230)
        self.inspector.pack_propagate(False)
        tk.Label(self.inspector,text='KAYNAK İNCELEME',bg=PAPER,fg=MUTED,font=(self.family,9,'bold')).pack(anchor='w',padx=10,pady=(10,2))
        self.inspector_count = tk.StringVar(master=root,value='0 kaynak bölümü')
        tk.Label(self.inspector,textvariable=self.inspector_count,bg=PAPER,fg=INK,font=(self.family,13,'bold')).pack(anchor='w',padx=10,pady=(0,8))
        self.inspector_query = tk.StringVar(master=root)
        self.inspector_speaker = tk.StringVar(master=root,value='Tümü')
        self.inspector_page = 0
        self.inspector_matches = ()
        self.inspector_ids = ()
        self.inspector_visible_ids = ()
        search_row=tk.Frame(self.inspector,bg=PAPER)
        search_row.pack(fill='x',padx=10,pady=(0,4))
        self.inspector_search = ttk.Entry(search_row,textvariable=self.inspector_query,width=1)
        self.inspector_search.pack(side='left',fill='x',expand=True)
        self.inspector_search.bind('<Return>',self.filter_inspector)
        self.button(search_row,'Ara',self.filter_inspector).pack(side='right',padx=(3,0))
        self.inspector_speaker_control=ttk.Combobox(self.inspector,textvariable=self.inspector_speaker,
                                                   values=('Tümü',),state='readonly',width=1)
        self.inspector_speaker_control.pack(fill='x',padx=10,pady=(0,4))
        self.inspector_speaker_control.bind('<<ComboboxSelected>>',self.filter_inspector)
        list_frame=tk.Frame(self.inspector,bg=PAPER)
        list_frame.pack(fill='both',expand=True,padx=10)
        self.inspector_sources = tk.Listbox(list_frame,bg=WHITE,fg=INK,selectbackground=SELECT,
            selectforeground=INK,relief='flat',highlightthickness=0,exportselection=False,height=4,font=(self.family,10))
        scrollbar=ttk.Scrollbar(list_frame,command=self.inspector_sources.yview)
        self.inspector_sources.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y')
        self.inspector_sources.pack(side='left',fill='both',expand=True)
        paging=tk.Frame(self.inspector,bg=PAPER)
        paging.pack(fill='x',padx=10,pady=(3,0))
        self.inspector_previous=self.button(paging,'‹',lambda:self.turn_inspector_page(-1))
        self.inspector_previous.pack(side='left')
        self.inspector_next=self.button(paging,'›',lambda:self.turn_inspector_page(1))
        self.inspector_next.pack(side='right')
        self.inspector_range=tk.StringVar(master=root,value='0 / 0')
        tk.Label(paging,textvariable=self.inspector_range,bg=PAPER,fg=MUTED,
                 font=(self.family,9)).pack(side='left',fill='x',expand=True)
        self.inspector_sources.bind('<<ListboxSelect>>',self.select_inspector_source)
        self.inspector_sources.bind('<Double-1>',self.open_inspector_source)
        self.inspector_sources.bind('<Return>',self.open_inspector_source)
        self.inspector_excerpt = tk.StringVar(master=root,value='Bir kaynak seçin.')
        self.inspector_preview = tk.Label(self.inspector,textvariable=self.inspector_excerpt,bg=PAPER,fg=INK,
            justify='left',anchor='nw',wraplength=190,height=3,font=(self.family,10))
        self.inspector_preview.pack(fill='x',padx=10,pady=6)
        self.inspector_open = self.button(self.inspector,'Kaynağı aç',self.open_inspector_source,primary=True)
        self.inspector_open.pack(fill='x',padx=10,pady=(0,4))
        self.inspector_all = self.button(self.inspector,'Tüm kaynaklar',self.show_citations)
        self.inspector_all.pack(fill='x',padx=10,pady=(0,10))
        self.inspector_open.configure(state='disabled')
        self.tabs = ttk.Notebook(self.report_content); self.tabs.pack(fill='both',expand=True)
        self.report_content.bind('<Configure>',self.layout_inspector,add='+')
        self.views = {}
        for name in [*TABS, 'İşlem günlüğü']:
            frame = tk.Frame(self.tabs, bg=WHITE); self.tabs.add(frame, text=name)
            text = tk.Text(frame, bg=WHITE, fg=INK, relief='flat', wrap='word', padx=16, pady=12, font=(self.family, 12), spacing1=2, spacing3=5, selectbackground=SELECT, selectforeground=INK, state='disabled'); scroll = ttk.Scrollbar(frame, command=text.yview); text.configure(yscrollcommand=scroll.set); scroll.pack(side='right', fill='y'); text.pack(fill='both', expand=True)
            text.tag_configure('heading', font=(self.family, 14, 'bold'), foreground=TEAL, spacing1=12, spacing3=5); text.tag_configure('title', font=(self.family, 19, 'bold'), foreground=INK, spacing3=8); text.tag_configure('bullet', lmargin1=8, lmargin2=24); text.tag_configure('match', background='#ffe39a', foreground=INK); self.views[name] = text
            text.tag_configure('report-note', foreground=MUTED, font=(self.family, 10), spacing3=7)
            text.tag_configure('source-link', foreground=TEAL, underline=True, lmargin1=8, lmargin2=8)
            text.tag_bind('source-link', '<Enter>', lambda event: event.widget.configure(cursor='hand2'))
            text.tag_bind('source-link', '<Leave>', lambda event: event.widget.configure(cursor='xterm'))
            text.tag_bind('source-link', '<Button-1>', self.click_citation)
        self.playback_panel = tk.Frame(report_card,bg=PAPER,padx=8,pady=5)
        transport = tk.Frame(self.playback_panel,bg=PAPER); transport.pack(fill='x')
        tk.Label(transport,text='Başlangıç',bg=PAPER,fg=MUTED,font=(self.family,9)).pack(side='left')
        self.playback_entry = ttk.Entry(transport,textvariable=self.playback_start,width=9)
        self.playback_entry.pack(side='left',padx=(4,6))
        self.playback_entry.bind('<Return>',lambda _:self.play_selected_recording())
        self.playback_button = self.button(transport,'Dinle',self.play_selected_recording,primary=True)
        self.playback_button.pack(side='left')
        self.playback_stop = self.button(transport,'Durdur',self.stop_player)
        self.playback_stop.pack(side='left',padx=(4,0))
        self.playback_stop.configure(state='disabled')
        options = ttk.Menubutton(transport,text='Ses / hız')
        menu = tk.Menu(options,tearoff=False)
        speed_menu = tk.Menu(menu,tearoff=False)
        for speed in ('0.75','1.0','1.25','1.5','2.0'):
            speed_menu.add_radiobutton(label=speed+'×',variable=self.play_speed,value=speed)
        volume_menu = tk.Menu(menu,tearoff=False)
        for volume in (0,25,50,75,80,100):
            volume_menu.add_radiobutton(label=f'%{volume}',variable=self.play_volume,value=volume)
        menu.add_cascade(label='Sonraki oynatma hızı',menu=speed_menu)
        menu.add_cascade(label='Sonraki oynatma ses düzeyi',menu=volume_menu)
        menu.add_separator()
        menu.add_command(label='Kaynak bölümleri',command=self.show_citations)
        options.configure(menu=menu); options.pack(side='right')
        audio_info = tk.Frame(self.playback_panel,bg=PAPER); audio_info.pack(fill='x',pady=(3,0))
        tk.Label(audio_info,textvariable=self.playback_source_hint,bg=PAPER,fg=MUTED,
                 font=(self.family,9),width=1,anchor='w').pack(side='left',fill='x',expand=True)
        tk.Label(audio_info,textvariable=self.playback_state,bg=PAPER,fg=INK,font=(self.family,9),
                 width=1,anchor='e').pack(side='right',fill='x',expand=True)
        self.playback_visual.attach(self.playback_panel)
        self.report_card.bind('<Configure>',self.layout_recording_player,add='+')
        self.selected = None; self.refresh()
        self.restore_workspace()
        from .workspace_ui import Workspace
        self.navigation = Workspace(self)
        self.poll_id = root.after(100, self.poll)
        root.bind("<Destroy>", self.stop_poll, add="+")

    def restore_workspace(self):
        state = read_workspace(self.home)
        for name, value in state['settings'].items():
            getattr(self,name).set(value)
        self.paths.extend(state['paths'])
        self.failed_paths = state['failed']
        self.audio_tracks = state['audio_tracks']
        self.refresh_queue()
        if state.get('dark'): self.toggle_theme()

    def save_workspace(self):
        try:
            write_workspace(self.home,self.paths,{name:getattr(self,name).get() for name in SETTING_NAMES},self.dark,
                            failed=self.failed_paths,audio_tracks=self.audio_tracks)
            return True
        except (OSError,ValueError) as exc:
            self.status.set('Çalışma alanı kaydedilemedi: '+str(exc))
            return False

    def complete_queue(self):
        if not self.active_paths:
            return
        self.discard_queue_items(set(self.active_paths))
        self.active_paths = ()
        self.speaker_count.set('Otomatik')

    def selected_queue_paths(self):
        return [self.paths[index] for index in self.files.curselection()]

    def refresh_queue(self, selection=()):
        self.files.configure(height=min(4, max(2, len(self.paths))))
        self.files.delete(0, 'end')
        for i, path in enumerate(self.paths):
            prefix = 'İşleniyor · ' if path == self.running_path else 'Hata · ' if path in self.failed_paths else ''
            ordinal=self.audio_tracks.get(path,{}).get('index',0)
            self.files.insert('end', prefix + path.name + (f' · İz {ordinal+1}' if ordinal else ''))
            if path in selection:
                self.files.selection_set(i)
        self.refresh_queue_colors()
        self.update_queue_hint()

    def refresh_queue_colors(self):
        for i,path in enumerate(self.paths):
            if i>=self.files.size(): break
            color=('#fda4af' if self.dark else '#a12837') if path in self.failed_paths else (
                ACTIVE_LINK if self.dark else TEAL) if path==self.running_path else DARK[INK] if self.dark else INK
            self.files.itemconfigure(i,foreground=color)

    def discard_queue_items(self, paths):
        selection = self.selected_queue_paths()
        self.paths[:] = [path for path in self.paths if path not in paths]
        self.failed_paths.difference_update(paths)
        for path in paths: self.audio_tracks.pop(path,None)
        self.refresh_queue(selection)
        self.save_workspace()

    def handle_queue_event(self, event):
        if not self.active_paths or not isinstance(event, dict):
            return
        kind = event.get('event')
        selection = self.selected_queue_paths()
        if kind == 'plan':
            previous = set(self.active_paths)
            failed = set(valid_paths(event.get('failed'))) & previous
            planned = valid_paths(event.get('files'))
            self.active_paths = tuple(dict.fromkeys([*planned, *sorted(failed)]))
            extras = [path for path in self.paths if path not in previous]
            self.paths[:] = list(dict.fromkeys([*self.active_paths, *extras]))
            self.failed_paths.difference_update(previous - set(planned))
            self.failed_paths.update(failed)
        else:
            value = event.get('path')
            if not isinstance(value, str):
                return
            path = Path(value)
            if path not in self.active_paths or path not in self.paths:
                return
            if kind == 'done':
                self.running_path = None
                self.completed_count += 1
                self.discard_queue_items({path})
                return
            if kind == 'running':
                self.running_path = path
            elif kind == 'failed':
                self.running_path = None
                self.failed_paths.add(path)
            else:
                return
        self.refresh_queue(selection)
        if kind != 'running':
            self.save_workspace()

    def update_setting_hint(self):
        language=self.language.get().split(' (')[0]
        summary='Yerel AI' if self.llm.get().strip() else 'Alıntı notları'
        self.setting_hint.set(f'{language}  ·  {self.quality.get()}  ·  {summary}' + ('  ·  Otomatik model' if self.model.get()=='auto' else ''))

    def update_queue_hint(self):
        count = len(self.paths)
        self.queue_label.set(f'İşlem kuyruğu · {count}')
        failed = len(self.failed_paths)
        hint, action = queue_presentation(count, failed, self.kind if self.job else None,
                                          self.completed_count, self.recording_session is not None)
        self.queue_hint.set(hint)
        selected = self.selected_queue_paths()
        available = selected and not self.job and self.recording_session is None
        self.queue_selected.configure(state='normal' if available else 'disabled',
                                      text='Yeniden dene' if selected and all(p in self.failed_paths for p in selected) else 'Seçileni işle')
        self.queue_remove.configure(state='normal' if selected and not self.job else 'disabled')
        if hasattr(self,'start_button'):
            self.start_button.configure(text=action)

    def primary_action(self):
        if self.job or self.recording_session is not None: return
        if self.paths: self.start()
        else: self.add_files()

    def button(self, parent, text, fn, primary=False, light=False):
        return self.motion_buttons.button(parent,text,fn,primary)

    def scroll_settings(self, event):
        if isinstance(event.widget, ttk.Combobox):
            return None
        steps = -1 if getattr(event, 'num', None) == 4 else 1 if getattr(event, 'num', None) == 5 else (
            -max(1, abs(event.delta)//120) if event.delta > 0 else max(1, abs(event.delta)//120) if event.delta < 0 else 0)
        if steps:
            self.settings_canvas.yview_scroll(steps*3, 'units')
        return 'break'

    def reveal_setting(self, event):
        canvas, interior = self.settings_canvas, self.advanced
        widget = event.widget
        if widget is interior or not str(widget).startswith(str(interior)+'.'):
            return
        area = canvas.bbox('all')
        if not area:
            return
        for axis, coord, size, total, visible, move in (
            ('y', widget.winfo_rooty()-interior.winfo_rooty(), widget.winfo_height(),
             area[3]-area[1], canvas.winfo_height(), canvas.yview_moveto),
            ('x', widget.winfo_rootx()-interior.winfo_rootx(), widget.winfo_width(),
             area[2]-area[0], canvas.winfo_width(), canvas.xview_moveto),
        ):
            first = canvas.canvasy(0) if axis == 'y' else canvas.canvasx(0)
            if total <= visible:
                continue
            if coord < first:
                move(max(0, coord-12)/total)
            elif coord+size > first+visible:
                move(max(0, coord+size-visible+12)/total)

    def layout_report_title(self, event=None):
        from tkinter import font
        width = max(1, self.title_label.winfo_width()-4)
        measure = font.Font(root=self.root, font=self.title_label.cget('font')).measure
        height = 2 if measure(self.title.get()) > width and width > 20 else 1
        if self.title_label.winfo_pixels(str(self.title_label.cget('wraplength'))) != width or int(str(self.title_label.cget('height'))) != height:
            self.title_label.configure(wraplength=width, height=height)

    def show_full_title(self, event=None):
        messagebox.showinfo('Kayıt başlığı', self.title.get(), parent=self.root)
        return 'break'

    def toggle_advanced(self):
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.settings_canvas.itemconfigure(self.settings_interior, state='normal')
            self.settings_window.deiconify()
            self.settings_window.lift()
            self.settings_window.focus_set()
        else:
            self.settings_canvas.itemconfigure(self.settings_interior, state='hidden')
            self.settings_window.withdraw()
            self.advanced_button.focus_set()
        self.advanced_button.configure(text='Ayarları kapat' if self.advanced_visible else 'Analiz ayarları')

    def show_summary_audit(self):
        from .summary_audit_window import open_audit
        return open_audit(self)

    def show_backup(self):
        from .backup_window import open_backup
        return open_backup(self)

    def show_storage(self):
        from .storage_window import open_storage
        return open_storage(self)

    def show_help(self):
        existing = getattr(self, 'help_window', None)
        if existing is not None and existing.winfo_exists():
            existing.lift(); existing.focus_set(); return existing
        window = self.help_window = tk.Toplevel(self.root)
        window.title('SonaLore · Kullanım ve gelişmiş ayarlar'); window.transient(self.root)
        window.geometry(f'{min(800, int(self.root.winfo_screenwidth()*.90))}x{min(700, int(self.root.winfo_screenheight()*.82))}')
        frame = ttk.Frame(window, padding=16); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Kullanım rehberi', font=(self.family, 19, 'bold')).pack(anchor='w', pady=(0, 5))
        ttk.Label(frame, text='Ayarları tanı, kaydına uygun seçim yap. F1 ile her zaman açabilirsin.').pack(anchor='w', pady=(0, 12))
        footer = ttk.Frame(frame); footer.pack(side='bottom', fill='x', pady=(10, 0))
        ttk.Button(footer, text='Kapat', command=window.destroy).pack(side='right')
        bg, fg = ('#17212b', '#eaf0f6') if self.dark else (WHITE, INK)
        self.help_text = w = tk.Text(frame, wrap='word', bg=bg, fg=fg, font=(self.family, 11), padx=14, pady=10, relief='flat')
        scroll = ttk.Scrollbar(frame, command=w.yview); w.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y'); w.pack(fill='both', expand=True)
        w.tag_configure('heading', font=(self.family, 13, 'bold'), spacing1=12, spacing3=4)
        for title, detail in GUIDE:
            w.insert('end', title+'\n', 'heading'); w.insert('end', detail+'\n\n')
        w.configure(state='disabled'); window.bind('<Escape>', lambda _: window.destroy()); w.focus_set()
        return window

    def open_vocabulary_profiles(self):
        try:
            profiles = read_vocabulary_profiles(self.home)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Terim profilleri', str(exc), parent=self.root)
            return None
        win = tk.Toplevel(self.root)
        win.title('Terim profilleri')
        win.transient(self.root)
        frame = ttk.Frame(win, padding=15)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Proje adı').pack(anchor='w')
        names = ttk.Combobox(frame, values=tuple(sorted(profiles)), width=36)
        names.pack(fill='x', pady=(2,10))
        ttk.Label(frame, text='Özel adlar ve teknik terimler').pack(anchor='w')
        terms = tk.Text(frame, width=36, height=6, wrap='word')
        terms.pack(fill='both', expand=True, pady=(2,5))
        terms.insert('1.0', self.vocabulary.get())
        ttk.Label(frame, text='Bir terimi her satıra yazın veya virgülle ayırın.').pack(anchor='w')
        notice = tk.StringVar(master=win)
        ttk.Label(frame, textvariable=notice, wraplength=340).pack(anchor='w', pady=(3,4))

        def load_terms(_=None):
            terms.delete('1.0', 'end')
            terms.insert('1.0', profiles.get(names.get(), ''))
            notice.set('')

        def save_profile():
            nonlocal profiles
            name = names.get().strip()
            try:
                profiles = save_vocabulary_profile(self.home, name, terms.get('1.0','end-1c'))
            except (ValueError, OSError) as exc:
                notice.set(str(exc))
                return
            names.configure(values=tuple(sorted(profiles)))
            names.set(name)
            load_terms()
            notice.set('Profil kaydedildi.')

        def use_profile():
            name = names.get().strip()
            if name not in profiles:
                notice.set('Önce kaydedilmiş bir profil seçin.')
                return
            if terms.get('1.0','end-1c').strip() != profiles[name]:
                notice.set('Değişiklikleri önce kaydedin.')
                return
            self.vocabulary.set(profiles[name])
            if self.save_workspace():
                self.status.set(f'Terim profili etkin · {name}')
            win.destroy()

        names.bind('<<ComboboxSelected>>', load_terms)
        footer = ttk.Frame(frame)
        footer.pack(fill='x')
        ttk.Button(footer, text='Kaydet', command=save_profile).pack(side='left')
        ttk.Button(footer, text='Analizde kullan', command=use_profile).pack(side='right')
        win.bind('<Escape>', lambda _: win.destroy())
        win.grab_set()
        names.focus_set()
        return win

    def copy_text(self):
        w = list(self.views.values())[self.tabs.index('current')]
        self.root.clipboard_clear(); self.root.clipboard_append(w.get('1.0', 'end-1c'))
        self.status.set('Metin panoya kopyalandı.')

    def record_meeting(self):
        if self.job:
            return None
        panel = open_recorder(self, self.capture_area)
        if panel is not None:
            self.analysis_area.pack_forget()
        return panel

    def restore_analysis_controls(self):
        self.analysis_area.pack(fill='x', after=self.capture_area)

    def show_memory(self):
        if not self.job: return open_memory(self)

    def add(self, paths):
        selection = self.selected_queue_paths()
        for p in paths:
            p = Path(p).resolve()
            if p not in self.paths:
                self.paths.append(p)
        self.refresh_queue(selection)
        return self.save_workspace()
    def add_files(self): self.add(filedialog.askopenfilenames(filetypes=[('Ses ve video', ' '.join('*'+x for x in sorted(MEDIA))), ('Tüm dosyalar','*')]))
    def add_folder(self):
        p = filedialog.askdirectory()
        if p: self.add([p])
    def remove(self):
        if not self.job:
            self.discard_queue_items(set(self.selected_queue_paths()))

    def start_selected(self):
        selected = self.selected_queue_paths()
        if selected:
            self.start(selected)
    def archive_path(self):
        selected = self.archive.curselection()
        return self.reports[selected[0]] if selected else None

    def refresh(self, select=None):
        self.archive_entries = [
            (path, archive_title(path))
            for path in report_index(self.home, trashed=self.in_trash)
        ]
        self.filter_archive(select, reload_report=True)

    def toggle_sidebar(self):
        panes = self.workspace_panes
        if str(self.sidebar) in map(str, panes.panes()):
            self.sidebar_width = max(self.sidebar_minimum, self.sidebar.winfo_width())
            panes.forget(self.sidebar)
            self.sidebar_button.configure(text='Arşivi göster')
            self.sidebar_button.focus_set()
        else:
            panes.add(self.sidebar, before=self.body, width=self.sidebar_width,
                      minsize=self.sidebar_minimum, stretch='never')
            self.sidebar_button.configure(text='Arşivi gizle')
            self.archive.focus_set()
        return 'break'

    def filter_archive(self, select=None, *, reload_report=False):
        previous = select or self.archive_path()
        def searchable(text):
            return text.casefold().replace('\u0307', '').replace('ı', 'i')
        query = searchable(self.filter.get().strip())
        matches = [(path, title) for path, title in self.archive_entries
                   if query in searchable(title) or query in searchable(path.name)]
        self.reports = [path for path, _ in matches]
        self.archive_count.set(f'{len(matches)} / {len(self.archive_entries)}' if query else f'{len(matches)} kayıt')
        self.archive.delete(0, 'end')
        if matches:
            self.archive.insert('end', *(title for _, title in matches))
        if previous in self.reports:
            index = self.reports.index(previous)
            self.archive.selection_set(index)
            self.archive.see(index)
        if reload_report or previous not in self.reports:
            self.show_report()

    def toggle_trash(self, select=None):
        self.in_trash = not self.in_trash
        self.archive_heading.set('Çöp kutusu' if self.in_trash else 'Kayıt arşivi')
        self.trash_button.configure(text='Arşive dön' if self.in_trash else 'Çöp kutusu')
        self.remove_button.configure(text='Geri yükle' if self.in_trash else 'Çöpe taşı')
        self.archive.selection_clear(0, 'end')
        if self.filter.get():
            self.filter.set('')
        self.refresh(select)
        self.tabs.select(0)

    def rename_report(self):
        path = self.archive_path()
        if not path or self.in_trash or self.job:
            return
        value = simpledialog.askstring('Başlığı değiştir', 'Arşivde görünecek başlık',
                                       initialvalue=archive_title(path), parent=self.root)
        if value is None:
            return
        try:
            set_title(self.home, path, value)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Başlığı değiştir', str(exc), parent=self.root)
            return
        if self.filter.get():
            self.filter.set('')
        self.refresh(path)
        self.status.set('Arşiv başlığı güncellendi.')

    def remove_report(self):
        path = self.archive_path()
        if not path or self.job:
            return
        if self.in_trash:
            try:
                restored = restore(self.home, path)
            except (OSError, ValueError) as exc:
                messagebox.showerror('Geri yükle', str(exc), parent=self.root)
                return
            self.toggle_trash(restored)
            self.status.set('Rapor arşive geri yüklendi.')
            return
        confirmed = messagebox.askyesno('Çöpe taşı',
                                       f'“{archive_title(path)}” raporu arşivden kaldırılsın mı? '
                                       'Çöp kutusundan geri yükleyebilirsiniz. Kaynak ses ve video dosyaları yerinde kalır.',
                                       parent=self.root)
        if not confirmed:
            return
        self.stop_player()
        try:
            move_to_trash(self.home, path)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Çöpe taşı', str(exc), parent=self.root)
            return
        self.refresh()
        self.status.set('Rapor çöp kutusuna taşındı.')
    def replace(self, name, value):
        w = self.views[name]
        self.clear_review_text(w)
        for line in value.splitlines(keepends=True):
            if name in ('Tek bakışta', 'Tam özet'):
                if line.startswith('# '): w.insert('end', line[2:].replace('**', ''), 'title')
                elif line.startswith('##'): w.insert('end', line.lstrip('# ').replace('**', ''), 'heading')
                elif line.startswith('- '): w.insert('end', '• ' + line[2:].replace('**', ''), 'bullet')
                else: w.insert('end', line.replace('**', ''))
            else: w.insert('end', line)
        w.configure(state='disabled')

    def clear_review_text(self, widget):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        source_tags = [tag for tag in widget.tag_names() if tag.startswith('source:')]
        if source_tags:
            widget.tag_delete(*source_tags)

    def replace_notes(self, name, report):
        from .recall import recall_overview, RECALL_ORDER, RECALL_LABELS
        w = self.views[name]
        preview = name == 'Tek bakışta'
        self.clear_review_text(w)
        w.insert('end', NOTE_WARNINGS.get(report['mode'], NOTE_WARNINGS['extractive']) + '\n', 'report-note')
        sections=recall_overview(report['sections'],[row for row,_ in self.citations.values()]) if preview else report['sections']
        if preview:
            w.insert('end','Hatırlama kartları · tüm kayıttaki kaynaklı notlardan seçim\n','title')
        if preview:
            sections['_main_idea']=recall_overview({'topics':report.get('main_idea',[])},[row for row,_ in self.citations.values()],limit=3)['topics']
        order=(('_main_idea',)+RECALL_ORDER if sections.get('_main_idea') else RECALL_ORDER) if preview else REPORT_ORDER
        labels=dict(RECALL_LABELS,_main_idea='Ana fikir · seçili kaynaklardan yerel AI sentezi')
        for section in order:
            items = sections.get(section, [])
            if not items:
                if preview:
                    w.insert('end', RECALL_LABELS[section] + '\n', 'heading')
                    w.insert('end','Kaynaklı not bulunamadı.\n','report-note')
                continue
            w.insert('end', (labels[section] if preview else LABELS[section]) + '\n', 'heading')
            for note in items:
                if report['mode'] != 'extractive':
                    w.insert('end', note['title'] + '\n', 'bullet')
                w.insert('end', note['text'] + '\n', 'bullet')
                if section == 'actions':
                    owner = note.get('owner') or 'Belirtilmedi'
                    due = note.get('due') or 'Belirtilmedi'
                    w.insert('end', f'Sorumlu {owner} · Tarih {due}\n', ('bullet', 'report-note'))
                for ident in note['refs']:
                    if ident not in self.citations:
                        continue
                    row, source = self.citations[ident]
                    action = 'Kaynağı dinle' if source else 'Metne git'
                    time = stamp(row['start'])[:8]
                    if self.batch_review and source:
                        time += f' · {Path(source).name}'
                    w.insert('end', f'{action} {time}   ', ('source-link', f'source:{ident}'))
                w.insert('end', '\n')
        w.configure(state='disabled')

    def click_citation(self, event):
        index = event.widget.index(f'@{event.x},{event.y}')
        for tag in event.widget.tag_names(index):
            if tag.startswith('source:'):
                self.open_citation(tag.removeprefix('source:'))
                return 'break'

    def show_citations(self):
        if self.job or not self.citations:
            return None
        window = tk.Toplevel(self.root)
        window.title('Kaynak bölümleri')
        window.transient(self.root)
        window.geometry('620x390')
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Zaman ve konuşmacıya göre kaynak seçin').pack(anchor='w')
        body = ttk.Frame(frame)
        body.pack(fill='both', expand=True, pady=8)
        palette = DARK if self.dark else {}
        items = tk.Listbox(body, exportselection=False, bg=palette.get(WHITE, WHITE),
                           fg=palette.get(INK, INK), selectbackground=palette.get(SELECT, SELECT),
                           selectforeground=palette.get(INK, INK))
        scrollbar = ttk.Scrollbar(body, orient='vertical', command=items.yview)
        items.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        items.pack(side='left', fill='both', expand=True)
        references = tuple(self.citations)
        labels = []
        for ident in references:
            row, _ = self.citations[ident]
            time = stamp(row['start'])[:8]
            text = ' '.join(row.get('text', '').split())[:160]
            labels.append(f"{time}  ·  {row.get('speaker', '')}  ·  {text}")
        items.insert('end', *labels)

        def open_selected(event=None):
            selection = items.curselection()
            if selection:
                ident = references[selection[0]]
                window.destroy()
                self.open_citation(ident)
            return 'break'

        ttk.Button(frame, text='Kaynağı aç', command=open_selected).pack(anchor='e')
        items.bind('<Return>', open_selected)
        items.bind('<Double-Button-1>', open_selected)
        window.bind('<Escape>', lambda _: window.destroy())
        window.update_idletasks()
        window.grab_set()
        items.selection_set(0)
        items.activate(0)
        items.focus_set()
        return window

    def open_citation(self, ident):
        if self.job or ident not in self.citations:
            return None
        row, source = self.citations[ident]
        if not self.batch_review:
            return self.timeline(focus_id=ident, autoplay=bool(source))
        if source:
            prefix = ident.partition('-')[0] + '-'
            try:
                verify_playback_source(source, self.batch_source_signatures.get(prefix))
            except (OSError, ValueError) as error:
                messagebox.showinfo('Ses oynatıcı', str(error), parent=self.root)
            else:
                self.play(source, row['start'], max(.1, row['end']-row['start']),audio_index=self.batch_audio_indices.get(prefix,0))
        self.tabs.select(2)
        w = self.views['Transkript']
        if w.tag_ranges(f'source:{ident}'):
            w.see(f'source:{ident}.first')
        return None

    def show_decisions(self):
        if not self.selected or self.job:
            return
        self.tabs.select(1)
        w = self.views['Tam özet']
        ranges = w.tag_ranges('heading')
        for first, last in zip(ranges[::2], ranges[1::2]):
            if w.get(first, last).strip() == LABELS['decisions']:
                w.see(first)
                break

    def show_report(self, _=None):
        self.batch_source_signatures = {}
        self.batch_audio_indices = {}
        path = self.archive_path()
        next_selected = None if self.in_trash else path
        if next_selected != self.selected:
            self.stop_player()
            self.close_recording_player()
            self.playback_start.set('00:00:00')
        self.selected = next_selected
        self.playback_available = False
        self.playback_panel.pack_forget()
        self.playback_button.configure(state='disabled')
        self.remove_button.configure(state='normal' if path else 'disabled')
        self.rename_button.configure(state='normal' if self.selected else 'disabled')
        self.report_button.configure(state='normal' if self.selected else 'disabled')
        for button in self.review_buttons.values():
            button.configure(state='disabled')
        self.report_meta.set('')
        self.candidate_strip.pack_forget()
        self.citations = {}
        self.refresh_inspector()
        self.batch_review = False
        if not self.selected:
            self.title.set('Kayıt ayrıntıları')
            for name in TABS:
                self.replace(name, '')
            if self.in_trash:
                self.replace('Tek bakışta', 'Çöp kutusu boş.' if not self.reports else 'Arşive almak istediğiniz raporu seçip Geri yükle’ye basın.')
            else:
                self.replace('Tek bakışta', '# Kayıt seçin\n\nRaporu açmak için arşivden bir kayıt seçin. Yeni bir kayıt için dosya ekleyin veya Toplantı kaydı’nı kullanın.')
            return
        self.title.set(archive_title(self.selected))
        try:
            if recover_report(self.selected):
                self.status.set('Yarım kalan rapor yazımı geri alındı')
        except (OSError, ValueError) as error:
            self.selected = None
            self.report_button.configure(state='disabled')
            self.rename_button.configure(state='disabled')
            self.remove_button.configure(state='disabled')
            for name in TABS:
                self.replace(name, '')
            self.replace('Tek bakışta', str(error))
            return
        data_path = self.selected/'transcript.json'
        self.batch_review = not data_path.is_file()
        if not self.batch_review:
            for button in self.review_buttons.values():
                button.configure(state='normal')
        if self.batch_review:
            data_path = self.selected/'batch-transcript.json'
        data = {}
        try:
            data = load(data_path)
            if self.batch_review:
                data=dict(data,sources=[resolve_source(self.selected.parent,item) for item in data.get('sources',[])])
            else:
                data=resolve_source(self.selected.parent,data)
            self.citations = citation_sources(data)
            self.batch_source_signatures = {
                item['prefix']: item.get('source_signature') for item in data.get('sources', [])
            }
            self.batch_audio_indices={item['prefix']: track_index(item) for item in data.get('sources', [])}
        except (OSError, ValueError, TypeError, KeyError):
            pass
        try:
            note_data = load(self.selected/'notes.json')
        except (OSError, ValueError):
            note_data = None
        if isinstance(data, dict) and isinstance(data.get('rows'), list):
            self.report_meta.set(report_metadata(data, note_data if isinstance(note_data, dict) else {}, self.batch_review))
            if isinstance(note_data, dict) and isinstance(note_data.get('sections'), dict):
                decisions, tasks = report_candidate_counts(data, note_data)
                self.decision_button.configure(text=f'{decisions} karar adayı',
                                               state='normal' if decisions else 'disabled')
                self.task_summary_button.configure(text=f'{tasks} görev adayı',
                                                   state='normal' if tasks else 'disabled')
                self.candidate_strip.pack(fill='x',padx=12,pady=(4,0),before=self.report_content)
        for name, file in TABS.items():
            if name == 'Transkript' and self.citations:
                continue
            p = self.selected/file
            if name == 'Transkript' and not p.exists(): p = self.selected/'batch-transcript.json'
            try:
                if name != 'Transkript' and note_data:
                    try:
                        self.replace_notes(name, note_data)
                        continue
                    except (ValueError, TypeError, AttributeError, KeyError):
                        pass
                value = p.read_text(encoding='utf-8')
                if p.suffix == '.json':
                    value = '\n'.join(f'[{stamp(r["start"])}] {r["speaker"]}: {r["text"]}' for r in json.loads(value)['rows'])
                self.replace(name, value)
            except (OSError, ValueError, KeyError): self.replace(name, 'Bu raporda bu görünüm bulunmuyor.')
        self.color_transcript()
        self.tabs.select(0)
        self.refresh_inspector()
        self.configure_recording_player(data)

    def layout_inspector(self,event=None):
        if event is not None and event.widget is not self.report_content:
            return
        scale=max(1.0,self.root.winfo_fpixels('1i')/96)
        visible=(bool(self.inspector_ids) and self.report_content.winfo_width() >= 780*scale
                 and self.report_content.winfo_height() >= 345*scale)
        mapped=bool(self.inspector.winfo_manager())
        if visible and not mapped:
            self.inspector.configure(width=round(230*scale))
            self.inspector_preview.configure(wraplength=round(190*scale))
            self.inspector.pack(side='right',fill='y',padx=(10,0),before=self.tabs)
        elif mapped and not visible:
            self.inspector.pack_forget()

    def refresh_inspector(self):
        self.inspector_ids=tuple(self.citations)
        self.inspector_query.set('')
        self.inspector_speaker.set('Tümü')
        speakers=sorted({str(row.get('speaker') or 'UNKNOWN') for row,_ in self.citations.values()},
                        key=str.casefold)
        self.inspector_speaker_control.configure(values=('Tümü',*speakers))
        self.inspector_all.configure(state='normal' if self.inspector_ids else 'disabled')
        self.filter_inspector()
        self.layout_inspector()

    def filter_inspector(self,event=None):
        speaker=self.inspector_speaker.get()
        self.inspector_matches=filter_citation_ids(self.citations,self.inspector_query.get(),
                                                  None if speaker=='Tümü' else speaker)
        self.inspector_page=0
        count=len(self.inspector_ids)
        self.inspector_count.set(f'{count} kaynak bölümü' if len(self.inspector_matches)==count
                                 else f'{len(self.inspector_matches)} / {count} kaynak')
        self.render_inspector_page()
        return 'break'

    def render_inspector_page(self):
        size=80
        total=len(self.inspector_matches)
        self.inspector_page=max(0,min(self.inspector_page,max(0,(total-1)//size)))
        start=self.inspector_page*size
        self.inspector_visible_ids=self.inspector_matches[start:start+size]
        self.inspector_sources.delete(0,'end')
        for ident in self.inspector_visible_ids:
            row,_=self.citations[ident]
            self.inspector_sources.insert('end',f"{stamp(row['start'])[:8]}  ·  {row.get('speaker') or 'UNKNOWN'}")
        self.inspector_range.set(f'{start+1}–{start+len(self.inspector_visible_ids)} / {total}' if total else '0 / 0')
        self.inspector_previous.configure(state='normal' if start else 'disabled')
        self.inspector_next.configure(state='normal' if start+size<total else 'disabled')
        self.inspector_excerpt.set('Bir kaynak seçin.' if total else 'Eşleşen kaynak yok.')
        self.inspector_open.configure(state='disabled')

    def turn_inspector_page(self,delta):
        self.inspector_page+=delta
        self.render_inspector_page()

    def select_inspector_source(self,event=None):
        choice=self.inspector_sources.curselection()
        if not choice or choice[0]>=len(self.inspector_visible_ids):
            self.inspector_open.configure(state='disabled')
            self.inspector_excerpt.set('Bir kaynak seçin.' if self.inspector_visible_ids else 'Eşleşen kaynak yok.')
            return
        row,_=self.citations[self.inspector_visible_ids[choice[0]]]
        self.inspector_excerpt.set(' '.join(str(row.get('text') or '').split())[:100])
        self.inspector_open.configure(state='normal')

    def open_inspector_source(self,event=None):
        choice=self.inspector_sources.curselection()
        if choice and choice[0]<len(self.inspector_visible_ids):
            self.open_citation(self.inspector_visible_ids[choice[0]])
        return 'break'

    def configure_recording_player(self, data):
        if not self.selected or not isinstance(data, dict):
            return
        if self.batch_review:
            if not any(source for _, source in self.citations.values()):
                return
        elif not data.get('source'):
            # Text-only reports have nothing to play; keep the report area available.
            return
        self.playback_available = True
        self.layout_recording_player()
        self.playback_button.configure(state='disabled')
        self.playback_entry.configure(state='disabled')
        if self.batch_review:
            self.playback_source_hint.set('Toplu rapor · Ses / hız → Kaynak bölümleri')
            return
        try:
            _, ordinal = recording_playback_source(data)
        except (OSError, ValueError) as exc:
            self.playback_source_hint.set(str(exc))
            return
        self.playback_button.configure(state='normal')
        self.playback_entry.configure(state='normal')
        verified = 'Kaynak doğrulandı' if data.get('source_signature') is not None else 'Eski kayıt · kaynak kimliği doğrulanmadı'
        self.playback_source_hint.set(f'{verified} · İz {ordinal+1}')

    def layout_recording_player(self,event=None):
        if event is not None and event.widget is not self.report_card:
            return
        scale = max(1.0,self.root.winfo_fpixels('1i')/96)
        inline = (self.playback_available and not self.report_search.winfo_manager()
                  and self.report_card.winfo_height() >= 420*scale)
        visible = bool(self.playback_panel.winfo_manager())
        if inline and not visible:
            self.playback_panel.pack(side='bottom',fill='x',padx=10,pady=(0,6),before=self.report_content)
        elif visible and not inline:
            self.playback_panel.pack_forget()

    def close_recording_player(self):
        window = self.playback_window
        self.playback_window = None
        if window is not None and window.winfo_exists():
            window.destroy()

    def open_recording_player(self):
        if self.job or self.recording_session is not None:
            return None
        if not self.playback_available:
            messagebox.showinfo('Ses oynatıcı','Bu raporda oynatılabilir kaynak bulunmuyor.',parent=self.root)
            return None
        if self.playback_panel.winfo_ismapped() and not self.batch_review:
            self.playback_entry.focus_set()
            return None
        if self.playback_window is not None and self.playback_window.winfo_exists():
            self.playback_window.lift()
            return self.playback_window
        win = self.playback_window = tk.Toplevel(self.root)
        win.title('SonaLore · Ses oynatıcı')
        win.transient(self.root)
        frame = ttk.Frame(win,padding=14); frame.pack(fill='both',expand=True)
        ttk.Label(frame,textvariable=self.playback_source_hint,wraplength=360).pack(anchor='w')
        row=ttk.Frame(frame); row.pack(fill='x',pady=(8,4))
        ttk.Label(row,text='Başlangıç').pack(side='left')
        entry=ttk.Entry(row,textvariable=self.playback_start,width=10)
        entry.pack(side='left',padx=5)
        button=ttk.Button(row,text='Dinle',style='WorkspacePrimary.TButton',command=self.play_selected_recording)
        button.pack(side='left')
        if self.playback_button.instate(['disabled']):
            entry.configure(state='disabled'); button.configure(state='disabled')
        else:
            entry.bind('<Return>',lambda _:self.play_selected_recording())
        ttk.Button(row,text='Durdur',command=self.stop_player).pack(side='left',padx=5)
        settings=ttk.Frame(frame); settings.pack(fill='x',pady=4)
        ttk.Label(settings,text='Sonraki oynatma · Hız').pack(side='left')
        ttk.Combobox(settings,textvariable=self.play_speed,values=('0.75','1.0','1.25','1.5','2.0'),
                     state='readonly',width=5).pack(side='left',padx=4)
        ttk.Label(settings,text='Ses').pack(side='left')
        ttk.Scale(settings,from_=0,to=100,variable=self.play_volume,length=75).pack(side='left',padx=4)
        ttk.Label(frame,textvariable=self.playback_state,wraplength=360).pack(anchor='w',pady=4)
        self.playback_visual.attach(frame)
        ttk.Button(frame,text='Kaynak bölümleri',command=self.show_citations).pack(anchor='w')
        def close():
            self.stop_player()
            self.close_recording_player()
        win.protocol('WM_DELETE_WINDOW',close)
        return win

    def play_selected_recording(self):
        if self.job or self.recording_session is not None or not self.selected or self.batch_review:
            return
        data = self.selected_data()
        if data is None:
            return
        try:
            source, ordinal = recording_playback_source(data)
            start = playback_start(self.playback_start.get(), data.get('duration'))
        except (OSError, ValueError) as exc:
            self.playback_source_hint.set(str(exc))
            messagebox.showinfo('Ses oynatıcı',str(exc),parent=self.root)
            return
        self.play(source, start, audio_index=ordinal)

    def show_quality(self):
        data = self.selected_data()
        if data is not None:
            return quality_dialog(self, data)

    def open_isolation(self):
        if self.job: return
        root=Path(__file__).resolve().parents[1]
        if not isolation_ready(self.home):
            if messagebox.askyesno('Deneysel ses izolasyonu','İki sesin örtüştüğü kısa bölümleri ayırmak için bağımsız CPU ortamı ve yaklaşık 113 MB model hazırlanacak. PyTorch CPU ve bağımlılıkları ayrıca birkaç GB disk alanı kullanabilir; en az 4 GiB boş alan gerekir. Bu özellik isteğe bağlıdır. Model İngilizce seslerle eğitilmiştir. Dört kontrollü Türkçe test karışımının üçünde kalite düştü; bu deneysel özellik yanlış ayrım üretebilir. Kurulum başlatılsın mı?',parent=self.root):
                self.spawn([sys.executable,'-u','-m','sonalore.isolation','prepare',str(self.home)],cwd=root,kind='isolation-setup')
            return
        data=self.selected_data()
        if data is None: return
        source=Path(data.get('source') or '')
        try:
            verify_playback_source(source,data.get('source_signature'))
            ordinal=track_index(data)
        except (OSError,ValueError) as error:
            messagebox.showinfo('Ses izolasyonu',str(error),parent=self.root); return
        if not source.is_file():
            messagebox.showinfo('Ses izolasyonu','Orijinal ses dosyası bulunamadı.',parent=self.root); return
        directory=self.selected
        window=tk.Toplevel(self.root); window.title('SonaLore · Deneysel ses izolasyonu'); window.transient(self.root)
        panel=ttk.Frame(window,padding=18); panel.pack(fill='both',expand=True)
        ttk.Label(panel,text='İki sesi ayır',font=(self.family,18,'bold')).pack(anchor='w')
        ttk.Label(panel,text='İki kişinin üst üste konuştuğu 1–12 saniyelik bölümü seç. İki anonim ses dosyası üretilir; dört kontrollü Türkçe test karışımının üçünde kalite düştü. Sonucu orijinal kayıtla karşılaştırın. Kimlik veya kusursuz ayrım garantisi yoktur.',wraplength=430).pack(anchor='w',pady=(5,10))
        windows=overlap_windows(data.get('speaker_turns') or [], data.get('duration') or 0)
        start=tk.StringVar(master=window,value='0'); end=tk.StringVar(master=window,value='8')
        if windows:
            ttk.Label(panel,text='Tespit edilen üst üste konuşmalar').pack(anchor='w')
            choices=ttk.Combobox(panel,state='readonly',values=[f'{stamp(x["start"])[:8]}–{stamp(x["end"])[:8]} · {len(x["speakers"])} etiket' for x in windows])
            choices.pack(fill='x',pady=(0,8))
            def choose_overlap(event=None):
                index=choices.current()
                if index<0: return
                selected=windows[index]
                start.set(str(selected['start'])); end.set(str(selected['end']))
            choices.bind('<<ComboboxSelected>>',choose_overlap)
            choices.current(0); choose_overlap()
        else:
            ttk.Label(panel,text='Otomatik örtüşme aralığı bulunamadı. İstersen elle bir zaman aralığı seç.',wraplength=430).pack(anchor='w',pady=(0,8))
        for label,var in [('Başlangıç (saniye)',start),('Bitiş (saniye)',end)]:
            ttk.Label(panel,text=label).pack(anchor='w'); ttk.Entry(panel,textvariable=var).pack(fill='x',pady=(0,7))
        def begin():
            try: first,last=isolation_interval(start.get().replace(',','.'),end.get().replace(',','.'))
            except ValueError as exc: messagebox.showinfo('Ses izolasyonu',str(exc),parent=window); return
            folder=directory/'isolation'
            try: folder.mkdir(exist_ok=True)
            except OSError as exc: messagebox.showerror('Ses izolasyonu',str(exc),parent=window); return
            import uuid
            self.isolation_result=folder/('bolum-'+uuid.uuid4().hex[:12])
            window.destroy()
            self.spawn([str(isolation_python(self.home)),'-u','-m','sonalore.isolation','run',str(self.home),str(source.resolve()),str(first),str(last),str(self.isolation_result),'--audio-index',str(ordinal)],cwd=root,kind='isolation')
        ttk.Button(panel,text='İki ayrı ses oluştur',command=begin).pack(anchor='e',pady=(8,0))
        window.grab_set()

    def finish_isolation(self):
        folder=self.isolation_result
        if not (folder/'kanal-1.wav').is_file() or not (folder/'kanal-2.wav').is_file(): return
        window=tk.Toplevel(self.root); window.title('SonaLore · Ayrı sesler'); window.transient(self.root)
        frame=ttk.Frame(window,padding=18); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Deneysel iki ayrı ses',font=(self.family,17,'bold')).pack(anchor='w')
        ttk.Label(frame,text='Kanalların konuşmacı kimliği doğrulanmadı; orijinal kayıt değişmedi.',wraplength=430).pack(anchor='w',pady=8)
        for i in (1,2):
            ttk.Button(frame,text=f'Kanal {i} dinle',command=lambda n=i:self.play(folder/f'kanal-{n}.wav')).pack(fill='x',pady=4)
        ttk.Button(frame,text='Sesi durdur',command=self.stop_player).pack(fill='x',pady=4)
        ttk.Button(frame,text='Kapat',command=lambda:(self.stop_player(),window.destroy())).pack(anchor='e')
        window.protocol('WM_DELETE_WINDOW',lambda:(self.stop_player(),window.destroy()))

    def open_translation(self):
        if self.job: return
        data=self.selected_data()
        if data is None: return
        model=self.llm.get().strip() or data.get('llm')
        if not model:
            messagebox.showinfo('Yerel AI gerekli','Önce Ayarlar → Özet modeli hazırla ile yerel model seç.',parent=self.root); return
        try: local_model_name(model)
        except ValueError as exc: messagebox.showerror('Çeviri',str(exc),parent=self.root); return
        directory=self.selected
        w=tk.Toplevel(self.root); w.title('SonaLore · Bağlama duyarlı çeviri'); w.transient(self.root)
        frame=ttk.Frame(w,padding=18); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Kaydı çevir',font=(self.family,18,'bold')).pack(anchor='w')
        source=data.get('language','auto')
        if source not in TRANSLATION_LANG: source='auto'
        targets=[c for c in TRANSLATION_LANG if c!=source]
        ttk.Label(frame,text='Hedef dil').pack(anchor='w',pady=(8,0))
        language=ttk.Combobox(frame,state='readonly',values=[TRANSLATION_LANG[c] for c in targets]); language.pack(fill='x'); language.current(0)
        ttk.Label(frame,text='Konu / terminoloji (isteğe bağlı)').pack(anchor='w',pady=(8,0))
        domain=ttk.Entry(frame); domain.pack(fill='x')
        ttk.Label(frame,text='Hatırlanan terimler · kaynak = hedef (bir satıra bir terim)').pack(anchor='w',pady=(8,0))
        glossary=tk.Text(frame,height=7,width=54); glossary.pack(fill='both',expand=True)
        def refill(event=None):
            try: value=read_glossary(self.home,source,targets[language.current()])
            except (OSError,ValueError,TypeError) as exc:
                messagebox.showerror('Terimler',str(exc),parent=w); return
            glossary.delete('1.0','end'); glossary.insert('1.0',value)
        language.bind('<<ComboboxSelected>>',refill); refill()
        def begin():
            target=targets[language.current()]; value=glossary.get('1.0','end-1c'); context=domain.get().strip()
            try:
                if len(context)>300: raise ValueError('Konu açıklaması çok uzun.')
                remember_glossary(self.home,source,target,value)
                self.template_temp=tempfile.TemporaryDirectory(prefix='sonalore-translate-')
                temp=Path(self.template_temp.name); self.template_result=temp/'result.json'; self.template_directory=directory.resolve()
                settings=temp/'settings.json'; save(settings,dict(domain=context,glossary=value))
                args=[sys.executable,'-u','-m','sonalore','translate-recording',str(directory),source,target,str(settings),str(self.template_result),'--llm',model,'--out',str(self.home/'reports'),'--cache',str(self.home/'cache')]
            except (OSError,ValueError,TypeError) as exc:
                messagebox.showerror('Çeviri',str(exc),parent=w); return
            w.destroy(); self.spawn(args,cwd=self.home,kind='translation')
        ttk.Button(frame,text='Çevir ve aç',command=begin).pack(anchor='e',pady=(12,0))
        w.grab_set()
        return w

    def start_ai_template(self, profile):
        if self.job: return
        if profile not in PROFILES: return
        if not self.selected:
            messagebox.showinfo('AI raporu','Önce arşivden bir rapor seçin.',parent=self.root); return
        directory=self.selected
        try:
            source=directory/'transcript.json'
            if not source.is_file(): source=directory/'batch-transcript.json'
            data=load(source)
            model=self.llm.get().strip() or data.get('llm')
            if not model:
                messagebox.showinfo('Yerel AI gerekli','Ayarlar → Özet modeli hazırla ile yerel Ollama modelini seçin. Rapor görünümleri AI olmadan da açılabilir.',parent=self.root); return
            local_model_name(model)
            self.template_temp=tempfile.TemporaryDirectory(prefix='sonalore-template-')
            self.template_result=Path(self.template_temp.name)/'result.json'
            self.template_directory=directory.resolve()
            args=[sys.executable,'-u','-m','sonalore','template-ai',str(directory),profile,str(self.template_result),'--llm',model,
                  '--cache',str(self.home/'cache'),'--out',str(self.home/'reports'),'--report-language',data.get('report_language','Turkish')]
            self.spawn(args,cwd=self.home,kind='template')
        except (OSError,ValueError,KeyError,TypeError) as exc:
            messagebox.showerror('AI raporu',str(exc),parent=self.root)

    def finish_ai_template(self, code):
        try:
            if code==0:
                path=Path(load(self.template_result)['path']).resolve()
                if path.parent!=self.template_directory or not path.name.startswith('translation-' if self.kind=='translation' else 'report-ai-') or path.suffix!='.html' or not path.is_file():
                    raise ValueError('Üretilen rapor bulunamadı.')
                webbrowser.open(path.as_uri())
        except (OSError,ValueError,KeyError,TypeError) as exc:
            messagebox.showerror('AI raporu',str(exc),parent=self.root)
        finally:
            self.template_temp.cleanup()

    def open_template(self, profile):
        if self.job: return
        if not self.selected:
            messagebox.showinfo('Rapor şablonları','Önce arşivden bir rapor seçin.',parent=self.root); return
        try:
            path = template_report(self.selected,archive_title(self.selected),profile)
            webbrowser.open(path.resolve().as_uri())
            return path
        except (OSError,ValueError,KeyError,TypeError) as exc:
            messagebox.showerror('Rapor şablonları',str(exc),parent=self.root)

    def export_report(self, filename):
        if not self.selected or self.job:
            return
        source = self.selected/filename
        is_tasks = filename == 'gorevler.csv'
        if not (self.selected/'notes.json' if is_tasks else source).is_file():
            messagebox.showinfo('Dışa aktar', 'Bu çıktı seçili raporda bulunmuyor.', parent=self.root)
            return
        suffix = source.suffix
        result = filedialog.asksaveasfilename(
            parent=self.root, title='Rapor çıktısını kaydet',
            defaultextension=suffix, initialfile=filename,
            filetypes=[(suffix[1:].upper(), f'*{suffix}')],
        )
        if not result:
            return
        try:
            content = tasks_csv(self.selected) if is_tasks else source.read_text(encoding='utf-8')
            if is_tasks:
                content = content.replace('\r\n', '\n')
            write(Path(result), content)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            messagebox.showerror('Dışa aktar', str(error), parent=self.root)
            return
        self.status.set(f'{suffix[1:].upper()} dışa aktarıldı')

    def show_report_history(self):
        if not self.selected or self.job:
            return
        directory = self.selected
        history = directory/REVISION_DIRECTORY
        try:
            revisions = list_report_revisions(directory)
        except OSError as error:
            messagebox.showerror('Rapor sürümleri', str(error), parent=self.root)
            return
        if not revisions:
            messagebox.showinfo('Rapor sürümleri', 'Bu raporun önceki sürümü yok.', parent=self.root)
            return
        window = tk.Toplevel(self.root)
        window.title('SonaLore · Rapor sürümleri')
        window.transient(self.root)
        frame = ttk.Frame(window, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Rapor geçmişi', font=(self.family, 18, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='Önceki sürümü aç veya geri yükle. Güncel rapor silinmez.',
                  wraplength=510).pack(anchor='w', pady=(3, 12))
        items = tk.Listbox(frame, width=56, height=min(8, len(revisions)), exportselection=False)
        for item in revisions:
            timestamp = item['name'].partition('-')[0]
            try:
                label = datetime.strptime(timestamp, '%Y%m%dT%H%M%S%fZ').strftime('%d.%m.%Y %H:%M:%S UTC')
            except ValueError:
                label = timestamp
            items.insert('end', label + ('  ·  Geri yüklenebilir' if item['complete'] else '  ·  Eksik sürüm'))
        items.pack(fill='both', expand=True)
        description = tk.StringVar(master=window)
        ttk.Label(frame, textvariable=description, wraplength=510, justify='left').pack(anchor='w', pady=(10, 2))

        def selected_item():
            selected = items.curselection()
            return revisions[selected[0]] if selected else None

        def open_previous(event=None):
            item = selected_item()
            if item and not history.is_symlink():
                path = history/item['name']/'report.html'
                if not path.parent.is_symlink() and not path.is_symlink() and path.is_file():
                    webbrowser.open(path.resolve().as_uri())

        def restore_previous():
            item = selected_item()
            if not item or not item['complete'] or self.job:
                return
            if not messagebox.askyesno('Rapor sürümünü geri yükle',
                                       'Seçili sürüm etkinleşecek. Güncel rapor sürüm geçmişinde saklanacak.',
                                       parent=window):
                return
            try:
                restore_report_revision(directory, item['name'])
            except (OSError, ValueError) as error:
                messagebox.showerror('Rapor sürümleri', str(error), parent=window)
                return
            window.destroy()
            self.refresh(directory)
            self.status.set('Önceki rapor sürümü geri yüklendi')

        def selection_changed(event=None):
            item = selected_item()
            if not item:
                description.set('')
                restore_button.configure(state='disabled')
                return
            mode = {'ollama':'Yerel AI', 'extractive':'Alıntı notları','mixed':'Yerel AI + alıntılar'}.get(item['mode'], 'Bilinmiyor')
            count = str(item['rows']) if item['rows'] is not None else 'Bilinmiyor'
            description.set(f'Konuşma bölümü: {count} · Özet: {mode}\n' +
                            ('Rapor dosyaları mevcut.' if item['complete'] else 'Eksik sürüm yalnızca görüntülenebilir.'))
            restore_button.configure(state='normal' if item['complete'] else 'disabled')

        controls = ttk.Frame(frame)
        controls.pack(fill='x', pady=(10, 0))
        restore_button = ttk.Button(controls, text='Bu sürümü geri yükle', command=restore_previous)
        restore_button.pack(side='right')
        ttk.Button(controls, text='Önceki raporu aç', command=open_previous).pack(side='right', padx=(0, 6))
        items.bind('<<ListboxSelect>>', selection_changed)
        items.bind('<Return>', open_previous)
        window.bind('<Escape>', lambda _: window.destroy())
        items.selection_set(0)
        selection_changed()
        items.focus_set()
        return window

    def open_report(self):
        if self.selected: webbrowser.open((self.selected/'report.html').resolve().as_uri())
    def open_folder(self):
        p = self.selected or self.home
        if sys.platform == "win32": os.startfile(p)
        else: webbrowser.open(p.resolve().as_uri())

    def show_report_search(self):
        if not self.report_search.winfo_manager():
            # Keep search and report text available even on short Windows displays.
            self.playback_panel.pack_forget()
            before = self.candidate_strip if self.candidate_strip.winfo_manager() else self.report_content
            self.report_search.pack(fill='x', padx=12, pady=(6,0), before=before)
        self.search_entry.focus_set()

    def hide_report_search(self):
        self.report_search.pack_forget()
        self.layout_recording_player()

    def search_text(self):
        w = list(self.views.values())[self.tabs.index('current')]; w.tag_remove('match','1.0','end'); query = self.find.get()
        if not query: return
        pos = '1.0'; first = None
        while (hit := w.search(query, pos, stopindex='end', nocase=True)):
            pos = f'{hit}+{len(query)}c'; w.tag_add('match',hit,pos); first = first or hit
        if first: w.see(first)
    def selected_data(self, *, resolved=True):
        if not self.selected:
            messagebox.showinfo('Kayıt', 'Önce arşivden bir kayıt seçin.'); return None
        try:
            stored = load(self.selected/'transcript.json')
            return resolve_source(self.selected.parent,stored) if resolved else stored
        except (OSError, ValueError):
            messagebox.showinfo('Kayıt', 'Bu işlem için toplu rapor yerine tek bir kayıt seçin.'); return None

    def relink_source(self):
        if self.job or self.recording_session is not None: return None
        data=self.selected_data()
        if data is None: return None
        ident=data.get('recording_id'); expected=data.get('sha256')
        if not ident or not expected:
            messagebox.showinfo('Kaynağı yeniden bağla','Bu eski raporda kalıcı kaynak kimliği yok. Rapor göçü tamamlanana kadar orijinal konumu kullan.',parent=self.root)
            return None
        directory=self.selected
        chosen=filedialog.askopenfilename(parent=self.root,title='Aynı orijinal medya dosyasını seç',
                filetypes=[('Ses ve video',' '.join('*'+x for x in sorted(MEDIA))),('Tüm dosyalar','*')])
        if not chosen: return None
        if not messagebox.askyesno('Kaynağı yeniden bağla','Bu kayıt kimliğine bağlı raporlar yeni dosya konumunu kullanacak. İçerik aynı değilse işlem reddedilir. Devam edilsin mi?',parent=self.root): return None
        self.stop_player()
        win=tk.Toplevel(self.root); win.title('SonaLore · Kaynak doğrulaması'); win.transient(self.root)
        frame=ttk.Frame(win,padding=20); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Kaynak doğrulanıyor',font=(self.family,18,'bold')).pack(anchor='w')
        state=tk.StringVar(master=win,value='Orijinal dosyayla aynı içerik olup olmadığı kontrol ediliyor.')
        ttk.Label(frame,textvariable=state,wraplength=440).pack(anchor='w',pady=(5,10))
        bar=ttk.Progressbar(frame,mode='indeterminate'); bar.pack(fill='x'); bar.start(15)
        close_button=ttk.Button(frame,text='Kapat',command=win.destroy,state='disabled'); close_button.pack(anchor='e',pady=(12,0))
        events=queue.Queue(); timer=[None]
        def worker():
            try:
                relink_recording(directory.parent,ident,Path(chosen),expected_hash=expected)
                events.put((True,'Kaynak yeniden bağlandı. Rapor ve zaman damgaları korundu.'))
            except Exception as error:
                events.put((False,str(error)))
        def poll():
            timer[0]=None
            try: ok,message=events.get_nowait()
            except queue.Empty: timer[0]=win.after(100,poll); return
            bar.stop(); state.set(message); close_button.configure(state='normal')
            win.protocol('WM_DELETE_WINDOW',win.destroy)
            if ok:
                self.refresh(directory); self.status.set('Kaynak yeniden bağlandı')
        def destroyed(event):
            if event.widget is win and timer[0] is not None:
                try: win.after_cancel(timer[0])
                except tk.TclError: pass
                timer[0]=None
        win.protocol('WM_DELETE_WINDOW',lambda:None)
        win.bind('<Destroy>',destroyed,add='+')
        threading.Thread(target=worker,daemon=True).start()
        timer[0]=win.after(100,poll); win.grab_set()
        return win

    def terminate_player(self):
        if self.player:
            try:
                if self.player.poll() is None:
                    self.player.terminate()
                try:
                    self.player.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.player.kill(); self.player.wait(timeout=2)
            except OSError:
                pass
        self.player = None

    def stop_player(self):
        Studio.terminate_player(self)
        if hasattr(self,'playback_visual'): self.playback_visual.stop()
        if hasattr(self,'playback_state'): self.playback_state.set('Ses durduruldu')
        if hasattr(self,'playback_stop'): self.playback_stop.configure(state='disabled')

    def restart_playback(self, path, start, duration, audio_index):
        try:
            self.terminate_player()
            self.player = subprocess.Popen(playback_command(path,start,duration,speed=self.play_speed.get(),volume=self.play_volume.get(),audio_index=audio_index), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.playback_state.set(f'Oynatılıyor · {stamp(start)[:8]} başlangıç · {self.play_speed.get()}×')
            self.playback_stop.configure(state='normal')
            return True
        except (OSError, ValueError, tk.TclError) as exc:
            self.playback_state.set('Ses başlatılamadı')
            self.playback_stop.configure(state='disabled')
            messagebox.showerror('Ses oynatıcı', str(exc), parent=self.root.grab_current() or self.root)
            return False

    def play(self, path, start=0, duration=None, *, audio_index=0):
        self.stop_player()
        if self.restart_playback(path, start, duration, audio_index):
            try:
                self.playback_visual.begin(path, start, duration, audio_index, self.play_speed.get())
            except (OSError, ValueError):
                self.stop_player()
                self.playback_state.set('Kaynak değişti veya bulunamadı')

    def play_source_sample(self,data,source,row):
        try:
            verify_playback_source(source,data.get('source_signature'))
            self.play(source,row['start'],min(8,row['end']-row['start']),audio_index=track_index(data))
        except (OSError,ValueError) as error:
            messagebox.showinfo('Ses oynatıcı',str(error),parent=self.root)

    def speaker_dialog(self):
        if self.job: return
        if not self.selected:
            self.setup(); return
        data = self.selected_data()
        if data is None: return
        directory = self.selected
        labels = sorted({r.get('speaker_id',r['speaker']) for r in data['rows']} - {'UNKNOWN'})
        if not labels:
            if messagebox.askyesno('Konuşmacılar','Bu kayıt konuşmacı etiketi içermiyor. Konuşmacı modelini kontrol edip hazırlamak ister misin? Ardından kaynak kaydı yeniden analiz edebilirsin.',parent=self.root): self.setup()
            return
        try: index = load(directory/'samples'/'index.json')
        except (OSError, ValueError): index = {}
        window = tk.Toplevel(self.root); window.title('Konuşmacı kimlikleri'); window.geometry('760x520'); window.transient(self.root)
        ttk.Label(window,text='Ses örneklerini dinle, isimleri kendin doğrula.',font=(self.family,15,'bold')).pack(anchor='w',padx=18,pady=12)
        ttk.Label(window,text='İsimler bu kayıtla sınırlıdır; sesler otomatik kimlik olarak tanınmaz.').pack(anchor='w',padx=18)
        review=data.get('voice_review',{})
        if isinstance(review,dict) and isinstance(review.get('pairs'),list):
            pairs=[p for p in review['pairs'] if isinstance(p,dict) and p.get('first') in labels and p.get('second') in labels
                   and isinstance(p.get('similarity'),(int,float)) and math.isfinite(p['similarity']) and -1<=p['similarity']<=1]
            flagged=[p for p in pairs if p.get('review')]
            lines=['Benzer sesler · kayıt içi karşılaştırma (olasılık değildir).']
            for p in (flagged or pairs)[:3]:
                lines.append(f"{p['first']} / {p['second']} · benzerlik {p['similarity']:.2f} · örnekleri karşılaştırın")
            ttk.Label(window,text='\n'.join(lines),wraplength=690,justify='left').pack(anchor='w',padx=18,pady=6)
        frame = ttk.Frame(window); frame.pack(fill='both',expand=True,padx=18,pady=10)
        canvas = tk.Canvas(frame,highlightthickness=0); scroll=ttk.Scrollbar(frame,orient='vertical',command=canvas.yview); canvas.configure(yscrollcommand=scroll.set); scroll.pack(side='right',fill='y'); canvas.pack(side='left',fill='both',expand=True)
        inner = ttk.Frame(canvas); canvas.create_window((0,0),window=inner,anchor='nw'); inner.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        names = {}; previous=data.get('speaker_names',{})
        for i,label in enumerate(labels):
            ttk.Label(inner,text=label).grid(row=i,column=0,padx=5,pady=6,sticky='w'); var=tk.StringVar(value=previous.get(label,'')); names[label]=var; ttk.Entry(inner,textvariable=var,width=24).grid(row=i,column=1,padx=5,pady=6)
            for j,clip in enumerate(index.get(label,[])[:3]):
                name=Path(clip['file']).name; path=directory/'samples'/name
                ttk.Button(inner,text=f'Örnek {j+1}',command=lambda p=path:self.play(p)).grid(row=i,column=2+j,padx=2)
            if not index.get(label):
                spans=[r for r in data['rows'] if r.get('speaker_id',r['speaker'])==label]; source=data.get('source')
                if spans and source:
                    r=max(spans,key=lambda r:r['end']-r['start'])
                    ttk.Button(inner,text='Kayıttan dinle',command=lambda r=r,p=source:self.play_source_sample(data,p,r)).grid(row=i,column=2)
        bottom=ttk.Frame(window); bottom.pack(fill='x',padx=18,pady=12)
        def apply():
            if self.job: return
            self.stop_player(); mapping={k:v.get().strip() for k,v in names.items()}; model=data.get('llm') or self.llm.get().strip()
            # Old AI notes must not be silently replaced with extractive notes.
            if not model:
                try: old=load(directory/'notes.json')
                except (OSError,ValueError): old={}
                if old.get('mode') in ('ollama','mixed'): messagebox.showinfo('Yerel model','Önce raporun Ollama modelini gelişmiş ayarlarda belirtin.',parent=window); return
            path=directory/'speaker-names.pending.json'; save(path,mapping)
            args=[sys.executable,'-u','-m','sonalore','rename-speakers',str(directory),str(path),'--cache',str(self.home/'cache'),'--out',str(self.home/'reports'),'--report-language',data.get('report_language','Turkish')]
            if model: args+=['--llm',model]
            self.review_target=directory; window.destroy(); self.spawn(args,cwd=self.home,kind='review')
        ttk.Button(bottom,text='Sesi durdur',command=self.stop_player).pack(side='left'); ttk.Button(bottom,text='İsimleri uygula ve raporu yenile',command=apply).pack(side='right')
        window.protocol('WM_DELETE_WINDOW',lambda:(self.stop_player(),window.destroy()))
        window.grab_set()

    def color_transcript(self):
        if not self.selected: return
        if not self.citations: return
        w=self.views['Transkript']; palette=['#a9caff','#8be1d4','#ffcb97','#dfb7ff','#ffa7c3'] if self.dark else ['#2158b4','#08746a','#9b4b12','#8152a2','#9e3457']; colors={}
        self.clear_review_text(w)
        for ident, (r, _) in self.citations.items():
            label=r['speaker']; colors.setdefault(label,len(colors)%len(palette)); tag=f'speaker-color-{colors[label]}'
            w.tag_configure(tag,foreground=palette[colors[label]],font=(self.family,11,'bold'))
            w.insert('end',f'{stamp(r["start"])[:8]}  {label}\n',(tag, f'source:{ident}'))
            if r.get('edited'): w.insert('end','[Düzeltilmiş] ')
            if r.get('speaker_status') in STATUS_LABELS:
                w.insert('end', '[' + STATUS_LABELS[r['speaker_status']] + '] ')
            if isinstance(r.get('confidence'),(int,float)) and r['confidence']<.65: w.insert('end','[Dinleyerek kontrol edin] ')
            w.insert('end',r['text']+'\n\n')
        w.configure(state='disabled')

    def timeline(self, *, focus_id=None, autoplay=False):
        if self.job: return
        stored=self.selected_data(resolved=False)
        if stored is None: return
        data=resolve_source(self.selected.parent,stored)
        editor = TranscriptEditor(self, data, focus_id=focus_id, base_revision=key(stored))
        if autoplay:
            editor.listen()
        return editor

    def tasks(self):
        if not self.selected: return
        directory=self.selected
        from .accepted_tasks import task_sections
        from .task_planning import load_plans,set_plan,timing,PRIORITIES
        try:
            rows=load(directory/'transcript.json')['rows']
            notes=task_sections(directory,rows,load(directory/'notes.json')['sections'])
        except (OSError,ValueError,KeyError): return
        window=tk.Toplevel(self.root); window.title('Projeler ve görevler'); window.geometry('1050x560'); window.transient(self.root)
        ttk.Label(window,text='Projeler ve görevler',font=(self.family,16,'bold')).pack(anchor='w',padx=18,pady=12)
        ttk.Label(window,text='AI adaylarını doğrulayın. Durum değişiklikleri yalnızca bu cihazda saklanır.').pack(anchor='w',padx=18)
        frame=ttk.Frame(window); frame.pack(fill='both',expand=True,padx=18,pady=10)
        table=ttk.Treeview(frame,columns=('title','owner','date','status','priority','deadline'),show='headings'); scroll=ttk.Scrollbar(frame,command=table.yview); table.configure(yscrollcommand=scroll.set); scroll.pack(side='right',fill='y'); table.pack(fill='both',expand=True)
        for col,title,width in [('title','Görev / proje',320),('owner','Sorumlu',130),('date','Kaynak tarih',100),('status','Durum',120),('priority','Öncelik',85),('deadline','Teslim / durum',150)]: table.heading(col,text=title); table.column(col,width=width)
        items=notes.get('actions',[])+notes.get('projects',[]); states=task_states(directory)
        try: plans=load_plans(directory)
        except (OSError,ValueError) as error:
            plans={}
            messagebox.showwarning('Görev planı',str(error),parent=window)
        def values(n):
            ident=task_id(n)
            plan=plans.get(ident,{'priority':'Normal','deadline':None})
            state=states.get(ident,'Açık')
            return (n['text'],n.get('owner') or 'Belirtilmedi',n.get('due') or 'Belirtilmedi',state,
                    plan['priority'],(plan['deadline'] or '—')+' · '+timing(plan,state))
        for i,n in enumerate(items):
            table.insert('', 'end',iid=str(i),values=values(n))
        def change(state):
            for sel in table.selection():
                n=items[int(sel)]
                try: set_task(directory,n,state)
                except (OSError,ValueError) as error:
                    messagebox.showwarning('Görev durumu',str(error),parent=window)
                    return
                states[task_id(n)]=state
                table.item(sel,values=values(n))

        def edit_plan():
            selected=table.selection()
            if len(selected)!=1:
                messagebox.showinfo('Görev planı','Bir görev seçin.',parent=window)
                return
            sel=selected[0]
            note=items[int(sel)]
            initial=plans.get(task_id(note),{'priority':'Normal','deadline':None})
            dialog=tk.Toplevel(window)
            dialog.title('Görev önceliği ve teslim tarihi')
            dialog.transient(window)
            body=ttk.Frame(dialog,padding=12); body.pack(fill='both',expand=True)
            ttk.Label(body,text=note['text'][:300],wraplength=420).pack(anchor='w')
            ttk.Label(body,text='Öncelik').pack(anchor='w',pady=(8,0))
            priority=ttk.Combobox(body,values=PRIORITIES,state='readonly')
            priority.set(initial['priority']); priority.pack(fill='x')
            ttk.Label(body,text='Kesin teslim tarihi (YYYY-AA-GG; boş = tarihsiz)').pack(anchor='w',pady=(8,0))
            deadline=ttk.Entry(body); deadline.insert(0,initial['deadline'] or ''); deadline.pack(fill='x')
            def apply_plan():
                try:
                    plan=set_plan(directory,note,priority.get(),deadline.get().strip() or None)
                except (OSError,ValueError) as error:
                    messagebox.showwarning('Görev planı',str(error),parent=dialog)
                    return
                plans[task_id(note)]=plan
                table.item(sel,values=values(note))
                dialog.destroy()
            ttk.Button(body,text='Kaydet',command=apply_plan).pack(anchor='e',pady=(8,0))
            dialog.grab_set()

        def inspect_source():
            if self.job or not table.selection():
                return
            note = items[int(table.selection()[0])]
            ident = next((ref for ref in note['refs'] if ref in self.citations), None)
            if ident is None:
                messagebox.showinfo('Görev kaynağı', 'Bu görev için bir kaynak bölümü bulunamadı.', parent=window)
                return
            window.destroy()
            self.open_citation(ident)

        footer=ttk.Frame(window); footer.pack(fill='x',padx=18,pady=10)
        for state in ('Açık','Devam ediyor','Tamamlandı'): ttk.Button(footer,text=state,command=lambda s=state:change(s)).pack(side='left',padx=4)
        ttk.Button(footer,text='Öncelik / teslim',command=edit_plan).pack(side='left',padx=5)
        ttk.Button(footer, text='Kaynağı aç', command=inspect_source).pack(side='right')
        window.grab_set()

    def ask_recording(self):
        data=self.selected_data()
        if data is None: return
        from tkinter.simpledialog import askstring
        question=askstring('Kayda sor','Soru veya aramak istediğin konu:',parent=self.root)
        if not question: return
        hits=evidence_search(data['rows'],question)
        model=self.llm.get().strip() or data.get('llm')
        if model and hits and not self.job:
            temp=tempfile.TemporaryDirectory(prefix='sonalore-question-'); self.question_temp=temp
            question_path=Path(temp.name)/'question.txt'; question_path.write_text(question,encoding='utf-8'); self.answer_path=Path(temp.name)/'answer.json'
            self.spawn([sys.executable,'-u','-m','sonalore','ask-recording',str(self.selected/'transcript.json'),str(question_path),str(self.answer_path),'--llm',model,'--cache',str(self.home/'cache'),'--out',str(self.home/'reports')],cwd=self.home,kind='question'); return
        self.show_answer(hits,[])

    def show_answer(self,hits,answers,limited_groups=0):
        window=tk.Toplevel(self.root); window.title('Kayıtta kanıt ara'); window.geometry('750x500'); window.transient(self.root)
        ttk.Label(window,text='Kaynaklı AI yanıtı' if answers else 'İlgili kaynaklar · yerel kelime eşleşmesi',font=(self.family,14,'bold')).pack(anchor='w',padx=18,pady=12)
        w=tk.Text(window,wrap='word',font=(self.family,12),padx=14,pady=10); w.pack(fill='both',expand=True,padx=18,pady=(0,18))
        if limited_groups:
            w.insert('end',f'Yerel AI, {limited_groups} kaynak grubunu yanıt sınırı nedeniyle tamamlayamadı. Aşağıdaki özgün kaynaklar korunuyor. Yanıt eksik olabilir.\n\n')
        if answers: w.insert('end','\n\n'.join(n['text']+' · '+', '.join(n['refs']) for n in answers)+'\n\nKAYNAKLAR\n')
        w.insert('end','\n\n'.join(f'{r["id"]} · {stamp(r["start"])[:8]} · {r["speaker"]}\n{r["text"]}' for r in hits) or 'Eşleşme bulunamadı. Başka bir kelime deneyin.'); w.configure(state='disabled')

    def toggle_theme(self):
        self.dark = not self.dark
        mapping = DARK if self.dark else {v:k for k,v in DARK.items()}
        # Widget backgrounds, foregrounds and selection colors, no opacity effects.
        def visit(w):
            if not isinstance(w, ttk.Widget):
                for attr in ('background','foreground','highlightbackground','selectbackground','selectforeground'):
                    try:
                        old=str(w.cget(attr))
                        if old in mapping and not (attr=='foreground' and isinstance(w,tk.Button) and getattr(w,'_sonalore_primary',False)): w.configure(**{attr:mapping[old]})
                    except tk.TclError: pass
            for child in w.winfo_children(): visit(child)
        visit(self.root)
        self.motion_buttons.set_dark(self.dark)
        self.refresh_queue_colors()
        apply_theme(self.root, self.dark)
        self.brand_logo = self.brand_drawings[self.dark]
        self.brand_logo_label.configure(image=self.brand_logo)
        accent = ACTIVE_LINK if self.dark else TEAL
        self.status_label.configure(fg=accent)
        for w in self.views.values():
            w.tag_configure('title', foreground=DARK[INK] if self.dark else INK)
            w.tag_configure('report-note', foreground=DARK[MUTED] if self.dark else MUTED)
            w.tag_configure('heading', foreground=accent)
            w.tag_configure('source-link', foreground=accent)
        self.color_transcript()
        if self.recorder_panel is not None:
            self.recorder_panel.redraw_waveform()
        self.playback_visual.redraw()

    def show_performance_profiles(self):
        if self.job or self.recording_session is not None or benchmark_busy():
            self.status.set('Önce mevcut işlemi tamamlayın.')
            return
        win=tk.Toplevel(self.settings_window)
        win.title('SonaLore · Performans profilleri')
        win.transient(self.settings_window)
        panel=ttk.Frame(win,padding=16); panel.pack(fill='both',expand=True)
        ttk.Label(panel,text='Transkript için hazır ayarlar',font=(self.family,14,'bold')).pack(anchor='w')
        ttk.Label(panel,text='Yalnızca Whisper modeli, işlemci ve transkript profili değişir. Dil, yerel AI, konuşmacı ve gizlilik ayarları korunur.',wraplength=460).pack(anchor='w',pady=(3,10))
        selected=tk.StringVar(master=win,value='')
        for name,(_,_,_,description) in PRESETS.items():
            ttk.Radiobutton(panel,text=name,value=name,variable=selected).pack(anchor='w',pady=(5,0))
            ttk.Label(panel,text=description,wraplength=430).pack(anchor='w',padx=(22,0))
        status=ttk.Label(panel,text='',wraplength=460); status.pack(anchor='w',pady=4)
        def apply():
            if not selected.get():
                status.configure(text='Önce bir profil seçin.')
                return
            if self.job or self.recording_session is not None or benchmark_busy():
                status.configure(text='Önce mevcut işlemi tamamlayın.')
                return
            if not self.apply_performance_profile(selected.get()):
                status.configure(text='Ayarlar uygulandı ancak çalışma alanı kaydedilemedi.')
                return
            win.destroy()
        advice=ttk.Label(panel,text='Donanım önerisi henüz alınmadı.',wraplength=460)
        advice.pack(anchor='w',pady=(4,0))
        results=queue.Queue()
        timer=None
        def worker():
            try:
                from .hardware import probe
                _,description=recommend_profile(probe())
                results.put(description)
            except (OSError,ValueError,TypeError,KeyError):
                results.put('Donanım önerisi alınamadı.')
        def poll():
            nonlocal timer
            timer=None
            try:
                description=results.get_nowait()
            except queue.Empty:
                timer=win.after(100,poll)
                return
            advice.configure(text=description)
            suggest.configure(state='normal')
        def request_advice():
            nonlocal timer
            if timer is not None or self.job or self.recording_session is not None or benchmark_busy():
                return
            suggest.configure(state='disabled')
            advice.configure(text='Yerel modeller ve boş bellek kontrol ediliyor…')
            threading.Thread(target=worker,daemon=True).start()
            timer=win.after(100,poll)
        def close(event):
            if event.widget is win and timer is not None:
                win.after_cancel(timer)
        win.bind('<Destroy>',close,add='+')
        suggest=ttk.Button(panel,text='Donanıma göre öner',command=request_advice)
        suggest.pack(anchor='w',pady=(3,0))
        bar=ttk.Frame(panel); bar.pack(fill='x',pady=(8,0))
        ttk.Button(bar,text='Vazgeç',command=win.destroy).pack(side='left')
        ttk.Button(bar,text='Profili uygula',command=apply).pack(side='right')
        win.bind('<Escape>',lambda _:win.destroy())
        win.grab_set()
        return win

    def apply_performance_profile(self,name):
        for key,value in preset_settings(name).items():
            getattr(self,key).set(value)
        if not self.save_workspace():
            return False
        self.status.set(name+' profili uygulandı · '+PRESETS[name][3])
        return True

    def recommend(self):
        self.model.set('auto'); self.save_workspace(); self.status.set('Akıllı seçim etkin · donanım ve indirilen modeller analizde kontrol edilecek.')

    def show_performance(self):
        if self.job or self.recording_session is not None:
            return
        from .performance_window import open_performance
        open_performance(self.root,self.home,model=self.llm.get().strip(),
                         busy=lambda:self.job or self.recording_session is not None)

    def show_ai_resources(self):
        if self.job or self.recording_session is not None:
            return
        from .ollama_resources_window import open_resources
        open_resources(self.root,lambda:self.job or self.recording_session is not None or benchmark_busy())

    def show_model_preparation(self):
        messagebox.showinfo('Yerel model hazırlığı', preparation_summary(self.model_component_state), parent=self.root)

    def first_model_setup(self):
        if not self.model_setup_marker.exists() and not self.offline.get():
            self.prepare_llm(first_run=True)

    def prepare_llm(self, first_run=False):
        if self.job or self.recording_session is not None: return
        if self.offline.get():
            messagebox.showinfo('Çevrimdışı mod', 'Model hazırlığı için çevrimdışı modu kapatın.', parent=self.root)
            return
        ram = ram_gib()
        model = self.llm.get().strip() or recommended_llm(ram)
        try: local_model_name(model)
        except ValueError as exc: messagebox.showerror('Model', str(exc), parent=self.root); return
        size = MODEL_GB.get(model)
        estimate = f'Yaklaşık {size:g} GB dil modeli ağırlığı' if size else 'Dil modeli boyutu seçilen modele bağlı'
        whisper = self.model.get()
        if not messagebox.askyesno(
                'Yerel AI ve transkript kurulumu',
                f'RAM: {ram:.1f} GiB · Dil modeli: {model}\n'
                f'Whisper: {whisper} (en çok yaklaşık {WHISPER_GB.get(whisper, 3.2):g} GB)\n\n'
                f'{estimate}; ayrıca yaklaşık 639 MB hafıza modeli, 47 MB konuşmacı ağırlıkları, Whisper ve gerekirse Ollama kurulumu disk alanı ve internet kullanır. '
                'Mevcut modeller tekrar indirilmez. Windows üzerinde eksik FFmpeg ve Ollama, WinGet ile kurulur; '
                'onayınız WinGet kaynak/paket koşullarını da kapsar. '
                'Model yerelde çalışır; kayıtlar gönderilmez.\n\n'
                'Eksik bileşenler otomatik hazırlansın mı? Hayır: kurulum atlanır; Ayarlar üzerinden tekrar açabilirsiniz.',
                parent=self.root):
            if first_run:
                try: save(self.model_setup_marker, {'decision': 'declined'})
                except OSError: pass
            return
        # Consent is one-time; interrupted/failed setup remains explicitly retryable in Settings.
        try:
            save(self.model_setup_marker, {'decision':'attempted','llm':model})
        except OSError as exc:
            messagebox.showerror('Model hazırlığı',str(exc),parent=self.root)
            return
        self.model_setup_pending = model
        self.spawn([sys.executable, '-u', '-m', 'sonalore.model_setup',
                    '--whisper', whisper, '--llm', model, '--consent',
                    '--state-file',str(self.model_component_state)],
                   cwd=self.home, kind='local-model-setup')

    def setup(self):
        if self.job: return
        if open_speakers.ready(self.home):
            self.diarize.set(True); self.save_workspace()
            self.status.set('Yerel konuşmacı motoru hazır · hesap gerekmez')
            messagebox.showinfo('Konuşmacılar','Yerel model hazır. Kayıtları yeniden analiz ederek konuşmacıları ayırabilirsin.',parent=self.root)
            return
        if not messagebox.askyesno('Yerel konuşmacı motoru','İlk kullanım için yaklaşık 47 MB model ve ONNX çalışma paketi indirilecek. Hesap, abonelik veya erişim anahtarı gerekmez. Devam?',parent=self.root): return
        self.begin_speaker_setup()

    def begin_speaker_setup(self, resume=False):
        self.resume_speaker_analysis=resume
        self.speaker_setup_deferred=False
        self.spawn([sys.executable,'-u','-m','sonalore.open_speakers','prepare',str(self.home)],cwd=self.home,kind='speaker-model')

    def choose_audio_track(self):
        if self.job or self.recording_session is not None: return None
        selected=self.selected_queue_paths() or (self.paths if len(self.paths)==1 else [])
        if len(selected)!=1 or not selected[0].is_file():
            messagebox.showinfo('Ses izi','Kuyruktan tek bir ses veya video dosyası seç.',parent=self.root)
            return None
        path=selected[0]
        win=tk.Toplevel(self.root); win.title('SonaLore · Ses izi'); win.transient(self.root)
        frame=ttk.Frame(win,padding=18); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Kaynak ses izini seç',font=(self.family,18,'bold')).pack(anchor='w')
        ttk.Label(frame,text=path.name,wraplength=470).pack(anchor='w',pady=(3,8))
        state=tk.StringVar(master=win,value='Medya izleri okunuyor…')
        ttk.Label(frame,textvariable=state,wraplength=470).pack(anchor='w')
        choices=ttk.Combobox(frame,state='disabled',width=48); choices.pack(fill='x',pady=(8,10))
        events=queue.Queue(); loaded=[None]; timer=[None]
        def signature():
            st=path.stat(); return [st.st_size,st.st_mtime_ns,st.st_ino]
        def worker():
            try:
                before=signature(); clock=probe_media(path)
                if signature()!=before: raise ValueError('Kaynak dosya değişti.')
                events.put((clock,before,None))
            except (OSError,ValueError) as error: events.put((None,None,str(error)))
        def close():
            if timer[0] is not None: win.after_cancel(timer[0]); timer[0]=None
            win.destroy()
        def apply():
            if self.job or path not in self.paths or loaded[0] is None: return
            index=choices.current()
            if index<0: return
            try:
                if signature()!=loaded[0]: raise ValueError('Kaynak değişti; izleri yeniden aç.')
            except (OSError,ValueError) as error:
                state.set(str(error)); return
            if index: self.audio_tracks[path]=dict(index=index,signature=loaded[0])
            else: self.audio_tracks.pop(path,None)
            self.refresh_queue([path]); self.save_workspace(); close()
        controls=ttk.Frame(frame); controls.pack(fill='x')
        ttk.Button(controls,text='Vazgeç',command=close).pack(side='left')
        confirm=ttk.Button(controls,text='Bu izi kullan',command=apply,state='disabled'); confirm.pack(side='right')
        def poll():
            timer[0]=None
            try: clock,before,error=events.get_nowait()
            except queue.Empty: timer[0]=win.after(100,poll); return
            if error:
                state.set(error); return
            tracks=clock['tracks']; loaded[0]=before
            choices.configure(values=[f'{x["ordinal"]+1}. iz · {x.get("language") or "Dil bilinmiyor"} · {x.get("codec") or "?"} · {x.get("channels") or "?"} kanal'+(' · Varsayılan' if x["default"] else '') for x in tracks],state='readonly')
            index=self.audio_tracks.get(path,{}).get('index',0)
            choices.current(index if index<len(tracks) else 0)
            state.set('Seçim yalnızca bu dosya için geçerli. İlk iz eski kayıtlarla uyumludur.')
            confirm.configure(state='normal'); choices.focus_set()
        win.protocol('WM_DELETE_WINDOW',close); win.bind('<Escape>',lambda _:close())
        threading.Thread(target=worker,daemon=True).start()
        timer[0]=win.after(100,poll); win.grab_set()
        return win

    def start(self, paths=None):
        if self.job or self.recording_session is not None: return
        if benchmark_busy():
            self.status.set('Benchmark işlemi veya temizliği sürüyor · analiz için yeniden deneyin.')
            return
        paths = tuple(self.paths if paths is None else (p for p in paths if p in self.paths))
        if not paths: messagebox.showinfo("Kayıt ekle", "Önce ses, video veya klasör ekleyin."); return
        ordinals={self.audio_tracks.get(p,{}).get('index',0) for p in paths}
        if len(ordinals)>1:
            messagebox.showinfo('Ses izleri','Farklı ses izi seçilen kayıtları Seçileni işle ile ayrı çalıştır.',parent=self.root); return
        ordinal=next(iter(ordinals))
        for p in paths:
            if p in self.audio_tracks:
                try:
                    verify_playback_source(p,self.audio_tracks[p]['signature'])
                except (OSError,ValueError):
                    messagebox.showinfo('Ses izi','Kaynak değişti veya taşındı. Ses izini yeniden seç.',parent=self.root); return
        tracks = self.tracks.get()
        count=int(self.speaker_count.get()) if self.diarize.get() and self.speaker_count.get().isdigit() else None
        if tracks and not self.diarize.get():
            messagebox.showinfo('Ayrı sesler', 'Ayrı sesler için otomatik konuşmacı ayrımı açık olmalı.')
            return
        if self.diarize.get() and not open_speakers.ready(self.home):
            if not self.speaker_setup_deferred or tracks or count:
                if not self.offline.get() and messagebox.askyesno('Otomatik konuşmacı ayrımı','Konuşmacıları otomatik ayırmak için yerel modeli bir kez hazırlayalım mı? Hesap veya abonelik gerekmez. Hazırlanınca bu analiz otomatik başlar. Hayır: konuşmacısız metin oluştur.',parent=self.root):
                    self.resume_speaker_paths = paths
                    self.begin_speaker_setup(resume=True); return
                self.speaker_setup_deferred=True
            if tracks or count:
                messagebox.showinfo('Konuşmacılar','Önce Konuşmacılar düğmesinden modeli hazırla; dosyaların kuyrukta kalıyor.',parent=self.root); return
        self.active_paths = paths
        self.save_workspace()
        self.spawn(command(self.active_paths, self.model.get(), self.language.get(), self.device.get(),
                           self.llm.get(), tracks, tracks, self.offline.get(), self.quality.get(),
                           self.vocabulary.get(), adaptive_cleanup=self.cleanup.get(), auto_diarize=self.diarize.get(),speakers=count,audio_index=ordinal)
                   + ['--studio-queue', '--no-model-download'],
                   cwd=self.home, kind='analysis')
    def spawn(self, args, cwd, kind):
        if kind=='analysis' and benchmark_busy():
            self.active_paths=()
            self.status.set('Benchmark henüz tamamlanmadı · kayıtlar kuyrukta kaldı.')
            return
        self.job = tempfile.TemporaryDirectory(prefix='sonalore-job-'); cancel = str(Path(self.job.name)/'cancel'); self.kind = kind
        self.job_args = list(args); self.job_cwd = cwd; self.job_lines = []; self.gpu_failed = False; self.speaker_warning = False; self.summary_warning = False
        self.completed_count = 0
        self.update_queue_hint()
        self.progress_value.set('')
        self.bar.pack(fill='x', pady=(3,0))
        if kind in ('analysis','template','translation','isolation','question'): self.cancel_button.pack(side='right',padx=(4,0))
        self.start_button.configure(state='disabled'); self.cancel_button.configure(state='normal' if kind in ('analysis','template','translation','isolation','question') else 'disabled'); self.replace('İşlem günlüğü',''); self.status.set('Başlatılıyor…'); self.bar.configure(mode='indeterminate'); self.bar.start(12)
        env = dict(os.environ, PYTHONIOENCODING='utf-8', SONALORE_PROGRESS='1', SONALORE_CANCEL_FILE=cancel, SONALORE_WINDOWED='1')
        events=self.events
        def worker():
            try:
                with subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                    for line in proc.stdout: events.put(('line',line))
                    code = proc.wait()
            except OSError as exc: events.put(('line',str(exc)+'\n')); code = 1
            events.put(('done',code))
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self):
        if self.job and self.kind in ('analysis','template','translation','isolation','question'):
            (Path(self.job.name)/'cancel').touch(); self.status.set('İptal istendi · güvenli aşama sonunda duracak'); self.cancel_button.configure(state='disabled')
    def poll(self):
        if self.player is not None:
            code=self.player.poll()
            if code is not None:
                self.player=None
                if not self.playback_visual.playback_finished(code):
                    self.playback_stop.configure(state='disabled')
                    self.playback_state.set('Oynatma bitti' if code==0 else 'Oynatma tamamlanamadı')
        self.playback_visual.poll(self.player is not None)
        for _ in range(200):
            try: kind, value = self.events.get_nowait()
            except queue.Empty: break
            if kind=='line':
                if value.startswith('@queue ') and self.kind == 'analysis' and '--studio-queue' in self.job_args:
                    try:
                        self.handle_queue_event(json.loads(value[7:]))
                    except ValueError:
                        pass
                    continue
                if value.startswith('@hardware '):
                    try: self.job_args=resolved_command(self.job_args,json.loads(value[10:]))
                    except (TypeError,ValueError): pass
                    continue
                if value.startswith('@progress '):
                    parsed = progress_message(value)
                    if parsed is None:
                        continue
                    if self.job and (Path(self.job.name)/'cancel').exists():
                        continue  # A queued progress message must not hide cancellation.
                    stage, pct = parsed
                    self.status.set(stage)
                    self.bar.stop()
                    if pct is None:
                        self.progress_value.set('')
                        self.bar.configure(mode='indeterminate')
                        self.bar.start(12)
                    else:
                        self.progress_value.set(f'Aşama %{pct:g}')
                        self.bar.configure(mode='determinate',value=pct)
                else:
                    self.job_lines.append(value); self.job_lines = self.job_lines[-100:]
                    if value.startswith('CUDA:'): self.gpu_failed = True
                    if value.startswith('UYARI:'): self.speaker_warning = True
                    if value.startswith('ÖZET UYARISI:'): self.summary_warning = True
                    w=self.views['İşlem günlüğü']; w.configure(state='normal'); w.insert('end',value); w.see('end'); w.configure(state='disabled')
            else:
                self.bar.pack_forget()
                self.progress_value.set('')
                self.bar.stop(); self.bar.configure(mode='determinate',value=100 if value==0 else 0); self.job.cleanup(); self.job=None; self.start_button.configure(state='normal'); self.cancel_button.configure(state='disabled'); self.cancel_button.pack_forget(); self.status.set('Tamamlandı' if value==0 else 'İptal edildi' if value==130 else 'İşlem tamamlanamadı · günlüğü inceleyin'); self.refresh(); self.update_queue_hint()
                partial = self.kind == 'analysis' and value != 0 and self.completed_count > 0
                if self.kind == 'analysis':
                    pending = tuple(path for path in self.active_paths if path in self.paths)
                    if self.running_path and value not in (0, 130):
                        self.failed_paths.add(self.running_path)
                    self.running_path = None
                    if value == 0:
                        self.complete_queue()
                    self.active_paths = ()
                    self.refresh_queue(self.selected_queue_paths())
                    self.save_workspace()
                    if partial:
                        outcome = 'İptal edildi · ' if value == 130 else ''
                        self.status.set(f'{outcome}{self.completed_count} kayıt arşive eklendi · {len(pending)} öğe kuyrukta kaldı')
                if (value==0 and self.kind in ('analysis','review')) or partial:
                    if self.in_trash:
                        self.toggle_trash()
                    if self.reports:
                        i=self.reports.index(self.review_target) if self.kind=='review' and self.review_target in self.reports else 0
                        self.archive.selection_clear(0, 'end'); self.archive.selection_set(i); self.show_report()
                elif value!=0: self.tabs.select(len(self.views)-1)
                if value not in (0, 130) and (not partial or self.gpu_failed or native_crash(value)):
                    self.show_failure(value, pending=pending if self.kind == 'analysis' else None)
                if value == 0 and self.speaker_warning:
                    self.status.set('Tamamlandı · konuşmacı ayrımı yok. Konuşmacılar düğmesinden kurulumu kontrol edin.')
                if value == 0 and self.summary_warning:
                    self.status.set('Tamamlandı · bazı AI bölümleri kaynak alıntılarıyla korundu' + (' · konuşmacı ayrımı yok' if self.speaker_warning else ''))
                if self.kind == 'local-model-setup':
                    model = self.model_setup_pending
                    self.model_setup_pending = None
                    if value == 0 and model:
                        refresh_windows_path()
                        self.llm.set(model)
                        if self.save_workspace():
                            try: save(self.model_setup_marker, {'decision': 'ready', 'llm': model})
                            except OSError: pass
                        self.status.set('Whisper, konuşmacı, yerel AI ve hafıza hazır')
                    elif value != 0:
                        self.status.set('Model hazırlığı tamamlanmadı · Analiz ayarları → Son model hazırlığı')
                if self.kind=='speaker-model':
                    resume=self.resume_speaker_analysis; self.resume_speaker_analysis=False
                    resume_paths=self.resume_speaker_paths; self.resume_speaker_paths=None
                    if value==0:
                        self.token.set(''); self.diarize.set(True); self.save_workspace(); self.status.set('Konuşmacı modeli hazır · sonraki analizlerde otomatik ayrım')
                        if resume: self.start(resume_paths)
                if value==0 and self.kind=='isolation': self.finish_isolation()
                if value==0 and self.kind=='isolation-setup': self.status.set('Deneysel ses izolasyonu hazır · Diğer işlemler menüsünden aç')
                if self.kind in ('template','translation'): self.finish_ai_template(value)
                if self.kind=='question':
                    try:
                        if value==0:
                            result=load(self.answer_path); self.show_answer(result['rows'],result['answer'],result.get('limited_groups',0))
                    finally: self.question_temp.cleanup()
        self.poll_id = self.root.after(100,self.poll)
    def show_failure(self, code, *, pending=None):
        detail = failure_details(self.job_lines, code)
        retry = cpu_retry(self.job_args) if self.kind == 'analysis' else None
        self.status.set('Hata · ' + detail.splitlines()[0][:140])
        if retry and (self.gpu_failed or native_crash(code)) and (pending is None or pending):
            self.status.set('GPU işlemi başarısız · CPU ile tekrar denenebilir')
            if messagebox.askyesno('GPU analizi tamamlanamadı', detail + '\n\nKalan dosyalar aynı modelle CPU (int8) üzerinden tekrar denensin mi?', parent=self.root):
                self.device.set('cpu')
                if self.model.get()=='auto': self.model.set(retry[retry.index('--model')+1]); self.save_workspace()
                if pending is not None:
                    retry[5:retry.index('--model')] = list(map(str, pending))
                    self.active_paths = pending
                self.spawn(retry, self.job_cwd, 'analysis')
        else:
            messagebox.showerror('İşlem tamamlanamadı', detail + ('\n\nCUDA seçili. GPU uyumsuzluğundan şüpheleniyorsanız CPU seçip yeniden deneyebilirsiniz.' if retry else '') + '\n\nAyrıntılar İşlem günlüğü sekmesinde.', parent=self.root)

    def stop_poll(self, event):
        if event.widget is self.root:
            if self.poll_id:
                self.root.after_cancel(self.poll_id)
                self.poll_id = None
            Studio.terminate_player(self)
            self.playback_visual.stop()
    def close(self):
        if self.recording_session is not None:
            messagebox.showinfo('Kayıt açık','Önce toplantı kaydını durdur.',parent=self.root); return
        if self.job: messagebox.showinfo('İşlem sürüyor','Analiz için iptal isteyin veya kurulumun tamamlanmasını bekleyin.'); return
        if benchmark_busy():
            messagebox.showinfo('Benchmark sürüyor','Benchmark penceresinden işlemi iptal edin veya temizliğin tamamlanmasını bekleyin.',parent=self.root); return
        if not self.save_workspace():
            if not messagebox.askyesno('Çalışma alanı','Tercihler kaydedilemedi. Yine de kapatılsın mı?',parent=self.root): return
        self.stop_player()
        self.root.destroy()


def main():
    root = create_root()
    try: studio = Studio(root, private_home())
    except (OSError, ValueError) as exc: messagebox.showerror('SonaLore',str(exc)); root.destroy(); return 1
    refresh_windows_shortcut()
    if os.environ.get("SONALORE_WINDOWED") == "1":
        print("@desktop-ready", flush=True)
    root.after(300, studio.first_model_setup)
    from .storage import maintain_default_cache
    from .privacy import data_home
    threading.Thread(target=maintain_default_cache, args=(data_home()/'cache',), daemon=True).start()
    root.mainloop(); return 0
