# SonaLore Studio tasarım planı

## Yerleşim

- Sol sütun kayıt ekleme, kuyruk ve arşive ayrılır. Kayıt ve hafıza eylemleri dosya içe aktarmanın yanında görünür.
- Analiz kartı kuyruk durumunu, etkin analiz tercihlerini ve ana eylemi tek yerde gösterir. İşlem durumu ve ilerleme çizgisi kartın altında kalır. Gelişmiş ayarlar isteğe bağlı açılır.
- Rapor alanı seçili kayıt başlığını, konuşma bölümü sayısını ve tek kayıt süresini gösterir. İnceleme ve sekmeler aynı yüzeyde bulunur. Arama ve metin kopyalama alanı Ara veya Ctrl+F ile açılır.
- Açık temada kırık beyaz çalışma yüzeyi, mavi-gri arşiv sütunu ve koyu mürekkep kullanılır. Koyu temada aynı görsel hiyerarşi korunur. Klavye odağı görünür kalır.
- Windows simgesinde mevcut tüy ve dalga piksel maskesi ve şeffaflık korunur. Altın işaret koyu mavi zeminle daha belirgin görünür.

## Arayüzün durum akışı

```mermaid
flowchart LR
    Input["Dosya ekle"] --> Queue["Analiz kuyruğu"]
    Capture["Toplantı kaydı"] -->|Geçerli yerel kayıt| Queue
    Queue -->|Analizi başlat| Work["Mevcut analiz süreci"]
    Work -->|Rapor yazıldı| Archive["Kayıt arşivi"]
    Work -->|Hata veya iptal| Queue
    Archive -->|Kayıt seç| Review["Özet ve transkript"]
    Review -->|Kaynağı dinle| Evidence["Ses bölümü ve düzeltme"]
    Evidence -->|Rapor yenilendi| Review
```

1. Kuyruk, işlem durumu ve rapor ayrıntıları mevcut verilerden gösterilir. Arayüz ilerleme değeri üretmez.
2. Tek raporda süre, kayıt üst verisinden alınır. Eski kayıtta bu bilgi yoksa son transkript bölümü kullanılır. Toplu raporda toplam süre yerine kaynak kayıt sayısı gösterilir.
3. Arşiv seçimi değiştiğinde detay üst verileri yenilenir. Seçim yoksa veya çöp kutusuna geçildiyse önceki detaylar temizlenir.
4. Mikrofon paneli mevcut kayıt işleyicisini kullanır. Kuyruk, dosyalar, model ayarları ve arşiv mevcut yerel biçimlerini kullanmaya devam eder.

## Doğrulama

- Windows ve Linux test matrisi, arşiv seçimi, işlem durumu, kayıt paneli ve çalıştırıcı kısayolu.
- Windows'ta küçük pencere, açık ve koyu tema, simge ve klavye odağı.
- Küçük simge boyutlarında kaynakla aynı saydamlık ve şekil. Gerçek Windows kısayol kaplamasının üzerindeki görünüm.

Tasarım referansları [Microsoft Windows simgeleri](https://learn.microsoft.com/en-us/windows/apps/design/style/app-icons-and-logos) ve [W3C görsel kontrast rehberi](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast).
