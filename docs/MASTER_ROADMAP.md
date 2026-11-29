# SonaLore Studio — ana geliştirme ve kabul planı

**Tarih:** 29 Kasım 2026 · **Çalışma tabanı:** `6fbba3d` · Paket sürümü: `0.3.9` (ön sürüm; doğrulanmış Release yok).

Bu belge, önceki SL-01–SL-29 planını ve son kullanıcı isteklerini birleştiren açık işler listesidir. [GELISTIRME.md](../GELISTIRME.md), [ses ve hafıza araştırması](RESEARCH_AUDIO_MEMORY.md), [arayüz rehberi](WORKSPACE_DESIGN.md) ve [destek](../SUPPORT.md) ayrıntıları korunur. Buradaki hedefler ölçülmüş sonuç değildir. Kodlanmış bir özellik, ilgili kabul testleri geçmeden tamamlanmış sayılmaz.

## Durum ve öncelik

- **P0:** Yayın, kullanıcı verileri, disk alanı, kurulum, uygulama açılışı ve doğru ses kaynağı. Bunlar çözülmeden kararlı yayın yok.
- **P1:** Türkçe ses doğruluğu, konuşmacı ayrımı, sağlam kayıt ve raporlama, yerel model yönetimi.
- **P2:** Kaynaklı kalıcı hafıza, kapsamlı arayüz ve performans.
- **P3:** Pilot sonrası platform/özellik genişlemesi.
- Durumlar: Açık; Kısmi (kod var, eksik kabul); Engelli (dış erişim/altyapı gerekli); Doğrulandı (kanıt bağlantılı). Aşağıdaki bütün maddeler henüz açık veya kısmi; bir test dosyasının bulunması başarılı çalıştırma kanıtı değildir.

### 29 Kasım 2026 başlangıç envanteri

- Main'de model hazırlığı, ses/hafıza geliştirmeleri, depolama ekranı, navigasyon, README ve yayın altyapısı var.
- PR #49, #52, #53 birleştirildi. #50 ve #51 açık, #52'ye aktarılmış değişiklikleri var; kapsam eşitliği denetlenmeden kapatılmayacak. #48 (SL-06) açık.
- GitHub Releases API boş; son main CI çalışması [46208343029](https://github.com/snansrin/sonalore/actions/runs/46208343029) kontrol anında kuyrukta. İki küçük kaynak-bootstrap ZIP'i depoda mevcut; gerçek kurulum ve HTTP indirme testi henüz yapılmadı. Bunlar Release ya da tam çevrimdışı yükleyici değildir.
- Kullanıcının bildirdiği yaklaşık 20 GB tüketimin dosya bazlı ölçümü yok. Fiziksel cihaz erişimi, imza anahtarı, izinli ses kayıtları, gerçek model çalıştırma ortamı ve bağımsız ajan çalıştırma imkanları henüz sağlanmadı.
- Son logo mevcut `sonalore/logo.png` dosyasına bağlandı; GitHub/Windows görünümü fiziksel olarak doğrulanmadı.

### Sonraki doğrulamalar (29 Kasım 2026)

- 0.3.9 ön sürümü yayımlandı: [Release](https://github.com/snansrin/sonalore/releases/tag/v0.3.9). İmzalı kararlı sürüm değildir. Başlangıç envanteri yukarıda tarihsel kayıt olarak korunur.
- PR [#56](https://github.com/snansrin/sonalore/pull/56), [CI](https://github.com/snansrin/sonalore/actions/runs/46255613038): Windows/Linux testleri ve paket smoke geçti; Windows aynı paket tekrar kurulumunda runtime 289912229 bayt kaldı. Fiziksel cihaz toplam disk ölçümü değildir. DATA-01 manifest ve kurtarma doğrulaması kısmi; atomik aktif işaretçi açık.
- PR [#57](https://github.com/snansrin/sonalore/pull/57), [CI](https://github.com/snansrin/sonalore/actions/runs/46257634674), main `749525f`: onaylanan GUI yönü, kaynaklı aday sayıları, sol logo çizimi, arşiv navigasyonu ve aşama ilerlemesi; dört matris ve iki paket smoke başarılı. UI-01/04/05 kısmi; gerçek ekran/DPI/pilot açık.

## A — Önce çalışan ve güvenli dağıtım

- [ ] **REL-01 / P0 / SL-01:** Mevcut main CI kuyruk nedenini incele; en yeni commitin Windows/Linux matrisini ve iki kurulum smoke testini tamamlat. Başarısız adımların loglarını düzelt, eski kuyruğa alınmış yayın işlerinin yeni sürümü yanlış committen yayımlamasını engelle. Dal koruması, zorunlu test, en az yetki, SHA sabitleme ve başarısız adayın yayınlanmaması testi. Main'e doğrudan kontrolsüz push durdurulmalı. Açık PR'ları uzlaştır.
- [ ] **REL-02 / P0 / SL-11,12,28:** Gerçek sürüm etiketi ve GitHub Release oluştur; aynı doğrulanmış committen Windows/Linux paketleri, SHA-256 manifesti, sürüm notu ve SBOM. İndirilen dosyanın HTTP 200, ZIP bütünlüğü ve SHA-256 doğrulaması. Anonim kullanıcıyla tıklama/indirme ve kurulum kanıtı. Mevcut bootstrap paketlerini ancak uçtan uca test sonrası geçici kanal olarak tut; resmî paketler doğrulanınca emekliye ayır.
- [ ] **REL-03 / P0 / SL-11,14:** Windows 10/11 x64 için Git'siz imzalı EXE/MSI yükleyici fizibilitesi ve uygulaması; Linux x86-64 için dağıtıma uygun AppImage/DEB veya test edilmiş kullanıcı paketi. Python, Tk, FFmpeg/FFprobe/FFplay ve Ollama eksikliği için güvenli, izinli kurulum veya açık yönlendirme. CPU/GPU, Unicode ve boşluklu yollar, kullanıcı hesabı, kısayol, Başlat menüsü, gerçek logo, kaldırıcı. Sistem bağımlılıkları ve lisanslar belgelenmeli. Windows imzalama sertifikası yoksa imzalı olduğu iddia edilmez.
- [ ] **REL-04 / P0 / SL-07,12:** Sürüm temelli güncelleme: önce indir, doğrula, ayrı ortamda sağlık testi, atomik aktif sürüm değişimi, son sağlam sürüme geri dönüş. Eski Git başlatıcısının doğrulanmamış main'i otomatik çekmesini kaldır veya güvenli sürüm kanalına geçir. Kurulum kesintisi, düşük disk, ağ yok, bozuk imza, aynı sürümü yeniden kurma ve kaldırma testleri. Veriler ve modeller kullanıcı onayı olmadan silinmez.
- [ ] **REL-05 / P0 / SL-28:** README'yi gerçek indirme durumu ile uyumlu tut; canlı Tests rozeti, doğru logo ve doğrudan doğrulanmış indirme düğmeleri. SHA-256, sürüm notları, Türkçe kurulum/kurtarma/kaldırma rehberi, hata şablonu, güvenlik bildirim yolu ve maskeli tanılama. Boş Releases/404 bağlantısını son kullanıcıya gösterme. Yayın etkinleştirme scriptinin mevcut manifest biçimi, ön sürüm URL'leri ve eski workflow yarışları için regresyon.
- [ ] **REL-06 / P0 / SL-14:** Gerçek temiz VM'lerde ilk başlatma ve ilk analiz; mevcut smoke testin paket içinde logo/Tk/ASR/uygulama modüllerini ve gerçek başlatıcıyı kullanmasını doğrula. Windows kullanıcı kısayolu ve Linux başlatıcısı dahil. Önceden hazırlanmış modellerle ilk örnek rapor ≤5 dakika hedefi; model indirme süresi ayrıca ölçülür.

## B — 20 GB disk alanı ve kaynak optimizasyonu

- [ ] **DISK-01 / P0 / SL-13,25:** Kullanıcının 20 GB bildirimini gerçek yerel envanterle çöz. Eski Git klonları, .venv, SonaLoreApp/runtime, SonaLoreData, pip cache, Hugging Face blobları, Ollama model katmanları, SpeechBrain/PyTorch izolasyon ortamı, FFmpeg ve geçici dosyaları ayrı ölç. Aynı yol ve hardlinkleri iki kez sayma; mantıksal/fiziksel baytları ayır. Hangi yolun hangi uygulamaya ait olduğu ve boşaltılabilir alan raporlanır. Cihazdan veri alınana kadar gerçek neden bilinmiyor.
- [ ] **DISK-02 / P0 / SL-07,13:** Eski klon/ortam göç ve temizlik sihirbazı. Önizleme, yedek, kaynak referansı ve aktif süreç kontrolü, eşleşen dosya hash'leri, kullanıcı onayı ve sonuç raporu. Yeni kurulum ve eski raporlar doğrulanmadan eski klon silinmez; .git içinde kullanıcı değişikliği, özgün medya veya arşiv varsa korunur. Diğer uygulamalara ait ortak model/cache otomatik silinmez.
- [ ] **DISK-03 / P0 / SL-11,25:** Tek aktif uygulama ortamı, tek model deposu veya var olan ortak depo kullanımı. İndirilen wheel/ZIP/ara derleme için geçici klasör ve kota; yeni pip kurulumlarında cache kapalı. Yarım kalan geçici dosyaları güvenli biçimde temizle. Tekrar kurulumda aynı model veya ortam için ikinci tam kopya oluşmadığını ölç. Yerel kayıtların gereksiz medya kopyalarını önle.
- [ ] **DISK-04 / P1 / SL-11,14:** Kurulum ekranında eksik bileşen listesi, indirme/kalıcı disk/tahmini tepe disk, boş RAM/VRAM, lisans, doğrulama sonucu; minimum/standart/gelişmiş profiller. ASR+hafif konuşmacı motoru temel; LLM, embedding ve ağır izolasyon isteğe bağlı. Toplam hedef disk bütçesini gerçek ölçümden sonra belirle; 20 GB'ı sabit kazanç sözüyle değerlendirme.
- [ ] **DISK-05 / P1 / SL-13,25:** Analiz cache 2 GiB ve geçici indeks 32 MiB politikalarını gerçek namespace ve hash formatına karşı doğrula; bozuk cache karantinası, LRU, eşzamanlı okuma, düşük disk, silme sonrası yeniden üretim. Gelecekteki SQLite/vektör indeksine ayrı ölçülü kota; özgün rapor/kayıt hiçbir zaman otomatik silinmez.
- [ ] **DISK-06 / P1 / SL-09,25:** İsteğe bağlı izolasyon ortamını doğru bağımlılık ve modül yükleme yoluyla doğrula; mevcut `separation-env` içinde `sonalore.isolation` çalıştırma ve tekrar kurulum akışı kontrol edilecek. CPU paketini gereksiz CUDA paketlerine çevirmeme, düşük disk ön kontrolü ve kullanıcı onaylı izolasyon kaldırma. Ağır motorlar varsayılan kurulumda yok.
- [ ] **DISK-07 / P1 / SL-05,25:** Sınırlı bellekli uzun kayıt işleme, akışlı PCM/JSON, model oturumu yeniden kullanma, boşta ASR/LLM/embedding serbest bırakma ve eşzamanlı iş kaynak bütçesi. Soğuk/sıcak cache, 2 saat kayıt ve 10 bin arşivle RSS/VRAM, disk ve zaman ölç.

## C — Yerel model ve gerçek ses kalitesi

- [ ] **MODEL-01 / P0 / SL-11,14:** Tek seferlik model hazırlığı ve per-model durum. Var olan Whisper/Ollama/Sherpa/embedding ağırlıklarını doğrula; indirme reddi, eksik/bozuk ağırlık, model değişimi, uygulama yeniden açılışı ve çevrimdışı çalışmayı sınayıp doğru durum mesajı ver. Model indirme ile belleğe yüklemeyi ayır. Eksik model nedeniyle başarısız analizin içinden izinli kurulum ekranına dönülebilsin. Kurulumun kısmi başarısı kaybolmasın; her adım yeniden denenebilir olsun. Ortak Ollama servisini kullanıcı onayı olmadan değiştirme.
- [ ] **MODEL-02 / P1 / SL-05,15,21:** Qwen2.5 1.5B/3B/7B mevcut seçim politikasıdır; kalite şampiyonu değildir. Araştırma belgesindeki alternatifleri (Qwen, Gemma, Granite, Mistral, GPT-OSS) güncel resmî belgeler ve aynı Türkçe görev setiyle kıyasla. Lisans, quantization, context, RAM/VRAM, disk, süre, doğruluk, yapılandırılmış çıktı ve yerel çalışma. Her model indirmesi izinli; yalnız kazanan/tercih edilen model tutulur.
- [ ] **AUDIO-01 / P0 / SL-02,03:** Ortak medya saati, doğru ses izi, içerik hash'inden bağımsız kayıt ID, dosya kararlılığı ve yeniden bağlama. Ofsetli, çok izli, değişken zaman tabanlı, aynı adlı/aynı içerikli dosya fixture'ları. Yanlış kayıt/iz 0, p95 zaman sapması ≤100 ms. Yeni analiz ve model değişikliği eski alıntıyı bozmasın.
- [ ] **AUDIO-02 / P1 / SL-05,15,16:** İzinli en az 30 Türkçe kayıt/6 saat, iki etiketleyici, kayıt/konuşmacı ayrımlı dondurulmuş test. Gürültü, şive, farklı mikrofon, alan terimleri, kod değişimi. WER/CER, isim/sayı/tarih ve süre için ASR model, VAD, temizleme ve zorlanmış hizalama karşılaştırması. Baz çizgiye göre ≥%10 göreli WER iyileşmesi hedef; alt grupta >2 yüzde puan gerileme yok.
- [ ] **AUDIO-03 / P1 / SL-17:** Konuşmacı sayısı tahmini ve kullanıcı kontrolü, örtüşme tespiti, belirsiz etiket, konuşmacı geçişleri, kelime-zaman eşlemesi. Sherpa/Pyannote/uygun NeMo seçeneklerini aynı DER/JER protokolünde ölç. %20/%50/%20 mevcut eşikler sezgiseldir; kalibre et. DER'de ≥%10 göreli iyileşme hedef. Sesleri fiziksel ayırmış gibi göstermeme.
- [ ] **AUDIO-04 / P1 / SL-17,19:** Gerçek örtüşmeli kısa klip izolasyonu; ayrı anonim kanallar, kaynak saatini koruma, dinleme ile A/B. SI-SDRi >0 dB ve insan dinleme kabulü. Uzun toplantıda tutarlı kanal/konuşmacı eşleşmesi ve 3+ ses araştırma olarak P3'e taşınır, kanıt yoksa deneysel etiket kalır.
- [ ] **AUDIO-05 / P1 / SL-08,09,10:** Kayıt .partial, aygıt seçimi, disk/izin ön kontrolü, iptal ve kurtarma; aygıt çekme, uyku, uygulama kapanması, 2 saat kayıt; USB/entegre/Bluetooth fiziksel mikrofon. Gerçek seviye/dalga, canlı önizleme ile son transkript ayrımı. Yetim süreç ve görünür kısmi rapor 0.

## D — Güvenilir veri, rapor ve hafıza

- [ ] **DATA-01 / P0 / SL-06,07:** Açık PR #48'i denetle ve atomik revizyon deposunu bitir. Recording, Job, Analysis, Revision, Artifact, Citation ilişkileri; revizyon hash/şema doğrulaması, aynı disk geçici yazım ve atomik aktif işaretçi. Eşzamanlı yazar, disk dolması, zorla kapanma, eski 0.2.x–0.3.8 arşiv göçü ve geri alma. Kayıp segment/düzeltme/işaret 0; ikinci göçte kopya kayıt 0.
- [ ] **DATA-02 / P0 / SL-08,09:** Kalıcı iş kuyruğu, aşama checkpoint, zaman sınırı, deneme/hata kodu, kontrollü iptal, yeniden dene ve son sağlam aşamadan devam; tamamlanan iş ikinci rapor üretmez. UI iptal görünürlüğü ≤200 ms, sonlandırılabilir işçi ≤5 s hedefi.
- [ ] **DATA-03 / P1 / SL-13:** Gizlilik ve yaşam döngüsü; çevrimdışı ağ testi, opt-in maskeli tanılama, arşiv yedekleme/geri yükleme, çöp ve kalıcı silme kapsamı, türev referansları, paylaşım önizlemesi. Kayıt metni/sesi CI, log veya dış hizmete gönderilmez.
- [ ] **MEM-01 / P1 / SL-19,20:** Taslak ve insan onaylı karar/görevleri ayır. Kalıcı ID, sorumlu/tarih/durum, kullanıcı düzenlemesi, aynı cümlede farklı görevler, çelişki geçmişi ve yeniden özetlemede onayların korunması. Kaynak yoksa alan boş.
- [ ] **MEM-02 / P1 / SL-21:** Ortak yerel Ollama istemcisi, model digest, şema ve kaynak denetimi, metindeki prompt injection'a karşı test. Kaynak ID geçerli olması iddianın doğru olduğunu tek başına kanıtlamaz; ≥100 insan denetimli öneride ≥%95 desteklenen iddia hedefi, geçerli kaynak %100, onaylı uydurma sorumlu/tarih 0. Çeviride terim/isim/sayı ve orijinal metin korunur.
- [ ] **MEM-03 / P2 / SL-23:** SQLite katalog/FTS5, etiket/koleksiyon ve filtreler, sayfalama, asenkron arama. Düzeltme/yeniden adlandırma/çöp/geri yükleme/göç ile indeks senkronu. 10 bin kayıt p95 katalog araması ≤150 ms hedefi.
- [ ] **MEM-04 / P2 / SL-24:** Mevcut 600 bölüm sınırını kaldıracak artımlı, revizyon ve model kimlikli vektör indeksi. Kelime + vektör hibrit sıralama; gerekirse reranker, tarih/sayı/isim tam eşleşmesi. Kaynak silinince ilgili indeks kaydı da silinir. Tüm kayıtlar arası kaynaklı soru-cevap, çelişki ve yetersiz kanıt yanıtı. Model kendi oluşturduğu notları doğrulanmış gerçek diye kaydetmez.
- [ ] **MEM-05 / P2 / SL-20,23,24:** Kalıcı kişi/proje/konu/karar/görev bağlantıları ve zaman çizelgesi. Kullanıcı onaylı kişi birleştirme, takma adlar, proje seçimi; otomatik kimlik eşleştirmesi yapılmaz. Grafik bağlantısında kaynak, ilişki türü, güven düzeyi ve filtre. Hafıza düzeltilebilir ve silinebilir.
- [ ] **REPORT-01 / P1 / SL-20,21,22:** Kullanıma uygun raporlar: kısa/ayrıntılı özet, zaman çizelgesi, alınan karar, görev, açık soru/risk, kişiler/projeler, çelişkiler ve kaynak alıntıları. Rapor türü toplantı/görüşme/ders; taslak/onay durumu, kullanıcı şablonu ve revizyon geçmişi. Tekrar, uydurma ve kaynak karışması testleri.
- [ ] **REPORT-02 / P2 / SL-22:** Ortak dışa aktarım menüsü: mevcut HTML/MD/TXT/JSON/SRT/VTT/CSV/klipleri doğrula; PDF ve DOCX ekle; bölüm seçimi, kişi karartma ve önizleme, Türkçe karakter, sayfa bölünmesi, kaynak/sürüm, klip/altyazı zamanı doğrulaması.

## E — Gerçek profesyonel arayüz

- [ ] **UI-01 / P1 / SL-04,18,27:** Tek tutarlı SonaLore tasarım sistemi: özgün logo, renk/kontrast, tipografi, boşluklar, ikonlar, boş/yükleniyor/hata durumları, tema. Ana sayfa, Kayıtlar, Hafıza, Bilgi ağı, Görevler, Kişiler, Projeler ve Ayarlar/Depolama için ayrı gerçek ekran akışları; mevcut Tk liste yüzeyini işlevsel olarak geliştir, ağır framework geçişine ölçüm olmadan karar verme.
- [ ] **UI-02 / P1 / SL-18:** Alt sabit oynatıcı: hız, ses, duraklat/devam, ±5 s, A/B döngü, zaman çizelgesi, konuşmacı renkleri ve üst üste konuşma işaretleri. Kaynak/rapor/altyazıdan doğru iz ve konuma git. Video önizleme yalnız zaman/iz doğruluğu sağlandığında.
- [ ] **UI-03 / P1 / SL-19:** Birleşik transkript/özet/dinleme/kanıt inceleme, konuşmacı böl/birleştir/yeniden ata, terim düzeltme önizleme, undo/redo, taslak otomatik koruma, revizyon farkı. İş sürerken gezinme/güvenli durum; gereksiz modal veya gizli ayar yok.
- [ ] **UI-04 / P2 / SL-23,24:** Ana sayfa gerçek arşiv metrikleri; hafıza arama ve kaynak paneli; görev durumu filtreleri, kişi/proje detayları, ilişkili kayıtlar; grafik yakınlaştırma/arama/filtre/kaynak açma. Boş arşiv ve geçersiz kaynak akışları.
- [ ] **UI-05 / P1 / SL-04,27:** 820×580, 1040×580 ve büyük ekranlar, 100/125/150/200% DPI, açık/koyu tema, Türkçe Unicode, klavye, ekran okuyucu ve kontrast. Ekran görüntüsü karşılaştırması ve gerçek Windows görev çubuğu/kısayol simgesi. Normal metin kontrast ≥4,5:1; gerekli odak/grafik ≥3:1.
- [ ] **UI-06 / P2 / SL-27,28:** En az 8 pilot ile beş görev: dosya ekle/analiz, kaynak dinle, düzelt, görev onayla, aktar. ≥%90 yardımsız tamamlanma hedefi. Tıklama, süre ve yanlış kayıt açma ölçümü; geri bildirime göre gerçek UI düzenlemesi.

## F — Araştırma, kalite, bakım ve ekip

- [ ] **QA-01 / P0 / SL-01,05,28:** Her PR için sentetik medya, Unicode/yol, kaynak saati, veri atomikliği, göç, depolama, paket ve Tk smoke testleri; her sürümde gerçek OS kurulumları ve çevrimdışı deneme. Başarılı log/artefakt bağlantısı, test edilen commit ve donanım olmadan “başarılı” yazma.
- [ ] **QA-02 / P1 / SL-05,15,16,17,25:** Tekrarlanabilir yerel benchmark, sürüm/model SHA, cihaz, OS, profil, soğuk/sıcak cache; en az 3 tekrar ve p50/p95. 60 dk CPU ASR RTF ≤0,5, uygun NVIDIA ≤0,2; 16 GB makinede 2 saat standart CPU tepe RSS ≤4 GiB başlangıç hedefleri. Gerçek ölçümle doğrula, ticari rakiplerden üstünlük iddia etme.
- [ ] **QA-03 / P1 / SL-26:** Tk sunumu, uygulama servisleri, veri deposu, model istemcileri ve CLI ortak iş fonksiyonları. Sürümlü olay şeması, hata sınıfları, kapsam raporu. Büyük yeniden yazımdan önce regresyon ve performans baz çizgisi.
- [ ] **RES-01 / P1:** Rakip araştırmasını güncelle: Plaud, Otter, Fireflies, Fathom, Notta, Obsidian, MacWhisper ve açık ASR/diarization projeleri. Resmî ürün/teknik belge, açık depo, lisans ve kıyas yöntemi; ticari kapalı algoritmayı biliyormuş gibi davranma. Her ekran ve özellik için ihtiyaç/karar/ölçüm kaydı. Tasarım kaynakları Fluent, NN/g, WCAG; erişilebilirlik ve cihaz performansı eşit önemli.
- [ ] **RES-02 / P2:** Araştırma, ses/DSP, yerel AI, veri mimarisi, UX, paketleme/güvenlik ve QA ayrı iş paketleri. Ajan altyapısı sağlanırsa her rol için araştırma kaynakları, sınırları, PR ve kabul testleri tanımla; paralel değişikliklerde tek entegrasyon sorumlusu ve çapraz inceleme. İzinli tasarım skill'lerini değerlendir; bilinmeyen eklentiyi kör yükleme. Bu oturumda bağımsız ajan başlatıldığı iddia edilmez.
- [ ] **QA-04 / P2 / SL-28:** 1.0 pilotu, gerçek CPU/GPU/model/mikrofon testleri, 60+ kayıt/15+ saat geniş kalite seti, geri alma tatbikatı, güvenlik incelemesi, açık P0=0. Testi geçmeyen özellik deneysel kalır veya varsayılan olarak kapanır.
- [ ] **EXT-01 / P3 / SL-29:** İzlenen klasör, sistem sesi/ayrı iz, macOS ve Linux kayıt eşdeğerliği, Intel/AMD/Apple hızlandırma, QDA entegrasyonu, isteğe bağlı şifreli alan; her biri bağımsız fizibilite, izin ve pilot. Temel sürümden önce kritik yolu genişletmez.

## Sürüm sırası ve bağımlılıklar

| Aşama | İş paketleri | Çıkış kapısı |
|---|---|---|
| 0.3.9 düzeltme / 0.3.10 gerekiyorsa | REL-01/02/05/06, DISK-01/03, MODEL-01, QA-01 | Gerçek indirme, en yeni committe yeşil CI, kurulum ve doğru yayın. Mevcut sürüm yayımlanmışsa değiştirme, yeni etiket. |
| 0.4 güvenli beta | REL-03/04, DISK-02/04/05/06, AUDIO-01/05, DATA-01/02/03, UI-05 | Temiz Windows/Linux, göç/rollback, disk ve veri bütünlüğü. |
| 0.5 ses ve rapor | AUDIO-02/03/04, MODEL-02, MEM-01/02, REPORT-01/02, UI-01/02/03, QA-02, RES-01 | İzinli Türkçe benchmark, kaynak doğruluğu ve insan onayı, tasarım kullanım testi. |
| 0.6–0.9 hafıza ve ölçek | MEM-03/04/05, DISK-07, UI-04/06, QA-03, RES-02 | 10 bin kayıt, 2 saat kayıt, kaynaklı cevap ve indeks/silme bütünlüğü. |
| 1.0 | QA-04 ve bütün P0/P1 kapanış kanıtları | Pilot, güvenlik, imzalı doğrulanabilir dağıtım ve geri dönüş. |
| 1.x | EXT-01 | Ayrı pilot ve kabul kararı. |

Aşamalar öncelik sırası ve bağımlılık önerisidir; kesin tarih veya kapasite taahhüdü değildir. Önceki SL planının tahminleri ek ekip/cihaz/veri varsayımı içeriyordu, güncel gerçek kapasite ölçülmeden takvim yenilenmez. P0 hatası yeni özellik araştırmasından önce gelir.

## İş kapatma kuralı

Her işte: test edilen commit, önce/sonra ölçüm, ilgili PR, tekrar üretim senaryosu, log veya cihaz/izinli veri kanıtı, veri koruma ve geri alma adımı. Kodu yazmak, taslak PR açmak, README'ye bağlantı koymak, örnek ekran göstermek veya test sıraya almak tamamlanmış iş değildir. Kullanıcıya yalnızca doğrulanmış sürüm indirmesi ve ölçülmüş performans sunulur.

### MODEL-01 bileşen hazırlığı (geliştirme)

Son hazırlık adımları FFmpeg, Whisper, yerel dil modeli, hafıza ve konuşmacı bazında atomik bir durum dosyasına yazılır. Başarısız/yarıda kalan kurulum diğer bileşenleri hazır göstermez; yeniden deneme mevcut ağırlıkları yeniden kontrol eder. İlk kurulum onayı tekrar tekrar sorulmaz; kullanıcı Analiz ayarları üzerinden elle yeniden deneyebilir. Gerçek model, bozuk ağırlık ve çevrimdışı cihaz kabulü açık kalır.

### 0.3.10 düzeltme adayı

Kullanıcı bildirimi: sıfır süreli Whisper kelimesinde konuşmacı örtüşme alanı eksikliği analizi durduruyordu. Eksiksiz belirsiz konuşmacı şeması ve güvenli birleştirme düzeltmesi, sentetik regresyon ve sürüm başlığında açık sürüm numarası eklendi. Önceki 0.3.9 varlıkları değiştirilmez; güncel GUI ancak yeni paket yayımlanınca kurulabilir. Gerçek kayıt ve yeni paket doğrulaması açık.

### REL-04 — 0.3.11 otomatik güncelleme adayı

Paketli başlatıcı aynı kurulum kilidi altında resmi Release listesini kontrol eder. Yalnız daha yeni, yayınlanmış ve manifest SHA-256 değeri doğrulanmış wheel; bağımlılık metadatası aynı ise mevcut tek runtime içinde uygulanır. Küçük mevcut wheel ve atomik işlem günlüğü ile başarısız/yarıda kalan güncellemede geri alma yapılır. Çevrimdışı ayara uyulur. Yeni sürüm yükleme sağlık kontrolü ve pip check içerir. İmzalı dağıtım, bağımlılık değişikliklerinde otomatik geri alma ve fiziksel cihaz kabulü açık. İlk geçiş için 0.3.11 ZIP gerekir.

Yayın iş akışı: sürüm numarası değişmeden main ilerlediğinde mevcut değişmez paketi koru; yalnız aynı yayın commit'i ise herkese açık bağlantı doğrulamasını tekrar çalıştır. Yeni sürüm doğrulama kapısı korunur.

### Otomatik güncelleme yayın kapısı

Önceki yayımlanmış 0.3.11 veya sonraki paketin gerçek başlatıcısı ile aday wheel aynı sanal ortamda yükseltilir. HTTP yanıtları aday manifesti ile simüle edilir, pip ve sağlık denetimi gerçek çalışır. Kullanıcı verisi, çalışma ortamı ve tek wheel önbelleği korunması denetlenir. Bu kontrol yalnız CI'a eklenir, kullanıcı kurulumuna yeni bağımlılık getirmez. Henüz gerçek internet üzerinden kullanıcı bilgisayarında yükseltme kabulü yapılmamıştır.

### AUDIO-05 — 0.3.14 mikrofon kurtarma adayı

Kayıt başlamadan yerel kurtarma işareti oluşturulur. Kayıt analiz kuyruğuna kalıcı yazılmadan işaret kaldırılmaz. Yarım kalan kayıtlar ekranında yalnız uygulamaya ait işaretli FLAC'lar listelenir; tamamlanmış STREAMINFO başlığı olanlar kullanıcı seçimiyle yeniden kuyruğa eklenebilir. Eksik dosyalar silinmez ve otomatik onarılmaz; tam decode ve fiziksel mikrofon/kesinti kabulü açık. Mikrofon aygıtı arama ve analiz işçileri Tk nesnelerini tutmaz. Otomatik güncelleme, model ve kayıt dizinleri değişmez.

### 0.3.14 — LLM çıktı sınırı kullanıcı regresyonu

Ollama done_reason=length tamamlanmamış yanıtı önbelleğe yazmadan reddeder. Normal rapor üretiminde yalnız taşan kanıt grupları özgün kaynak kimlikleri korunarak ikiye bölünür; başlangıç grubu başına en çok 15 deneme ve 6 bölme derinliği. Kalan parçalar açık kaynak alıntısı olarak korunur; karma mod ve uyarı raporda görünür. Başarılı mevcut not önbelleği anahtarları değiştirilmez. Şablon raporu sınır aşımı devam ederse özgün raporu koruyarak başarısız olur. Model erişim hataları ve iptal gizlenmez. Kullanıcının özel MP3'ü ile kabul açık; sentetik regresyonlar eklendi.

### 0.3.15 adayı — Kayda sor kapsamı

Seçilen yerel kanıtların yalnız ilk bütçe grubu yerine tüm grupları incelenir. Uzun model yanıtı aynı kaynak kimlikleriyle sınırlı yeniden bölünür; eksik gruplar açık uyarı, özgün alıntılar ve başarılı yanıtlarla gösterilir. Geçerli olmayan model yanıtı başarı sayılmaz; diğer model hataları ve iptal gizlenmez. Önceki arama sonucu seçimi ve model bağımlılıkları değişmez. Bu geliştirme tüm arşiv için kapsam garantisi değil, mevcut getirilen kaynak gruplarının kapsamını düzeltir.

### 0.3.16 adayı — gerçek özet ilerlemesi

İlerleme, tamamlanan kaynak satırları / toplam kaynak satırı olarak raporlanır; yeniden denemeler sayacı artırmaz, alıntı olarak korunan satırlar tamamlanan işlem sayısına dahil edilir. %100 işlem kapsamıdır, AI kalite ölçümü değildir. İptal, her tamamlanan model çağrısından sonra kontrol edilir; başarılı önbellek saklanır, yarım rapor yayımlanmaz. Devam eden bloklayan HTTP isteğinin anında iptali henüz sağlanmaz. Yeni model ve bağımlılık eklenmedi.

Kayda sor işinde de iptal düğmesi etkin. İptal işareti oluşturulduktan sonra sırada kalan ilerleme olayları iptal durumunu değiştirmez; normal iptal çıkışında geçici soru/yanıt dosyaları temizlenir. Gerçek çocuk süreçle GUI regresyonu eklendi.

### 0.3.17 adayı — model yanıtı beklerken iptal

Yerel AI chat yanıtı, iptal işareti olan CLI işleminde yalnız ağ okuyan daemon işçisiyle beklenir. Ana işçi 100 ms aralıkla iptali kontrol eder; iptalde yanıtı işleme/önbelleğe yazma/yayımlama yapılmaz. CLI çıkışında soket kapanır; ortak Ollama sunucusu zorla durdurulmaz. Model sunucusunun kendi üretimini anında durdurduğu garanti edilmez. Model hazırlığı ve ASR iptali bu değişiklik kapsamında değildir. Bloklanmış yanıtı taklit eden regresyon ve hata iletimi testi eklendi.

### Ses ve hafıza kalite programı

[Ölçülebilir plan ve kabul kapıları](VOICE_MEMORY_QUALITY.md). 0.3.18 adayı: kısmi kelime hizalama, yerel DER skoru, hassas CPU modeli seçimi, kaynaklı hatırlama kartları ve çelişkili görevlerin korunması. Gerçek Türkçe benchmark ve ses izolasyonu kabulü açık.
