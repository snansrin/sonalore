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
