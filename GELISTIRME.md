# SonaLore geliştirme sırası

Studio 0.3.8 çalışma alanı, renk sistemi ve görsel doğrulama için [tasarım planı ve akış diyagramı](TASARIM.md).

## Studio 0.3.5 — kayıt ve arayüz

1. İlk kuş tüyü çizimini kaynak al. Altın tüy ve ses çizgisi aynı konumda kalsın. Açık lavanta arka planı ve şeffaf köşeleri Windows kısayolunda, görev çubuğunda ve Studio’da aynı görselle doğrula.
2. Toplantı kaydını çalışma alanındaki bir panel olarak göster. Arşiv ve rapor ekranı açık kalsın. Dar ekranda da yer kazanmak için kayıt paneli, analiz kontrollerinin alanını kullansın.
3. Mikrofonun PCM örneklerini 50 ms aralıklarla ölç. Son altı saniyeyi sabit zaman ölçeğiyle çiz. Sayacı gelen örneklerden hesapla. Sessizlikte taban çizgisi, yüksek seviyede renk uyarısı göster.
4. Mikrofon seçimi, başlatma, durdurma, geçerli FLAC doğrulaması, yerelde dinleme ve analiz kuyruğuna aktarımı uçtan uca test et. Ayrı kayıt denemesi gerektiren fiziksel mikrofonu sonuçlarda açıkça belirt.
5. Açık ve koyu temayı, küçük ekranı, Windows kısayolunu ve Windows/Linux testlerini doğrula. Masaüstü güncelleme kanalını testler yeşil olduğunda güncelle.

## Kayıttan doğrulanmış rapora

1. İşlenecek dosyayı al ve kaynak kimliğini içeriğin özetiyle belirle. Kuyruk dosya başına durumu saklayacak. Aynı iş ayarları ve dosya içeriği eski sonucu yeniden kullanabilecek.
2. Sesi yerelde hazırla. Temizleme profili zaman tabanını korusun. Transkripsiyon ve anonim konuşmacı ayrımı birbirinden bağımsız önbelleğe alınsın.
3. Her konuşma bölümünü kaynak kimliği ve zaman aralığıyla göster. Eksik veya düşük güvenli bölümler incelemeye açılabilsin. Elle düzeltmeler ve işaretler yeniden özetleme sırasında korunsun. İşaretin eşleşmesi bölüm kimliğiyle birlikte zaman aralığını da gerektirsin.
4. Doğrulanmış metinden yerel özet oluştur. Her notu kaynağa bağla. Sorumlu ve tarih gibi alanları yalnızca kanıtta açıkça belirtilmişse doldur. Şablon ve kullanıcı düzeltmeleri ayrı sürümlenebilsin.
5. Sonucu arşive ekle. Dışa aktarım kullanıcı işlemiyle üretilsin. Arşiv araması çöp kutusundaki raporları atlar. Toplu raporda her bölüm kendi kaydından oynatılır.

## Sürümler ve kabul koşulları

| Aşama | İş | Kabul koşulu |
| --- | --- | --- |
| 0.3.4 | Masaüstü özetinde doğrudan kaynak oynatma. Görevden kaynağa gitme. Düzenlenebilir bölüm işaretleri ve filtre. | Eski tekli ve toplu rapor açılır. Bağlantı doğru satırı ve doğru dosyanın zaman aralığını seçer. İşaret uygulama yeniden açılınca ve transkript metni düzeltildikten sonra kalır. |
| 0.3.4 kalite paneli | Referans TXT ile yerel WER/CER ölçümü, ilk ve düzeltilmiş metni ayrı karşılaştırma, ASR süre ve önbellek kaydı. | Sentetik kesin sonuç testleri ve masaüstü açılış testi. Gerçek ölçüm için bağımsız referans gereklidir. |
| Türkçe başlangıç ölçümü | İzinli ve yerelde saklanan 12–20 kayıtta sessiz konuşma, gürültü, örtüşme ve alan terimleri için referans metin ve konuşmacı aralıkları hazırla. | Aynı donanımda 0.3.3 için kelime hata oranı, konuşmacı ayrım hatası ve işlem süresi kaydedilir. İlk model yüklemesi ile önbellek süresi ayrı raporlanır. |
| 0.3.6 | Kalıcı kuyrukta dosya başına sonuç ve seçili öğeleri yeniden deneme. | Klasörde bir dosya hata verirse diğer geçerli dosyalar işlenir. Tamamlananlar arşivde kalır. İptal ve yeniden açılışta bekleyen öğeler kalır. |
| 0.3.7 | Windows simgesinde boyuta özel görüntüler ve yerel proje terim profilleri. | Windows kısayolu yeni simgeyi kullanır. Kaydedilen profil yeni analiz komutundaki kelime ipuçlarına aktarılır. |
| Sonraki altyapı | İsteğe bağlı klasör izleme ve önizlemeli terim düzeltmeleri. | Dosya kopyalanırken işleme başlanmaz. Onaylanan terim düzeltmesi kaynak metni ve zaman damgasını korur. |
| 0.4.0 | Aynı kayıt için sürümlü toplantı, görüşme ve ders raporları. Görev alanlarını düzenleme. Word, PDF, görev CSV’si ve seçili ses klibi aktarımı. | Yeniden üretim eski rapor ve onaylı görevleri korur. Aktarım önizlemesinde içerik seçilebilir ve alanlar ile zaman damgaları dosyada doğrulanır. |
| 0.4.x | Windows’ta yerel mikrofon kaydı. Seçili kayıtlar arasında arama ve kaynaklı soru-cevap. | Kayıt kullanıcı işlemiyle başlar ve sonlanır, sonuç yerel dosyada açılır. Her cevap doğru kayda ve zaman aralığına gider. Çöp kutusu aramaya dahil edilmez. |

Rakiplerdeki doğrulanan iş akışları için [Plaud](https://global.plaud.ai/pages/plaud-notepin-s), [MacWhisper](https://docs.macwhisper.com/article/35-automatically-transcribing-files-in-watch-folders), [Notta](https://support.notta.ai/hc/en-us/articles/15451756393243-Generate-AI-Notes-with-templates), [Fireflies](https://guide.fireflies.ai/articles/2365705932-managing-soundbites-edit-delete-download-share) ve [Buzz](https://buzzcaptions.com/) belgeleri referans alınır.

Her aşamada önce hata veya eksik akışı gösteren bir test ekle. Windows ve Linux testlerini çalıştır, eski arşiv uyumluluğunu kontrol et ve masaüstü başlatıcısıyla güncellemeyi doğrula. Gerçek doğruluk ve hız iddialarını ölçülen kayıtlar ve donanımla sınırla.

## Sade Studio arayüzü

- Varsayılan tek akış: dosya ekle → analizi başlat → kaynağı incele. Ayarlar kademeli açılır, yerel model durumu gizlenmez.
- Kısa etkileşim hareketi Windows hareket tercihine ve uygulama ayarına uyar; boşta animasyon döngüsü çalışmaz.
- Plaud otomatik ve özel üretim ayrımı: https://support.plaud.ai/hc/en-us/articles/53793130069657-Transcribe-and-summarize
- Aşamalı gösterim: https://www.nngroup.com/articles/progressive-disclosure/
- Hareket erişilebilirliği: https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions

- Kalıcı çalışma alanında kuyruk, hata işaretleri ve ayarlar yerelde saklanır. Dosyanın raporu yazıldığında kuyruktan çıkar. Başarısız ve henüz işlenmemiş öğeler, sonradan eklenenlerle birlikte kuyrukta kalır.

## Birleşik yerel bilgi ve toplantı mimarisi

1. Açık kullanıcı işlemiyle mikrofon kaydı veya dosya alımı; kaynak yerelde saklanır. Kaydı durdurma ve hata kurtarma, gerçek mikrofon testi gerektirir.
2. Mevcut ses temizleme, ASR, anonim konuşmacı ayrımı ve hassas inceleme zinciri; kaynak kimlikleri değişmez.
3. Yerel hafıza: arşivdeki güncel kaynak metinler üzerinde kelime araması; çöp kutusu ve toplu kopyalar hariç. Sonraki aşamada kaynaklı çok kayıtlı AI yanıtı ve anlamsal indeks, indeksin silme/düzeltme uyumu.
4. Terminoloji katmanı: kullanıcının doğruladığı proje terimleri, dil çifti ve bağlam; yerel modelle kaynak ID başına çeviri, terim/isim/sayı tutarlılığı, orijinal metin korunur. İnsan doğrulaması olmadan çeviri kesin kabul edilmez.
5. Görsel katman: zaman çizelgesi, kaynaklı bilgi haritası, karar ve görev kartları; ana ekranda Kayıt, Dosya, Hafıza; teknik seçenekler ikincil alanda.

Kabul ölçümleri: fiziksel Windows mikrofon kaydı, farklı dil çiftleri için bağımsız terim referansları, düzeltme/silme sonrası hafıza, kaynak bağlantıları, küçük ekran ve yüksek DPI. Fiziksel konuşmacı izolasyonu ayrı deneysel model gerektirir.
