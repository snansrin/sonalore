import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter
from .performance import analyst_counters,analysis_delta
from pathlib import Path
from .archive import TRASH, archive_title
from .source_identity import register as register_recording, resolve_source
from .core import (Engine, SPEECH_FILTER, asr_options, auto_diarization_ready, cached, cached_with_status,
                   digest, discover, ffmpeg_signature, group_words, group_segments, key, load,
                   model_signature, normalize, package, save, speaker_at, tracks)
from .summary import Analyst, merge
from .report import REVISION_DIRECTORY, render, transcript, stamp, ai_template_report, write_bundle, report_revision, recover_report
from .report_profiles import PROFILES
from .translation import LANG as TRANSLATION_LANG, parse_glossary, translate_report
from .progress import stage
from .runtime import cuda_problem, CUDAUnavailable
from .speakers import samples, relabel, labeled
from .corrections import revise, preserve_corrections
from .review import evidence_search, verify_playback_source
from .privacy import configure, data_home, private_home, local_model_name
from .hardware import choose, probe
from .audio_quality import ADAPTIVE_VERSION, adaptive_audio
from .targeted_review import VERSION as REVIEW_VERSION, candidates, suggest, attach
from .speaker_setup import model_location
from . import open_speakers
from .speaker_evidence import attribution, VERSION as SPEAKER_EVIDENCE_VERSION
from .media_clock import probe_media, track_index, audio_selector


def parser():
    p = argparse.ArgumentParser(prog='sonalore', description='Yerel ses/video analiz aracı')
    sub = p.add_subparsers(dest='command', required=True)
    run = sub.add_parser('run', help='Medya dosyalarını işle')
    run.add_argument('paths', nargs='*'); run.add_argument('--manifest', action='append', default=[])
    run.add_argument('--studio-queue', action='store_true', help=argparse.SUPPRESS)
    run.add_argument('--no-model-download', action='store_true', help=argparse.SUPPRESS)
    run.add_argument('--audio-index', type=int, default=0, help='Ses izi sıra numarası (0 = ilk ses izi)')
    run.add_argument('--model', default='large-v3-turbo'); run.add_argument('--device', choices=['cpu','cuda'], default='cpu')
    run.add_argument('--quality', choices=['fast','standard','precision'], default='standard'); run.add_argument('--compute-type', default='int8'); run.add_argument('--language', default='auto'); run.add_argument('--vocabulary', default='')
    cleaning = run.add_mutually_exclusive_group()
    cleaning.add_argument('--cleanup', action='store_true', help='Hafif dip gürültüsü azaltma uygula')
    cleaning.add_argument('--adaptive-cleanup', action='store_true', help='Ses seviyesine göre güvenli temizlik seç')
    speaker_mode = run.add_mutually_exclusive_group()
    speaker_mode.add_argument('--diarize', action='store_true')
    speaker_mode.add_argument('--auto-diarize', action='store_true', help='Model erişimi hazırsa anonim konuşmacı ayrımı yap')
    run.add_argument('--diar-model', default=open_speakers.MODEL)
    run.add_argument('--speakers', type=int); run.add_argument('--speaker-tracks', action='store_true'); run.add_argument('--offline', action='store_true')
    backup = sub.add_parser('backup-create', help='Studio kapalıyken özel yerel yedek oluştur')
    backup.add_argument('destination',type=Path)
    restore = sub.add_parser('backup-restore',help='Doğrulanmış yedeği yeni klasöre aç')
    restore.add_argument('backup',type=Path); restore.add_argument('destination',type=Path)
    verify = sub.add_parser('backup-verify',help='Yerel yedek dosyasını doğrula')
    verify.add_argument('backup',type=Path)
    score = sub.add_parser('speaker-score', help='İzinli etiketli referansa karşı konuşmacı hatasını ölç')
    score.add_argument('reference', type=Path); score.add_argument('hypothesis', type=Path)
    sweep=sub.add_parser('speaker-sweep',help='Yerel etiketli kayıtta konuşmacı eşiklerini karşılaştır')
    sweep.add_argument('source',type=Path); sweep.add_argument('reference',type=Path)
    sweep.add_argument('--thresholds',type=float,nargs='+',default=[.65,.7,.75,.8,.85,.9])
    sweep.add_argument('--speakers',type=int)
    separation=sub.add_parser('isolation-score',help='İki referans ses ile izolasyon kalitesini ölç')
    separation.add_argument('mixture',type=Path)
    separation.add_argument('reference',type=Path,nargs=2)
    separation.add_argument('estimate',type=Path,nargs=2)
    notes = sub.add_parser('notes', help='Mevcut transcript JSON dosyasını özetle')
    notes.add_argument('transcript', type=Path)
    rename = sub.add_parser('rename-speakers', help='Konuşmacı adlarıyla raporu yeniden üret')
    rename.add_argument('directory', type=Path); rename.add_argument('names', type=Path)
    edit = sub.add_parser('edit-transcript', help='Kaynak kimliklerini koruyarak metni düzelt ve raporu yenile')
    edit.add_argument('directory', type=Path); edit.add_argument('changes', type=Path)
    clip = sub.add_parser('export-clip', help='Transkriptteki kaynak bölümünü FLAC olarak aktar')
    clip.add_argument('transcript', type=Path); clip.add_argument('segment')
    clip.add_argument('destination', type=Path)
    waveclip = sub.add_parser('export-waveform-clip', help='Seçili dalga aralığını yeni FLAC dosyasına aktar')
    waveclip.add_argument('source', type=Path)
    waveclip.add_argument('destination', type=Path)
    waveclip.add_argument('start', type=float)
    waveclip.add_argument('end', type=float)
    waveclip.add_argument('audio_index', type=int)
    waveclip.add_argument('signature', type=json.loads)
    sequence = sub.add_parser('export-waveform-sequence', help='Seçilen ses bölümlerini sırayla FLAC olarak birleştir')
    sequence.add_argument('source',type=Path)
    sequence.add_argument('destination',type=Path)
    sequence.add_argument('intervals',type=json.loads)
    sequence.add_argument('audio_index',type=int)
    sequence.add_argument('signature',type=json.loads)
    sequence.add_argument('--crossfade-ms',type=float,default=0)
    balance = sub.add_parser('export-speaker-balance',help='Ölçülen ses penceresine konuşmacı kazancı uygula')
    balance.add_argument('source',type=Path)
    balance.add_argument('destination',type=Path)
    balance.add_argument('start',type=float)
    balance.add_argument('end',type=float)
    balance.add_argument('spans',type=json.loads)
    balance.add_argument('audio_index',type=int)
    balance.add_argument('signature',type=json.loads)
    stereo = sub.add_parser('export-stereo',help='İki kanallı ses penceresini ayrı kazançlarla aktar')
    stereo.add_argument('source',type=Path)
    stereo.add_argument('destination',type=Path)
    stereo.add_argument('start',type=float)
    stereo.add_argument('end',type=float)
    stereo.add_argument('audio_index',type=int)
    stereo.add_argument('signature',type=json.loads)
    stereo.add_argument('left',type=float)
    stereo.add_argument('right',type=float)
    stereo.add_argument('--mix',type=json.loads,default=None)
    for command in (waveclip,sequence):
        command.add_argument('--effects',type=json.loads,default=None)
    ask = sub.add_parser('ask-recording', help='Yerel kanıtlarla kayıt hakkında soru sor')
    ask.add_argument('transcript', type=Path); ask.add_argument('question', type=Path); ask.add_argument('answer', type=Path)
    variant = sub.add_parser('template-ai', help='Yerel AI ile farklı rapor şablonu oluştur')
    variant.add_argument('directory', type=Path); variant.add_argument('profile', choices=tuple(PROFILES)); variant.add_argument('result', type=Path)
    tr = sub.add_parser('translate-recording', help='Yerel bağlama duyarlı çeviri')
    tr.add_argument('directory',type=Path); tr.add_argument('source',choices=('auto',*TRANSLATION_LANG)); tr.add_argument('target',choices=tuple(TRANSLATION_LANG)); tr.add_argument('settings',type=Path); tr.add_argument('result',type=Path)
    for s in [run, notes, rename, edit, ask, variant, tr]:
        s.add_argument('--out', type=Path, default=data_home() / 'reports'); s.add_argument('--cache', type=Path, default=data_home() / 'cache')
        s.add_argument('--llm', help='Ollama model adı; verilmezse sıfır LLM token ile alıntı modu')
        s.add_argument('--report-language', default='Turkish'); s.add_argument('--chunk-bytes', type=int, default=10000)
        s.add_argument('--context', type=int, default=16384); s.add_argument('--predict', type=int, default=2048)
    doctor = sub.add_parser('doctor', help='Kurulum ve yerel bağımlılıkları kontrol et')
    doctor.add_argument('--diarize', action='store_true')
    doctor.add_argument('--llm', help='Ollama modelinin hazır olduğunu kontrol et')
    storage = sub.add_parser('storage', help='Yerel disk ve model kullanımını göster; önbellek temizliği önizlemesi')
    storage.add_argument('--clean-cache', action='store_true')
    storage.add_argument('--clear-memory-index', action='store_true')
    storage.add_argument('--yes', action='store_true', help='Seçilen yeniden üretilebilir verileri silmeyi onayla')
    search = sub.add_parser('search', help='Transkriptlerde yerel kelime araması')
    search.add_argument('query'); search.add_argument('--out', type=Path, default=data_home() / 'reports'); search.add_argument('--limit', type=int, default=20)
    return p


def report(a, directory, name, data, analyst):
    recover_report(directory)
    revision = report_revision(directory)
    rows = [dict(r, id=f'S{i:05d}') for i,r in enumerate(data['rows'], 1)]
    data = preserve_corrections(directory, dict(data, rows=rows))
    if a.command == 'run' and data.get('source_signature') is not None:
        data['recording_id'] = register_recording(a.out,data['source'],data['sha256'],
            data.get('audio_index',0),signature=data['source_signature'])
    rows = data['rows']
    stage("Özet hazırlanıyor")
    before=analyst_counters(analyst)
    started=perf_counter()
    notes, mode = analyst.summarize(rows)
    stage("Rapor yazılıyor")
    overview=analyst.overview(notes,rows,mode)
    data['llm_metrics']=analysis_delta(before,analyst_counters(analyst),perf_counter()-started)
    write_bundle(directory, name, data, notes, mode, overview, expected_revision=revision)
    print(f'OK: {directory / "report.html"}')
    return rows, notes, mode


def queue_event(event, **data):
    print('@queue '+json.dumps(dict(event=event, **data)), flush=True)


def run(a, analyst):
    errors = 0
    if a.studio_queue:
        stage('Kayıtlar hazırlanıyor')
        found, missing = set(), []
        for path in a.paths:
            stage('Kayıtlar hazırlanıyor')
            try:
                found.update(discover([path]))
            except (OSError, ValueError) as exc:
                missing.append(path)
                print(f'HATA {path}: {exc}', file=sys.stderr)
        sources = sorted(found)
        errors = len(missing)
        queue_event('plan', files=list(map(str, sources)), failed=missing)
        if not sources:
            return 1
    else:
        sources = discover(a.paths, a.manifest)
    if a.model == 'auto':
        stage('Donanım ve yerel modeller kontrol ediliyor')
        selected = choose(**probe(), quality=a.quality, offline=a.offline or getattr(a, 'no_model_download', False))
        a.model, a.device, a.compute_type = selected['model'], selected['device'], selected['compute']
        a.smart_cached = selected['cached']
        print('@hardware '+json.dumps(selected), flush=True)
        print(f'Otomatik seçim: {a.model} / {a.device} · '+('yerel model' if a.smart_cached else 'ilk model indirmesi'),flush=True)
    if a.speaker_tracks and not a.diarize:
        raise ValueError('--speaker-tracks için --diarize gerekli.')
    if a.speakers is not None and (a.speakers < 1 or not (a.diarize or a.auto_diarize)):
        raise ValueError('--speakers pozitif olmalı ve konuşmacı ayrımıyla kullanılmalı.')
    if a.offline:
        os.environ['HF_HUB_OFFLINE'] = '1'
    engine = Engine(a)
    use_speakers = a.diarize or (a.auto_diarize and auto_diarization_ready(a.diar_model, a.offline))
    if a.auto_diarize and not use_speakers:
        print('UYARI: Konuşmacı ayrımı hazır değil. Ayarlar → Konuşmacı kurulumu ile modeli hazırlayın. Transkript konuşmacı ayrımı olmadan hazırlanacak.', file=sys.stderr)
    audio_selector(a.audio_index)
    audio_config = ['pcm16-mono-16k-v2', ffmpeg_signature()]
    if a.audio_index: audio_config += ['track',a.audio_index]
    asr_config = ['asr-v3', asr_options(a.quality), ADAPTIVE_VERSION if a.adaptive_cleanup else SPEECH_FILTER if a.cleanup else None,
                  model_signature(a.model), a.device, a.compute_type, a.language, a.vocabulary,
                  package('faster-whisper'), package('ctranslate2'), package('tokenizers'), package('onnxruntime')]
    diar_config = ['diar-v4-cpu', model_signature(model_location(a.diar_model) or a.diar_model), 'cpu', a.speakers,
                   package('pyannote.audio'), package('torch')] if use_speakers else None
    if use_speakers and a.diar_model == open_speakers.MODEL:
        diar_config=['diar-open-v1',open_speakers.signature(),a.speakers]
    batch = []
    for source in sources:
        try:
            stage("Dosya ve önbellek kontrolü")
            if a.studio_queue:
                queue_event('running', path=str(source))
            source_stat = source.stat()
            def verify_source():
                current = source.stat()
                if (current.st_size, current.st_mtime_ns, current.st_ino) != (
                    source_stat.st_size, source_stat.st_mtime_ns, source_stat.st_ino
                ):
                    raise ValueError('Kaynak dosya analiz sırasında değişti. Dosya hazır olduğunda yeniden deneyin.')

            filehash = digest(source)
            verify_source()
            try:
                clock = probe_media(source,a.audio_index)
            except ValueError:
                if a.audio_index: raise
                # Historical first-track CLI remains usable when metadata cannot be read.
                clock = None
            verify_source()
            config = [filehash, audio_config, asr_config]
            dconfig = [filehash, audio_config, diar_config]
            slug = re.sub(r'[^\w.-]+', '-', source.stem)[:60].strip('.-') or 'media'
            with tempfile.TemporaryDirectory(prefix='sonalore-') as tmp:
                def audio(cleanup=False):
                    wav = Path(tmp)/('speech.wav' if cleanup else 'audio.wav')
                    if not wav.exists():
                        stage("Dip gürültüsü azaltılıyor" if cleanup else "Ses hazırlanıyor")
                        if a.audio_index: normalize(source, wav, cleanup, audio_index=a.audio_index)
                        else: normalize(source, wav, cleanup)
                        verify_source()
                    return wav
                started = perf_counter()
                def transcribe_selected():
                    if not a.adaptive_cleanup:
                        return engine.transcribe(audio(a.cleanup))
                    stage('Ses kalitesi değerlendiriliyor')
                    selected, stats = adaptive_audio(audio(), Path(tmp)/'adaptive.wav')
                    stage('Hafif temizlik uygulandı' if stats['profile']=='mild' else 'Orijinal ses korunuyor')
                    return dict(engine.transcribe(selected), audio_quality=stats)
                data, asr_hit = cached_with_status(a.cache, 'asr', config, transcribe_selected)
                timing = dict(model=a.model, device=a.device, quality=a.quality, cleanup=a.cleanup or a.adaptive_cleanup,
                              asr_cache_hit=asr_hit, asr_seconds=perf_counter()-started)
                turns = None
                if use_speakers:
                    stage("Konuşmacılar ayrılıyor")
                    timing['diar_cache_hit'] = False
                    started = perf_counter()
                    try:
                        turns, timing['diar_cache_hit'] = cached_with_status(
                            a.cache, 'diarization', dconfig, lambda: engine.diarize(audio()))
                    except Exception:
                        if a.diarize:
                            raise
                        print('UYARI: Otomatik konuşmacı ayrımı tamamlanamadı. Paket ve model erişimini kontrol edin. Transkript hazırlandı.', file=sys.stderr)
                    finally:
                        timing['diar_seconds'] = perf_counter()-started
                data = dict(data, analysis_metrics=timing)
                # Processing revisions get their own output so prior reviews and speaker names stay intact.
                report_key = key([config, dconfig if turns is not None else None, a.llm, a.report_language] + ([SPEAKER_EVIDENCE_VERSION] if turns is not None else []))
                base = f'{slug}-{filehash[:12]}-{report_key[:8]}'
                legacy = a.out / base
                directory = a.out / f'{base}-{key(os.path.normcase(str(source)))[:16]}'
                if not directory.exists():
                    try:
                        existing = load(legacy/'transcript.json')
                    except FileNotFoundError:
                        existing = {}
                    if isinstance(existing, dict) and existing.get('source') == str(source):
                        directory = legacy
                if turns is not None:
                    if not turns:
                        print('UYARI: Model konuşmacı aralığı bulamadı; konuşmacılar bilinmiyor.',file=sys.stderr)
                    data['rows'] = group_segments(data, turns)
                    data['speaker_turns'] = turns
                    if turns and a.quality=='precision' and a.diar_model==open_speakers.MODEL:
                        try:
                            data['voice_review']=open_speakers.voice_review(audio(),turns)
                        except (OSError,ValueError,RuntimeError,ImportError,AttributeError,TypeError) as exc:
                            print('SES BİLGİSİ: Ek ses benzerliği karşılaştırması yapılamadı; konuşmacı ayrımı korunuyor.',file=sys.stderr)
                    if not (directory/'samples'/'index.json').exists():
                        stage('Konuşmacı örnekleri hazırlanıyor')
                        samples(audio(), turns, directory)
                    if a.speaker_tracks:
                        tracks(audio(), turns, directory/'speakers')
                if a.quality == 'precision':
                    rows = data['rows']
                    duration = data.get('duration') or max((r['end'] for r in rows),default=0)
                    if candidates(rows,duration):
                        review_config = [REVIEW_VERSION,config,dconfig if turns is not None else None,rows]
                        try:
                            started = perf_counter()
                            review = cached(a.cache,'targeted-review',review_config,lambda: suggest(rows,audio(),Path(tmp)/'retry.wav',engine,data.get('language') or a.language,duration))
                            data['rows'] = attach(rows,review)
                            data['review_metrics'] = dict(attempted=review['attempted'],suggestions=len(review['suggestions']),seconds=perf_counter()-started)
                        except (OSError,ValueError,RuntimeError) as exc:
                            print('İkinci analiz tamamlanamadı; ilk transkript korunuyor.',file=sys.stderr)
                    else:
                        data['review_metrics'] = dict(attempted=0,suggestions=0,seconds=0)
                if (directory/'transcript.json').exists():
                    names = load(directory/'transcript.json').get('speaker_names', {})
                    if names: data = labeled(data, names)
                verify_source()
                signature = [source_stat.st_size, source_stat.st_mtime_ns, source_stat.st_ino]
                rows, notes, mode = report(a, directory, source.name, dict(data, source=str(source), sha256=filehash, source_signature=signature, audio_index=a.audio_index, media_clock=clock, llm=a.llm, report_language=a.report_language), analyst)
                batch.append((source, directory, rows, notes, mode))
            if a.studio_queue:
                queue_event('done', path=str(source))
        except Exception as exc:
            errors += 1
            if a.studio_queue:
                queue_event('failed', path=str(source))
            print(f'HATA {source}: {exc}', file=sys.stderr)
            if a.device == 'cuda' and (isinstance(exc, CUDAUnavailable) or cuda_problem(exc)):
                print('CUDA: GPU çalıştırılamadı. CPU (int8) ile tekrar deneyebilir veya NVIDIA CUDA/cuDNN uyumunu kontrol edebilirsiniz.', file=sys.stderr)
    stage("İşlem tamamlanıyor")
    if len(batch) > 1:
        batch_report(a, batch, analyst)
    return int(bool(errors))


def batch_report(a, batch, analyst):
    rows, parts, sources = [], [], []
    for i, (source, directory, rr, notes, mode) in enumerate(batch, 1):
        prefix = f'F{i:03d}-'
        rows.extend(dict(r, id=prefix+r['id'], speaker=f'{source.name} / {r["speaker"]}') for r in rr)
        parts.append({f:[dict(n, refs=[prefix+r for r in n['refs']]) for n in items] for f,items in notes.items()})
        stored = load(directory/'transcript.json')
        signature = stored.get('source_signature')
        sources.append(dict(prefix=prefix, source=str(source), report=str(directory/'report.html'),
                            source_signature=signature, audio_index=track_index(stored),
                            recording_id=stored.get('recording_id'), sha256=stored.get('sha256')))
    identity = [{k: v for k, v in source.items() if k not in ('source_signature','audio_index','recording_id','sha256')} for source in sources]
    directory = a.out / ('batch-' + key(identity)[:12])
    notes = merge(parts)
    modes={b[4] for b in batch}
    mode=next(iter(modes)) if len(modes)==1 else 'mixed'
    save(directory/'sources.json', sources)
    save(directory/'batch-transcript.json', dict(rows=rows, sources=sources))
    render(directory, 'Toplu analiz — '+str(len(batch))+' kayıt', rows, notes, mode, analyst.overview(notes,rows,mode))
    print(f'TOPLU: {directory / "report.html"}')


def doctor(a):
    """Check prerequisites without downloading models or sending media."""
    from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    checks = [('Python >= 3.10', sys.version_info >= (3, 10)),
              ('FFmpeg', bool(shutil.which('ffmpeg'))),
              ('faster-whisper', package('faster-whisper') != 'not-installed')]
    if a.diarize:
        checks.append(('Yerel konuşmacı motoru', open_speakers.ready()))
    if a.llm:
        available = False
        try:
            opener = build_opener(ProxyHandler({}), NoRedirect())
            with opener.open('http://127.0.0.1:11434/api/tags', timeout=3) as response:
                models = json.load(response).get('models', [])
            name = a.llm if ':' in a.llm else a.llm + ':latest'
            available = any(m.get('name') == name for m in models)
        except (OSError, ValueError):
            pass
        checks.append(('Ollama model: ' + a.llm, available))
    for name, ok in checks:
        print(f'{"OK" if ok else "EKSİK"}: {name}')
    tcl_available = False
    try:
        from tkinter import Tcl, TclError
    except ImportError:
        pass
    else:
        try:
            tcl_available = bool(Tcl().eval('info patchlevel'))
        except (TclError, RuntimeError, OSError):
            pass
    optional = (
        ('FFprobe · medya bilgileri', bool(shutil.which('ffprobe'))),
        ('FFplay · kaynaktan dinleme', bool(shutil.which('ffplay'))),
        ('Tcl · Studio çalışma zamanı', tcl_available),
    )
    for name, ok in optional:
        print(f'{"OK" if ok else "İSTEĞE BAĞLI EKSİK"}: {name}')
    print('BİLGİ: Bu kontrol gerçek transkripsiyon/özet doğruluk testi değildir.')
    return int(not all(ok for _, ok in checks))


def main(argv=None):
    if os.name == 'nt':
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8', errors='replace')
    configure()
    a = parser().parse_args(argv)
    try:
        if getattr(a, 'llm', None):
            local_model_name(a.llm)
        if a.command in ('run', 'notes', 'rename-speakers', 'edit-transcript', 'ask-recording', 'template-ai') and (a.out == data_home() / 'reports' or a.cache == data_home() / 'cache'):
            private_home()
        if a.command == 'storage':
            from .storage import inventory, prune_cache, clear_memory_index
            home = data_home()
            result = {}
            if a.clean_cache:
                result['cache_cleanup'] = prune_cache(home, limit=0, dry_run=not a.yes)
            if a.clear_memory_index:
                result['memory_index_bytes'] = clear_memory_index(home, dry_run=not a.yes)
                result['dry_run'] = not a.yes
            result['storage'] = inventory(home)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if a.command == 'doctor':
            return doctor(a)
        if a.command in ('backup-create','backup-restore','backup-verify'):
            from . import backup
            from zipfile import BadZipFile
            try:
                result=backup.create(data_home(),a.destination) if a.command=='backup-create' else backup.restore(a.backup,a.destination) if a.command=='backup-restore' else backup.verify(a.backup)
            except (BadZipFile,TypeError,KeyError) as exc:
                raise ValueError('Geçersiz yedek dosyası.') from exc
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
        if a.command == 'speaker-sweep':
            from .voice_benchmark import speaker_sweep
            data=load(a.reference)
            reference=data.get('speaker_turns') if isinstance(data,dict) else data
            print(json.dumps(speaker_sweep(a.source,reference,data_home(),a.thresholds,a.speakers),ensure_ascii=False,indent=2))
            return 0
        if a.command == 'isolation-score':
            from .voice_benchmark import score_wavs
            print(json.dumps(score_wavs(a.mixture,a.reference,a.estimate),ensure_ascii=False,indent=2))
            return 0
        if a.command == 'speaker-score':
            from .speaker_score import score_turns
            def read_turns(path):
                data=load(path)
                return data.get('speaker_turns') if isinstance(data,dict) else data
            print(json.dumps(score_turns(read_turns(a.reference),read_turns(a.hypothesis)),ensure_ascii=False,indent=2))
            return 0
        if a.command == 'export-stereo':
            from .stereo_audio import export_stereo
            export_stereo(a.source,a.destination,a.start,a.end,a.audio_index,a.signature,a.left,a.right,mix=a.mix)
            print('OK: Stereo FLAC oluşturuldu.')
            return 0
        if a.command == 'export-speaker-balance':
            from .speaker_balance import export_speaker_balance
            export_speaker_balance(a.source,a.destination,a.start,a.end,a.spans,a.audio_index,a.signature)
            print('OK: Dengelenmiş FLAC oluşturuldu.')
            return 0
        if a.command == 'export-waveform-sequence':
            from .waveform_clip import export_waveform_sequence
            export_waveform_sequence(a.source,a.destination,a.intervals,a.audio_index,a.signature,
                                     effects=a.effects,crossfade_ms=a.crossfade_ms)
            print('OK: Birleşik FLAC klibi oluşturuldu.')
            return 0
        if a.command == 'export-waveform-clip':
            from .waveform_clip import export_waveform_clip
            stage('Seçili ses klibi hazırlanıyor')
            export_waveform_clip(a.source, a.destination, a.start, a.end, a.audio_index, a.signature,effects=a.effects)
            print('OK: FLAC ses klibi oluşturuldu.')
            return 0
        if a.command == 'export-clip':
            data = resolve_source(a.transcript.resolve().parent.parent,load(a.transcript))
            row = next((item for item in data['rows'] if item['id'] == a.segment), None)
            if row is None or not data.get('source'):
                raise ValueError('Kaynak bölüm veya ses dosyası bulunamadı.')
            source = Path(data['source']).resolve(strict=True)
            destination = a.destination.resolve()
            if destination.suffix.lower() != '.flac' or destination in (source, a.transcript.resolve()):
                raise ValueError('Yeni klip için farklı bir FLAC dosyası seçin.')
            start, end = float(row['start']), float(row['end'])
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
                raise ValueError('Kaynak zaman aralığı geçersiz.')
            verify_playback_source(source, data.get('source_signature'))
            stage('Kaynak klibi hazırlanıyor')
            try:
                normalize(source, destination, interval=(start, end), audio_index=track_index(data))
            except subprocess.CalledProcessError as error:
                raise ValueError('FFmpeg kaynak klibini oluşturamadı.') from error
            print('OK: FLAC kaynak klibi oluşturuldu.')
            return 0
        if a.command == 'search':
            if not a.query.strip() or a.limit < 1:
                raise ValueError('Arama metni ve pozitif limit gerekli.')
            count = 0
            for p in sorted(a.out.rglob('transcript.json')):
                ancestors = p.relative_to(a.out).parts[:-1]
                if TRASH in ancestors or REVISION_DIRECTORY in ancestors or any(
                    part.startswith(('.report-', '.restore-')) for part in ancestors
                ):
                    continue
                data = load(p)
                for r in data['rows']:
                    if a.query.casefold() in r['text'].casefold():
                        print(f'{p.parent.name} {stamp(r["start"])} {r["speaker"]}: {r["text"]}')
                        count += 1
                        if count >= a.limit: return 0
            return 0
        if a.chunk_bytes < 500 or a.predict < 128 or a.context < 2048 or a.predict >= a.context:
            raise ValueError('Geçersiz chunk/context/predict sınırı.')
        analyst = Analyst(a, a.cache)
        if a.command == 'run':
            status = run(a, analyst)
        elif a.command == 'translate-recording':
            settings=load(a.settings)
            target=translate_report(a.directory,a.source,a.target,settings.get('domain',''),parse_glossary(settings.get('glossary','')),a.llm or '',a.cache)
            save(a.result,{'path':str(target.resolve())}); status=0
        elif a.command == 'template-ai':
            target = ai_template_report(a.directory, archive_title(a.directory), a.profile, analyst)
            save(a.result, {'path':str(target.resolve())})
            status = 0
        elif a.command == 'ask-recording':
            question = a.question.read_text(encoding='utf-8')[:1000]
            rows = evidence_search(load(a.transcript)['rows'], question)
            answer=analyst.answer(question, rows)
            save(a.answer, dict(question=question, rows=rows, answer=answer,
                                limited_groups=getattr(analyst,'answer_limited',0)))
            status = 0
        elif a.command in ('rename-speakers', 'edit-transcript'):
            recover_report(a.directory)
            if a.command == 'rename-speakers':
                relabel(a.directory, load(a.names), analyst)
            else:
                changes = load(a.changes)
                revise(a.directory, changes, analyst)
                managed = (a.changes.parent.resolve() == a.directory.resolve()
                           and re.fullmatch(r'transcript-edits(?:-[0-9a-f]{12})?\.pending\.json',
                                            a.changes.name))
                if managed and isinstance(changes, dict) and changes.get('version') == 1:
                    try:
                        if load(a.changes) == changes:
                            a.changes.unlink()
                    except (OSError, ValueError):
                        pass
            # Refresh existing batch reports built from this exact recording folder.
            for sources_path in a.directory.parent.glob('batch-*/sources.json'):
                sources = load(sources_path)
                if not any(Path(x['report']).parent.resolve()==a.directory.resolve() for x in sources): continue
                parts = []
                for x in sources:
                    folder = Path(x['report']).parent
                    if not (folder/'transcript.json').is_file():
                        # The source report may be in the trash. Keep the archived batch as it was.
                        break
                    stored = load(folder/'notes.json')
                    parts.append((Path(x['source']),folder,load(folder/'transcript.json')['rows'],stored['sections'],stored['mode']))
                else:
                    batch_report(a, parts, analyst)
            print(f'OK: {a.directory / "report.html"}')
            status = 0
        else:
            data = load(a.transcript)
            directory = a.out / ('notes-' + digest(a.transcript)[:12] + '-' + key([a.llm,a.report_language])[:8])
            report(a, directory, a.transcript.name, data, analyst)
            status = 0
        print(f'LLM çağrı: {analyst.calls} | giriş token: {analyst.input_tokens} | çıkış token: {analyst.output_tokens}')
        return status
    except KeyboardInterrupt:
        print("İşlem iptal edildi.", file=sys.stderr)
        return 130
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        print(f'HATA: {exc}', file=sys.stderr)
        return 1
