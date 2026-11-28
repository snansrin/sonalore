import struct
import unittest
import zlib
from pathlib import Path
from sonalore.ui_theme import APP_ICON


class BrandAssetTests(unittest.TestCase):
    def test_multisize_quill_icon(self):
        raw=APP_ICON.read_bytes()
        self.assertEqual(raw[:6],b'\0\0\1\0\t\0')
        self.assertEqual(raw,APP_ICON.with_name('SonaLore.ico').read_bytes())
        sizes=[]
        for i in range(9):
            w,h,_,_,planes,bpp,length,offset=struct.unpack_from('<BBBBHHII',raw,6+16*i)
            w,h=w or 256,h or 256
            self.assertEqual(w,h); self.assertEqual(planes,1)
            image=raw[offset:offset+length]
            self.assertEqual(len(image),length)
            sizes.append(w)
            if w<64:
                self.assertEqual(struct.unpack_from('<IiiHH',image),(40,w,2*w,1,32))
            else:
                self.assertEqual(image[:8],b'\x89PNG\r\n\x1a\n')
                self.assertEqual(struct.unpack_from('>II',image,16),(w,w))
                pos=8
                while pos<len(image):
                    size=struct.unpack_from('>I',image,pos)[0]
                    end=pos+8+size
                    self.assertEqual(zlib.crc32(image[pos+4:end]),struct.unpack_from('>I',image,end)[0])
                    pos=end+4
                self.assertEqual(pos,len(image))
        self.assertEqual(sizes,[16,24,32,40,48,64,96,128,256])

    def test_sidebar_brand_is_32px_png(self):
        from importlib.resources import files
        data=files('sonalore').joinpath('logo.png').read_bytes()
        self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack_from('>II',data,16),(32,32))
        self.assertEqual(data[25],6) # RGBA
        pos=8; payload=b''
        while pos<len(data):
            n=struct.unpack_from('>I',data,pos)[0]
            if data[pos+4:pos+8]==b'IDAT': payload+=data[pos+8:pos+8+n]
            pos+=12+n
        pixels=zlib.decompress(payload)
        self.assertEqual(pixels[4],0) # transparent upper-left, no black frame
        stride=1+32*4
        for x,y in ((0,0),(0,31),(31,0),(31,31)):
            self.assertEqual(pixels[y*stride+1+x*4+3],0)
        r,g,b,a=pixels[4*stride+1+19*4:4*stride+1+20*4]
        self.assertLess(max(r,g,b),125)
        self.assertEqual(a,255)
        self.assertEqual(pixels[16*stride+1+16*4+3],255)
        colors = [pixels[y*stride+1+x*4:y*stride+5+x*4] for y in range(32) for x in range(32)]
        self.assertTrue(any(r > 230 and g > 180 and b < r and a == 255 for r,g,b,a in colors))

    def test_recolor_keeps_the_existing_desktop_silhouette_and_gold_mask(self):
        old = APP_ICON.with_name('SonaLore-quill-v4.ico').read_bytes()
        new = APP_ICON.read_bytes()
        for variant in range(5):
            entries = []
            for raw in (old, new):
                size, _, _, _, _, _, _, offset = struct.unpack_from('<BBBBHHII',raw,6+16*variant)
                entries.append([tuple(raw[i:i+4]) for i in range(offset+40,offset+40+size*size*4,4)])
            self.assertEqual([p[3] for p in entries[0]], [p[3] for p in entries[1]])
            # A fully covered gold source pixel remains gold at the same location.
            for before, after in zip(*entries):
                if before == (83,174,234,255):
                    self.assertEqual(after, (193,238,255,255))
