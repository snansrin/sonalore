"""Bounded local waveform preview of a real source-audio interval."""
import math
import os
import shutil
import subprocess
import sys
from array import array
from pathlib import Path

RATE = 8000
MAX_SECONDS = 30
BINS = 160


def waveform(path, start, end):
    path=Path(path).resolve(strict=True)
    start,end=float(start),float(end)
    if not path.is_file() or not math.isfinite(start) or not math.isfinite(end) or start<0 or end<=start:
        raise ValueError('Geçersiz ses aralığı.')
    exe=shutil.which('ffmpeg')
    if not exe: raise ValueError('FFmpeg bulunamadı.')
    seconds=min(end-start,MAX_SECONDS)
    args=[exe,'-nostdin','-v','error','-protocol_whitelist','file,pipe,crypto',
          '-ss',str(start),'-i',str(path),'-t',str(seconds),'-map','0:a:0',
          '-vn','-ac','1','-ar',str(RATE),'-f','s16le','-acodec','pcm_s16le','pipe:1']
    result=subprocess.run(args,capture_output=True,check=True,timeout=20,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    data=array('h',result.stdout)
    if sys.byteorder!='little': data.byteswap()
    if not data: raise ValueError('Bu aralıkta ses örneği bulunamadı.')
    width=min(BINS,len(data))
    peaks=[max(abs(x) for x in data[i*len(data)//width:(i+1)*len(data)//width])/32768
           for i in range(width)]
    return dict(start=start,end=start+len(data)/RATE,peaks=peaks)
