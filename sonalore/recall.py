"""Source-grounded recall view; selection, never new claims or invented priorities."""
from .quality import tokens

RECALL_ORDER=('topics','decisions','actions','risks','questions','projects','details')
RECALL_LABELS=dict(topics='Konu ve ana fikirler',decisions='Neye karar verildi? · Karar adayları',
    actions='Ne yapılmalı? · Görev adayları',risks='Kritik notlar ve riskler',
    questions='Açık kalan sorular',projects='İlgili projeler',details='Hatırlanacak ayrıntılar')


def recall_overview(notes, rows, limit=5):
    """Rank supported notes across the entire recording, not the first chunk.

    Coverage is source-order based (works on batch reports with reset clocks).
    Diversity is lexical and chronological, not an AI confidence score.
    """
    positions={row['id']:i for i,row in enumerate(rows) if isinstance(row,dict) and 'id' in row}
    width=max(1,len(positions))
    result={}
    for category in RECALL_ORDER:
        candidates=[]
        for index,note in enumerate(notes.get(category,[])):
            if not isinstance(note,dict) or not isinstance(note.get('text'),str) or not note['text'].strip():
                continue
            refs=note.get('refs',[])
            if not isinstance(refs,list) or not refs or any(not isinstance(r,str) or r not in positions for r in refs):
                continue
            anchors={min(3,4*positions[r]//width) for r in refs}
            words=set(tokens(note['text']))
            candidates.append((index,note,anchors,words,len(set(refs))))
        selected=[]
        bands=set()
        vocabulary=set()
        while candidates and len(selected)<limit:
            def score(item):
                index,note,anchors,words,count=item
                novelty=len(words-vocabulary)/max(1,len(words))
                return (len(anchors-bands)*3 + novelty*2 + min(count,5)*.3,
                        -index)
            winner=max(candidates,key=score)
            candidates.remove(winner)
            selected.append(winner[1])
            bands.update(winner[2])
            vocabulary.update(winner[3])
        result[category]=selected
    return result


def synthesis_payload(notes,rows,limit):
    """Bounded whole-record candidate digest with original cited evidence.

    Round-robin category selection uses recall diversity; no partial source
    rows or unsupported note IDs are sent to the synthesizer.
    """
    import json
    source={row['id']:row for row in rows}
    ranked=recall_overview(notes,rows,limit=3)
    payload={'notes':[],'evidence':[]}
    added=set()
    for i in range(3):
        for category in RECALL_ORDER:
            if i>=len(ranked[category]):
                continue
            note=ranked[category][i]
            refs=list(dict.fromkeys(note['refs']))
            # A multi-source claim must keep all its references or be omitted.
            # Never shrink a source row or erase uncertainty to fit the budget.
            evidence=list(payload['evidence'])
            for ident in refs:
                if ident in added:
                    continue
                row=source[ident]
                compact=dict(id=ident,speaker=row.get('speaker','UNKNOWN'),text=row['text'])
                if row.get('speaker_status'):
                    compact['speaker_status']=row['speaker_status']
                evidence.append(compact)
            candidate=dict(category=category,text=note['text'],refs=refs)
            proposal=dict(notes=payload['notes']+[candidate],evidence=evidence)
            if len(json.dumps(proposal,ensure_ascii=False).encode('utf-8'))<=limit:
                payload=proposal
                added.update(refs)
    return payload
