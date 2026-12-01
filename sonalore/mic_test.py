"""Explicit, short microphone check: PCM in memory, no recording or ASR."""
import shutil
import subprocess
import time
import threading
from .live_preview import LivePreview
from .signal_meter import dbfs

TEST_SECONDS=8


def test_command(exe,device):
    if not isinstance(device,str) or not device or '\0' in device:
        raise ValueError('Geçersiz mikrofon.')
    return [exe,'-nostdin','-hide_banner','-loglevel','error','-f','dshow',
            '-i','audio='+device,'-t',str(TEST_SECONDS),'-map','0:a:0','-vn',
            '-ac','1','-ar','16000','-c:a','pcm_s16le','-f','s16le','pipe:1']


def calibration_hint(quality):
    if not quality or quality['measured_seconds']<1:
        return 'Henüz yeterli sinyal ölçülmedi.'
    if quality['peak_dbfs']>=-0.18:
        return 'Tepe sınıra yakın: mikrofon giriş seviyesini azaltmayı deneyin.'
    if quality['rms_dbfs']<-40:
        return 'Sinyal düşük: normal sesle konuşun, mikrofon mesafesini ve giriş seviyesini kontrol edin.'
    if quality['peak_dbfs']>-3:
        return 'Tepe boşluğu az: daha yüksek sesler için giriş seviyesini biraz azaltın.'
    return 'Ölçülen seviyede belirgin tepe veya düşük sinyal uyarısı yok.'


def mic_test_worker(device,cancel,events):
    meter=None
    try:
        if cancel.is_set():
            return
        exe=shutil.which('ffmpeg')
        if not exe:
            raise ValueError('FFmpeg bulunamadı.')
        with subprocess.Popen(test_command(exe,device),stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
            try:
                meter=LivePreview(process.stdout,'auto',enabled=False)
                deadline=time.monotonic()+TEST_SECONDS+10
                while process.poll() is None:
                    if cancel.wait(.1):
                        break
                    if time.monotonic()>deadline:
                        raise ValueError('Mikrofon testi zaman aşımı.')
                    seconds,levels=meter.meter_snapshot()
                    events.put(('meter',(seconds,levels,meter.quality_snapshot())))
                if not cancel.is_set() and process.returncode not in (0,None):
                    raise ValueError('Mikrofon açılamadı; cihaz ve Windows izinlerini kontrol edin.')
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
                if meter is not None:
                    meter.input_finished.wait(1)
            if not cancel.is_set():
                quality=meter.quality_snapshot()
                if not quality:
                    raise ValueError('Mikrofondan PCM örneği alınamadı.')
                events.put(('result',quality))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        events.put(('error',str(error)))
    finally:
        if meter is not None:
            meter.close()
        events.put(('done',None))
