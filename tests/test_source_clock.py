import array
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from sonalore.core import normalize
from sonalore.media_clock import media_clock,probe_media,audio_selector,interval_pcm
from sonalore.waveform import waveform
from sonalore.core import save
from sonalore.cli import main
from sonalore.review import playback_command


class SourceClockTests(unittest.TestCase):
    def test_invalid_or_unknown_media_metadata(self):
        doc=dict(format=dict(start_time='N/A',duration='N/A'),streams=[
            dict(index=2,codec_type='audio',time_base='1/0',start_time='N/A')])
        clock=media_clock(doc)
        self.assertIsNone(clock['origin'])
        self.assertIsNone(clock['selected']['time_base'])
        self.assertIsNone(clock['selected']['relative_start'])
        for invalid in (-1,True,'1'):
            with self.assertRaises(ValueError): audio_selector(invalid)
        with self.assertRaises(ValueError): media_clock(doc,1)
        with self.assertRaises(ValueError): media_clock(dict(streams=[]))

    def test_real_offset_multitrack_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); source=home/'offset.mkv'
            cmd=['ffmpeg','-hide_banner','-v','error',
                 '-f','lavfi','-i','color=c=black:s=32x32:r=25:d=2',
                 '-itsoffset','0.7','-f','lavfi','-i','sine=frequency=440:sample_rate=16000:duration=1',
                 '-itsoffset','0.2','-f','lavfi','-i','sine=frequency=880:sample_rate=16000:duration=1',
                 '-map','0:v','-map','1:a','-map','2:a','-c:v','ffv1','-c:a','pcm_s16le',
                 '-disposition:a:0','0','-disposition:a:1','default',
                 '-metadata:s:a:0','language=tur','-metadata:s:a:1','language=eng',str(source)]
            subprocess.run(cmd,check=True,capture_output=True,timeout=30)
            clock=probe_media(source)
            self.assertEqual(clock['origin'],0.)
            self.assertEqual(clock['selected']['stream_index'],1)
            self.assertEqual(clock['selected']['language'],'tur')
            self.assertAlmostEqual(clock['duration'],2.,delta=.1)
            self.assertTrue(clock['tracks'][1]['default'])
            self.assertEqual(probe_media(source,1)['selected']['stream_index'],2)
            for ordinal,offset,frequency in ((0,.7,440),(1,.2,880)):
                selected=clock['tracks'][ordinal]
                self.assertAlmostEqual(selected['relative_start'],offset,delta=.1)
                self.assertEqual(selected['channels'],1)
                self.assertEqual(selected['codec'],'pcm_s16le')
                self.assertTrue(selected['time_base'])
                wav=home/f'track-{ordinal}.wav'
                normalize(source,wav,audio_index=ordinal)
                with wave.open(str(wav),'rb') as stream:
                    pcm=array.array('h',stream.readframes(stream.getnframes()))
                first=next(i for i,v in enumerate(pcm) if abs(v)>20)
                self.assertAlmostEqual(first/16000,offset,delta=.1)
                crossings=sum(a<=0<b for a,b in zip(pcm,pcm[1:]))
                self.assertAlmostEqual(crossings,frequency,delta=5)
                # Clip and full normalization use the same track and timebase.
                clip=home/f'track-{ordinal}.flac'
                normalize(source,clip,interval=(offset+.1,offset+.35),audio_index=ordinal)
                raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(clip),'-f','s16le','-'])
                self.assertEqual(len(raw),8000)
                sample=array.array('h',raw)
                self.assertAlmostEqual(sum(a<=0<b for a,b in zip(sample,sample[1:])),frequency/4,delta=3)
                with patch('sonalore.review.shutil.which',return_value='ffplay'):
                    play=playback_command(source,offset+.1,.25,audio_index=ordinal)
                self.assertEqual(play[play.index('-ast')+1],f'a:{ordinal}')
                actual=interval_pcm(source,offset+.1,offset+.35,audio_index=ordinal)
                self.assertEqual(actual,raw)
                view=waveform(source,0,offset+.2,audio_index=ordinal)
                self.assertTrue(all(v==0 for v in view['peaks'][:int(offset/(offset+.2)*len(view['peaks']))-2]))
                metadata=home/f'track-{ordinal}.json'
                save(metadata,dict(source=str(source),audio_index=ordinal,rows=[dict(id='S1',start=offset+.1,end=offset+.35)]))
                exported=home/f'export-{ordinal}.flac'
                self.assertEqual(main(['export-clip',str(metadata),'S1',str(exported)]),0)
                out=subprocess.check_output(['ffmpeg','-v','error','-i',str(exported),'-f','s16le','-'])
                self.assertEqual(out,raw)
