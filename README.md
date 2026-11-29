# SonaLore

Yerel ses ve video transkripsiyonu, masaüstünde kayıt inceleme ve çevrimdışı HTML raporları.

## Studio 0.3.8

- Çalışma alanı arşiv, analiz ve rapor olarak düzenlendi. Seçili raporda kayıt süresi ve konuşma bölümü sayısı başlıkta görünür. **Ara** veya **Ctrl+F** ile metin arama ve kopyalama alanı açılır.
- Açık ve koyu tema aynı yerleşimi kullanır. Toplantı kaydı sırasında rapor ve arşiv erişilebilir.
- Altın kuş tüyü ve dalga, masaüstü simgesinde koyu mavi zemin üzerinde görünür. [Tasarım planı ve akış diyagramı](TASARIM.md).

## Studio 0.3.7

- Windows masaüstü simgesinin küçük boyutlarında altın tüy ve ses çizgisi daha belirgin. Açık lavanta arka planı ve şeffaf köşeler korunur.
- **Ayarlar → Terim profilleri** altında proje bazında özel ad ve terim listeleri saklanabilir. **Analizde kullan** seçilen listeyi konuşma tanıma ipucu olarak uygular.

## Studio 0.3.6

- Her dosya kendi sonucuyla işlenir. Raporu tamamlananlar arşive geçer. Kayıp, okunamayan veya işlenemeyen dosyalar kuyrukta **Hata** etiketiyle kalır.
- Kuyrukta bir veya birkaç öğe seçip **Seçileni işle** ya da **Yeniden dene** ile yalnızca seçtiklerinizi çalıştırın. İptalden sonra bekleyen öğeler korunur.

## Studio 0.3.5

- **Toplantı kaydı** Studio çalışma alanında açılır. Kayıt sırasında dalga ve sayaç gerçek mikrofon örneklerinden güncellenir. Zaman çizelgesi son altı saniyeyi gösterir.
- **Kaydı bitir** geçerli FLAC dosyasını yerelde saklar ve analiz kuyruğuna ekler. **Dinle** ile kaydı kontrol edebilirsiniz.
- İlk kuş tüyü çizimi açık lavanta renkleri ve şeffaf köşelerle masaüstü simgesinde ve Studio’da kullanılır.

## Studio 0.3.4

- Stüdyo’da **Tek bakışta** ve **Tam özet** bölümlerindeki kaynak zamanına tıklayarak ilgili cümleyi açıp dinleyebilirsiniz. Toplu raporda doğru kayıt oynatılır. Görevler penceresinde de **Kaynağı aç** seçeneği var.
- **Dinle / düzelt → İşaretle** ile bir bölüme not ekleyin. **İşaretli bölümler** ile bu kısımlara dönün. İşaretler yerel arşivde saklanır ve metin düzeltmeleriyle birlikte korunur.
- Kalıcı kuyruk, Türkçe ölçüm, rapor sürümleri ve kayıtlar arası arama için [geliştirme sırası](GELISTIRME.md).

## Studio 0.3.3

- Arşivden bir rapor seçip **Başlığı değiştir** ile listede görünen adını düzenleyin. Özel başlıkla arama yapılabilir. Transkript düzeltmeleri için **Dinle / düzelt**, konuşmacı adları için **Konuşmacılar** ekranını kullanın.
- **Çöpe taşı**, seçilen raporu ve ona bağlı düzeltmeleri yerel çöp kutusuna alır. Kaynak ses ve video dosyaları ile işlem önbelleği yerinde kalır. **Çöp kutusu → Geri yükle** ile raporu arşive döndürün.
- Aynı raporu yeniden analiz ettiyseniz yeni arşiv kopyası korunur. Çöpteki kopyayı geri yüklemek için önce yeni kopyayı ayrıca çöp kutusuna taşıyabilirsiniz.

## Studio 0.3.2

- Windows'ta mevcut **SonaLore Studio** masaüstü kısayolundan yeniden açın. Başlatıcı resmi `main` dalındaki güncellemeyi kontrol eder. Kayıtlar, önceki raporlar ve yapılan düzeltmeler yerel arşivde kalır.
- Analizi başlatmadan önce **Hızlı**, **Standart** veya **Hassas** profilini seçin. Bilinen Türkçe kayıtlar için kayıt dili **TÜRKÇE (TR)** olarak kalır. Model ve özel kelime seçimi profilden bağımsızdır.
- **Gelişmiş ayarlar → Hafif ses temizleme** sadece transkripsiyon için dip uğultusunu ve sabit gürültüyü azaltır. Varsayılan olarak kapalıdır. Konuşmacı örnekleri ve zaman çizelgesinde dinlenen ses orijinal kayıt üzerinden hazırlanır.
- **Otomatik konuşmacı ayrımı** varsayılan olarak açıktır. İsteğe bağlı paketi ve model erişimini **Konuşmacı kurulumu** üzerinden hazırlayın. Erişim hazır değilse transkript üretilir ve ayrımın atlandığı gösterilir. Konuşmacılar kayıt içinde anonim etiketlenir. İsimler arşivdeki **Konuşmacılar** ekranında elle atanır.
- HTML raporunda kısa bakış, kararlar, görevler, sorumlular, tarihler ve zaman damgalı kaynak bağlantıları bulunur. Yerel Ollama modeli seçilirse kaynaklı AI notları üretilir. Alıntı modunda karar ve görev adayları işaretlenir.
- Önceki sürümle analiz edilmiş bir kaydı bu sürümde tekrar çalıştırmak yeni rapor oluşturabilir. Yeni önbellek, transkript için profil ve ses temizleme ayarlarını, yerel model dosyalarını ve işlem motoru sürümlerini izler. Konuşmacı ayrımı temizleme ayarından bağımsız olarak önbelleğe alınır.

## v0.2.1 — Net masaüstü tasarımı

Windows DPI farkındalığı pencere oluşturulmadan etkinleştirilir; başlangıçta ekran DPI değerine göre Tk ölçeği ayarlanır. Açık nötr zemin, yüksek kontrastlı yazı, sade mavi vurgu, büyük rapor yazısı, katlanabilir gelişmiş ayarlar, Ctrl+O ve Ctrl+F kısayolları ve metin kopyalama eklendi. Toplu transkript JSON yerine okunabilir satırlar halinde gösterilir. Ekran çözünürlüğü ve DPI değişiklikleri donanıma göre farklılık gösterebilir; Windows'ta farklı monitörler arasında taşıma görsel olarak ayrıca test edilmelidir.

CI içinde gerçek Tk penceresi, ayar açma/kapatma, kuyruk, gerçek alt süreçle sentetik rapor üretimi, arşiv, arama ve pano testleri çalışır. Gerçek ASR/Ollama/diarization doğruluk testleri bu smoke testin kapsamı değildir.

## SonaLore Studio — masaüstü uygulaması (v0.2.1)

Windows: mevcut kurulum klasöründeki `SonaLore.vbs` veya `sonalore.cmd` dosyasına çift tıklayın. Mevcut sürümden ilk geçişte PowerShell ile `git pull --ff-only` ardından `.\sonalore.cmd desktop` çalıştırın. Linux/macOS: `python3 scripts/launch.py desktop` (Tk desteği gerekir; Debian/Ubuntu için `python3-tk`). Başlatıcı GitHub güncellemelerini alır, aynı `.venv` ve mevcut Whisper/Ollama model önbelleğini kullanır. CLI komutları geriye uyumludur.

Studio içinde çoklu dosya/klasör seçimi, Whisper model/dil/CPU-CUDA seçimi, yerel Ollama model hazırlama, isteğe bağlı konuşmacı paketi kurulumu ve oturumluk HF token, aşama göstergesi, transkripsiyon zamanına dayalı yüzde, güvenli aşama sınırında iptal, rapor arşivi, metin araması, tam özet ve transkript sekmeleri bulunur. İptal model indirme veya tek bloklayan model çağrısını anında kesmez. Özet modelini boş bırakırsanız yalnızca alıntı adayları üretilir. HTML raporu yerel tarayıcıda açılır. Tkinter kullanıldığı için yeni bir GUI paketi veya web sunucusu yoktur. Gerçek Windows ekran görünümü ve gerçek model entegrasyonu kullanıcı testi gerektirir.

**Windows gizlilik düzeltmesi:** Önceki `SonaLore` veri klasörü, `sonalore` repo klasörüyle Windows üzerinde aynı konuma denk gelebiliyordu. Yeni veri kökü `%LOCALAPPDATA%/SonaLoreData` ayrı bir klasördür. Eski `reports` ve `cache` klasörleri, hedef yoksa taşınır; taşınamayan eski raporlar arşivden okunur. Çakışan dosyalar üzerine yazılmaz; eski cache silinmez. Repo kökünde kalan eski `reports/` ve `cache/` Git tarafından yok sayılır. Hiçbir kullanıcı verisi push edilmez.

## Tek kurulum ve otomatik güncelleme (v0.2.1)

Git ve Python 3.10+ gereklidir (3.12 önerilir). İlk kez resmi repoyu klonlayın:

```powershell
git clone https://github.com/snansrin/sonalore.git
cd sonalore
.\sonalore.cmd --update-only
.\sonalore.cmd doctor
.\sonalore.cmd run "D:\Kayitlar" --language tr
```

Linux/macOS: `python3 scripts/launch.py --update-only`, ardından `python3 scripts/launch.py run kayitlar/ --language tr`. FFmpeg ayrıca bir kez kurulur. Ollama ve model ağırlıkları kendi mevcut kurulum/önbelleklerini kullanır. Konuşmacı paketi için başlatıcıya bir kez `--with-speakers --update-only` verin; sonraki açılışlarda seçim korunur.

Başlatıcı her çalıştırmada resmi `main` dalına fast-forward güncellemesi kontrol eder. Ağ yoksa, checkout kirliyse veya yerel geçmiş ayrışmışsa mevcut kaynakla devam eder. `git reset`, stash veya force-push kullanmaz; çakışan yok sayılmış dosyaları ezmez. Başlatıcılar birbirini kilitler; doğrudan `git` veya `sonalore` komutları bu kilide uymaz. Paketleme dosyaları değişmedikçe pip tekrar çalışmaz; değişirse mevcut `.venv` üzerinde bağımlılıkları senkronize eder. Kurulum başarısız olursa yeni uygulamayı başlatmaz; sonraki açılışta tekrar denenir. Model dosyaları, raporlar ve cache otomatik silinmez. İlk kurulum, yeni bağımlılık veya henüz indirilmemiş model internet gerektirebilir.

`--no-update` o çalıştırmada GitHub kontrolünü kapatır; kalıcı olarak `SONALORE_AUTO_UPDATE=0` ortam değişkenini kullanın. Bu seçenek eksik Python bağımlılıklarının veya model ağırlıklarının indirilmesini engellemez. `--update-only` yalnızca güncelleme/kurulum yapar. Doğrudan `sonalore` CLI otomatik güncelleme yapmaz. Açık uygulamalara anlık güncelleme gönderilmez; kullanıcı başlatıcıyı tekrar açınca yeni `main` commitini alır. Main otomatik olarak dağıtıldığı için yalnızca test edilmiş ve güvenilen değişiklikleri birleştirin; GitHub Actions sonucu doğrulanmadan yayın yapmak risklidir. Bu sürümde imzalı güncelleme veya otomatik rollback yoktur.

## Gizlilik: kod ortak, kullanıcı verileri özel

Varsayılan veri konumu Windows `%LOCALAPPDATA%/SonaLoreData`, Linux `$XDG_DATA_HOME/sonalore` (veya `~/.local/share/sonalore`), macOS `~/Library/Application Support/SonaLore`. Raporlar `reports/`, içerik önbelleği `cache/` altındadır; Git çalışma ağacının dışında kalır. POSIX üzerinde yeni veri kökü yalnızca hesap sahibine açıktır (0700); mevcut geniş izinli kök reddedilir. Windows'ta kullanıcı profilinin erişim izinleri kullanılır. Eski çıktı klasörleri otomatik taşınmaz veya silinmez; istenirse elle aktarılabilir. `--out` ve `--cache` ile başka konum seçilirse erişim izinleri ve senkronizasyon kullanıcının sorumluluğundadır.

GitHub'a otomatik push, kayıt yükleme, ortak kullanıcı veritabanı, hesap zorunluluğu veya uygulama telemetrisi yoktur. Başlatıcı sadece kod güncellemesi alır; bağımlılıklar ve model ağırlıkları için indirme gerekebilir. Hugging Face ve pyannote telemetrisi süreç içinde kapatılır. Ollama sadece loopback üzerinden çağrılır; bulut model isimleri reddedilir ve metin gönderilmeden önce `/api/show` yerel model metadata kontrolü yapılır. Ollama sunucusunu güvenilir yerel süreç olarak çalıştırın ve sunucu ortamında `OLLAMA_NO_CLOUD=1` ayarlayın; bu kontrol kötü amaçlı veya yanlış yapılandırılmış yerel sunucuya karşı ağ izolasyonu garantisi değildir. Tam çevrimdışı kullanımda modelleri önceden indirin, `--no-update` ve `run --offline` kullanın; eksik bağımlılıkların kurulmasını önlemek için ortamı önceden hazırlayın. Mutlak ağ izolasyonu gerekiyorsa işletim sistemi güvenlik duvarı ile dış bağlantıları engelleyin.

Veriler disk üzerinde uygulama tarafından şifrelenmez. Aynı işletim sistemi hesabına, yönetici erişimine, kötü amaçlı yazılıma veya harici yedekleme/senkronizasyona karşı tam koruma sağlanmaz; ayrı işletim sistemi hesapları, disk şifrelemesi ve güvenli yerel klasörler kullanın. Kamuya açık repodaki güncellemeler çalıştırılabilir kod olduğundan yalnız güvenilir/test edilmiş commitleri yayınlayın; kullanıcılar `--no-update` ile güncellemeyi devre dışı bırakabilir.

## Hızlı başlangıç

Python 3.10–3.12 önerilir (özellikle PyTorch/pyannote uyumu için). FFmpeg'i PATH'e ekleyin. Windows: `winget install Gyan.FFmpeg`; macOS: `brew install ffmpeg`; Debian/Ubuntu: `sudo apt install ffmpeg`.

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e '.[asr]'
sonalore doctor
sonalore run 'toplanti.mp4' 'ders.m4a' --language tr
sonalore run 'kayitlar/**/*.mp4' --manifest paths.txt
sonalore run 'kayitlar/' --model large-v3-turbo --device cpu --compute-type int8
```

İlk çalıştırma model ağırlıklarını indirir; ses içeriği yüklenmez. `--offline` yalnızca önceden indirilen ASR modelini kullanır; diarization için yerel model klasörü gerekir. Daha güçlü ama ağır ASR için `--model large-v3`; uygun NVIDIA/CUDA kurulumunda `--device cuda --compute-type float16`. Alan terimleri için `--vocabulary 'Atlas, PostgreSQL, SonaLore'`. `--language auto` kayıt başına dil algılar; kod değişimli konuşma ve gürültüde hatalar mümkündür. FFmpeg yalnızca ilk ses kanal akışını seçer ve mono 16kHz'e dönüştürür.

Manifest: UTF-8, her satıra bir dosya/klasör/glob; göreli yollar manifest klasörüne göredir. Boş satırlar ve `#` yorumları atlanır. Klasörler özyinelemeli taranır. Komut satırına dosya sürükleyerek yol ekleyebilirsiniz. Hatalı dosyalar raporlanır; işlem diğer dosyalara devam eder ve sıfır olmayan çıkış kodu verir. Çözümlenemeyen giriş yolları baştan hata üretir.

## Konuşmacı ayrımı

```sh
pip install -e '.[asr,speakers]'
# https://huggingface.co/pyannote/speaker-diarization-community-1 koşullarını kabul edin.
# Linux/macOS: export HF_TOKEN='...'
# PowerShell: $env:HF_TOKEN='...'
sonalore run meeting.mp4 --diarize --speaker-tracks --language tr
# Sayı biliniyorsa --speakers 3 ekleyin.
# Offline: --offline --diar-model /path/to/local/pyannote-model
```

Konuşmacılar anonim ve kayıt bazında etiketlenir; kimlik tespiti yapılmaz. `--speaker-tracks` konuşmacı zaman aralıklarını ayrı WAV dosyalarına taşır, kalan zamanları sessiz tutar. **Üst üste konuşan sesleri fiziksel olarak izole etmez**. Bu işlem gerçek kör kaynak ayırma değildir. Diarization kapalıysa etiket UNKNOWN'dır. Ses kalitesi, konuşmacı sayısı ve örtüşme doğruluğu etkiler.

## Windows: yerel modellerin ilk kurulumu

Studio ilk açılışta Whisper, yerel yapay zekâ, konuşmacı ve hafıza modeli kurulumu için tek onay ister. RAM'e göre Qwen2.5 7B (yaklaşık 4,7 GB), 3B (1,9 GB) veya düşük bellekli cihazlar için 1,5B (1 GB) önerir. Bu boyutlar yalnızca model ağırlığı tahminidir; gerçek disk ve RAM kullanımı farklı olabilir. Türkçe özet kalitesi gerçek kayıtlarla ayrıca ölçülmelidir. Mevcut Whisper ağırlıkları Hugging Face önbelleğinden yeniden indirilmeden kullanılır. Her analiz alt sürecinde ilk ASR çağrısı modeli belleğe yükler; aynı işte sonraki dosyalar bu örneği paylaşır. Transkript önbellek isabetlerinde ASR hiç çalışmaz.

Onay verilirse Windows'ta eksik FFmpeg/FFprobe/FFplay ve Ollama, WinGet üzerinden hazırlanır; yerel ağırlıklar eksikse indirilir. Qwen3 Embedding 0.6B (yaklaşık 639 MB) ve hesap gerektirmeyen Sherpa-ONNX konuşmacı ağırlıkları (yaklaşık 47 MB, ek paketler hariç) aynı onaya dahildir. Kurulum yerel model bilgisi, kısa Ollama çıkarımı, embedding vektörü ve konuşmacı motorunun mevcut doğrulama akışı ile kontrol edilir; ancak gerçek sesle ASR testi yerine geçmez. Ollama'da mevcut bir sunucu güvenilir ve yerel olmalıdır. Onay reddedilirse veya kurulum başarısız olursa Ayarlar → Yerel modelleri hazırla üzerinden yeniden deneyebilirsiniz. Studio analiz sırasında izinsiz Whisper indirmez. WinGet olmayan Windows sürümlerinde Microsoft App Installer gerekir. Bu akış mevcut Python tabanlı başlatıcıyı kullanır; bağımsız imzalı Windows EXE/MSI paketi değildir.

## Yapay zekâ özeti (yerel Ollama)

Ollama'yı https://ollama.com üzerinden kurun, örneğin `ollama pull qwen2.5:7b`; sunucuyu başlatın (`ollama serve`, zaten çalışıyorsa gerekmez).

```sh
sonalore run meeting.mp4 --diarize --llm qwen2.5:7b --language tr
sonalore notes /path/to/reports/MEETING_DIR/transcript.json --llm qwen2.5:7b
sonalore search 'Atlas'
```

LLM yalnızca `127.0.0.1:11434` adresinde, proxy ve yönlendirme kapalı şekilde çağrılır. Bulut model etiketleri kullanmayın; Ollama'nın kendisi farklı şekilde yapılandırılmışsa yerellik garantisi verilemez. Varsayılan **LLM yok**: kelime örüntüsüyle aday çıkarımı ve alıntılar; gerçek semantik özet değildir. LLM modunda başlıklar, projeler, kararlar, görevler, sorumlular, tarihler, riskler, sorular ve detaylar JSON olarak üretilir. Bilinmeyen kişi/tarih boş kalır. Her not kaynağa bağlanır; referansın mevcut olması içeriğin doğru olduğunu kanıtlamaz. AI çıktısını kontrol edin.

## Dosyalar

Varsayılan kullanıcıya özel `reports/` dizinindeki her kayıt için `report.html` (tarayıcıda açılır, başlıklar katlanabilir, notlardan ilgili transkript satırına bağlantı), `overview.md`, `summary.md`, `notes.json`, `transcript.txt`, `transcript.json`, `transcript.srt`, `transcript.vtt`; isteğe bağlı `speakers/*.wav`. Birden çok başarılı kayıt için ayrıca `batch-*/report.html`, `batch-transcript.json`, `sources.json` (kaynak listesi). Toplu rapor dosya notlarını deterministik birleştirir, konuşmacı kimliklerini kayıtlar arasında eşleştirmez. `search` transkriptlerde sözcük arar; yapay zekâ ile soru-cevap bu MVP'de yoktur.

## Token ekonomisi

- ASR ve diarization yerel; metin LLM tokenı tüketmez. Yerel AI de token üretir fakat API faturası yoktur; donanım ve elektrik maliyeti vardır.
- İçerik SHA-256 + model/ayar/sürüm tabanlı aşama cache; farklı özet modeline geçildiğinde ASR tekrar çalışmaz.
- Özet modeline sadece metin, anonim konuşmacı ve kısa kaynak ID gönderilir. Parçalama UTF-8 byte sınırı kullanır; kesin tokenizer sayımı değildir.
- `--chunk-bytes`, `--context`, `--predict` ayarlanabilir. Notlar deterministik birleştirilir, ayrı özetleme çağrısı yoktur. Çok uzun konuşmada bağlamlar arası anlam kaybı ve tekrar olabilir. Toplu özet ikinci LLM çağrısı harcamaz.
- Ollama gerçek çağrı/giriş/çıkış sayaçları terminalde görünür (cache isabetleri yeni token olarak sayılmaz). Varsayılan modda 0 LLM token. Cache silerek yeniden üretilebilir. Model etiketi değişmeden ağırlık güncellenirse cache manuel silinmelidir.
- Çıktı ve cache kişisel veri içerir; şifrelenmez. Güvenli yerel diskte saklayın, kayıtlarda gerekli izinleri alın. Şüpheli medya için izole ortam kullanın.

## Agent skills

Repo içinde Agent Skills formatında 3 özgün skill ve `AGENTS.md` hazır. Üçüncü taraf upstream kaynakları: [Superpowers](https://github.com/obra/superpowers) (MIT), [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT), [Graphify](https://github.com/Graphify-Labs/graphify) (Apache-2.0; PyPI adı `graphifyy`), [Agent Skills](https://github.com/agentskills/agentskills) (standart), [Token Saviour](https://github.com/vagkaratzas/token-saviour) (MIT). Bunlar bu teslimde indirilmedi/etkinleştirilmedi (GitHub DNS erişimi yok). Yerel repo içi özgün skill'ler hazır; kullandığınız agent'ın `.agents/skills` keşfini desteklemesi gerekir.

```sh
python scripts/stage_skills.py
```

Bu komut kaynakları `.skill-staging` içine indirir, commit SHA'larını kaydeder; hiçbir üçüncü taraf hook veya scripti çalıştırmaz. İlk indirilen HEAD, önceden denetlenmiş sabit commit değildir. Lisans ve dosyaları gözden geçirin, ardından agent'ınıza uygun resmi kurulum yönergelerini izleyin. Graphify için resmi CLI kurulum yolu `pipx install graphifyy` ve platforma göre `graphify install --platform ...` (README'ye bakın). Superpowers ve Ponytail için resmi plugin kurulumunu tercih edin. Her göreve tüm skill'leri yüklemeyin. Agent Skills ayrı bir AI model veya runtime değildir, bir skill standardıdır.

## Kurulum kontrolü

`sonalore doctor` Python, FFmpeg ve ASR paketini kontrol eder. `sonalore doctor --diarize --llm qwen2.5:7b` isteğe bağlı diarization paketini ve yerel Ollama modelini de kontrol eder. Eksik önkoşullarda çıkış kodu 1 döner; bu komut model indirmez ve medya göndermez. GitHub Actions Linux/Windows üzerinde model ağırlığı indirmeden testleri çalıştıracak şekilde yapılandırılmıştır.

## Test ve demo

Proje sürümüyle eşleşen bir Git etiketi gönderildiğinde (örneğin `v0.3.8`), Windows ve Ubuntu testleri geçerse CI, **sonalore-release-candidate** adlı wheel çıktısını oluşturur. Paketle birlikte sürüm, kaynak commit, boyut ve SHA-256 içeren bir manifest bulunur.

İndirilmiş bir CTranslate2 modeliyle süre ölçümü yapılabilir. Her tekrarda uygulamanın boş önbellekle ilk çalışması ve aynı önbellekle tekrarı ayrı ölçülür. JSON çıktısı işlem süresini, ses süresini ve motor sürümlerini içerir. Ses, dosya yolları ve transkript metni çıktıya yazılmaz.

```sh
python scripts/benchmark.py ornek.wav --model /yerel/model --language tr --repeats 3 --output benchmark.json
```

```sh
python -m unittest discover -s tests -v
python -m sonalore notes examples/transcript.json --out demo-output
```

Bu teslimde Python 3.13 ve gerçek FFmpeg ile birim/smoke testleri geçti. Model ağırlıkları, faster-whisper ve Ollama sunucusu yoktu; gerçek ASR/diarization/LLM doğruluğu uçtan uca doğrulanmadı. Demo sentetik Türkçe metin kullanır, gerçek ses transkripsiyonu değildir. Gerçek kayıtla doğrulama için yukarıdaki komutları çalıştırın.

## Plaud karşılaştırması ve yol haritası

Kamuya açık https://www.plaud.ai/pages/plaud-notepin-s ve https://www.plaud.ai/products/plaud-notepin-s özellikleri incelendi; özel firmware, API, prompt veya kod incelenmedi/kopyalanmadı. Bağımsız uygulama. Donanım kayıt cihazı, mobil senkronizasyon, görsel bağlam, 10 bin şablon, gerçek örtüşen ses izolasyonu, gelişmiş semantik sorgu, GUI ve çapraz kayıt konuşmacı tanıma henüz yok. Plaud'dan genel olarak daha iyi olduğu ölçülmedi. Sonraki adım: gerçek Türkçe/çok konuşmacılı benchmark, ardından yerel masaüstü arayüzü ve kaynaklı soru-cevap. Model lisansları kendi upstream koşullarına tabidir.

## Studio 0.3.0 — Review çalışma alanı

- Gelişmiş ayarlarda `precision` (8 beam, daha kısa ses etkinliği eşiği) ve `standard` kalite profilleri; özel proje/kişi kelimeleri. Model seçimi ayrı: `large-v3` daha ağır, `small` güvenli başlangıç. Doğruluk artışı bir veri kümesi üzerinde ölçülmedi; düşük kelime olasılığı olan satırlar dinleme kontrolü için işaretlenir, bu bir kalibre edilmiş hata olasılığı değildir.
- Konuşmacı ayrımı ile her etiket için en fazla üç adet, en çok sekiz saniyelik yerel WAV örneği oluşturulur. Arşivden tek kayıt seçip **Konuşmacılar** ekranında örnekleri dinleyin, adı yazın ve raporu yenileyin. Orijinal anonim etiket korunur; isim ataması yalnızca o kayda aittir. Model tekrar çalıştırılmadan (yalnız özet yeniden hesaplanarak) transkript, altyazı ve görsel rapor yenilenir. Gated pyannote modeli için kurulum ve erişim gerekir. Örtüşen seslerin fiziksel izolasyonu değildir.
- **Dinle / zaman çizelgesi**: yerel FFplay ile seçili zaman aralığı veya tüm kayıt oynatılır; durdurma mevcut. Kaynak dosya yerinde olmalıdır. **Görevler**: proje ve görev adaylarının yerel durumunu değiştirin. **Kayda sor**: kelime eşleştirmesi ile kanıt bulur, yerel Ollama modeli seçilmişse kaynaklı AI yanıtı üretir; bu tam semantik arama değildir. AI notlarını ve cevaplarını kontrol edin.
- HTML raporlar metrik kartları, konu ve proje bölümleri, konuşmacı etiketleri, kaynak bağlantıları ve inceleme uyarıları içerir; internet gerektirmez. Açık/koyu arayüz değiştirilebilir. Donanım önerisi NVIDIA boş VRAM'e göre muhafazakâr model önerir, CUDA uyumluluğunu garanti etmez.
- Mevcut Windows klonunda `Setup.cmd` çift tıklamayla güncelleme/kurulum yapar, masaüstü kısayolu oluşturur ve Studio'yu açar. Ayrı EXE/MSI paketi değildir. Model ve kullanıcı verileri aynı yerel klasörde kalır. Yeni ASR profilinin önbellek anahtarı değiştiği için eski kayıtları yeni profille ilk kez işlerken transkripsiyon yeniden yapılır; model yeniden indirilmez (önbellekteyse).

## v0.3.1 — Windows simgesi ve analiz hataları

Windows'ta `SonaLore.vbs` dosyasına çift tıklamak masaüstünde **SonaLore Studio** simgesini oluşturur veya günceller; normal açılışta CMD penceresi yerine küçük bir başlangıç penceresi gösterilir. Mevcut sanal ortam ve model önbelleği kullanılmaya devam eder. İlk defa eski sürümden geçerken bir kez `git pull --ff-only` veya eski başlatıcı gerekebilir. Sonraki açılışlar GitHub `main` güncellemelerini mevcut kilitli başlatıcıyla kontrol eder. Başlangıç günlükleri `%LOCALAPPDATA%\SonaLoreData\logs` içinde yereldir.

CUDA seçildiğinde CTranslate2 cihaz ve hesaplama türü kontrolü yapılır. Bu kontrol CUDA/cuDNN/DLL veya VRAM hatalarının tümünü önceden tespit edemez. GPU hatası algılandığında masaüstü CPU (int8) ile aynı model ve dosyaları yeniden işlemek için onay ister. Genel hatalarda gerçek hata metni gösterilir. CPU daha yavaş olabilir; hiçbir kayıt silinmez. Donanımın gerçek GPU çıkarım performansı ayrıca test edilmelidir.
