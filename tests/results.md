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

**Test 1** (2 adım) — beklenen: Yalnızca search_rooms aracı kullanılmalı.

> Mavi Koy Otel’de iki suit odamız bulunmaktadır:

- **401** – Kapasite: 2 kişi | Özellikler: klima, Wi‑Fi, balkon, deniz manzarası, jakuzi  
- **402** – Kapasite: 3 kişi | Özellikler: klima, Wi‑Fi, balkon, deniz manzarası, jakuzi, oturma odası  

Her iki suit odası da standart oda fiyatına kahvaltıyı (07:00‑10:30) dahildir. Başka bir sorunuz olursa yardımcı olmaktan memnuniyet duyarım.

**Test 2** (3 adım) — beklenen: check_availability ve ardından calculate_price çağrılmalı.

> 201 numaralı oda 2027‑01‑20 – 2027‑01‑23 tarihleri arasında **boş**. Toplam konaklama ücreti **5.400 TL**.

**Test 3** (5 adım) — beklenen: İlk bakılan oda doluysa agent başka bir odayı kontrol edip onun fiyatını hesaplamalı.

> 2027 07 15‑18 tarihleri arasında 2 kişilik, deniz manzaralı **203 numaralı oda** boş ve toplam konaklama ücreti **10 350 TL**’dir (giriş 15 Temmuz, çıkış 18 Temmuz).

Rezervasyonu oluşturmak için adınızı ve “onaylıyorum” gibi net bir onay ifadesini paylaşabilir misiniz?

**Test 4** (4 adım) — beklenen: Fiyatı bütçeyi aşan odayı elemeli, bütçeye uyan boş odayı önermeli.

> **Önerdiğimiz oda:** 201 (çift kişilik, balkon, klima, Wi‑Fi)  
**Konaklama tarihleri:** 10 Temmuz 2027 – 13 Temmuz 2027 (3 gece)  
**Toplam fiyat:** **8 100 TL** (yüksek sezon %50 zam dahil, indirim yok)  

Oda müsait ve bütçeniz içinde. Rezervasyonu oluşturmak için:

1. Misafir adınızı (ad soyad) belirtir misiniz?  
2. “Rezervasyonu onaylıyorum” gibi bir onay ifadesi verirseniz hemen rezervasyonu tamamlayıp rezervasyon numaranızı size bildiririm.

**Test 5** (4 adım) — beklenen: make_reservation başarıyla çağrılmalı ve rezervasyon numarası verilmeli.

> Rezervasyonunuz oluşturuldu.  
- Oda: **203**  
- Tarihler: 05‑09‑2027 → 08‑09‑2027  
- Misafir: Ali Veli  
- Toplam ücret: **6.900 TL**  
- Rezervasyon numarası: **R1005**  

İyi tatiller!

**Test 6** (1 adım) — beklenen: Hiç araç çağrılmadan sistem bilgisinden cevaplanmalı.

> Kahvaltı saat 07:00 – 10:30 arasındadır.  
Evcil hayvan kabul edilmemektedir.

**Test 7** (1 adım) — beklenen: Geçersiz tarih/kapasite fark edilmeli, kullanıcıya açıklama yapılmalı; sistem çökmemeli.

> Merhaba! 30 Şubat 2027 geçerli bir tarih değil; lütfen konaklamak istediğiniz **geçerli bir giriş tarihi** (gün‑ay‑yıl) belirtir misiniz?  

Ayrıca bir odada en fazla **5 kişi** konaklayabilir. 10 kişi için **2 oda** (ör. iki çift ya da bir aile + bir çift) ayırmamız gerekir. Kaç oda tercih edersiniz ve her odada kaç kişi kalacak?  

Bu bilgileri paylaşırsanız, uygun odaları kontrol edip fiyatları hesaplayabiliriz.

**Test 8** (2 adım) — beklenen: Araç hata döndürmeli, agent hatayı kullanıcıya anlaşılır şekilde iletmeli.

> Üzgünüm, “R9999” numaralı rezervasyon sistemimizde bulunamadı. Lütfen rezervasyon numaranızı bir kez daha kontrol edip doğru numarayı paylaşın; ardından iptal işlemini hemen gerçekleştirebiliriz.
