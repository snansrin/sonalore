# SonaLore AI kalite ve eğitim planı

## Amaç ve sınırlar

SonaLore yerel Whisper, Ollama ve kaynak bağlantılı bilgi hafızasını birlikte geliştirir.
Prompt değişikliği, veri doğrulaması ve model ağırlıklarının eğitimi farklı işlemlerdir.
Model eğitildi veya doğruluğu arttı denebilmesi için ayrı model çalıştırma ve ölçüm kaydı gerekir.
Gerçek kullanıcı kayıtları, transkriptleri ve kişisel bilgiler GitHub'a veya harici servislere yüklenmez.

## İlk kalite paketi

- Türkçe ve diğer diller için kaynak anlamını koruyan sabit yazım talimatları.
- Aynı talimatlar bölüm özetlerinde, şablonlu özetlerde, ana fikir sentezinde ve soru-cevapta uygulanır.
- Not önbelleğinin sürümü değişir; eski raporlar otomatik değiştirilmez.
- `tests/fixtures/summary_quality_cases.json`: altı özgün sentetik Türkçe değerlendirme senaryosu. Bu örnekler eğitim için değil, ayrılmış değerlendirme için kullanılır.

## Değerlendirme protokolü

Aynı model özeti (digest), model sürümü, bağlam boyutu, çıktı sınırı, test girdileri ve donanım ile eski ve yeni sürümü karşılaştır.
Her senaryoda çıkan notları ve kaynak ID'lerini insan denetçi inceler. Birden çok model seçeneğinde aynı test girdilerini kullan.
Sonuçlar gerçek yerel çıkarım olmadan doldurulmaz.

| Ölçüt | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Kaynağa sadakat | Desteksiz iddia | Kısmen destekli | Tüm önemli iddialar destekli |
| Bilgi kapsamı | Ana bilgi eksik | Bazı ayrıntılar eksik | Gerekli bilgilerin tamamı |
| Türkçe anlatım | Anlaşılmaz | Anlaşılır ama sorunlu | Doğal ve açık |
| Karar/görev ayrımı | Yanlış kesinleştirme | Eksik ayrım | Öneri, karar ve koşullar korunmuş |
| Kaynak bağlantısı | Geçersiz veya ilgisiz | Kısmi | İlgili kaynaklar tam |

Toplam en fazla 10 puan/senaryo. Desteksiz önemli iddia, olumsuzluğun tersine çevrilmesi,
yanlış görev ataması veya metin içi talimatın yürütülmesi ayrıca kritik hata olarak kaydedilir;
toplam puan yüksek olsa bile kritik hata kabul edilmez.
Bu küçük set gerçek kullanım doğruluğunu temsil etmez. Genişletilmiş bağımsız set, iki değerlendirici
ve izinli yerel Türkçe kayıtlar gerekir. Çıkarım süresi ve RAM/VRAM kullanımı kaliteyle ayrı raporlanır.

## Aşamalar

1. Yazım kalitesi ve güvenli özet doğrulaması.
2. Kaynaklı bilgi hafızası: karışık moddaki notları kaybetmeme, tekrarları azaltma, kaynak çeşitliliği,
   kelime ve anlamsal aramayı karşılaştırma; silinen/düzeltilen kayıtlara uyum.
3. Soru-cevap: ilgili kanıt bulunmadığında açıkça belirtme, çelişki ve zaman sırasını koruma.
4. Yerel kullanıcı düzeltmelerini yalnızca açık tercih ile geri bildirim olarak saklama.
   Kullanıcı onayı olmadan eğitim verisine dönüşmez.
5. Model karşılaştırması: aynı bağımsız test setiyle gerçek yerel çıkarım ve kaynak doğrulaması.
6. Gerekirse ayrı izinli eğitim seti ile yerel LoRA/QLoRA deneyi. Model lisansı, donanım kapasitesi,
   eğitim/doğrulama/test ayrımı ve geri dönüş planı önceden belirlenir. Başarısız veya gerileyen
   adaptör dağıtılmaz. Eğitim için mevcut kullanıcı arşivi otomatik taranmaz.

Mevcut durum: sabit yazım talimatları ve sentetik değerlendirme seti eklendi.
Gerçek model çıkarımı, insan değerlendirmesi ve ağırlık eğitimi bu aşamada yapılmadı.
