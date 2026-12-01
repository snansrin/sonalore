"""Aggregate human-reviewed summary quality without copying claim text."""
from collections import Counter


def audit_claims(items):
    """Rows are independent human annotations: supported, contradicted, uncertain.
    Optional decision_error flags an incorrectly presented decision or task.
    No model judge and no automatic correctness inference.
    """
    if not isinstance(items,list) or not items:
        raise ValueError('İnsan denetimi kayıtları gerekli.')
    counts=Counter()
    decision_errors=0
    for item in items:
        if not isinstance(item,dict) or item.get('verdict') not in ('supported','contradicted','uncertain'):
            raise ValueError('Geçersiz insan denetimi etiketi.')
        if 'decision_error' in item and type(item['decision_error']) is not bool:
            raise ValueError('Geçersiz karar hata işareti.')
        counts[item['verdict']]+=1
        decision_errors+=item.get('decision_error',False)
    total=len(items)
    return dict(reviewed_claims=total,supported=counts['supported'],contradicted=counts['contradicted'],
                uncertain=counts['uncertain'],decision_errors=decision_errors,
                supported_fraction=counts['supported']/total,minimum_100_reviewed=total>=100,
                human_review_only=True)


def collect_claims(data,notes):
    """Return every displayed claim, including invalid/missing source references."""
    from .core import key
    from .summary import FIELDS
    if not isinstance(data,dict) or not isinstance(data.get('rows'),list) or not isinstance(notes,dict) or not isinstance(notes.get('sections'),dict):
        raise ValueError('Geçersiz rapor yapısı.')
    rows=data['rows']
    source={r['id']:r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str)}
    if len(source)!=len(rows):
        raise ValueError('Kaynak kimlikleri eksik veya yinelenmiş.')
    claims=[]
    groups=[('main_idea',notes.get('main_idea',[]))]+[(category,notes['sections'].get(category,[])) for category in FIELDS]
    for category,items in groups:
        if not isinstance(items,list):
            raise ValueError('Geçersiz not bölümü.')
        for i,note in enumerate(items):
            if not isinstance(note,dict) or not isinstance(note.get('text'),str):
                raise ValueError('Geçersiz not.')
            raw=note.get('refs')
            refs=list(dict.fromkeys(r for r in raw if isinstance(r,str) and r in source)) if isinstance(raw,list) else []
            invalid=not isinstance(raw,list) or not raw or any(not isinstance(r,str) or r not in source for r in raw)
            ident=key([category,i,note])
            claims.append(dict(id=ident,category=category,title=str(note.get('title','')),text=note['text'],
                               owner=note.get('owner'),due=note.get('due'),refs=refs,invalid_references=invalid))
    return claims,source


class AuditSession:
    """Revision-scoped human verdicts, not edits to the original report."""
    def __init__(self,directory):
        from pathlib import Path
        from .core import load,key
        self.directory=Path(directory)
        self.data_file=self.directory/'transcript.json'
        if not self.data_file.is_file():
            self.data_file=self.directory/'batch-transcript.json'
        data=load(self.data_file)
        notes=load(self.directory/'notes.json')
        self.revision=key([data.get('rows'),notes])
        self.claims,self.source=collect_claims(data,notes)
        self.by_id={claim['id']:claim for claim in self.claims}
        self.path=self.directory/f'summary-audit-{self.revision}.json'
        self.verdicts=self.read()

    def read(self):
        from .core import load
        if self.path.is_symlink():
            raise ValueError('Denetim dosyası güvenli değil.')
        try:
            value=load(self.path)
        except FileNotFoundError:
            return {}
        if not isinstance(value,dict) or value.get('version')!=1 or value.get('revision')!=self.revision or not isinstance(value.get('verdicts'),dict):
            raise ValueError('Geçersiz denetim dosyası.')
        verdicts=value['verdicts']
        for ident,v in verdicts.items():
            self.validate(ident,v)
        return verdicts

    def validate(self,ident,value):
        if ident not in self.by_id or not isinstance(value,dict) or set(value)!={'verdict','decision_error'}:
            raise ValueError('Geçersiz iddia denetimi.')
        audit_claims([value])
        if value['decision_error'] and self.by_id[ident]['category'] not in ('actions','decisions'):
            raise ValueError('Karar/görev hatası yalnız ilgili bölümde işaretlenebilir.')

    def mark(self,ident,verdict,decision_error=False):
        from .core import load,key,save
        from .report import report_publish_lock
        value=dict(verdict=verdict,decision_error=decision_error)
        self.validate(ident,value)
        with report_publish_lock(self.directory):
            data=load(self.data_file)
            notes=load(self.directory/'notes.json')
            if key([data.get('rows'),notes])!=self.revision:
                raise ValueError('Rapor değişti. Önceki denetim korunuyor; yeni raporu açın.')
            verdicts=self.read()
            verdicts[ident]=value
            save(self.path,dict(version=1,revision=self.revision,verdicts=verdicts))
            self.verdicts=verdicts
        return self.metrics()

    def metrics(self):
        result=audit_claims(list(self.verdicts.values())) if self.verdicts else dict(
            reviewed_claims=0,supported=0,contradicted=0,uncertain=0,decision_errors=0,
            supported_fraction=None,minimum_100_reviewed=False,human_review_only=True)
        return dict(**result,total_claims=len(self.claims))
