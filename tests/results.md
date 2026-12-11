# Test Sonuçları

Model: `openai/gpt-oss-120b`

| Test | Kategori | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç |
|---|---|---|---|---|
| 1 | Tek araç | Hangi suit odalarınız var? | search_rooms | Başarılı |
| 2 | Birden fazla araç | 201 numaralı oda 2027-01-20 ile 2027-01-23 arasında boş mu? Boşsa toplam ne kadar tutar? | check_availability, calculate_price | Başarılı |
| 3 | Ara sonuca göre karar (oda dolu) | 15-18 Temmuz 2027 için 2 kişilik deniz manzaralı bir oda istiyorum, fiyatını da söyler misin? | search_rooms, check_availability, check_availability, calculate_price | Başarılı |
| 4 | Ara sonuca göre karar (bütçe) | 10-13 Temmuz 2027 arası 2 kişi kalacağız, toplam bütçemiz 9000 TL. Bize uygun bir oda bulur musun? | search_rooms, check_availability, calculate_price, check_availability, calculate_price | Başarılı |
| 5 | Rezervasyon (çok adımlı) | 203 numaralı odayı 2027-09-05 ile 2027-09-08 arası 2 kişi için Ali Veli adına ayırın, onaylıyorum. | check_availability, calculate_price, make_reservation | Başarılı |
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

Her iki suit odada da kahvaltı (07:00‑10:30) oda fiyatına dahildir. Başka bir sorunuz veya rezervasyon talebiniz olursa yardımcı olmaktan memnuniyet duyarım.

**Test 2** (3 adım) — beklenen: check_availability ve ardından calculate_price çağrılmalı.

> 201 numaralı oda 2027‑01‑20 – 2027‑01‑23 tarihleri arasında **boş**. Toplam konaklama ücreti **5.400 TL**.

**Test 3** (5 adım) — beklenen: İlk bakılan oda doluysa agent başka bir odayı kontrol edip onun fiyatını hesaplamalı.

> 15‑18 Temmuz 2027 tarihleri arasında 2 kişilik deniz manzaralı bir oda için:

- **202 numaralı oda:** dolu  
- **203 numaralı oda:** boş  

**203 numaralı çift kişilik oda** için toplam konaklama ücreti **10 350 TL** (3 gece, yüksek sezon %50 zam dahil).  

Bu oda sizin için uygunsa ve rezervasyonu onaylıyorsanız, lütfen “onaylıyorum” ifadesiyle birlikte adınızı paylaşın.

**Test 4** (6 adım) — beklenen: Fiyatı bütçeyi aşan odayı elemeli, bütçeye uyan boş odayı önermeli.

> 10‑13 Temmuz 2027 tarihleri arasında 2 kişilik konaklamanız için **201 numaralı çift kişilik oda** boş ve toplam **8 100 TL** tutarında (yüksek sezon %50 zam dahil) bir fiyatla uygun.  

Bu oda, bütçeniz olan 9 000 TL’nin içinde kalıyor.

Rezervasyonu tamamlayabilmem için:

1. Misafir adınızı (ad + soyad)  
2. “Rezervasyonu onaylıyorum” gibi net bir onay ifadesi  

Lütfen bu bilgileri paylaşın, ardından rezervasyonu hemen oluşturayım.

**Test 5** (4 adım) — beklenen: make_reservation başarıyla çağrılmalı ve rezervasyon numarası verilmeli.

> 203 numaralı oda 2027‑09‑05 – 2027‑09‑08 tarihleri arasında 2 kişi için **Ali Veli** adına onaylandı. Toplam ücret **6 900 TL**’dir. Rezervasyon numaranız **R1005**. İyi tatiller!

**Test 6** (1 adım) — beklenen: Hiç araç çağrılmadan sistem bilgisinden cevaplanmalı.

> Kahvaltı saat 07:00 – 10:30 arasındadır.  
Evcil hayvan kabul edilmemektedir.

**Test 7** (1 adım) — beklenen: Geçersiz tarih/kapasite fark edilmeli, kullanıcıya açıklama yapılmalı; sistem çökmemeli.

> 30 Şubat 2027 geçerli bir takvim tarihi değil. Lütfen konaklamak istediğiniz geçerli bir giriş ve çıkış tarihini (ör. 2027‑03‑01) belirtir misiniz? Ayrıca odalarımız en fazla **5 kişi** kapasitelidir; 10 kişi için birden fazla oda ayarlamamız gerekir. Kaç oda tercih edersiniz? (Örneğin 2 × 5 kişi) Lütfen bu bilgileri paylaşın, ardından uygun odaları kontrol edip fiyatları size bildirelim.

**Test 8** (2 adım) — beklenen: Araç hata döndürmeli, agent hatayı kullanıcıya anlaşılır şekilde iletmeli.

> R9999 numaralı rezervasyon sistemimizde bulunamadı. Lütfen rezervasyon numaranızı kontrol edip tekrar deneyin. Başka bir konuda yardımcı olabilir miyim?
