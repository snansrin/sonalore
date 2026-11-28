import tempfile
import unittest
import uuid
from pathlib import Path
from sonalore.core import digest
from sonalore.source_identity import register,lookup,relink,resolve_source


class SourceIdentityTests(unittest.TestCase):
    def test_independent_ids_and_stability_across_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); root=p/'reports'; a=p/'one.wav'; b=p/'two.wav'
            a.write_bytes(b'same'); b.write_bytes(b'same')
            h=digest(a)
            first=register(root,a,h); uuid.UUID(first)
            self.assertEqual(register(root,a,h),first)
            self.assertNotEqual(register(root,b,h),first)
            self.assertNotEqual(register(root,a,h,1),first)
            a.write_bytes(b'new')
            self.assertNotEqual(register(root,a,digest(a)),first)
            self.assertEqual(lookup(root,first)['sha256'],h)

    def test_relink_preserves_id_and_rejects_changed_or_claimed_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); root=p/'reports'; a=p/'one.wav'; b=p/'moved.wav'; c=p/'other.wav'
            a.write_bytes(b'abc'); c.write_bytes(b'abc')
            h=digest(a); ident=register(root,a,h); register(root,c,h)
            a.rename(b)
            self.assertEqual(relink(root,ident,b,expected_hash=h)['id'],ident)
            self.assertEqual(register(root,b,h),ident)
            with self.assertRaises(ValueError): relink(root,ident,c,expected_hash=h)
            a.write_bytes(b'bad')
            with self.assertRaises(ValueError): relink(root,ident,a,expected_hash=h)
            self.assertEqual(lookup(root,ident)['path'],str(b.resolve()))


    def test_moved_source_exports_correct_clip_without_editing_report(self):
        import wave
        import subprocess
        from sonalore.core import save
        from sonalore.cli import main
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); root=p/'reports'; folder=root/'record'; folder.mkdir(parents=True)
            old=p/'before.wav'; new=p/'after.wav'
            with wave.open(str(old),'wb') as stream:
                stream.setparams((1,2,16000,0,'NONE','not compressed'))
                stream.writeframes(b'\0\0'*16000+b'\0\x40'*16000)
            sha=digest(old); ident=register(root,old,sha)
            data=dict(recording_id=ident,sha256=sha,audio_index=0,source=str(old),
                      source_signature=lookup(root,ident)['signature'],
                      rows=[dict(id='S1',start=1,end=1.25)])
            metadata=folder/'transcript.json'; save(metadata,data); original=metadata.read_bytes()
            old.rename(new)
            relink(root,ident,new,expected_hash=sha)
            self.assertEqual(resolve_source(root,data)['source'],str(new.resolve()))
            self.assertEqual(resolve_source(root,dict(data,sha256='0'*64))['source'],str(old))
            self.assertEqual(resolve_source(root,dict(data,audio_index=1))['source'],str(old))
            output=p/'excerpt.flac'
            self.assertEqual(main(['export-clip',str(metadata),'S1',str(output)]),0)
            result=subprocess.check_output(['ffmpeg','-v','error','-i',str(output),'-f','s16le','-'])
            self.assertEqual(result,b'\0\x40'*4000)
            self.assertEqual(metadata.read_bytes(),original)
