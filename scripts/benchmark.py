"""Measure local ASR and cache runs without recording transcript text or paths."""
import argparse
import csv
import hashlib
import io
import math
import wave
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter


def package_version(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None



def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def safe_command(command):
    try:
        return subprocess.check_output(command, stderr=subprocess.DEVNULL,
                                       text=True, encoding='utf-8', errors='replace', timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def manifest(model):
    root = Path(__file__).resolve().parents[1]
    commit = safe_command(['git', '-C', str(root), 'rev-parse', 'HEAD'])
    if len(commit) != 40 or any(c not in '0123456789abcdef' for c in commit):
        commit = None
    ffmpeg = safe_command(['ffmpeg', '-version']).splitlines()
    gpu = safe_command(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
                        '--format=csv,noheader,nounits'])
    gpu_info = []
    for row in csv.reader(gpu.splitlines()):
        if len(row) == 3:
            try:
                gpu_info.append(dict(name=row[0].strip(), total_vram_mib=int(row[1]), driver=row[2].strip()))
            except ValueError:
                pass
    files = {}
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.json', 'vocabulary.txt'):
        path = model/name
        if path.is_file():
            files[name] = dict(sha256=sha256(path), bytes=path.stat().st_size)
    return dict(commit=commit, version=package_version('sonalore'), os=platform.system(),
                os_release=platform.release(), architecture=platform.machine(),
                cpu=platform.processor() or None, logical_cpus=os.cpu_count(),
                python=platform.python_version(), ffmpeg=ffmpeg[0] if ffmpeg else None,
                gpu=gpu_info, model_files=files,
                packages={name: package_version(name) for name in ('faster-whisper', 'ctranslate2', 'av', 'onnxruntime', 'numpy')})


def percentile95(values):
    ordered = sorted(values)
    if not ordered:
        raise ValueError('Ölçüm listesi boş.')
    return ordered[math.ceil(.95 * len(ordered)) - 1]


def synthetic_fixture(path):
    """Deterministic silence/tone input: plumbing smoke, not speech quality."""
    import struct
    pattern = (0, 3000, 6000, 3000, 0, -3000, -6000, -3000)
    tone = struct.pack('<8h', *pattern) * 2000
    silence = b'\0\0' * 16000
    with wave.open(str(path), 'wb') as audio:
        audio.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        audio.writeframes(silence + tone + silence)


def summarize(pairs):
    return {
        kind: {
            metric: dict(p50=statistics.median(values), p95=percentile95(values), n=len(values))
            for metric in ('wall_seconds', 'asr_seconds', 'realtime_factor', 'asr_realtime_factor')
            for values in [[pair[kind][metric] for pair in pairs]]
        }
        for kind in ('uncached', 'cached')
    }


def csv_output(pairs):
    stream = io.StringIO(newline='')
    columns = ('repeat', 'cache_state', 'asr_cache_hit', 'audio_seconds', 'wall_seconds',
               'asr_seconds', 'realtime_factor', 'asr_realtime_factor')
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    for i, pair in enumerate(pairs, 1):
        for kind in ('uncached', 'cached'):
            writer.writerow(dict(repeat=i, cache_state=kind, **{k:v for k,v in pair[kind].items() if k in columns}))
    return stream.getvalue()


def run_pair(args, directory):
    out, cache = directory/'reports', directory/'cache'
    command = [sys.executable, '-m', 'sonalore', 'run', str(args.source), '--offline',
               '--model', str(args.model), '--language', args.language,
               '--quality', args.quality, '--device', args.device, '--compute-type',
               args.compute_type, '--out', str(out), '--cache', str(cache)]
    env = dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1')
    results = {}
    for label, expected_hit in (('uncached', False), ('cached', True)):
        started = perf_counter()
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=args.timeout)
        elapsed = perf_counter() - started
        if result.returncode:
            raise ValueError(f'Yerel analiz başarısız oldu (kod {result.returncode}).')
        reports = list(out.glob('*/transcript.json'))
        if len(reports) != 1:
            raise ValueError('Ölçüm için tam bir transkript kaydı bekleniyor.')
        data = json.loads(reports[0].read_text(encoding='utf-8'))
        metrics, duration = data['analysis_metrics'], data['duration']
        if bool(metrics['asr_cache_hit']) != expected_hit or duration <= 0:
            raise ValueError('Önbellek durumu veya ses süresi beklenen değerle uyuşmuyor.')
        results[label] = dict(wall_seconds=elapsed, asr_seconds=metrics['asr_seconds'],
                              audio_seconds=duration, realtime_factor=elapsed/duration,
                              asr_realtime_factor=metrics['asr_seconds']/duration, asr_cache_hit=expected_hit)
        if args.reference is not None:
            from sonalore.quality import evaluate
            results[label]['accuracy']=evaluate(data,args.reference.read_text(encoding='utf-8'))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='?')
    parser.add_argument('--synthetic-fixture', action='store_true',
                        help='Sabit 3 sn sentetik altyapı testi; konuşma kalitesi ölçmez.')
    parser.add_argument('--model', type=Path, required=True, help='Yerel CTranslate2 model klasörü')
    parser.add_argument('--language', default='tr')
    parser.add_argument('--quality', choices=('fast', 'standard', 'precision'), default='standard')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--compute-type', default='int8')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--timeout', type=int, default=7200, help='Her çalıştırma için saniye sınırı')
    parser.add_argument('--reference',type=Path,help='İzinli yerel insan transkripti; yalnız WER/CER sayıları çıkar')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--csv', type=Path, help='Yalnızca sayısal çalışma ölçümlerini CSV olarak kaydet')
    args = parser.parse_args(argv)
    args.model = args.model.resolve()
    if bool(args.source) == args.synthetic_fixture:
        parser.error('Kaynak dosya veya --synthetic-fixture seçeneklerinden birini seçin.')
    if not (args.model/'model.bin').is_file() or not 1 <= args.repeats <= 20 or args.timeout < 1:
        parser.error('Yerel model, 1–20 tekrar ve pozitif zaman sınırı gerekli.')
    if args.reference is not None and (args.synthetic_fixture or not args.reference.is_file()):
        parser.error('Referans metni yalnız gerçek yerel kayıtla kullanın.')
    if args.source is not None and not args.source.is_file():
        parser.error('Kaynak dosya bulunamadı.')
    pairs = []
    try:
        device = manifest(args.model)
        with tempfile.TemporaryDirectory(prefix='sonalore-fixture-') as temporary:
            if args.synthetic_fixture:
                args.source = Path(temporary)/'fixture.wav'
                synthetic_fixture(args.source)
            args.source = args.source.resolve()
            for _ in range(args.repeats):
                with tempfile.TemporaryDirectory(prefix='sonalore-benchmark-') as directory:
                    pairs.append(run_pair(args, Path(directory)))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        # No raw media, transcripts, paths or child stderr in benchmark artifacts.
        parser.exit(1, f'Ölçüm tamamlanamadı: {type(error).__name__}\n')
    payload = dict(
        schema_version=2, **device,
        fixture='synthetic-tone-v1' if args.synthetic_fixture else 'user-local',
        settings=dict(language=args.language, profile=args.quality, device=args.device,
                      compute_type=args.compute_type),
        runs=pairs, summary=summarize(pairs),
        median_wall_seconds={
            kind: statistics.median(pair[kind]['wall_seconds'] for pair in pairs)
            for kind in ('uncached', 'cached')
        },
        limitations=['peak RSS/VRAM not measured', 'no speaker quality measurement'] + ([] if args.reference else ['no WER/CER reference supplied']),
    )
    output = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(output, encoding='utf-8')
    else:
        sys.stdout.write(output)
    if args.csv:
        args.csv.write_text(csv_output(pairs), encoding='utf-8', newline='')


if __name__ == '__main__':
    main()
