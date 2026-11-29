# SonaLore destek ve sorun giderme

## İndirme bağlantısı 404

Ana sayfadaki yayın durumunu kontrol edin. Henüz yayınlanmamış bir paketi indirmeye çalışmayın. [Test ve yayın durumu](https://github.com/snansrin/sonalore/actions/workflows/ci.yml). Yayın oluşturulduğunda ZIP ve SHA-256 dosyaları [Releases](https://github.com/snansrin/sonalore/releases) bölümünde bulunur. Geliştirme kaynak kodu bir kurulum paketi değildir.

## Kurulum

- Windows: Python 3.10–3.12, Tk ve venv. ZIP'i tamamen açıp Setup.cmd çalıştırın. WinGet ile resmi Python 3.12 kurulumunu onaylayabilirsiniz. Eksik FFmpeg ve Ollama için Studio'nun yerel model kurulumunu kullanın.
- Linux: Python 3.10–3.12, Tk/venv ve FFmpeg'i dağıtımınızın paket yöneticisi ile hazırlayın. ZIP'i açıp `sh setup.sh` çalıştırın. Ollama gerekiyorsa https://ollama.com/download adresinden kurun.
- Kurulum tamamlanmadan ZIP'i veya çıkarılan klasörü silmeyin. Eski kayıt, rapor ve modellerinizi elle silmeyin.

## Tanılama

Kurulu çalışma ortamındaki Python ile:

```sh
python -m sonalore doctor
python -m sonalore storage
```

Disk alanı için Studio'daki Depolama ekranını kullanın. Yalnızca yeniden üretilebilir önbellekleri temizleyin. İlk model hazırlığı internet gerektirebilir.

## Sorun bildir

[Hata bildir](https://github.com/snansrin/sonalore/issues/new?template=bug_report.md) · [Mevcut sorunlar](https://github.com/snansrin/sonalore/issues)

Sürümü, işletim sistemini, Python sürümünü, hata mesajını ve tekrar üretme adımlarını ekleyin. Kişisel ses kayıtlarını, transkriptleri, özel dosya yollarını, erişim anahtarlarını ve diğer hassas verileri göndermeyin.

## Eski Git kurulumunu açma

Bu başlatıcı sürümünde Studio açılırken kurulu kod kullanılır. Geliştirici, temiz bir resmi Git klonunda `python scripts/launch.py --update-only` komutuyla açıkça `main` güncellemesi isteyebilir. Bu komut aynı klonu ve Python ortamını kullanır. Kararlı yayın doğrulaması ayrıca izlenir.
