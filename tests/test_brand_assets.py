import struct
import unittest
import zlib
from pathlib import Path
from sonalore.ui_theme import APP_ICON


class BrandAssetTests(unittest.TestCase):
    def test_multisize_quill_icon(self):
        raw=APP_ICON.read_bytes()
        self.assertEqual(raw[:6],b'\0\0\1\0\7\0')
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(raw,(root/'SonaLore.ico').read_bytes())
        self.assertEqual(raw,(root/'SonaLore-quill-v5.ico').read_bytes())
        sizes=[]
        for i in range(7):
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
        self.assertEqual(sizes,[16,24,32,48,64,128,256])

    def logo_pixels(self):
        from importlib.resources import files
        data=files('sonalore').joinpath('logo.png').read_bytes()
        self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack_from('>II',data,16),(32,32))
        self.assertEqual(data[25],6)
        pos=8; payload=b''
        while pos<len(data):
            n=struct.unpack_from('>I',data,pos)[0]
            if data[pos+4:pos+8]==b'IDAT': payload+=data[pos+8:pos+8+n]
            pos+=12+n
        raw=zlib.decompress(payload)
        self.assertEqual(len(raw),32*129)
        self.assertTrue(all(raw[y*129]==0 for y in range(32)))
        return {(x,y):tuple(raw[y*129+1+x*4:y*129+5+x*4])
                for y in range(32) for x in range(32)}

    def test_sidebar_brand_is_transparent_gold_quill_with_connected_wave(self):
        pixels=self.logo_pixels()
        for x,y in ((0,0),(0,31),(31,0),(31,31),(4,4)):
            self.assertEqual(pixels[x,y][3],0)
        opaque={pos for pos,(r,g,b,a) in pixels.items() if a>=128}
        self.assertGreater(len(opaque),40)
        self.assertTrue(any(x<12 and y>16 for x,y in opaque))
        self.assertTrue(any(x>20 and y<15 for x,y in opaque))
        self.assertTrue(all(r>g>b for r,g,b,a in pixels.values() if a))
        # One connected silhouette: wave flows into the feather's nib.
        visited=set(); todo=[next(iter(opaque))]
        while todo:
            x,y=todo.pop()
            if (x,y) in visited: continue
            visited.add((x,y))
            todo.extend((x+dx,y+dy) for dx in (-1,0,1) for dy in (-1,0,1)
                        if (x+dx,y+dy) in opaque and (x+dx,y+dy) not in visited)
        self.assertEqual(visited,opaque)

    def test_icon_and_transparent_logo_use_same_gold_drawing(self):
        raw=APP_ICON.read_bytes()
        _,_,_,_,_,_,length,offset=struct.unpack_from('<BBBBHHII',raw,6+16*2)
        image=raw[offset:offset+length]
        core=0
        for (x,y),(r,g,b,a) in self.logo_pixels().items():
            if a==255:
                start=40+((31-y)*32+x)*4
                self.assertEqual(tuple(image[start:start+4]),(b,g,r,255))
                core+=1
        self.assertGreater(core,40)
