"""Source-bound real peak summaries for an ordered audio edit timeline."""
import subprocess
from .review import verify_playback_source
from .waveform import playback_waveform
from .waveform_clip import validate_intervals


def load_part_peaks(context,parts,cancel,events):
    path,signature,ordinal=context
    try:
        verify_playback_source(path,signature)
        for a,b in dict.fromkeys(validate_intervals(parts)):
            if cancel.is_set():
                return
            try:
                data=playback_waveform(path,a,b-a,audio_index=ordinal)
                verify_playback_source(path,signature)
            except (OSError,ValueError,subprocess.SubprocessError):
                data=None
            if not cancel.is_set():
                events.put(((a,b),data))
    except (OSError,ValueError,subprocess.SubprocessError):
        return
    finally:
        events.put((None,None))


def visible_peaks(cache,part):
    """Reuse only bins whose source-time centers lie inside a trimmed section."""
    a,b=part
    candidates=[(key,data) for key,data in cache.items()
                if data and key[0]<=a and b<=key[1]]
    if not candidates:
        return []
    _,data=min(candidates,key=lambda pair:pair[0][1]-pair[0][0])
    peaks=data['peaks']
    if not peaks:
        return []
    step=(data['end']-data['start'])/len(peaks)
    return [((t-a)/(b-a),peak) for i,peak in enumerate(peaks)
            if a<=(t:=data['start']+(i+.5)*step)<b]


def reorder_part(parts,source,target):
    result=list(parts)
    if 0<=source<len(result) and 0<=target<len(result):
        result.insert(target,result.pop(source))
    return result
