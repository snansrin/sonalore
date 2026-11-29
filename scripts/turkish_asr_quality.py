"""Public Turkish read-speech QA, never touches user media or uploads transcriptions."""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from sonalore.core import Engine,normalize,digest
from sonalore.quality import tokens,distance
from sonalore.model_setup import prepare_whisper
from scripts.benchmark import manifest

DATASET='google/fleurs'
REVISION='70bb2e84b976b7e960aa89f1c648e09c59f894dd'
BASE='data/tr_tr/'
COUNT=24


def choose_rows(tsv,count=COUNT):
    candidates=[]
    with Path(tsv).open(encoding='utf-8',newline='') as stream:
        for fields in csv.reader(stream,delimiter='\t',quoting=csv.QUOTE_NONE):
            if len(fields)!=7 or not re.fullmatch(r'[0-9]+\.wav',fields[1]):
                continue
            if not tokens(fields[2]): continue
            candidates.append((fields[0],fields[1],fields[2]))
    # Reproducible sample of distinct sentences, not a handpicked easy subset.
    candidates.sort(key=lambda row:hashlib.sha256(row[1].encode()).hexdigest())
    selected={}
    seen=set()
    for ident,name,text in candidates:
        if ident in seen or name in selected: continue
        selected[name]=text
        seen.add(ident)
        if len(selected)==count: break
    if len(selected)!=count: raise ValueError('FLEURS reference sample incomplete.')
    return selected


def extract_selected(archive,selected,target):
    found={}
    with tarfile.open(archive,'r|gz') as tar:
        for entry in tar:
            name=Path(entry.name).name
            if name not in selected: continue
            if not entry.isfile() or name in found or not 0<entry.size<=20*1024**2:
                raise ValueError('Unexpected public dataset member.')
            path=target/name
            with tar.extractfile(entry) as src,path.open('xb') as dst:
                shutil.copyfileobj(src,dst,1024*1024)
            found[name]=path
            if len(found)==len(selected): break
    if set(found)!=set(selected): raise ValueError('Missing public audio.')
    return found


def errors(reference,hypothesis):
    r,h=tokens(reference),tokens(hypothesis)
    chars,other=''.join(r),''.join(h)
    return dict(words=len(r),chars=len(chars),word_errors=distance(r,h),char_errors=distance(chars,other))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
    from huggingface_hub import hf_hub_download
    def public(name):
        return Path(hf_hub_download(DATASET,BASE+name,repo_type='dataset',revision=REVISION,token=False))
    tsv=public('test.tsv')
    archive=public('audio/test.tar.gz')
    selected=choose_rows(tsv)
    model=prepare_whisper('small')
    os.environ['HF_HUB_OFFLINE']='1'
    engine=Engine(SimpleNamespace(model=str(model),device='cpu',compute_type='int8',offline=True,
                                  language='tr',vocabulary='',quality='standard'))
    result={}
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        files=extract_selected(archive,selected,folder)
        for quality in ('standard','precision'):
            totals=dict(words=0,chars=0,word_errors=0,char_errors=0)
            duration=elapsed=0.
            for name,reference in selected.items():
                pcm=folder/'normalized.wav'
                normalize(files[name],pcm)
                started=perf_counter()
                data=engine.transcribe(pcm,quality=quality,progress=False)
                elapsed+=perf_counter()-started
                duration+=data['duration']
                score=errors(reference,' '.join(row['text'] for row in data['rows']))
                for k,v in score.items(): totals[k]+=v
            result[quality]=dict(**totals,wer=totals['word_errors']/totals['words'],
                                 cer=totals['char_errors']/totals['chars'],audio_seconds=duration,
                                 inference_seconds=elapsed,realtime_factor=elapsed/duration)
    output=dict(dataset=DATASET,revision=REVISION,license='CC-BY-4.0',split='tr_tr/test',
                sample_count=COUNT,selection='sha256 filename order; distinct sentence ids',
                tsv_sha256=digest(tsv),archive_sha256=digest(archive),environment=manifest(model),
                profiles=result,limitations=['small deterministic read-speech subset','no speaker labels or overlap',
                                             'model may have seen public data during training','not a user recording'])
    a.output.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(sample_count=COUNT,profiles=result),ensure_ascii=False))
if __name__=='__main__': main()
