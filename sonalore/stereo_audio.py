"""Bounded, non-destructive two-channel PCM analysis and stereo FLAC export."""
import math
import os
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

from .media_clock import audio_selector, probe_media, source_filter
from .progress import check_cancel, stage
from .recorder import flac_sample_count
from .review import verify_playback_source
from .waveform import amplitude_bins
from .signal_meter import dbfs

RATE=16000
MAX_SECONDS=30


def stereo_pcm(path,start,end,ordinal,signature):
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end
            and end-start<=MAX_SECONDS):
        raise ValueError('Stereo pencere en fazla 30 saniye olabilir.')
    if not isinstance(signature,list) or len(signature)!=3 or any(type(n) is not int for n in signature):
        raise ValueError('Kaynak kimliği geçersiz.')
    path=Path(path).resolve(strict=True)
    verify_playback_source(path,signature)
    if probe_media(path,ordinal)['selected']['channels']!=2:
        raise ValueError('Seçilen ses izi iki kanallı değil.')
    args=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe,crypto',
          '-i',str(path),'-map','0:'+audio_selector(ordinal),'-vn',
          '-af',source_filter(RATE)+f',atrim=start={start}:end={end},asetpts=PTS-STARTPTS',
          '-t',str(end-start),'-ac','2','-ar',str(RATE),'-f','s16le','-c:a','pcm_s16le','pipe:1']
    pcm=subprocess.run(args,capture_output=True,check=True,timeout=40,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout
    verify_playback_source(path,signature)
    if not pcm or len(pcm)%4:
        raise ValueError('Stereo örnekler okunamadı.')
    samples=array('h',pcm)
    if sys.byteorder!='little':
        samples.byteswap()
    return samples


def channel_levels(samples):
    rows=[]
    for channel in (samples[::2],samples[1::2]):
        peaks,rms=amplitude_bins(channel,min(160,len(channel)))
        rows.append(dict(peaks=peaks,peak_dbfs=dbfs(max(peaks)),
                         rms_dbfs=dbfs(math.sqrt(sum(x*x for x in channel)/len(channel))/32768)))
    return rows


def validate_gains(left,right):
    if any(type(x) not in (int,float) or not math.isfinite(x) or not -24<=x<=12 for x in (left,right)):
        raise ValueError('Kanal kazancı −24…+12 dB olmalı.')
    return left,right


def validate_mix(mix=None):
    result=dict(balance=0,solo='none',mute_left=False,mute_right=False,
                width=100,mid_gain=0,side_gain=0,invert_left=False,invert_right=False)
    if mix is not None:
        if not isinstance(mix,dict) or set(mix)-set(result):
            raise ValueError('Geçersiz stereo mikser ayarı.')
        result.update(mix)
    balance=result['balance']
    if type(balance) not in (int,float) or not math.isfinite(balance) or not -100<=balance<=100:
        raise ValueError('Balance −100…+100 olmalı.')
    if result['solo'] not in ('none','left','right'):
        raise ValueError('Geçersiz solo seçimi.')
    for key,low,high in (('width',0,200),('mid_gain',-24,12),('side_gain',-24,12)):
        value=result[key]
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError('Geçersiz Mid/Side ayarı: '+key)
    if any(type(result[key]) is not bool for key in ('mute_left','mute_right','invert_left','invert_right')):
        raise ValueError('Geçersiz mute ayarı.')
    return result


def mix_factors(samples,left,right,mix=None):
    gains=validate_gains(left,right)
    mix=validate_mix(mix)
    factors=[]
    for i,gain in enumerate(gains):
        peak=max(abs(x) for x in samples[i::2])
        factor=10**(gain/20)
        if factor>1 and peak:
            factor=max(1,min(factor,28835/peak))
        # Balance attenuates the opposite existing channel, not a mono panner.
        factor*=1-max(0,mix['balance'] if i==0 else -mix['balance'])/100
        if mix['mute_left' if i==0 else 'mute_right'] or mix['solo']==('right' if i==0 else 'left'):
            factor=0
        factors.append(factor)
    return factors


def adjust_stereo(samples,left,right,mix=None):
    mix=validate_mix(mix)
    validate_gains(left,right)
    # Work in floating point until final quantization; linked headroom protection
    # preserves the spatial relationship of transformed channels.
    if (mix['width']!=100 or mix['mid_gain'] or mix['side_gain']
            or mix['invert_left'] or mix['invert_right']):
        mid=10**(mix['mid_gain']/20)
        side=10**(mix['side_gain']/20)*mix['width']/100
        left_sign=-1 if mix['invert_left'] else 1
        right_sign=-1 if mix['invert_right'] else 1
        transformed=array('d')
        for l,r in zip(samples[::2],samples[1::2]):
            l,r=l*left_sign,r*right_sign
            center=(l+r)*.5*mid
            difference=(l-r)*.5*side
            transformed.extend((center+difference,center-difference))
        factors=mix_factors(transformed,left,right,mix)
        peak=max(abs(v*factors[i%2]) for i,v in enumerate(transformed))
        guard=min(1,28835/peak) if peak else 1
        factors=[f*guard for f in factors]
        for i,value in enumerate(transformed):
            samples[i]=max(-32768,min(32767,round(value*factors[i%2])))
        return [20*math.log10(f) if f else -math.inf for f in factors]
    factors=mix_factors(samples,left,right,mix)
    applied=[]
    for i,factor in enumerate(factors):
        applied.append(20*math.log10(factor) if factor else -math.inf)
        for j in range(i,len(samples),2):
            samples[j]=max(-32768,min(32767,round(samples[j]*factor)))
    return applied


def export_stereo(source,destination,start,end,ordinal,signature,left,right,*,mix=None):
    validate_gains(left,right)
    mix=validate_mix(mix)
    destination=Path(destination)
    if destination.suffix.lower()!='.flac':
        raise ValueError('Yeni bir FLAC dosyası seçin.')
    destination=destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError('Mevcut dosyanın üzerine yazılmaz.')
    stage('Stereo ses örnekleri okunuyor')
    samples=stereo_pcm(source,start,end,ordinal,signature)
    check_cancel()
    applied=adjust_stereo(samples,left,right,mix)
    stage(f'Kanal kazançları: sol {applied[0]:+.2f} dB · sağ {applied[1]:+.2f} dB')
    if sys.byteorder!='little':
        samples.byteswap()
    with tempfile.TemporaryDirectory(prefix='.sonalore-stereo-',dir=destination.parent) as folder:
        raw=Path(folder)/'stereo.pcm'
        target=Path(folder)/'stereo.flac'
        with raw.open('wb') as stream:
            samples.tofile(stream)
        check_cancel()
        subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
                        '-f','s16le','-ar',str(RATE),'-ac','2','-i',str(raw),
                        '-c:a','flac',str(target)],check=True,timeout=60,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if flac_sample_count(target)!=len(samples)//2 or probe_media(target,0)['selected']['channels']!=2:
            raise ValueError('Stereo çıktı doğrulanamadı.')
        check_cancel()
        verify_playback_source(source,signature)
        os.link(target,destination)
    return destination
