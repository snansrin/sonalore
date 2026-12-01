"""Read-only report performance history, separating cache hits from real inference."""
import math
from .archive import report_index,archive_title
from .core import load
from collections import defaultdict
from statistics import median

FIELDS=('calls','input_tokens','output_tokens','timed_output_tokens','generation_ns')


def number(value):
    return value if type(value) in (int,float) and math.isfinite(value) and value>=0 else None


def counter(value):
    return value if type(value) is int and 0<=value<=10**18 else 0


def generation_measurement(response):
    tokens=counter(response.get('eval_count'))
    duration=counter(response.get('eval_duration'))
    return (tokens,duration) if tokens and duration else (0,0)


def analyst_counters(analyst):
    return {field:counter(getattr(analyst,field,0)) for field in FIELDS}


def analysis_delta(before,after,elapsed):
    return dict({field:max(0,after[field]-before[field]) for field in FIELDS},
                seconds=number(elapsed))


def ratio(a,b):
    a,b=number(a),number(b)
    return a/b if a is not None and b else None


def report_metrics(data):
    metrics=data.get('analysis_metrics')
    if not isinstance(metrics,dict):
        return None
    duration=number(data.get('duration'))
    if duration is None:
        clock=data.get('media_clock')
        duration=number(clock.get('duration')) if isinstance(clock,dict) else None
    seconds=number(metrics.get('asr_seconds'))
    cached=metrics.get('asr_cache_hit')
    llm=data.get('llm_metrics')
    llm=llm if isinstance(llm,dict) else {}
    timed=number(llm.get('timed_output_tokens'))
    ns=number(llm.get('generation_ns'))
    rate=ratio(timed,ns/1e9) if ns else None
    return dict(duration=duration,asr_seconds=seconds,cache_hit=cached if type(cached) is bool else None,
                realtime=ratio(duration,seconds) if cached is False else None,
                diar_seconds=number(metrics.get('diar_seconds')),
                model=str(metrics.get('model') or '—')[:120],device=str(metrics.get('device') or '—')[:30],
                quality=str(metrics.get('quality') or '—')[:40],
                cleanup=metrics.get('cleanup') if type(metrics.get('cleanup')) is bool else None,
                llm_model=str(data.get('llm') or '—')[:120],
                llm_seconds=number(llm.get('seconds')),calls=number(llm.get('calls')),
                input_tokens=number(llm.get('input_tokens')),output_tokens=number(llm.get('output_tokens')),
                tokens_per_second=rate)


def performance_history(home,cancel=None,limit=100):
    result=[]
    missing=0
    limit=max(1,min(200,int(limit)))
    for directory in report_index(home):
        if cancel is not None and cancel.is_set():
            raise InterruptedError('İptal edildi.')
        try:
            data=load(directory/'transcript.json')
            metrics=report_metrics(data) if isinstance(data,dict) else None
            if metrics is None:
                missing+=1
                continue
            result.append(dict(metrics,title=archive_title(directory)))
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            missing+=1
        if len(result)>=limit:
            break
    return result,missing



def comparison_groups(rows,metric):
    """Descriptive statistics of measured reports, not controlled benchmark rankings."""
    if metric not in ('realtime','tokens_per_second'):
        raise ValueError('Bilinmeyen performans ölçümü.')
    groups=defaultdict(list)
    for row in rows:
        value=number(row.get(metric))
        if value is None or value<=0:
            continue
        if metric=='realtime':
            if row.get('cache_hit') is not False:
                continue
            cleanup={True:'temizlik açık',False:'temizlik kapalı',None:'temizlik ?'}.get(row.get('cleanup'),'temizlik ?')
            label=' / '.join((row.get('model','—'),row.get('device','—'),row.get('quality','—'),cleanup))
        else:
            label=row.get('llm_model','—')
        groups[label].append(value)
    result=[dict(label=label,count=len(values),median=median(values),minimum=min(values),maximum=max(values))
            for label,values in groups.items()]
    return sorted(result,key=lambda item:(-item['median'],item['label']))
