# SonaLore Studio — kaynak odaklı çalışma alanı

## Tasarım ilkeleri

Bu belge uygulamanın arayüz çalışmalarında insan ve kod ajanları için ortak rehberdir.

- **Fluent 2**: tutarlı navigasyon, okunabilir hiyerarşi, klavye erişimi ve pencere genişliğine uyum. [Navigation](https://fluent2.microsoft.design/components/web/react/core/nav/usage), [Layout](https://fluent2.microsoft.design/layout), [Accessibility](https://fluent2.microsoft.design/accessibility).
- **Obsidian**: grafiğin filtrelenebilmesi, arama ile kaynak arasında geçiş. [Graph view](https://obsidian.md/help/plugins/graph).
- **Otter**: görev ile dayanak transkript bölümünün bağlantısı ve oynatma. [Conversation overview](https://help.otter.ai/hc/en-us/articles/5093228433687-Conversation-Page-Overview).
- **Nielsen Norman Group**: az kullanılan uzman ayarları ana akıştan ayır. [Progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/).

## Navigasyon ve işlev

| Görünüm | Uygulanan davranış |
| --- | --- |
| Ana sayfa | Yerel arşiv sayıları ve son kayıtlar, örnek veri yok. |
| Kayıtlar | Mevcut kayıt, analiz, düzenleme ve arşiv iş akışları. |
| Hafıza | Kaynak transkript ve karar/görev/konu adaylarının sözcük araması; isteğe bağlı mevcut anlamsal arama. |
| Bilgi ağı | Filtrelenmiş arşiv sonuçlarından ortak sözcük grafiğine erişim; kenarlar doğrulanmış ilişkiler değildir. |
| Görevler | Arşiv genelinde adaylar ve mevcut yerel görev durumu; ilgili kayıt üzerinden düzenleme. |
| Kişiler | Kayıt içinde anonim veya elle adlandırılmış konuşmacılar; otomatik kayıtlar arası kimlik eşleştirmesi yok. |
| Projeler | Kaynaklı proje adayları; gerçek proje oluşturulduğu iddiası yok. |
| Depolama | Disk/RAM ve model/önbellek ölçümü; yalnız güvenli yeniden üretilebilir verilerin temizliği. |

Bütün kaynak açma eylemleri arşivde mevcut kayıt ve kaynak kimliğine yönlenir. Ses oynatımı için mevcut kaynak denetimleri korunur. Aktif işlem sırasında çalışma alanı değiştirilmez. Dar pencerelerde dikey navigasyon dört sütunlu iki satır olarak yerleşir; eşik mantıksal piksel ve DPI ile hesaplanır. Ctrl+K hafıza aramasını açar. Yeni bağımlılık veya ayrı web sunucusu yoktur; arşivden türetilen görünüm ayrı kalıcı veri kopyası oluşturmaz. Bir görünüm en fazla 120 sonuç gösterir (sorgu kapsamı ve sonuç adedi belirtilir); kalıcı veri modeli değildir.

## Kabul ölçütleri

- Her görünüm gerçek arşivden beslenir; boş durum anlaşılır.
- Kaynağa ulaşma ve görev durumunu düzenleme işlevi klavye ile erişilebilir.
- Açık/koyu tema, yüksek DPI, dar/geniş pencere ve uzun Türkçe metin elle test edilir.
- Sonuçlar güncelliğini yitirdiğinde arşiv tekrar kontrol edilir; çöp kutusundaki kayıtlar açılmaz.
- Gerçek yerel model testleri, ses ayrımı ölçümleri ve kurulum testleri geçmeden kalite iddiası yoktur.
- Gelecek işler: kalıcı tüm-arşiv hibrit indeks, kullanıcı onaylı kişiler/projeler, çelişki/revizyon görünümü, bütünleşik oynatıcı, gelişmiş grafik filtreleri. Bu belgede gelecek işler uygulanmış özellik olarak sunulmaz.

## GUI geliştirme paketi

Arşiv görünümlerinde dört gerçek metrik kartı (kayıt, konuşma bölümü, karar ve görev adayları), görünüm başlığı, arama temizleme, seçili kaynak için birincil açma eylemi ve boş/yükleniyor/sonuç bulunamadı durumları kullanılır. Anlamsal arama yalnız Hafıza görünümünde gösterilir. Bilgi ağı henüz gönderilmemiş metni değil tamamlanmış arama sorgusunu kullanır. Yeni GUI bağımlılığı ve kalıcı arşiv kopyası eklenmez. CI ve fiziksel DPI/görsel denetim sonuçlanmadan UI-01/UI-05 tamamlanmış sayılmaz.

Ana sayfadaki metrik kartları diğer görünümlerde gizlenerek içerik alanı genişletilir. Görevler görünümünde mevcut Açık / Devam ediyor / Tamamlandı durumları sonuç sınırı uygulanmadan filtrelenir; bu durumlar kullanıcı onayıyla eşanlamlı değildir. Uzun kaynak metinleri ve tablolar kaydırılabilir.

### Kayıt ekranı ve marka

Uygulama içindeki marka, mevcut SonaLore tüy/dalga çiziminin altın piksel maskesinden oluşur; mavi simge kutusu gösterilmez. Açık temada koyu altın, koyu temada açık altın kullanılır. Windows kısayol ve görev çubuğu ICO dosyası değişmez. Arşivde gerçek kayıt/filtre adedi, dar ekranda satıra sığan analiz profili ve kayıt seçimine bağlı inceleme düğmeleri gösterilir.

### Onaylanan Studio yönü

Tüy/dalga çizimi SonaLore yazısının solunda ve kutusuz kalır. Açık temada mavi, koyu temada altın birincil eylemler; kaynaklı karar/görev adedi ve ilgili rapora geçiş; kaydırılabilir kuyruk. Yüzde yalnız işçinin bildirdiği geçerli aşama yüzdesidir, toplam analiz yüzdesi değildir. Belirsiz sürelerde yüzde gösterilmez. Tasarım örneğindeki sahte kayıtlar veya dış belge bağlantıları kullanılmaz. Fiziksel Windows ekranı ve bütünleşik oynatıcı hâlâ kabul testine tabidir.

### Transkript taslağı (UI-03)

Geçerli metin düzeltmeleri 650 ms yazma duraklamasından sonra veya başka bölüme geçerken mevcut revizyon kimliğine bağlı yerel taslağa atomik yazılır. Kapatırken sakla/sil/dön seçenekleri vardır. Geçersiz metin son geçerli taslağı değiştirmez; hata görünür. Aktif rapor yalnız açıkça Uygula işlemi ile değişir. Yeni bağımlılık yoktur.

### Ana kayıt oynatıcısı (UI-02, kısmi)

Kayıt görünümündeki sabit alt panelde açık başlangıç zamanından dinleme, durdurma, hız/ses tercihi ve kaynak bölümleri bulunur. Her dinlemede güncel kaynak bağlantısı, dosya imzası ve seçili ses izi tekrar denetlenir; kaynak değişirse oynatma başlamaz. Eski imzasız kayıtlar doğrulanmış olarak gösterilmez. Başka kayda veya çalışma alanına geçince oynatma durur. Zaman alanı gerçek zamanlı oynatma konumu değildir. Duraklat/devam, anlık seek, A/B ve medya saati doğrulaması ayrı açık işlerdir.

Küçük pencerelerde arama satırı önceliklidir; metin-only raporda oynatıcı gösterilmez. Ses/hız seçenekleri ve kaynak bölümleri kompakt menüye alınır.

Oynatıcı yalnız yeterli rapor yüksekliği olduğunda sabit alt paneldir. Dar/kısa ekran veya rapor araması sırasında Diğer işlemler → Ses oynatıcı (Ctrl+Shift+P) aynı denetimleri küçük ayrı pencerede sunar; rapor metni gizlenmez.

Arşiv ve dalga formu arka plan işçileri yalnız veri ve sonuç kuyruğunu tutar; Tk bileşenlerini taşımaz. Çalışma alanından ayrılırken oynatıcı penceresi kapanır. Windows kapanış yarışı için regresyon doğrulaması gereklidir.

### Studio 0.3.12 — görünür yerleşim ve birleşik amblem

Tek arşiv sütunu, üst çalışma alanı gezinmesi, geniş ekranda gerçek kaynak bölümleri ve alıntı önizlemesi sunan sağ inceleme alanı, renkli gerçek metrik kartları. Kaynak listesi ilk 120 bölümü gösterir; tüm bölümler kaynak seçicisinde. Dar ekranda inceleme alanı gizlenir. Yeni tüy ucu ve bağlı ses dalgası aynı tasarımdan şeffaf PNG ve çok boyutlu Windows ICO olarak üretilmiştir. Paketli uygulama pencere simgesini kendi kaynaklarından yükler ve mevcut kısayol simgesini yeniler. Fiziksel Windows görünümü ve referansla birebir eşleşme henüz doğrulanmamıştır.

### 0.3.13 kaynak inceleme

Kaynak paneli metin/kimlik araması, Türkçe büyük-küçük harf eşleştirme, kayıt içi konuşmacı filtresi ve 80 bölümlük sayfalama ile bütün kaynaklara erişir. Sonuçların gerçek kimliği korunur, boş sonuçta kaynak açma devre dışı kalır; kayıt değişince filtreler temizlenir. Dar/kısa pencerede mevcut tüm kaynaklar seçicisi kullanılabilir. Kurulum/güncelleme mekanizması ve model bağımlılıkları değişmedi.
