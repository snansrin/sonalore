import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from sonalore.recorder import flac_sample_count
from sonalore.waveform_clip import export_waveform_clip


class WaveformClipTests(unittest.TestCase):
    def test_real_flac_export_preserves_source_and_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'input.wav'
            destination = Path(folder)/'selected.flac'
            with wave.open(str(source), 'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<16000h', *(round(12000*math.sin(i*.2)) for i in range(16000))))
            original = source.read_bytes()
            stat = source.stat()
            signature = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
            export_waveform_clip(source, destination, .5, 1.25, 0, signature)
            self.assertEqual(flac_sample_count(destination), 12000)
            self.assertEqual(source.read_bytes(), original)
            prior = destination.read_bytes()
            with self.assertRaises(ValueError):
                export_waveform_clip(source, destination, 0, .5, 0, signature)
            self.assertEqual(destination.read_bytes(), prior)
            with self.assertRaises(ValueError):
                export_waveform_clip(source, Path(folder)/'wrong.wav', 0, .5, 0, signature)
            source.write_bytes(b'changed')
            missing = Path(folder)/'changed.flac'
            with self.assertRaises(ValueError):
                export_waveform_clip(source, missing, 0, .5, 0, signature)
            self.assertFalse(missing.exists())

    def test_sequence_preserves_order_and_sample_count(self):
        from sonalore.waveform_clip import export_waveform_sequence
        from sonalore.media_clock import interval_pcm
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'source.wav'
            destination = Path(folder)/'sequence.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<32000h',*([1000]*16000+[-1000]*16000)))
            before = source.read_bytes()
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            export_waveform_sequence(source,destination,[(1.1,1.6),(.1,.6)],0,sig)
            self.assertEqual(flac_sample_count(destination),16000)
            pcm = interval_pcm(destination,0,1)
            self.assertLess(struct.unpack_from('<h',pcm,200)[0],0)
            self.assertGreater(struct.unpack_from('<h',pcm,18000)[0],0)
            self.assertEqual(source.read_bytes(),before)
            with self.assertRaises(ValueError):
                export_waveform_sequence(source,destination,[(0,.5)],0,sig)

    def test_sequence_bounds(self):
        from sonalore.waveform_clip import validate_intervals
        self.assertEqual(validate_intervals([(2,3),(0,1)]),[(2.,3.),(0.,1.)])
        for bad in ([],[(0,1)]*21,[(0,1000),(0,1000)],[(1,0)],[(0,float('nan'))]):
            with self.assertRaises(ValueError):
                validate_intervals(bad)

    def test_effects_gain_and_fades_preserve_samples(self):
        from sonalore.media_clock import interval_pcm
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'tone.wav'
            destination = Path(folder)/'effects.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<16000h',*([4000]*16000)))
            original = source.read_bytes()
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            export_waveform_clip(source,destination,0,1,0,sig,
                                 effects={'gain':6,'fade_in':.2,'fade_out':.2})
            self.assertEqual(flac_sample_count(destination),16000)
            pcm = interval_pcm(destination,0,1)
            self.assertLess(abs(struct.unpack_from('<h',pcm,10)[0]),100)
            self.assertGreater(struct.unpack_from('<h',pcm,16000)[0],7500)
            self.assertLess(abs(struct.unpack_from('<h',pcm,31990)[0]),100)
            self.assertEqual(source.read_bytes(),original)

    def test_effect_validation_rejects_nonfinite_and_invalid_values(self):
        from sonalore.clip_effects import validate_effects
        for bad in ({'gain':float('nan')},{'fade_in':6},{'peak':1},{'unknown':True}):
            with self.assertRaises(ValueError):
                validate_effects(bad)

    def test_equalizer_boost_and_peak_protection(self):
        from sonalore.media_clock import interval_pcm
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'tone.wav'
            boosted = Path(folder)/'boosted.flac'
            loud = Path(folder)/'loud.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<16000h',*(round(5000*math.sin(2*math.pi*1000*i/16000)) for i in range(16000))))
            original = source.read_bytes()
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            export_waveform_clip(source,boosted,0,1,0,sig,effects={'eq':[0,0,6,0,0]})
            export_waveform_clip(source,loud,0,1,0,sig,effects={'eq':[0,0,6,0,0],'gain':12})
            for dest,lower,upper in [(boosted,9500,10500),(loud,27000,29500)]:
                self.assertEqual(flac_sample_count(dest),16000)
                values = struct.unpack('<16000h',interval_pcm(dest,0,1))
                peak = max(abs(n) for n in values[4000:])
                self.assertGreater(peak,lower)
                self.assertLess(peak,upper)
            self.assertEqual(source.read_bytes(),original)

    def test_eq_profiles_and_validation(self):
        from sonalore.clip_effects import EQ_PROFILES, validate_effects
        for profile in EQ_PROFILES.values():
            self.assertEqual(validate_effects({'eq':profile})['eq'],list(profile))
        for bad in ([0]*4,[0,0,7,0,0],[0,0,float('nan'),0,0],[0,0,True,0,0]):
            with self.assertRaises(ValueError):
                validate_effects({'eq':bad})

    def test_dynamics_and_limiter_preserve_duration_and_bound_peak(self):
        from sonalore.media_clock import interval_pcm
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'dynamic.wav'
            compressed = Path(folder)/'compressed.flac'
            limited = Path(folder)/'limited.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<32000h',*(round((2000 if i<16000 else 24000)*
                                    math.sin(2*math.pi*1000*i/16000)) for i in range(32000))))
            original = source.read_bytes()
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            export_waveform_clip(source,compressed,0,2,0,sig,effects={'dynamics':'Konuşma dengeleme'})
            export_waveform_clip(source,limited,0,2,0,sig,effects={'gain':12,'limiter':True})
            self.assertEqual(flac_sample_count(compressed),32000)
            self.assertEqual(flac_sample_count(limited),32000)
            values = struct.unpack('<32000h',interval_pcm(compressed,0,2))
            quiet = max(abs(n) for n in values[8000:12000])
            loud = max(abs(n) for n in values[24000:28000])
            self.assertGreater(quiet,0)
            self.assertLess(loud/quiet,8)
            limited_values = struct.unpack('<32000h',interval_pcm(limited,0,2))
            self.assertLessEqual(max(abs(n) for n in limited_values),27600)
            self.assertGreater(max(abs(n) for n in limited_values),25000)
            self.assertEqual(source.read_bytes(),original)

    def test_dynamics_validation(self):
        from sonalore.clip_effects import DYNAMICS_PROFILES, validate_effects
        for profile in DYNAMICS_PROFILES:
            self.assertEqual(validate_effects({'dynamics':profile})['dynamics'],profile)
        for bad in ({'dynamics':'arbitrary filter'},{'dynamics':[]},{'limiter':1}):
            with self.assertRaises(ValueError):
                validate_effects(bad)

    def test_crossfade_preserves_order_and_reduces_exact_sample_count(self):
        from sonalore.waveform_clip import export_waveform_sequence
        from sonalore.media_clock import interval_pcm
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.wav'
            target=Path(folder)/'crossfade.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<32000h',*([4000]*16000+[-4000]*16000)))
            original=source.read_bytes()
            st=source.stat()
            sig=[st.st_size,st.st_mtime_ns,st.st_ino]
            export_waveform_sequence(source,target,[(0,1),(1,2)],0,sig,crossfade_ms=100)
            self.assertEqual(flac_sample_count(target),30400)
            pcm=struct.unpack('<30400h',interval_pcm(target,0,1.9))
            self.assertGreater(pcm[8000],3900)
            self.assertLess(abs(pcm[15200]),30)
            self.assertLess(pcm[24000],-3900)
            self.assertEqual(source.read_bytes(),original)

    def test_crossfade_bounds_for_short_sections(self):
        from sonalore.waveform_clip import crossfade_samples
        self.assertEqual(crossfade_samples([16000,1600,8000],500),[800,800])
        self.assertEqual(crossfade_samples([16000,1600],0),[0])
        for value in (-1,501,float('nan'),True):
            with self.assertRaises(ValueError):
                crossfade_samples([1600,1600],value)
