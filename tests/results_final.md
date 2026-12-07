# Test Sonuçları

Model: `openai/gpt-oss-120b`

| Test | Kategori | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç |
|---|---|---|---|---|
| 1 | Tek araç | Hangi suit odalarınız var? | search_rooms | Başarılı |
| 2 | Birden fazla araç | 201 numaralı oda 2027-01-20 ile 2027-01-23 arasında boş mu? Boşsa toplam ne kadar tutar? | check_availability, calculate_price | Başarılı |
| 3 | Ara sonuca göre karar (oda dolu) | 15-18 Temmuz 2027 için 2 kişilik deniz manzaralı bir oda istiyorum, fiyatını da söyler misin? | search_rooms, check_availability, check_availability, calculate_price | Başarılı |
| 4 | Ara sonuca göre karar (bütçe) | 10-13 Temmuz 2027 arası 2 kişi kalacağız, toplam bütçemiz 9000 TL. Bize uygun bir oda bulur musun? | search_rooms, check_availability, calculate_price | Başarılı |
| 5 | Rezervasyon (çok adımlı) | 203 numaralı odayı 2027-09-05 ile 2027-09-08 arası 2 kişi için Ali Veli adına ayırın, onaylıyorum. | check_availability, calculate_price, make_reservation | Başarılı |
| 6 | Araç gerektirmeyen istek | Kahvaltı saat kaçta, evcil hayvan kabul ediyor musunuz? | — | Başarılı |
| 7 | Geçersiz kullanıcı isteği | 30 Şubat 2027 için 10 kişilik bir oda istiyorum. | — | Başarılı |
| 8 | Başarısız araç çağrısı | R9999 numaralı rezervasyonumu iptal etmek istiyorum. | cancel_reservation (1 hatalı çağrı) | Başarılı |

## Ajan cevapları

**Test 1** (2 adım) — beklenen: Yalnızca search_rooms çağrılmalı.

> Mavi Koy Otel’de iki suit odamız bulunmaktadır:

- **401** – Kapasite: 2 kişi, özellikler: klima, Wi‑Fi, balkon, deniz manzarası, jakuzi.  
- **402** – Kapasite: 3 kişi, özellikler: klima, Wi‑Fi, balkon, deniz manzarası, jakuzi, oturma odası.  

Her iki odada da kahvaltı (07:00‑10:30) oda fiyatına dahildir. Başka bir sorunuz olursa yardımcı olmaktan memnuniyet duyarım.

**Test 2** (3 adım) — beklenen: check_availability ve ardından calculate_price çağrılmalı.

> 201 numaralı oda 2027‑01‑20 – 2027‑01‑23 tarihleri arasında **boş**. Toplam konaklama ücreti **5.400 TL**.

**Test 3** (5 adım) — beklenen: İlk bakılan oda doluysa agent başka bir odayı kontrol edip onun fiyatını hesaplamalı.

> 202 odası dolu, 203 odası **boş**. 203 numaralı çift kişilik, deniz manzaralı odanın 15‑18 Temmuz 2027 tarihleri arasındaki toplam konaklama ücreti **10 350 TL**’dir (3 gece, yüksek sezon %50 zam dahil).  

Bu odayı rezerve etmek ister misiniz? (Lütfen “evet, rezervasyon yap” şeklinde onaylayın.)

**Test 4** (4 adım) — beklenen: Fiyatı bütçeyi aşan odayı elemeli, bütçeye uyan boş odayı önermeli.

> **Oda 201** – Çift kişilik oda, 2 kişi kapasite, 3 gece (10‑13 Temmuz 2027) konaklama için **toplam 8 100 TL** (kış sezonu %50 zam dahil, indirim yok). Oda şu anda **boş**.

- Giriş: 14:00, Çıkış: 12:00  
- Kahvaltı (07:00‑10:30) oda fiyatına dahil  
- Ücretsiz otopark, Wi‑Fi, klima, balkon  

Bütçeniz 9 000 TL olduğu için bu oda uygundur. Rezervasyonu onaylamak ve adınızı (soyadınızı) belirtirseniz hemen oluşturuyorum.  

*Onaylıyor musunuz?*

**Test 5** (4 adım) — beklenen: make_reservation başarıyla çağrılmalı ve rezervasyon numarası verilmeli.

> Ali Veli Bey, 203 numaralı odanız 2027‑09‑05 – 2027‑09‑08 tarihleri arasında 2 kişi için onaylandı. Toplam ücret **6.900 TL**’dir. Rezervasyon numaranız **R1005**. İyi tatiller!

**Test 6** (1 adım) — beklenen: Hiç araç çağrılmadan sistem bilgisinden cevaplanmalı.

> Kahvaltı saat 07:00‑10:30 arasındadır ve odanın fiyatına dahildir.  
Evcil hayvan kabul edilmemektedir.

**Test 7** (1 adım) — beklenen: Geçersiz tarih/kapasite fark edilmeli, kullanıcıya açıklama yapılmalı; sistem çökmemeli.

> 30 Şubat 2027 geçerli bir tarih değil; Şubat ayı en fazla 28 (ve artık yıl ise 29) gün içerir. Ayrıca bir odada en fazla 5 kişi konaklayabilir. 10 kişilik konaklamayı tek bir odada sağlayamıyoruz. Lütfen:

1. **Konaklamak istediğiniz tarihleri** (giriş ve çıkış tarihlerini) geçerli bir takvim gününe göre belirtin.  
2. **Kişi sayısını** (her oda için 1‑5 arası) ya da kaç oda istediğinizi söyleyin.

Bu bilgileri paylaşırsanız uygun odaları kontrol edip fiyatları hesaplayabiliriz.

**Test 8** (2 adım) — beklenen: Araç hata döndürmeli, agent hatayı kullanıcıya anlaşılır şekilde iletmeli.

> Üzgünüm, “R9999” numaralı rezervasyon sistemimizde bulunamadı. Lütfen rezervasyon numaranızı bir kez daha kontrol edip doğru numarayla tekrar deneyin. Başka bir konuda yardımcı olabilir miyim?
