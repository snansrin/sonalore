# SonaLore Studio

**Ses ve video kayıtlarını, kaynaklarına geri dönebileceğiniz yerel bir bilgi arşivine dönüştürün.**

[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?logo=windows&logoColor=white)](https://github.com/snansrin/sonalore/releases)
[![Linux](https://img.shields.io/badge/Linux-x86__64-FCC624?logo=linux&logoColor=black)](https://github.com/snansrin/sonalore/releases)
[![Python](https://img.shields.io/badge/Python-3.10%E2%80%933.12-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Tests](https://github.com/snansrin/sonalore/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/snansrin/sonalore/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/Lisans-MIT-238636)](LICENSE)
[![Local first](https://img.shields.io/badge/Local--first-Ollama-5B6878)](https://ollama.com/)

SonaLore; Türkçe toplantılar, dersler ve görüşmeler için masaüstü transkripsiyonu, konuşmacı etiketleri, kaynak bağlantılı raporlar, görev takibi ve kayıtlar arası hafıza sunar. Kayıtların işlenmesi yerel bilgisayarda gerçekleşir. Model ve bağımlılık hazırlığı tamamlandıktan sonra çevrimdışı kullanılabilir.

> Mevcut paket sürümü 0.3.8. Yayımlanmış paketler ve test adayları aynı şey değildir. Gerçek Türkçe ses ayrımı, model kalitesi ve temiz Windows kurulumu ayrıca ölçülmektedir.

## İndir ve kur

[![Windows indir](https://img.shields.io/badge/Windows-Kurulum%20paketleri-0078D4?style=for-the-badge)](https://github.com/snansrin/sonalore/releases)
[![Linux indir](https://img.shields.io/badge/Linux-Kurulum%20paketleri-333333?style=for-the-badge)](https://github.com/snansrin/sonalore/releases)

| İşletim sistemi | Paket | Kurulum |
| --- | --- | --- |
| Windows 10/11 x64 | `SonaLore-<sürüm>-windows.zip` | ZIP'i aç, `Setup.cmd` çalıştır, onay ver. |
| Linux x86-64 | `SonaLore-<sürüm>-linux.zip` | ZIP'i aç, terminalde `sh setup.sh` çalıştır, onay ver. |

Paket adları yayın biçimini gösterir; yalnızca [Releases](https://github.com/snansrin/sonalore/releases) bölümünde gerçekten mevcut dosyaları indirin. Henüz yayımlanmamış test paketleri, başarılı [GitHub Actions](https://github.com/snansrin/sonalore/actions/workflows/ci.yml) çalıştırmasının **sonalore-release-candidate** artefaktında bulunur. Artefakt erişimi GitHub hesabı gerektirebilir. SHA-256 dosyaları paket bütünlüğü kontrolüne yardımcı olur; kod imzası değildir.

**Ön koşullar:** Python 3.10–3.12 (3.12 önerilir), Tk ve FFmpeg/FFprobe/FFplay. Windows'ta Python'u [python.org](https://www.python.org/downloads/windows/) üzerinden kurun. Linux'ta dağıtımınızın paket yöneticisini kullanın; örneğin Debian/Ubuntu'da `sudo apt install python3-venv python3-tk ffmpeg` (desteklenen Python sürümü gereklidir). Linux mikrofon erişimi ses sunucusu ve FFmpeg yapılandırmasına bağlıdır.

Paketli kurulum Git gerektirmez. Aynı kullanıcı için tek çalışma ortamını kullanır. Kurulum tamamlandıktan sonra indirilen ZIP ve çıkarılan geçici kurulum klasörü silinebilir. Uygulama Windows'ta masaüstü kısayolundan, Linux'ta kurulum sonunda gösterilen `SonaLore.sh` başlatıcısından açılır. Yeni paket aynı çalışma ortamına yüklenir; eski raporlar ve model dosyaları korunur. Paketli kurulum kendiliğinden Git güncellemesi yapmaz. İmzalı yükleyici ve otomatik geri alma henüz yoktur.

## Çalışma alanı

Ana sayfa, Kayıtlar, Hafıza, Bilgi ağı, Görevler, Kişiler ve Projeler görünümü aynı yerel arşivi kullanır. Ctrl+K hafıza aramasını açar. Kaynak ve görev adayları birbirinden ayrılır; ilgili kayda ve zaman damgasına geçilebilir. Kişiler kayıt içi konuşmacı etiketleridir, otomatik kimlik eşleştirmesi yapılmaz. [Arayüz ilkeleri ve kapsamı](docs/WORKSPACE_DESIGN.md).

## Neler yapabilir?

- Ses/video dosyalarını ve klasörleri işleme, yerel mikrofon kaydı, bekleyen dosya kuyruğu.
- Whisper ile Türkçe ve çok dilli transkripsiyon; hız, standart ve hassas kalite profilleri, özel terim listeleri, CPU veya uygun CUDA donanımı.
- Yerel konuşmacı etiketleri, konuşmacı adı düzenleme, referans klipleri ve deneysel kısa iki-ses izolasyonu.
- Zaman damgalı kaynak bağlantıları, ses oynatma, transkript düzeltme, işaretler ve rapor sürümleri.
- Yerel Ollama modeliyle karar/görev/konu/risk/soru adayları, toplantı/görüşme/ders rapor şablonları ve çeviri.
- Arşiv araması, isteğe bağlı anlamsal hafıza, görsel bilgi ağı; sonuçlar kaynak metne bağlanır.
- Çevrimdışı HTML, metin, SRT/VTT altyazı, görev CSV ve ses klibi dışa aktarımı.

Konuşmacı etiketleme gerçek ses izolasyonu değildir. Üst üste konuşmalarda hata olabilir; AI notları ve konuşmacı kimlikleri insan denetimi gerektirir. Anlamsal aramanın mevcut indeks kapsamı 600 transkript bölümü ile sınırlıdır; kelime araması arşivi tarar.

## Yerel modeller

| Bileşen | Kullanım |
| --- | --- |
| Faster-Whisper | Ses tanıma; mevcut yerel ağırlıkları yeniden kullanır. |
| Sherpa-ONNX | Hesap gerektirmeyen yerel konuşmacı ayrımı. |
| Ollama | Kaynaklı AI notları ve soru-cevap. |
| Qwen3 Embedding 0.6B | İsteğe bağlı anlamsal arama. |
| SepFormer | Deneysel, kısa aralıklarda iki anonim ses kanalı. |

Studio ilk açılışta yerel modelleri hazırlamak için onay ister. RAM'e göre Qwen2.5 1.5B, 3B veya 7B önerilir; Qwen3 Embedding 0.6B ve konuşmacı motoru da hazırlanır. Windows'ta eksik Ollama ve FFmpeg için WinGet kullanılır; Linux'ta gerekli sistem paketlerini önceden kurun. Onay verilmezse kurulum atlanır; **Analiz ayarları → Yerel modelleri hazırla** ile tekrar denenebilir. Mevcut ağırlıklar yeniden indirilmez.

Konuşmacı atamasında örtüşme, geçiş ve belirsizlik ayrı gösterilir. Raporlar kaynaklı hafıza zaman çizelgesini ve arşiv araması karar/görev adaylarını içerir. Gerçek Türkçe kayıtlarla kalite ölçümü henüz tamamlanmadı.

## Depolama ve gizlilik

| Veri | Windows | Linux |
| --- | --- | --- |
| Uygulama | `%LOCALAPPDATA%\SonaLoreApp` | `$XDG_DATA_HOME/sonalore-app` |
| Kayıtlar, raporlar, ayarlar | `%LOCALAPPDATA%\SonaLoreData` | `$XDG_DATA_HOME/sonalore` |
| Whisper/Hugging Face | Standart HF önbelleği | Standart HF önbelleği |
| Ollama | Ollama model klasörü | Ollama model klasörü |

Linux'ta `XDG_DATA_HOME` yoksa `~/.local/share` kullanılır. Paylaşılan model klasörlerinin gerçek yolu ortam ayarlarına bağlıdır. Kullanıcı verileri uygulama kurulumundan ayrıdır. Kaynak dosyaları otomatik kopyalanmaz; mikrofon kaydı yerel FLAC olarak saklanır. Revizyonlar kullanıcı düzeltmelerini korumak için yer kaplayabilir.

**Diğer işlemler → Depolama ve modeller** ekranı uygulama verileri, disk boşluğu, önbellek ve ortak model boyutlarını gösterir. Varsayılan analiz önbelleğinin tanınan yeniden üretilebilir girdileri 2 GiB hedefiyle en eski kullanımdan başlayarak temizlenir. Anlamsal vektör önbelleği en fazla 32 MiB saklanır. Kullanıcı yalnızca bu iki önbelleği onayla temizleyebilir. Kaynak kayıtlar, raporlar, revizyonlar ve model ağırlıkları otomatik silinmez. Paylaşılan model boyutları başka uygulamalara ait ağırlıkları da kapsayabilir; gösterilen mantıksal boyut fiziksel disk tüketiminden farklı olabilir.

Ollama istekleri yerel loopback adresine gönderilir; uzak model adları reddedilir. Ağda kesin yalıtım için işletim sistemi güvenlik duvarını kullanın. Dosyalar uygulama tarafından şifrelenmez; disk şifrelemesi ve hesap izinleri önerilir. İndirmeler internet gerektirir.

## Komut satırı

Kurulu çalışma ortamındaki Python ile:

```sh
python -m sonalore doctor
python -m sonalore run toplantı.wav --language tr --model auto
python -m sonalore storage
python -m sonalore storage --clean-cache --clear-memory-index
python -m sonalore storage --clean-cache --yes
```

Temizlik komutları `--yes` olmadan önizleme yapar. Özel CLI önbellek yollarına otomatik kota uygulanmaz. `run --offline` yalnızca hazır modelleri kullanır.

## Geliştiriciler ve katkı

Kaynak koddan çalışmak için Python 3.10–3.12 ve FFmpeg gerekir. Git klonu geliştirici akışı için isteğe bağlıdır; son kullanıcı kurulumunda gerekmez.

```sh
python -m venv .venv
# Sanal ortamı etkinleştir
python -m pip install -e '.[asr]'
python -m unittest discover -s tests -v
python -m sonalore desktop
```

Linux CI'da masaüstü testleri için Xvfb kullanılır. Model ağırlıkları indirilmeden sentetik regresyonlar test edilir. Gerçek kayıt, fiziksel cihaz, CPU/GPU ve model doğruluğu testleri ayrı kabul koşuludur.

[İş planı](GELISTIRME.md) · [Arayüz tasarımı](TASARIM.md) · [Sorun bildir](https://github.com/snansrin/sonalore/issues) · [Sürüm geçmişi](https://github.com/snansrin/sonalore/releases) · [MIT Lisansı](LICENSE)

SonaLore bağımsız bir projedir; kullanılan model ve bağımlılıkların kendi lisans koşulları geçerlidir.
