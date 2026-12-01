"""Match verified source-time bookmarks to transcript intervals."""
from bisect import bisect_left
from .waveform_marks import marker_file,read_markers


def source_marks(home,data):
    source=data.get('source')
    signature=data.get('source_signature')
    if not source or not isinstance(signature,list) or len(signature)!=3:
        return []
    from .media_clock import track_index
    return read_markers(marker_file(home,source,signature,track_index(data)))


def match_marks(rows,marks):
    """Use half-open intervals, including every simultaneous speaker."""
    marks=sorted(marks,key=lambda m:m['ms'])
    times=[m['ms']/1000 for m in marks]
    matches={}
    for ident,row in rows.items():
        a=bisect_left(times,row['start'])
        b=bisect_left(times,row['end'])
        if a<b:
            matches[ident]=marks[a:b]
    return matches


def marked_extract(rows,matches,marks):
    """Group source-linked excerpts by marker, including unmatched markers."""
    by_time={m['ms']:[] for m in marks}
    for ident,row in rows.items():
        for mark in matches.get(ident,[]):
            by_time[mark['ms']].append(ident)
    return [(mark,by_time[mark['ms']]) for mark in sorted(marks,key=lambda m:m['ms'])]
