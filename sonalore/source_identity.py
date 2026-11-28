"""Local recording identity catalog, independent of analysis/cache identity."""
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from .core import digest
from .media_clock import audio_selector, track_index

NAME='.recording-identities.sqlite3'
SCHEMA="""CREATE TABLE IF NOT EXISTS recording (
    id TEXT PRIMARY KEY, path TEXT NOT NULL, path_key TEXT NOT NULL,
    sha256 TEXT NOT NULL, audio_index INTEGER NOT NULL,
    size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, inode INTEGER NOT NULL,
    UNIQUE(path_key,sha256,audio_index)
)"""


def path_key(path):
    return os.path.normcase(str(path))


def checked_hash(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value):
        raise ValueError('Kaynak sağlama toplamı geçersiz.')
    return value


def file_state(path):
    path=Path(path).resolve(strict=True)
    if not path.is_file(): raise ValueError('Kaynak dosya bulunamadı.')
    st=path.stat()
    return path,(st.st_size,st.st_mtime_ns,st.st_ino)


@contextmanager
def transaction(root,write=False):
    root=Path(root)
    if write: root.mkdir(parents=True,exist_ok=True)
    path=root/NAME
    if path.is_symlink(): raise ValueError('Kayıt kimliği deposu güvenli değil.')
    if not write and not path.is_file():
        yield None
        return
    conn=sqlite3.connect(path,timeout=5)
    try:
        conn.row_factory=sqlite3.Row
        if write:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(SCHEMA)
        yield conn
        if write: conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def decoded(row):
    return dict(id=row['id'],path=row['path'],sha256=row['sha256'],
                audio_index=row['audio_index'],signature=[row['size'],row['mtime_ns'],row['inode']]) if row else None


def register(root,path,sha256,audio_index=0,*,signature=None):
    """Reuse only the same local source path, content and track; do not dedup recordings."""
    sha256=checked_hash(sha256)
    audio_selector(audio_index)
    path,state=file_state(path)
    if signature is not None and tuple(signature)!=state:
        raise ValueError('Kaynak dosya değişti.')
    if signature is None and digest(path)!=sha256:
        raise ValueError('Kaynak içeriği eşleşmiyor.')
    if file_state(path)[1]!=state: raise ValueError('Kaynak dosya değişti.')
    with transaction(root,True) as conn:
        row=conn.execute('SELECT id FROM recording WHERE path_key=? AND sha256=? AND audio_index=?',
                         (path_key(path),sha256,audio_index)).fetchone()
        if row:
            ident=row['id']
            conn.execute('UPDATE recording SET path=?,size=?,mtime_ns=?,inode=? WHERE id=?',
                         (str(path),*state,ident))
        else:
            ident=str(uuid.uuid4())
            conn.execute('INSERT INTO recording VALUES (?,?,?,?,?,?,?,?)',
                         (ident,str(path),path_key(path),sha256,audio_index,*state))
        return ident


def lookup(root,ident):
    with transaction(root) as conn:
        if conn is None: return None
        return decoded(conn.execute('SELECT * FROM recording WHERE id=?',(ident,)).fetchone())


def relink(root,ident,candidate,*,expected_hash):
    """Explicitly bind a moved, byte-identical source; never silently switch content."""
    expected_hash=checked_hash(expected_hash)
    existing=lookup(root,ident)
    if existing is None or existing['sha256']!=expected_hash:
        raise ValueError('Kayıt kimliği veya kaynak özeti eşleşmiyor.')
    path,state=file_state(candidate)
    if digest(path)!=expected_hash or file_state(path)[1]!=state:
        raise ValueError('Seçilen dosyanın içeriği aynı değil.')
    with transaction(root,True) as conn:
        row=conn.execute('SELECT * FROM recording WHERE id=?',(ident,)).fetchone()
        if decoded(row)!=existing:
            raise ValueError('Kayıt başka bir işlem tarafından değiştirildi.')
        if file_state(path)[1]!=state:
            raise ValueError('Kaynak dosya değişti.')
        try:
            conn.execute('UPDATE recording SET path=?,path_key=?,size=?,mtime_ns=?,inode=? WHERE id=?',
                         (str(path),path_key(path),*state,ident))
        except sqlite3.IntegrityError as error:
            raise ValueError('Bu kaynak başka bir kayıt kimliğine bağlı.') from error
        return decoded(conn.execute('SELECT * FROM recording WHERE id=?',(ident,)).fetchone())


def resolve_source(root,data):
    """Return a view of stored report metadata, never mutate a report revision."""
    ident=data.get('recording_id')
    if not isinstance(ident,str) or not ident or not isinstance(data.get('sha256'),str):
        return data
    try:
        binding=lookup(root,ident)
        if not binding or binding['sha256']!=checked_hash(data['sha256']):
            return data
        if binding['audio_index']!=track_index(data):
            return data
        path=Path(binding['path'])
        if not path.is_absolute():
            return data
        return dict(data,source=str(path),source_signature=binding['signature'])
    except (OSError,ValueError,TypeError,sqlite3.Error):
        # A missing/corrupt catalog never redirects an existing report to another file.
        return data
