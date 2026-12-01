"""Read-only local audio project catalogue with identity-checked reopening."""
from pathlib import Path
from itertools import islice
from .core import load
from .storage import is_link,HASH_FILE
from .waveform_project import project_path,project_identity,load_project,MAX_PROJECT_BYTES
from .waveform_draft import draft_path,load_draft,draft_state

MAX_SCAN=500


def read_entry(home,path,kind):
    if is_link(path) or not path.is_file() or path.stat().st_size>MAX_PROJECT_BYTES:
        raise ValueError('Geçersiz proje dosyası.')
    data=load(path)
    if not isinstance(data,dict) or type(data.get('version')) is not int or data['version']!=1:
        raise ValueError('Geçersiz proje sürümü.')
    identity=data.get('identity')
    if (not isinstance(identity,list) or len(identity)!=3 or
            not isinstance(identity[0],str) or not Path(identity[0]).is_absolute() or
            not isinstance(identity[1],list) or len(identity[1])!=3 or
            any(type(n) is not int for n in identity[1]) or
            type(identity[2]) is not int or identity[2]<0):
        raise ValueError('Geçersiz proje kimliği.')
    expected=(draft_path if kind=='draft' else project_path)(home,identity)
    if expected!=path:
        raise ValueError('Proje adı kimlikle uyuşmuyor.')
    state=draft_state(data.get('parts'),data.get('effects'),data.get('crossfade',0))
    if kind=='saved' and not state['parts']:
        raise ValueError('Boş kayıtlı proje.')
    return dict(path=path,kind=kind,identity=identity,mtime=path.stat().st_mtime,
                name=Path(identity[0]).name,count=len(state['parts']),
                duration=sum(b-a for a,b in state['parts']))


def list_projects(home):
    home=Path(home)
    entries=[]
    skipped=0
    limited=False
    for kind,folder in (('saved','waveform-projects'),('draft','waveform-drafts')):
        root=home/folder
        if not root.exists() or is_link(root):
            continue
        try:
            for i,path in enumerate(islice(root.iterdir(),MAX_SCAN+1)):
                if i==MAX_SCAN:
                    limited=True
                    break
                if not HASH_FILE.fullmatch(path.name):
                    continue
                try:
                    entries.append(read_entry(home,path,kind))
                except (OSError,ValueError,TypeError):
                    skipped+=1
        except OSError:
            skipped+=1
    entries.sort(key=lambda row:(row['mtime'],str(row['path'])),reverse=True)
    return entries,skipped,limited


def filter_projects(entries,query):
    terms=query.casefold().split()
    return [row for row in entries if all(term in
        (row['name']+' '+row['identity'][0]+' '+('taslak' if row['kind']=='draft' else 'proje')).casefold()
        for term in terms)]


def reopen_project(home,row):
    # Re-read the catalogue file and verify the actual media before opening.
    current=read_entry(Path(home),row['path'],row['kind'])
    if current['identity']!=row['identity']:
        raise ValueError('Proje kimliği değişti.')
    identity=project_identity(*current['identity'])
    if current['kind']=='draft':
        state=load_draft(home,*identity)
    else:
        state=draft_state(load_project(home,*identity))
    if not state['parts']:
        raise ValueError('Bu taslakta ses bölümü yok.')
    return identity,state
