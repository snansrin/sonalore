"""Bounded non-destructive edit history for ordered source intervals."""
from .waveform_clip import validate_intervals

MAX_HISTORY=50


class PartHistory:
    def __init__(self,parts):
        self.current=self.checked(parts)
        self.past=[]
        self.future=[]

    @staticmethod
    def checked(parts):
        return tuple(validate_intervals(parts)) if parts else ()

    def commit(self,parts):
        next_state=self.checked(parts)
        if next_state==self.current:
            return False
        self.past.append(self.current)
        self.past=self.past[-MAX_HISTORY:]
        self.current=next_state
        self.future.clear()
        return True

    def undo(self):
        if self.past:
            self.future.append(self.current)
            self.current=self.past.pop()
        return list(self.current)

    def redo(self):
        if self.future:
            self.past.append(self.current)
            self.current=self.future.pop()
        return list(self.current)


def split_part(parts,index,at):
    a,b=parts[index]
    if not a+.1<=at<=b-.1:
        raise ValueError('Her iki bölüm en az 0,1 saniye olmalı.')
    return validate_intervals([*parts[:index],(a,at),(at,b),*parts[index+1:]])


def replace_part(parts,index,start,end):
    return validate_intervals([*parts[:index],(start,end),*parts[index+1:]])


def trim_edge(part,edge,delta):
    """Inward-only trim in source seconds; retain at least 100 ms."""
    import math
    a,b=part
    if edge not in ('left','right') or not math.isfinite(delta):
        raise ValueError('Geçersiz kırpma hareketi.')
    if b-a<=.1:
        return part
    if edge=='left':
        return max(a,min(b-.1,a+delta)),b
    return a,min(b,max(a+.1,b+delta))


def sequence_layout(parts):
    """Map source sections to contiguous output time (before crossfade)."""
    offset=0.
    rows=[]
    for start,end in parts:
        duration=end-start
        rows.append((offset,offset+duration,start,end))
        offset+=duration
    return rows
