# SonaLore ses ve hafıza kalite programı

## Amaç ve çıkış kapıları

Mevcut v0.3.17 tabanı, yerel/çevrimdışı işleme, aynı güncelleyici, mevcut ses/model dosyaları korunur. "En iyi" iddiası ölçümden önce yapılmaz.

| Öncelik | Tespit | Uygulama / kabul |
|---|---|---|
| P0 | Eksik tek kelime zaman bilgisi tüm kayıtta kelime-konuşmacı hizalamasını düşürüyor | Segment bazlı güvenli hizalama, kaynak metni aynı; sentetik regresyon. |
| P0 | Benzer sesler için sabit Sherpa eşik ve ölçüm yok | Önce anonim konuşmacı DER ölçer (etiket permütasyonu, overlap, hata bileşenleri). İzinli Türkçe yakın tınılı sesler ve bilinen kişi sayısıyla eşik taraması; yanlış birleştirme/ayırma ölçümü. Gerçek veri yoksa eşik değiştirilmez. |
| P1 | Hassas CPU profili medium mevcutken small seçiyor | Önbellekteki medium önceliği; otomatik ağır model indirme yok, hız ve WER ölçülür. |
| P1 | İlk beş not, uzun kaydın son bölümünü kaçırıyor | Tüm mevcut kaynaklı notlardan zaman/kelime çeşitliliğiyle hatırlama kartları: konu, karar, görev, kritik not, açık soru, proje, ayrıntı; eski arşivde de çalışır. |
| P0 | Aynı görev metninde farklı sorumlu/tarih sessiz birleştiriliyor | Farklı sahip/tarih adayları korunur; yapay zekâ notuyla alıntı birbirine karıştırılmaz. |
| P1 | Genel AI ana fikri, konuşma örnekleri ve çelişki kalitesi ölçülmemiş | Sonraki iş: kaynaklı bütün-kayıt sentezinin ablation testi, açıkça öneri/karar ayrımı; 100 iddia insan denetimi. |
| P1 | Ses çakışması fiziksel izolasyon değil | Ayrı kanallı izinli fixture, SI-SDRi, dinleme kabulü; aynı perdeye bakarak kimlik atama yok. |
| P2 | Uzun kayıt RAM, arşiv performansı, yedek | 2 saat/10 bin kayıt ölçümleri, atomik veri ve yedek geri yükleme tatbikatı. |

## Ölçüm

Referans/tahmin JSON anonim konuşmacı aralıkları: [{"start":0,"end":1,"speaker":"A"}]. CLI: python -m sonalore speaker-score reference.json hypothesis.json. Sıfır collar, overlap dahil, maksimum 14 etiket, optimal kayıt-içi eşleme. Bu protokolün DER değerini farklı collar/UEM kullanan sonuçlarla doğrudan karşılaştırmayın. Aynı izinli kayıtlar, aynı ses izi, sürüm ve model hash'i ile WER/CER ve DER ölçün. Hedef göreli %10 iyileşme, alt grup gerilemesi en fazla 2 yüzde puanı; henüz ölçülmüş sonuç yok.

Kaynaklar: [Sherpa diarization API](https://k2-fsa.github.io/sherpa/onnx/c-api/html/speaker_diarization.html), [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Gerçek Türkçe kayıt/etiket ve fiziksel cihaz kabulü açık. Sentetik testler kalite üstünlüğü kanıtı değildir.

0.3.18 ana fikir sentezi: tüm grupların kaynaklı notlarından zaman/konu çeşitliliğiyle seçilen küçük bir kanıt bütçesi, en fazla üç ana fikir için yerel modele verilir. Sonuç ayrı etiketlenir; tüm transkripti tek çağrıda okuduğu veya önem sırasını kanıtladığı iddia edilmez. Asıl notlar değişmez; isteğe bağlı sentez başarısız olursa hatırlama kartları kalır. Geçerli kaynak ID semantik doğruluk garantisi değildir.

Hassas analizde aynı kurulu ERes2Net ses vektörü modeliyle en fazla 12 konuşmacı, her biri için en fazla üç temiz 2–6 saniyelik örnek karşılaştırılır. İki veya daha fazla örneği olan kümelerde küme içi ve kümeler arası medyan kosinüs benzerliği kullanılır. İnceleme işareti kalibrasyonsuz bir sezgiseldir; otomatik kimlik, birleştirme veya ayrım yapılmaz, vektörler diske yazılmaz. Konuşmacı penceresi benzer çiftleri ve dinleme örneklerini gösterir. Gerçek model ve yakın tınılı Türkçe örnek kabulü açıktır.

Gerçek model entegrasyon testi: mevcut izinli/public dört konuşmacı Çince fixture'ında kurulu ERes2Net ile en az iki anonim kümenin ses karşılaştırması ve sonlu kosinüs değerleri doğrulanır. Bu, Türkçe yakın tını DER başarısı değildir. Çok kaynaklı ana fikir notları tüm kaynakları bütçeye sığmazsa senteze dahil edilmez; orijinal notlar korunur.

## 0.3.19 ölçüm ve RAM paketi

PCM okuma 30 saniyelik bloklarla tek float32 çıktı dizisine yapılır; model yine bütün diziyi alır. İki saat 16 kHz mono PCM için çıktı yaklaşık 439 MiB, geçici PCM blok yaklaşık 0,92 MiB; model içi RAM dahil değildir. Eski ve yeni dönüşümün örnek örnek eşitliği sınanır. Yerel speaker-sweep CLI izinli ses + anonim referansla sabit eşikleri DER açısından karşılaştırır, otomatik ayarı değiştirmez; tek kayıt kalibrasyonu genelleme kanıtı değildir. isolation-score CLI örnek hizalı iki temiz PCM16 referans ve iki tahmin ile permütasyon bağımsız SI-SDRi ölçer (±100 dB sınırı). Gerçek referanslar ve bağımsız doğrulama seti gerekli.

Yerel yedekleme ve geri yükleme tatbikatı: Studio kapalıyken backup-create ile reports (revizyonlar ve çöp kutusu dahil), recordings ve çalışma alanı/terim profilleri yeni, şifresiz ZIP'e alınır. Model/önbellek ve dışarıdaki kaynak medya dahil değildir. backup-verify her dosyanın SHA-256 değerini ve boyutunu doğrular; backup-restore yalnız yeni klasöre açar, canlı çalışma alanının üstüne yazmaz. Kaynak yolları taşınırsa kayıtları yeniden bağlamak gerekir. Dosya sistemi atomik hardlink yayını desteklemiyorsa oluşturma güvenli biçimde başarısız olur. Gerçek büyük arşiv süre ölçümü, eski harici arşivler ve canlı GUI geri yükleme bu pakette yoktur.

Kapasite CI ölçümü Linux 3.12 testinde iki saatlik sparse PCM ve 10.000 sentetik rapor klasörünü üretir; PCM örnek sayısı, float32 dizi boyutu, süreç peak RSS ve arşiv listeleme süresi artefakt olarak kaydedilir. Bu gerçek ASR hız/RAM sonucu değildir. scripts/benchmark.py --reference ile izinli insan referansına karşı WER/CER hesaplanır; CSV yalnız süreleri, JSON sayısal doğruluk ölçümlerini içerir. summary_audit.audit_claims insan etiketli desteklenen/çelişen/belirsiz iddiaları sayar; 100 inceleme tamamlanmadan kabul işareti vermez. 100 gerçek insan etiketi henüz yok.

## 0.3.20 kullanıcı arayüzü

Yedekleme/doğrulama/ayrı klasöre çıkarma modal pencere; işlem sırasında başka Studio işlemi başlatılmaz. Şifresiz ZIP olduğu ve dış medya kapsamı açıkça belirtilir. Konuşmacı DER referansı kalite penceresinden seçilebilir. Toplu analiz de ana fikir sentezini kullanır. Gerçek Türkçe doğruluk veri seti ve insan denetimi hâlâ kabul şartıdır.

## Türkçe gerçek konuşma karşılaştırması

Ayrı CI kalite işi Google FLEURS tr_tr/test, CC BY 4.0 (https://huggingface.co/datasets/google/fleurs), sabit 70bb2e84b976b7e960aa89f1c648e09c59f894dd sürümü. 24 farklı cümle dosya adı SHA-256 sırası ile deterministik seçilir. Aynı küçük Whisper CPU int8 modeli, standart ve hassas profil; toplam kelime/karakter hatası, süre ve model dosya hashleri. Kullanıcı verisi, ham ses veya transkript artefaktı yok; model/dataset yalnız ayrı CI'da indirilir. Bu küçük okunmuş konuşma örneği toplantı diarization veya örtüşen konuşma testi değildir; eğitim seti çakışması bilinmiyor. Sonuç alınana dek WER iyileşmesi iddia edilmez.

### İlk ölçülen Türkçe FLEURS sonucu

CI run 46315670880: 24 kayıt, 322.38 sn, 463 kelime, 2956 karakter. Standart WER 14.2549%, CER 2.5034%, 62.345 sn; hassas WER 13.8229%, CER 2.5710%, 65.606 sn. Kelime hatası 66 -> 64, karakter hatası 74 -> 76. Hedeflenen göreli %10 WER iyileşmesi karşılanmadı; küçük okunmuş konuşma örneği. Otomatik profil değiştirilmez. Sonuçlar toplantı/diarization kalitesi değildir.

## 0.3.21 adayı — bölüm bazında konuşmacı düzeltmesi

Dinle ve düzelt ekranında mevcut anonim etiket veya yeni yerel etiket seçilebilir. Yalnız seçili metin bölümünün insan onaylı etiketi değişir; orijinal model ataması ve çakışma bilgisi saklanır, model speaker_turns ve ses dosyası değişmez. Yeni etiket otomatik kimlik tanıma veya fiziksel izolasyon değildir. Taslak atomik kaydedilir; eski v1 metin taslakları okunur, v2 konuşmacı değişikliklerini saklar. Rapor revizyonu korunur, eşleşmeyen tekrar analiz mevcut düzeltmeyi silmez. Kullanıcı doğrulaması algoritmik DER iyileşmesi olarak sayılmaz.

### Kontrollü gerçek Türkçe kaynak karışımı

Aynı sabit FLEURS sürümünden deterministik sekiz en az beş saniyelik kaynak parçasıyla dört adet yedi saniyelik, üç saniye örtüşen karışım. Temiz referans kanallar ayrı saklanır, gerçek kurulu SepFormer iki anonim kanal için SI-SDRi ölçülür. Sherpa .70/.75/.80/.85/.90 eşikleri 20 ms enerji tabanlı kaynak aktivitesi DER proxy metriği ile karşılaştırılır; ilk iki karışım kalibrasyon, kalan iki karışım sabit doğrulama. İnsan etiketli doğal konuşmacı DER değildir, ayrı dosyaların farklı kişi olduğunu veya yakın tınıyı kanıtlamaz. Varsayılan eşik değiştirilmez. Yalnız sayısal CI artefaktları; kullanıcı verisi ve ham kayıtlar dışarı aktarılmaz. Sonuçlar bekleniyor.

### Ölçülen kontrollü karışım sonucu

CI 46317705743: dört karışımda SepFormer SI-SDRi sırasıyla -5.437, +1.798, -0.625, -1.902 dB; ortalama -1.542 dB. Held-out enerji aktivitesi DER proxy %33.55; eşiklerin sonucu aynı, 0.80 korunur. İzolasyon uyarısı UI'da güçlendirildi; deneysel çıktı asıl kaynağı değiştirmez. Bu ölçümde model geliştirmesi kabul edilmedi.

### Gerçek diyalog doğrulama ve izolasyon adayları

Real-TurnTurk (Apache-2.0, Bayrak et al., 2026, arXiv:2608.22071; https://huggingface.co/datasets/tugrulbayrak/Real-TurnTurk), sabit cfe5a85098654fffe01d5a18f58ffa15bd29913a. rec01 ve rec05 kalibrasyon; rec04 ve rec06 doğrulama, konuşmacı kimliği grupları kesişmez. Her diyalogda referans etiketlerinden (model çalıştırmadan) iki sesin yeterli aktivitesi ve örtüşmesi bulunan ilk tam 120 saniyelik, birbirini izleyen çakışmasız blok seçilir; ayrı kanallar aynı kazanç ile toplanır. İlk CI denemesinde sabit ilk blokta uygun pencere bulunmadığından ölçüm durdu (46318156449); yeni protokol sonucu seçmez, sadece önceden tanımlı uygunluk koşuluna göre bloğu seçer. Doğal diyalogların bütününe genelleme yapılmaz. Yayımlanmış ayrı-kanal Silero VAD aktivite etiketlerine karşı DER (insan sınır etiketi değildir). Her diyalogdan ayrı, örtüşmeli 8 saniyelik pencereler; ham SepFormer ile referans gerektirmeyen eşit artık dağıtımı ve güç ağırlıklı mixture consistency adayları karşılaştırılır. Yalnız kalibrasyon grubuyla aday seçilir, doğrulama grubunda raporlanır. Yüz verisi veya transkript indirilmez; sadece sayısal metrikler artefakt olur. Hiçbir varsayılan eşik veya model henüz değiştirilmez. Sonuçlar bekleniyor.

## 0.3.22 adayı — insan kaynak denetimi

Her rapor notu (ana fikir dahil) ilgili kaynak satırlarıyla birlikte kullanıcı tarafından destekleniyor/çelişiyor/belirsiz olarak işaretlenebilir; karar/görev hatası ayrıca işaretlenir. Eksik kaynaklar saklanmaz, uyarılır. Notlar/ses değiştirilmez; revizyon özetiyle bağlı ayrı yerel JSON yalnız iddia hash'i ve insan kararı saklar. Rapor değişirse eski denetim korunur, yeni revizyon sıfır değerlendirmeyle başlar. 100 bağımsız insan incelemesi hâlâ yapılmamıştır; UI ve sentetik testler bu kabul yerine geçmez.

## 0.3.23 adayı — ölçülmüş izolasyon seçeneği

CI 46318579882: doğal Türkçe diyaloglarda konuşmacı ayrımı doğrulama DER %24,449 (0.80 ve kalibrasyonda seçilen 0.85 aynı), varsayılan eşik değişmedi. Dört doğrulama penceresinde ham SepFormer ortalama SI-SDRi -1,607 dB, kalibrasyonda seçilen güç ağırlıklı mixture consistency +1,921 dB (+3,528 dB fark). Dört doğrulama penceresinin birinde gerileme; örnek küçük ve ayrı-kanal VAD insan etiketli değil. Bu yüzden yeni algoritma isteğe bağlı, ham varsayılan korunur. Aynı model ve ortam, ortak peak gain ve PCM16 çıktı; boş model kanalında hata, kaynak değişmez. Gerçek uygulama çıkışının SI-SDRi metriği de aynı benchmark'a eklenir. Sonuç ekranında orijinal aralık kaynak doğrulamasıyla dinlenebilir; ekstra medya kopyası oluşturulmaz. Yeni model indirilmez. Son paket testleri bekleniyor.

## 0.3.24 adayı — düzeltilmiş konuşmacı örnekleri

Manuel atama yapılmış kayıtta eski diarization örnek indeksinin kullanılması engellenir. Güncel konuşma satırlarından etikete göre en fazla üç kaynak örneği seçilir; orijinal çakışma/geçiş/belirsizlik taşıyan satırlar temiz örnek sayılmaz. Orijinal medya imzası dinlemede denetlenir, ek ses kopyası oluşturulmaz. Metin etiketi sayısı gerçek kişi sayısı olarak sunulmaz. Real-TurnTurk testine veri setinde bilinen iki katılımcı sayısıyla ayrı DER ölçümü eklendi; varsayılan otomatik sayım değişmedi. Sonuç ve paket testleri bekleniyor.

Manuel atamadan sonra eski benzerlik puanları da gösterilmez (orijinal model kümelerinin puanlarıdır); temiz kaynak örneği olmayan etiket için örtüşmeli/belirsiz satır fallback olarak kullanılmaz. Gerçek Tk regresyonu eski örnek indeksi ve puanların yeni etikete taşınmadığını, dinleme çağrılarının güncel kaynak satırlarıyla yapıldığını kontrol eder.
