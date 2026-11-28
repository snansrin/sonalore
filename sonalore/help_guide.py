"""Turkish display labels and offline, in-app help. No network or file I/O."""
LANGUAGES = {
    'TÜRKÇE (TR)': 'tr',
    'OTOMATİK ALGILA': 'auto',
    'İNGİLİZCE (EN)': 'en',
    'ALMANCA (DE)': 'de',
    'FRANSIZCA (FR)': 'fr',
    'İSPANYOLCA (ES)': 'es',
}
QUALITIES = {'Hassas': 'precision', 'Standart': 'standard'}

GUIDE = (
    ('İlk analiz', 'Dosya veya klasör ekle. Kayıt dilini seç. İlk deneme için SMALL + CPU + Hassas iyi bir başlangıçtır. Analizi başlat. Kayıt arşivinden raporu seç; Tek bakışta, Tam özet ve Transkript sekmelerini kullan. İlk model indirmesi internet gerektirir.'),
    ('Transkript modeli ve kayıt dili', 'TINY ve BASE daha hafif; SMALL dengeli bir başlangıç; MEDIUM ve LARGE-V3 daha ağır kalite seçenekleridir. LARGE-V3-TURBO hız ve kalite arasında farklı bir dengedir. Büyük model her kayıtta daha doğru olacak diye bir garanti yoktur. Dili biliyorsan doğrudan seç; emin değilsen OTOMATİK ALGILA seçeneğini kullan.'),
    ('İşlemci ve donanım önerisi', 'CPU çoğu bilgisayarda çalışır. CUDA yalnızca uyumlu NVIDIA GPU ve gerekli çalışma kütüphaneleriyle çalışır. Donanım önerisi, uygun model ve işlemci önerir; gerçek GPU testi yerine geçmez. CUDA hatasında CPU ile yeniden denemeyi onaylayabilirsin.'),
    ('Kalite: Hassas / Standart', 'Hassas profil daha geniş arama (beam) ve kısa konuşmaları yakalamaya yönelik ses etkinliği ayarları kullanır; daha uzun sürebilir. Standart profil daha hızlı bir başlangıçtır. İsim, tarih ve rakamları kaynak sesle kontrol et.'),
    ('Özel kelimeler / proje adları', 'Kayıtta sık geçen özel isimleri, proje adlarını ve teknik terimleri virgülle ayırarak yaz. Örnek: Atlas, PostgreSQL, Ayşe. Whisper bu metni başlangıç ipucu olarak kullanır; doğru yazımı garanti etmez. Alan boş kalabilir.'),
    ('Yerel Ollama modeli ve Özet modeli hazırla', 'Alan boşsa alıntı ve anahtar kelime temelli notlar üretilir; tam bir yapay zekâ özeti değildir. Daha kapsamlı özet için Ollama kurulu ve çalışır olmalı. Örneğin qwen2.5:3b yaz ve Özet modeli hazırla düğmesine bas. İndirmeyi onayla; model hazır olunca analizi başlat. Ollama bulut desteğini kapalı tut; bulut modellerini kullanma.'),
    ('Konuşmacı kurulumu ve Konuşmacılar', 'Konuşmacı kurulumu ile isteğe bağlı pyannote paketini kur. Kurulum bitince aynı düğmeye tekrar bas. Hugging Face üzerinde pyannote/speaker-diarization-community-1 erişim koşullarını kabul et ve kişisel erişim tokenını yalnızca uygulamadaki oturumluk pencereye gir. Tokenı paylaşma. Konuşmacılar kutusunu işaretleyip analiz et. Arşivden kaydı seç, Konuşmacılar düğmesine bas, örnekleri dinle, isimleri yaz ve uygula. İsimler kayıt bazında atanır; uygulama kişiyi otomatik tanımaz.'),
    ('Ayrı sesler', 'Önce Konuşmacılar kutusunu işaretle, sonra Ayrı sesler seçeneğini aç. Konuşma zaman aralıklarına göre her konuşmacı için WAV dosyası oluşturulur. Üst üste binen sesleri fiziksel olarak ayırmaz; disk kullanımını artırabilir. Yalnızca isimlendirme için bu seçeneği açman gerekmez.'),
    ('Çevrimdışı ASR', 'Önceden indirilmiş Whisper modelini kullanır ve model indirmesini engeller. İlk kullanımda kapalı tut; model hazır olunca aç. Bu sürümde masaüstü üzerinden çevrimdışı ASR ile konuşmacı ayrımı birlikte kullanılamaz. Bu seçenek GitHub güncelleme kontrolünü veya Ollama ayarlarını kapatmaz.'),
    ('Hata ve gizlilik', 'İşlem tamamlanamazsa İşlem günlüğü sekmesini aç. CUDA yerine CPU ile dene; eksik modelleri veya paketleri kontrol et. Kayıtlar ve raporlar yerel kullanıcı klasöründe saklanır; model ve uygulama güncellemeleri için internet kullanılabilir. Veriler uygulama tarafından disk üzerinde şifrelenmez.'),
)
