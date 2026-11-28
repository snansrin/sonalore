import tempfile
import unittest
import uuid
from pathlib import Path
from sonalore.core import digest
from sonalore.source_identity import register,lookup,relink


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
