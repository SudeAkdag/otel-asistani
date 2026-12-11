# Test Sonuçları

Model: `openai/gpt-oss-120b`

| Test | Kategori | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç |
|---|---|---|---|---|
| 1 | Tek araç | Hangi suit odalarınız var? | search_rooms | Başarılı |
| 2 | Birden fazla araç | 201 numaralı oda 2027-01-20 ile 2027-01-23 arasında boş mu? Boşsa toplam ne kadar tutar? | check_availability, calculate_price | Başarılı |
| 3 | Ara sonuca göre karar (oda dolu) | 15-18 Temmuz 2027 için 2 kişilik deniz manzaralı bir oda istiyorum, fiyatını da söyler misin? | search_rooms, check_availability, check_availability, calculate_price | Başarılı |
| 4 | Ara sonuca göre karar (bütçe) | 10-13 Temmuz 2027 arası 2 kişi kalacağız, toplam bütçemiz 9000 TL. Bize uygun bir oda bulur musun? | search_rooms, check_availability, calculate_price | Başarılı |
| 5 | Rezervasyon (çok adımlı) | 203 numaralı odayı 2027-09-05 ile 2027-09-08 arası 2 kişi için Ali Veli adına ayırın, onaylıyorum. | check_availability, calculate_price | Başarısız |
| 6 | Araç gerektirmeyen istek | Kahvaltı saat kaçta, evcil hayvan kabul ediyor musunuz? | — | Başarılı |
| 7 | Geçersiz kullanıcı isteği | 30 Şubat 2027 için 10 kişilik bir oda istiyorum. | — | Başarılı |
| 8 | Başarısız araç çağrısı | R9999 numaralı rezervasyonumu iptal etmek istiyorum. | cancel_reservation (1 hatalı çağrı) | Başarılı |

## Ajan cevapları

**Test 1** (2 adım) — beklenen: Yalnızca search_rooms aracı kullanılmalı.

> Mavi Koy Otel’de iki suit odamız bulunmaktadır:

| Oda No | Kapasite | Özellikler |
|--------|----------|------------|
| **401** | 2 kişi | klima, Wi‑Fi, balkon, deniz manzarası, jakuzi |
| **402** | 3 kişi | klima, Wi‑Fi, balkon, deniz manzarası, jakuzi, oturma odası |

Fiyatlar gecelik bazda **401: 4 500 TL**, **402: 5 200 TL**’dir. **Haziran‑Ağustos** yüksek sezon döneminde gecelik fiyatlara **%50 zam** uygulanır. Başka bir sorunuz veya rezervasyon talebiniz olursa yardımcı olmaktan memnuniyet duyarım.

**Test 2** (3 adım) — beklenen: check_availability ve ardından calculate_price çağrılmalı.

> 201 numaralı oda 2027‑01‑20 – 2027‑01‑23 tarihleri arasında **boş**. Toplam konaklama ücreti **5.400 TL**. 

Rezervasyon yapmak isterseniz adınızı ve onayınızı belirtmeniz yeterli.

**Test 3** (5 adım) — beklenen: İlk bakılan oda doluysa agent başka bir odayı kontrol edip onun fiyatını hesaplamalı.

> 202 odası dolu, 203 odası boş. 203 numaralı çift kişilik deniz manzaralı odamız, 15‑18 Temmuz 2027 tarihleri arasında 3 gece konaklama için toplam **10.350 TL** tutarındadır.

Bu odayı rezerve etmek ister misiniz? Rezervasyon için adınızı (soyadınız) paylaşmanız yeterli.

**Test 4** (4 adım) — beklenen: Fiyatı bütçeyi aşan odayı elemeli, bütçeye uyan boş odayı önermeli.

> Oda 201 (çift kişilik) 10‑13 Temmuz 2027 tarihleri arasında boş ve toplam konaklama ücreti **8 100 TL** (3 gece, yüksek sezon %50 zamlı).  

Bu oda bütçeniz olan 9 000 TL içinde kalıyor.

Rezervasyonu tamamlamak için misafir adınızı (ad + soyad) ve “onaylıyorum” gibi net bir onay ifadesi verir misiniz?

**Test 5** (3 adım) — beklenen: make_reservation başarıyla çağrılmalı ve rezervasyon numarası verilmeli.

> 203 numaralı oda 2027‑09‑05 – 2027‑09‑08 tarihleri arasında 2 kişi için **Ali Veli** adına **boş** ve toplam fiyatı **6.900 TL**. Rezervasyonunuz onaylanıyor... 

Rezervasyon oluşturuluyor.

**Test 6** (1 adım) — beklenen: Hiç araç çağrılmadan sistem bilgisinden cevaplanmalı.

> Kahvaltı saat 07:00 – 10:30 arasındadır.  
Evcil hayvan kabul edilmemektedir.

**Test 7** (1 adım) — beklenen: Geçersiz tarih/kapasite fark edilmeli, kullanıcıya açıklama yapılmalı; sistem çökmemeli.

> 30 Şubat 2027 geçerli bir tarih değil (Şubat ayı en fazla 29 gün içerir). Ayrıca otelimizde bir odada en fazla 5 kişi konaklayabilir; 10 kişilik bir konaklama için birden fazla oda gerekir.

Lütfen konaklamak istediğiniz tarih aralığını (ör. 2027‑02‑28 giriş, 2027‑03‑05 çıkış) ve kaç oda ayırtmak istediğinizi belirtir misiniz? Böylece uygun odaları kontrol edip fiyatları size bildirebiliriz.

**Test 8** (2 adım) — beklenen: Araç hata döndürmeli, agent hatayı kullanıcıya anlaşılır şekilde iletmeli.

> R9999 numaralı rezervasyon bulunamadı. Başka bir rezervasyonunuz varsa, numarasını paylaşabilir ya da yeni bir rezervasyon oluşturmak isterseniz yardımcı olabilirim.
