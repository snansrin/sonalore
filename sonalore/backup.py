"""Explicit local backup and restore to a NEW folder; no live workspace overwrite."""
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZIP_STORED
from .storage import is_link
from .progress import check_cancel

ROOT_FILES={'workspace.json','workspace.previous.json','vocabulary-profiles.json'}
ROOT_DIRS={'reports','recordings'}
MANIFEST='sonalore-backup.json'
LIMIT=100000
BLOCK=1024*1024


def safe_name(name):
    if not isinstance(name,str) or not name or len(name)>4096 or '\\' in name or ':' in name:
        raise ValueError('Güvensiz yedek yolu.')
    path=PurePosixPath(name)
    if path.as_posix()!=name or path.is_absolute() or any(
        p in ('','.','..') or p.endswith((' ','.')) or any(ord(c)<32 or c in '<>"|?*' for c in p)
        or p.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}
        for p in path.parts):
        raise ValueError('Güvensiz yedek yolu.')
    if (len(path.parts)==1 and name in ROOT_FILES) or (len(path.parts)>1 and path.parts[0] in ROOT_DIRS):
        return path
    raise ValueError('Yedek kapsamı dışındaki dosya.')


def file_state(path):
    info=path.lstat()
    if is_link(path) or not stat.S_ISREG(info.st_mode):
        raise ValueError('Yedek yalnızca normal dosyaları destekler.')
    return info.st_size,info.st_mtime_ns,info.st_ino,info.st_dev


def inventory(home):
    if is_link(home) or not home.is_dir():
        raise ValueError('Veri klasörü güvenli değil.')
    entries={}
    pending=[home/name for name in sorted(ROOT_FILES|ROOT_DIRS) if (home/name).exists() or (home/name).is_symlink()]
    while pending:
        check_cancel()
        path=pending.pop()
        if is_link(path):
            raise ValueError('Yedek kapsamında bağlantı veya junction bulundu.')
        if path.name=='.publish.lock':
            continue
        if path.name.startswith(('.report-backup-','.report-','.restore-')) or path.name.endswith(('-wal','-shm','-journal')):
            raise ValueError('Tamamlanmamış işlem var; Studio kapalıyken tekrar deneyin.')
        if path.is_dir():
            pending.extend(path.iterdir())
            continue
        name=path.relative_to(home).as_posix()
        safe_name(name)
        entries[name]=file_state(path)
        if len(entries)>LIMIT:
            raise ValueError('Yedek dosya sayısı sınırı aşıldı.')
    if len({n.casefold() for n in entries})!=len(entries):
        raise ValueError('Platformlar arası dosya adı çakışması.')
    return entries


def transfer(src,dst,expected):
    h=hashlib.sha256()
    size=0
    while True:
        check_cancel()
        chunk=src.read(BLOCK)
        if not chunk: break
        size+=len(chunk)
        if size>expected:
            raise ValueError('Yedek dosya boyutu değişti.')
        h.update(chunk)
        if dst is not None: dst.write(chunk)
    if size!=expected:
        raise ValueError('Yedek dosya eksik.')
    return h.hexdigest()


def manifest(archive):
    infos=archive.infolist()
    names=[i.filename for i in infos]
    if len(infos)>LIMIT+1 or len({n.casefold() for n in names})!=len(names) or MANIFEST not in names:
        raise ValueError('Yedek dosya listesi geçersiz.')
    m=archive.getinfo(MANIFEST)
    if m.file_size>32*1024**2:
        raise ValueError('Yedek manifesti çok büyük.')
    data=json.loads(archive.read(m))
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('files'),dict):
        raise ValueError('Geçersiz yedek manifesti.')
    files=data['files']
    if set(names)!={MANIFEST,*files}:
        raise ValueError('Yedek manifesti ve dosya listesi uyuşmuyor.')
    for name,entry in files.items():
        safe_name(name)
        info=archive.getinfo(name)
        mode=info.external_attr>>16
        if (info.is_dir() or stat.S_ISLNK(mode) or not isinstance(entry,dict)
            or type(entry.get('bytes')) is not int or entry['bytes']<0 or entry['bytes']!=info.file_size
            or not isinstance(entry.get('sha256'),str) or not re.fullmatch('[0-9a-f]{64}',entry['sha256'])):
            raise ValueError('Geçersiz yedek dosya kaydı.')
    return files


def verify(path,target=None):
    with ZipFile(path) as archive:
        files=manifest(archive)
        # Detect file/parent collisions before creating any extracted paths.
        folded={n.casefold() for n in files}
        for name in files:
            if any(p.as_posix().casefold() in folded for p in safe_name(name).parents if p.as_posix()!='.'):
                raise ValueError('Yedek dosya/klasör çakışması.')
        for name,entry in files.items():
            with archive.open(name) as src:
                if target is None:
                    actual=transfer(src,None,entry['bytes'])
                else:
                    out=target.joinpath(*safe_name(name).parts)
                    out.parent.mkdir(parents=True,exist_ok=True)
                    with out.open('xb') as dst:
                        actual=transfer(src,dst,entry['bytes'])
                if actual!=entry['sha256']:
                    raise ValueError('Yedek SHA-256 doğrulaması başarısız.')
    return dict(files=len(files),bytes=sum(x['bytes'] for x in files.values()))


def create(home,destination):
    home=Path(home).absolute()
    destination=Path(destination).absolute()
    if destination.exists() or destination.is_symlink() or destination.resolve().is_relative_to(home.resolve()):
        raise ValueError('Yedek için veri klasörü dışında yeni bir dosya seçin.')
    before=inventory(home)
    if not before:
        raise ValueError('Yedeklenecek veri bulunamadı.')
    with tempfile.TemporaryDirectory(prefix='.sonalore-backup-',dir=destination.parent) as tmp:
        staged=Path(tmp)/'backup.zip'
        files={}
        with ZipFile(staged,'w',compression=ZIP_STORED,allowZip64=True) as archive:
            for name,state in sorted(before.items()):
                path=home.joinpath(*safe_name(name).parts)
                if file_state(path)!=state:
                    raise ValueError('Veri değişti; Studio kapalıyken tekrar deneyin.')
                with path.open('rb') as src, archive.open(name,'w',force_zip64=True) as dst:
                    hashed=transfer(src,dst,state[0])
                if file_state(path)!=state:
                    raise ValueError('Veri yedek sırasında değişti.')
                files[name]=dict(bytes=state[0],sha256=hashed)
            archive.writestr(MANIFEST,json.dumps(dict(version=1,files=files),ensure_ascii=False))
        if inventory(home)!=before:
            raise ValueError('Veri yedek sırasında değişti.')
        result=verify(staged)
        if os.name=='posix': staged.chmod(0o600)
        # Atomic no-overwrite publication on filesystems supporting hard links.
        # Fail safely rather than replace an existing destination.
        os.link(staged,destination)
    return result


def restore(backup,destination):
    destination=Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError('Geri yükleme için mevcut olmayan yeni klasör gerekli.')
    with tempfile.TemporaryDirectory(prefix='.sonalore-restore-',dir=destination.parent) as tmp:
        target=Path(tmp)/'data'
        target.mkdir(mode=0o700)
        result=verify(backup,target)
        if destination.exists() or destination.is_symlink():
            raise ValueError('Hedef klasör sonradan oluşturuldu.')
        target.rename(destination)
    return result
