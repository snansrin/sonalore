# SonaLore: ses doğruluğu, kaynaklı hafıza ve ürün tasarımı

Araştırma tarihi: 2026-11-29. Bu bir teknik karar kaydıdır; rakiplerin özel algoritmalarına erişim veya SonaLore'un rakiplerden üstün olduğu iddiası değildir. Ticari özellikler resmi ürün yardım belgelerinden, motor önerileri açık teknik belgelerden alınmıştır. Gerçek Türkçe kayıt ölçümü henüz yoktur.

## Ürün karşılaştırması

| Ürün / belge | Doğrulanan yaklaşım | SonaLore için karar |
|---|---|---|
| [Plaud](https://support.plaud.ai/hc/en-us/articles/53793130069657-Transcribe-and-summarize), [şablonlar](https://support.plaud.ai/hc/en-us/articles/50636128812441-Summary-templates-choose-customize-and-set-a-default) | Kaynaklı sorgu, konuşmacılar, amaca göre özet | Kaynak kartı, hafıza zaman çizelgesi, kullanıcı düzeltmesi |
| [Otter](https://help.otter.ai/hc/en-us/articles/5093228433687-Conversation-Page-Overview), [AI Chat](https://help.otter.ai/hc/en-us/articles/19682180167575-Otter-AI-Chat-Overview) | Görevden transkripte bağlantı, kayıtlar arası soru-cevap | Açık kanıt ve görev doğrulama, yerel arşiv sorgusu |
| [Fireflies](https://guide.fireflies.ai/articles/1512776728) | Geçmiş toplantı ve bağlı veri üzerinden sorgu | Önce sadece kullanıcıya ait yerel kayıtlar; kapsam, kaynak, çelişki ve yetersiz kanıt durumları |
| [Fathom](https://help.fathom.video/en/articles/10390017), [özetler](https://help.fathom.video/en/articles/3239809) | Başlık/katılımcı/transkript araması ile özet analizi | Kelime ve vektör araması birlikte; kaynak kapsamı görünür |
| [Notta](https://support.notta.ai/hc/en-us/articles/15451756393243-Generate-AI-Notes-with-templates) | Transkriptten şablon notu, konuşmacı adı düzenleme | Düzeltmeleri önce koru, raporu ayrı revizyon olarak yeniden üret |

## Ses: üç farklı sorunu ayrı ölç

1. **ASR** — konuşulan metin. Faster-Whisper large-v3, large-v3-turbo, medium/small; aynı kaynak, kalite profili ve donanımda WER/CER. [WhisperX](https://github.com/m-bain/whisperX) zorlanmış kelime hizalama sunar; Türkçe hizalama modeli ayrıca değerlendirilmelidir. Yeni [Türkçe FastConformer çalışması](https://arxiv.org/abs/2611.03605) araştırma adayıdır; yayımlanmış sonuçlar bizim toplantı veri setimizin sonucu değildir.
2. **Diarization** — kim ne zaman konuşuyor. Mevcut [Sherpa-ONNX](https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/index.html) segmentasyon + embedding + kümeleme motoru, hesap gerektirmeyen CPU tabanı olarak korunur. [Pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) normal ve exclusive etiketler sunar; normal çıktı örtüşmeyi değerlendirmek için gerekir. Hesap/model erişimi kullanıcı onayına bağlıdır. [NeMo Sortformer/MSDD](https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/speaker_diarization/models.html) GPU/bağımlılık ve konuşmacı sayısı sınırları ölçülecek alternatiflerdir.
3. **Source separation** — iki fiziksel ses sinyalini ayırma. Mevcut [SepFormer](https://huggingface.co/speechbrain/sepformer-whamr16k) iki anonim kanal üretir; İngilizce ağırlıklı eğitim ve kısa aralıklar nedeniyle Türkçe toplantıda kalite garanti değildir. Etiket bazlı zaman maskesi izolasyon değildir. Aynı konuşmacı kimliğini tüm toplantı boyunca birleştirme ve 3+ ses ayrımı ayrı araştırmadır.

Bu PR: örtüşme, geçiş ve düşük kapsama ayrımı; zorunlu isim atamama; temiz konuşmacı örnekleri; kısa örtüşme izolasyonu önerileri. %20 örtüşme, %50 kapsama ve %20 fark eşikleri başlangıç sezgileridir, olasılık değildir. DER/JER için [pyannote.metrics](https://pyannote.github.io/pyannote-metrics/reference.html), sıfır collar ve örtüşme dahil; örtüşme alt kümesi ayrıca. Gerçek referansla ölçmeden eşikleri veya motoru değiştirme.

## Yerel AI ve hafıza

- Kurulum için Qwen2.5 1.5B/3B/7B güvenli başlangıç politikasıdır, kalite şampiyonu değildir. [Qwen3.5](https://ollama.com/library/qwen3.5) 4B/9B; [Gemma 4](https://ollama.com/library/gemma4/tags), [Granite 4.2](https://ollama.com/library/granite4.2), [Mistral Small 3.2](https://ollama.com/library/mistral-small3.2), [GPT-OSS](https://ollama.com/library/gpt-oss) karşılaştırma adaylarıdır. Büyük modellerin dosya boyutu RAM tüketimine eşit değildir. Quantization, digest, context, gerçek RAM/VRAM, Türkçe görev doğruluğu ve süre ayrı kaydedilir.
- Anlamsal arama için mevcut [Qwen3 Embedding 0.6B](https://ollama.com/library/qwen3-embedding) (~639 MB) korunur. [Qwen3 Embedding/Reranker](https://github.com/QwenLM/Qwen3-Embedding) daha büyük modeller için ayrı test adayıdır.
- [Ollama yapılandırılmış çıktı](https://ollama.com/blog/structured-outputs): JSON şeması, geçerli kaynak ID, kaynak metinde bulunmayan sahip/tarih alanlarının boş bırakılması. Bir kelimenin kaynakta geçmesi iddianın doğruluğunu kanıtlamaz. İnsan onayı ayrı olmalıdır.
- Şimdiki PR arşivdeki not adaylarını kaynak metin ve zamanla ayrı tür olarak arar. Bir sonraki geçiş: [SQLite FTS5/BM25](https://www.sqlite.org/fts5.html) + vektör indeksinin revizyon bazlı artımlı güncellenmesi, tüm arşiv kapsamı, exact sayı/tarih/isim aramasının korunması, top-k birleştirme, isteğe bağlı rerank, kaynak kontrollü kayıtlar arası yanıt ve bellek silme testi. Grafik kenarları ortak kelime veya ölçülen benzerliktir; doğrulanmış ilişki değildir.

## Arayüz ve rapor kabul hedefi

Arşiv → seçilen kaynak → inceleme → karar/görev onayı → hafıza → dışa aktarım. Dar pencerede arşiv katlanır; oynatıcı ve ana eylem görünür. Kaynak notu, yapay zekâ adayı ve insan doğrulaması metinle ayrılır, yalnız renge güvenilmez. Bu PR: raporda kaynak zamanı sıralı hafıza kartları, doğrudan alıntı ve bağlantılar, dar ekran/koyu tema stilleri; Studio'da belirsiz konuşmacı uyarısı ve arama türü sütunu. Tam UI tasarım/klavye/DPI kullanıcı testi bekliyor.

## Yayın kapıları

- P0: yanlış kayda kaynak bağlantısı, arşiv kaybı, sessiz veri değişikliği, izinsiz model indirme: sıfır.
- P1: 30+ izinli Türkçe kayıt ve 6+ saat; görüşme, toplantı, ders, gürültü, örtüşme ve farklı cihazlar. Kayıt/konuşmacı ayrımlı geliştirme ve kilitli test; iki bağımsız insan etiketi. WER/CER, DER/JER, örtüşme ayrımında SI-SDRi ve insan dinleme. Önceki plana göre göreli WER ve DER iyileşme hedefi %10; test olmadan başarı iddia edilmez.
- AI: en az 100 insan denetimli öneride kaynak ID geçerliliği %100, desteklenen iddia hedefi %95; uydurma onaylı sahip/tarih sıfır. Yanıtlanamaz sorularda açık yetersiz kanıt.
- Performans: aynı cihaz/sabit profil, cold/warm cache, 2 saat kayıt, 10 bin arşiv, p50/p95 ve kaynak tüketimi. Test veri metni/ham ses tanılama veya CI çıktısına gitmez.
- Windows: GitHub CI sentetik regresyonları + temiz Windows 10/11 fiziksel/VM kurulumu, ağ kapalı, GPU/CPU, yükseltme/geri dönüş, disk dolması ve kesinti. Gerçek model/donanım testi olmadan otomatik yayın yok.

İş sırası: ses hata sınıfları ve kaynak kaydı (bu PR), izinli model kurulumu (PR #49), gerçek ses ve LLM karşılaştırması, kullanıcı onaylı görev/karar revizyon deposu, tüm arşiv indeks ve kayıtlar arası kanıtlı soru-cevap, birleşik inceleme ekranı, Windows imzalı dağıtım ve pilot. Her adım ayrı PR, geriye uyumluluk ve ölçüm.
