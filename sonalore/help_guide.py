"""Turkish display labels and offline, in-app help. No network or file I/O."""
LANGUAGES = {
    'TÜRKÇE (TR)': 'tr',
    'OTOMATİK ALGILA': 'auto',
    'İNGİLİZCE (EN)': 'en',
    'ALMANCA (DE)': 'de',
    'FRANSIZCA (FR)': 'fr',
    'İSPANYOLCA (ES)': 'es',
}
QUALITIES = {'Hızlı': 'fast', 'Standart': 'standard', 'Hassas': 'precision'}

GUIDE = (
    ('Ses oynatıcı', 'Dinle / düzelt ekranında tüm kaydı veya seçili bölümü dinle. Önceki ve Sonraki düğmeleri görünür transkript bölümleri arasında ilerler. Hız ve ses düzeyi bir sonraki oynatmada uygulanır. Oynatma durumu gerçek süreçten gelir; tam zamanlı oynatma imleci değildir.'),
    ('Şablona özel AI raporları', 'Arşivden bir kayıt seç. Diğer işlemler → Rapor görünümleri mevcut notları farklı biçimde sunar. AI ile yeniden özetle, Toplantı / Görüşme / Ders için transkripti yerel Ollama ile yeniden değerlendirir. Ses yeniden çözümlenmez; eski notlar ve raporlar korunur. Yerel model gerekir ve yeni AI notları kaynakla doğrulanmalıdır.'),
    ('Kaldığın yerden devam et', 'Kuyruk, dil, model, özet tercihi ve tema cihazında saklanır. Başarılı toplu analiz tamamlandığında işlenen öğeler kuyruktan çıkar. Hata veya iptalde kuyruk korunur; önceki analizler önbellekten kullanılabilir. Taşınmış dosyaları kaldırman gerekir. Hugging Face erişim anahtarı kaydedilmez.'),
    ('Sade çalışma alanı', 'Dosya ekle ve Analizi başlat ile varsayılan Türkçe / Standart profil çalışır. Ana ekrandaki satır seçili dil, profil ve özet türünü gösterir. Model, işlemci, gelişmiş ayarlar ve hareket efektleri Ayarlar altında; görevler, kalite ve klasör Diğer işlemler menüsündedir.'),
    ('Kalite ölçümü', 'Arşivden tek bir kayıt seç ve Diğer işlemler → Kalite ölçümü seç. Düşük güvenli bölümleri ve yeni analizlerde ölçülen süreyi gör. Doğruluk için bağımsız, elle doğrulanmış düz TXT metnini seç. WER kelime ve CER karakter hata oranıdır; güven puanı gerçek doğruluk değildir. Referans cihazdan çıkmaz.'),
    ('Kaynaklı notları inceleme', 'Tek bakışta veya Tam özet alanında Kaynağı dinle bağlantısına bas. Dinle / düzelt açıldığında ilgili bölüm seçilidir. İşaretle ile kısa bir not kaydet, İşaretli bölümler ile işaretlerini bul.'),
    ('Kayıt arşivi', 'Rapora arşivde bir ad vermek için Başlığı değiştir’i kullan. Dinle / düzelt ile transkripti düzenleyebilirsin. Çöpe taşı, raporu arşivden kaldırır. Çöp kutusu → Geri yükle raporu önceki yerine döndürür. Kaynak ses ve video dosyaları yerinde kalır.'),
    ('İlk analiz', 'Dosya veya klasör ekle. Kayıt dilini seç. Varsayılan otomatik model ve Standart profil indirilen modelleri ve donanımı kontrol eder; ilk model yoksa SMALL + CPU seçilir. Hassas profil daha fazla süre gerektirebilir. Analizi başlat. Kayıt arşivinden raporu seç; Tek bakışta, Tam özet ve Transkript sekmelerini kullan. İlk model indirmesi internet gerektirir.'),
    ('Transkript modeli ve kayıt dili', 'TINY ve BASE daha hafif; SMALL dengeli bir başlangıç; MEDIUM ve LARGE-V3 daha ağır kalite seçenekleridir. LARGE-V3-TURBO hız ve kalite arasında farklı bir dengedir. Büyük model her kayıtta daha doğru olacak diye bir garanti yoktur. Dili biliyorsan doğrudan seç; emin değilsen OTOMATİK ALGILA seçeneğini kullan.'),
    ('İşlemci ve akıllı model seçimi', 'CPU çoğu bilgisayarda çalışır. CUDA yalnızca uyumlu NVIDIA GPU ve gerekli çalışma kütüphaneleriyle çalışır. Akıllı model seçimi veya auto modu analiz başlamadan önce CUDA desteğini, GPU belleğini ve indirilen modelleri kontrol eder. Otomatik model açıkken işlemci de otomatik seçilir. Büyük model indirmez; önceden hiçbir model yoksa ilk SMALL indirmesi gerekebilir. CUDA ön kontrolü gerçek GPU çıkarımı garantisi değildir. CUDA hatasında CPU ile yeniden denemeyi onaylayabilirsin.'),
    ('Transkript profili ve ses temizleme', 'Hızlı profil daha dar arama yapar. Standart dengeli bir seçimdir. Hassas profil daha geniş arama ve kısa konuşmalar için daha duyarlı ses etkinliği ayarları kullanır. Gelişmiş ayarlardaki Hafif ses temizleme dip gürültüsünü azaltır. İsim, tarih ve rakamları kaynak sesle kontrol et.'),
    ('Özel kelimeler / proje adları', 'Kayıtta sık geçen özel isimleri, proje adlarını ve teknik terimleri virgülle ayırarak yaz. Örnek: Atlas, PostgreSQL, Ayşe. Whisper bu metni başlangıç ipucu olarak kullanır; doğru yazımı garanti etmez. Alan boş kalabilir.'),
    ('Yerel Ollama modeli ve Özet modeli hazırla', 'Alan boşsa alıntı ve anahtar kelime temelli notlar üretilir; tam bir yapay zekâ özeti değildir. Daha kapsamlı özet için Ollama kurulu ve çalışır olmalı. Örneğin qwen2.5:3b yaz ve Özet modeli hazırla düğmesine bas. İndirmeyi onayla; model hazır olunca analizi başlat. Ollama bulut desteğini kapalı tut; bulut modellerini kullanma.'),
    ('Konuşmacı kurulumu ve Konuşmacılar', 'Konuşmacı kurulumu ile isteğe bağlı pyannote paketini kur. Hugging Face üzerinde pyannote/speaker-diarization-community-1 erişim koşullarını kabul et ve erişim anahtarını uygulamadaki oturumluk pencereye gir. İlk kullanımda model indirilebilir. Otomatik konuşmacı ayrımı açıkken erişim hazırsa anonim etiketler oluşturulur. Arşivden kaydı seç, Konuşmacılar düğmesine bas, örnekleri dinle ve isimleri elle gir. İsimler yalnızca o kayda aittir.'),
    ('Ayrı sesler', 'Otomatik konuşmacı ayrımı açıkken Ayrı sesler seçeneğini aç. Her konuşmacının zaman aralıkları ayrı bir WAV dosyasına yazılır. Örtüşen konuşmalar bu dosyalarda birlikte duyulabilir.'),
    ('Çevrimdışı ASR', 'Önceden indirilmiş Whisper modelini kullanır. Bu seçenek açıkken masaüstünde otomatik konuşmacı ayrımı atlanır. GitHub güncelleme kontrolü ve Ollama ayarları bağımsızdır.'),
    ('Hata ve gizlilik', 'İşlem tamamlanamazsa İşlem günlüğü sekmesini aç. CUDA yerine CPU ile dene; eksik modelleri veya paketleri kontrol et. Kayıtlar ve raporlar yerel kullanıcı klasöründe saklanır; model ve uygulama güncellemeleri için internet kullanılabilir. Veriler uygulama tarafından disk üzerinde şifrelenmez.'),
)
