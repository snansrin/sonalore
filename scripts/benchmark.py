"""Measure local ASR and cache runs without recording transcript text or paths."""
import argparse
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
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
                              audio_seconds=duration, realtime_factor=elapsed/duration)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--model', type=Path, required=True, help='Yerel CTranslate2 model klasörü')
    parser.add_argument('--language', default='tr')
    parser.add_argument('--quality', choices=('fast', 'standard', 'precision'), default='standard')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--compute-type', default='int8')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    args.source, args.model = args.source.resolve(), args.model.resolve()
    if not args.source.is_file() or not (args.model/'model.bin').is_file() or not 1 <= args.repeats <= 20:
        parser.error('Geçerli bir medya dosyası, yerel model ve 1–20 tekrar gerekli.')
    pairs = []
    try:
        for _ in range(args.repeats):
            with tempfile.TemporaryDirectory(prefix='sonalore-benchmark-') as directory:
                pairs.append(run_pair(args, Path(directory)))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'Ölçüm tamamlanamadı: {error}\n')
    payload = dict(
        schema_version=1, os=platform.system(), architecture=platform.machine(),
        python=platform.python_version(),
        packages={name: package_version(name) for name in ('faster-whisper', 'ctranslate2', 'av')},
        settings=dict(language=args.language, profile=args.quality, device=args.device,
                      compute_type=args.compute_type),
        runs=pairs, median_wall_seconds={
            kind: statistics.median(pair[kind]['wall_seconds'] for pair in pairs)
            for kind in ('uncached', 'cached')
        },
    )
    output = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(output, encoding='utf-8')
    else:
        sys.stdout.write(output)


if __name__ == '__main__':
    main()
