"""
Otel Rezervasyon MCP Server
---------------------------
FastMCP ile yazılmış, stdio üzerinden çalışan MCP sunucusu.
Sunulan araçlar (MCP Tools):
  1. search_rooms        -> kriterlere göre oda arama
  2. check_availability  -> bir odanın tarih aralığında boş olup olmadığını kontrol
  3. calculate_price     -> sezon fiyatı + uzun konaklama indirimiyle toplam ücret
  4. make_reservation    -> rezervasyon oluşturma
  5. cancel_reservation  -> rezervasyon iptali

Hatalı girdilerde ToolError fırlatılır; MCP bunu istemciye isError=True olarak iletir.

ÖNEMLİ: Araçların docstring'leri (özellikle "Args:" bölümleri) LLM'e araç açıklaması olarak
gönderilir. Model hangi aracı, hangi parametre değerleriyle çağıracağını buradan öğrenir.
Bu açıklamalar silinirse model geçersiz değerler (ör. 'suite', 'deniz manzaralı') gönderebilir.
"""

import json
import shutil
from datetime import date, datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP  # MCP sunucusunu oluşturmak ve araçları tanımlamak için kullanılır
from mcp.server.fastmcp.exceptions import ToolError

DATA_DIR = Path(__file__).parent / "data"
ROOMS_FILE = DATA_DIR / "rooms.json"       # oteldeki oda bilgilerinin tutulduğu JSON
RES_FILE = DATA_DIR / "reservations.json"  # gerçek rezervasyon kayıtlarının tutulduğu JSON
RES_SEED = DATA_DIR / "reservations_seed.json"  # ilk çalıştırmada kullanılacak örnek rezervasyon verileri

VALID_TYPES = ["tek", "çift", "aile", "suit"]
# Modelin İngilizce veya farklı yazımla gönderebileceği oda tiplerini geçerli tiplere eşler
TYPE_ALIASES = {
    "single": "tek", "tek kisilik": "tek",
    "double": "çift", "cift kisilik": "çift", "iki kisilik": "çift",
    "family": "aile", "aile odasi": "aile",
    "suite": "suit", "suit oda": "suit",
}
HIGH_SEASON_MONTHS = {6, 7, 8}       # Haziran-Ağustos arası yüksek sezon
HIGH_SEASON_MULTIPLIER = 1.5         # yüksek sezonda oda fiyatlarına uygulanacak zam
LONG_STAY_NIGHTS = 7
LONG_STAY_DISCOUNT = 0.10
MAX_NIGHTS = 30

mcp = FastMCP("otel-asistani")  # otel-asistani adında MCP sunucusu oluşturulur


# ----------------------------------------------------------------- yardımcılar
def _norm(text: str) -> str:
    """Türkçe karakterleri sadeleştirip küçük harfe çevirir (karşılaştırma için)."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return text.translate(table).lower().strip()


def _canonical_type(room_type: str) -> str | None:
    """Gelen oda tipini geçerli tiplerden birine çevirir; tanınmazsa None döndürür."""
    n = _norm(room_type)
    for t in VALID_TYPES:
        if _norm(t) == n:
            return t
    return TYPE_ALIASES.get(n)


def _feature_match(wanted: str, room_feature: str) -> bool:
    """İstenen özellik odanın özelliğiyle eşleşiyor mu?
    Kelime köklerine bakar: 'deniz manzaralı' ~ 'deniz manzarası', 'balkonlu' ~ 'balkon'."""
    w_words = _norm(wanted).split()
    r_words = _norm(room_feature).split()
    return bool(w_words) and all(
        any(rw.startswith(ww[:5]) or ww.startswith(rw[:5]) for rw in r_words) for ww in w_words
    )


def _load_rooms() -> list[dict]:
    """Oda bilgilerini JSON dosyasından okuyarak Python listesi olarak döndürür."""
    return json.loads(ROOMS_FILE.read_text(encoding="utf-8"))


def _load_reservations() -> list[dict]:
    """Rezervasyon kayıtlarını okur; dosya henüz yoksa başlangıç verileri kopyalanır."""
    if not RES_FILE.exists():
        shutil.copy(RES_SEED, RES_FILE)
    return json.loads(RES_FILE.read_text(encoding="utf-8"))


def _save_reservations(items: list[dict]) -> None:
    """Güncel rezervasyon listesi JSON formatında dosyaya kaydedilir."""
    RES_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _get_room(room_id: str) -> dict:
    # Verilen oda numarasına karşılık gelen oda bilgisi aranır
    for r in _load_rooms():
        if r["room_id"] == str(room_id).strip():
            return r

    # Oda bulunamazsa geçerli oda numaralarıyla birlikte hata oluşturulur.
    ids = ", ".join(r["room_id"] for r in _load_rooms())
    raise ToolError(f"'{room_id}' numaralı oda bulunamadı. Geçerli oda numaraları: {ids}")


def _parse_dates(check_in: str, check_out: str) -> tuple[date, date]:
    try:
        # girilen tarihleri YYYY-AA-GG formatından tarih nesnesine dönüştürür
        d_in = datetime.strptime(check_in, "%Y-%m-%d").date()
        d_out = datetime.strptime(check_out, "%Y-%m-%d").date()
    except ValueError:
        # tarih formatı yanlışsa veya gerçek bir tarih değilse hata döndürülür
        raise ToolError(
            f"Geçersiz tarih: '{check_in}' / '{check_out}'. Tarihler gerçek bir gün olmalı "
            "ve YYYY-AA-GG formatında verilmeli (ör. 2027-07-15)."
        )
    # geçmiş bir tarih için rezervasyon yapılmasını engeller.
    if d_in < date.today():
        raise ToolError(f"Giriş tarihi ({d_in}) geçmişte olamaz. Bugün: {date.today()}")
    if d_out <= d_in:
        raise ToolError("Çıkış tarihi giriş tarihinden sonra olmalı.")
    if (d_out - d_in).days > MAX_NIGHTS:
        raise ToolError(f"En fazla {MAX_NIGHTS} gecelik rezervasyon yapılabilir.")
    return d_in, d_out


def _conflicts(room_id: str, d_in: date, d_out: date) -> list[dict]:
    # Aynı oda için tarihleri çakışan mevcut rezervasyonları tutar
    out = []
    for r in _load_reservations():
        if r["room_id"] != room_id:
            continue
        r_in = date.fromisoformat(r["check_in"])
        r_out = date.fromisoformat(r["check_out"])
        if d_in < r_out and r_in < d_out:  # aralıklar çakışıyor
            out.append({"check_in": r["check_in"], "check_out": r["check_out"]})

    # Çakışan rezervasyonlar listesi döndürülür
    return out


def _price(room: dict, d_in: date, d_out: date) -> dict:
    # Giriş ve çıkış tarihleri arasındaki toplam gece sayısı hesaplanır.
    nights = (d_out - d_in).days

    subtotal = 0.0
    high_nights = 0
    for i in range(nights):
        day = date.fromordinal(d_in.toordinal() + i)
        nightly = room["price_per_night"]
        if day.month in HIGH_SEASON_MONTHS:
            nightly *= HIGH_SEASON_MULTIPLIER
            high_nights += 1
        subtotal += nightly
    discount = subtotal * LONG_STAY_DISCOUNT if nights >= LONG_STAY_NIGHTS else 0.0

    # Hesaplanan fiyat bilgileri sözlük olarak döndürülür
    return {
        "nights": nights,
        "base_price_per_night": room["price_per_night"],
        "high_season_nights": high_nights,
        "avg_price_per_night_with_season": round(subtotal / nights),
        "subtotal": round(subtotal),
        "long_stay_discount": round(discount),
        "total_price": round(subtotal - discount),
        "currency": "TL",
    }


# ------------------------------------------------------------------- araçlar
@mcp.tool()
def search_rooms(
    guests: int,
    room_type: str | None = None,
    max_price_per_night: float | None = None,
    features: list[str] | None = None,
) -> dict:
    """Kişi sayısına ve isteğe bağlı kriterlere uyan odaları listeler.
    Tarihe göre doluluk KONTROL ETMEZ; bunun için check_availability kullanılmalı.

    Args:
        guests: Konaklayacak kişi sayısı (1-5).
        room_type: Oda tipi: 'tek', 'çift', 'aile' veya 'suit'. Boş bırakılırsa tüm tipler.
        max_price_per_night: Gecelik baz fiyat üst sınırı (TL, sezon zammı hariç).
        features: İstenen özellikler, ör. ['deniz manzarası', 'balkon', 'jakuzi', 'mini mutfak'].
    """
    # Kişi sayısının geçerli olup olmadığı kontrol edilir.
    if not isinstance(guests, int) or guests < 1:
        raise ToolError("Kişi sayısı en az 1 olmalı.")

    # Oteldeki oda bilgileri yüklenir ve maksimum oda kapasitesi belirlenir.
    rooms = _load_rooms()
    max_cap = max(r["capacity"] for r in rooms)

    # İstenen kişi sayısı otelin maksimum kapasitesini aşıyorsa hata döndürülür
    if guests > max_cap:
        raise ToolError(
            f"Otelde en fazla {max_cap} kişilik oda var; {guests} kişi tek odaya sığmaz. "
            "Misafirler birden fazla odaya bölünebilir."
        )

    # Kullanıcı oda tipi belirtmişse geçerli tiplerden birine çevrilir (ör. 'suite' -> 'suit')
    wanted_type = None
    if room_type:
        wanted_type = _canonical_type(room_type)
        if wanted_type is None:
            raise ToolError(f"Geçersiz oda tipi '{room_type}'. Geçerli tipler: {', '.join(VALID_TYPES)}")

    wanted = [f for f in (features or []) if f and f.strip()]
    results = []
    # Tüm odalar kullanıcının belirttiği kriterlere göre filtrelenir.
    for r in rooms:
        if r["capacity"] < guests:
            continue
        if wanted_type and r["type"] != wanted_type:
            continue
        if max_price_per_night is not None and r["price_per_night"] > max_price_per_night:
            continue
        if not all(any(_feature_match(w, rf) for rf in r["features"]) for w in wanted):
            continue
        results.append(r)

    response = {
        "count": len(results),
        "rooms": results,
        "note": "Yüksek sezonda (Haziran-Ağustos) gecelik fiyata %50 eklenir.",
    }
    # Hiç oda bulunamazsa, agent'ın kriteri düzeltip tekrar arayabilmesi için ipucu verilir
    if not results:
        all_features = sorted({f for r in rooms for f in r["features"]})
        response["hint"] = (
            "Kriterlere uyan oda bulunamadı. Mevcut özellikler: " + ", ".join(all_features)
            + f". Geçerli oda tipleri: {', '.join(VALID_TYPES)}. Kriterleri gevşetip tekrar aranabilir."
        )
    return response


@mcp.tool()
def check_availability(room_id: str, check_in: str, check_out: str) -> dict:
    """Belirli bir odanın verilen tarih aralığında boş olup olmadığını kontrol eder.

    Args:
        room_id: Oda numarası, ör. '202'.
        check_in: Giriş tarihi, YYYY-AA-GG.
        check_out: Çıkış tarihi, YYYY-AA-GG.
    """
    # Verilen oda numarasına ait oda bilgileri alınır.
    room = _get_room(room_id)
    d_in, d_out = _parse_dates(check_in, check_out)
    conflicts = _conflicts(room["room_id"], d_in, d_out)

    # Odanın müsaitlik durumu ve varsa çakışan rezervasyonlar döndürülür.
    return {
        "room_id": room["room_id"],
        "check_in": check_in,
        "check_out": check_out,
        "available": not conflicts,
        "conflicting_bookings": conflicts,
    }


@mcp.tool()
def calculate_price(room_id: str, check_in: str, check_out: str) -> dict:
    """Bir oda için toplam konaklama ücretini hesaplar.
    Kurallar: Haziran-Ağustos geceleri %50 zamlı; 7 gece ve üzeri konaklamada toplamdan %10 indirim.

    Args:
        room_id: Oda numarası, ör. '202'.
        check_in: Giriş tarihi, YYYY-AA-GG.
        check_out: Çıkış tarihi, YYYY-AA-GG.
    """
    room = _get_room(room_id)  # Fiyatı hesaplanacak odaya ait bilgiler alınır.
    d_in, d_out = _parse_dates(check_in, check_out)
    return {"room_id": room["room_id"], "room_type": room["type"], **_price(room, d_in, d_out)}


@mcp.tool()
def make_reservation(room_id: str, check_in: str, check_out: str, guest_name: str, guests: int) -> dict:
    """Rezervasyon oluşturur. Oda dolu veya kapasite yetersizse hata döner.
    Kullanıcı oda numarası, tarihler ve misafir adıyla birlikte rezervasyonu açıkça onayladıysa
    çağrılır. Agent'ın önerdiği alternatif bir oda için önce kullanıcıdan yeni onay alınmalıdır.

    Args:
        room_id: Oda numarası.
        check_in: Giriş tarihi, YYYY-AA-GG.
        check_out: Çıkış tarihi, YYYY-AA-GG.
        guest_name: Rezervasyonu yapan kişinin adı soyadı.
        guests: Kişi sayısı.
    """
    room = _get_room(room_id)
    d_in, d_out = _parse_dates(check_in, check_out)
    if not guest_name or not guest_name.strip():
        raise ToolError("Misafir adı boş olamaz.")
    if guests < 1 or guests > room["capacity"]:
        raise ToolError(f"Oda {room['room_id']} en fazla {room['capacity']} kişiliktir; {guests} kişi kabul edilemez.")
    if _conflicts(room["room_id"], d_in, d_out):
        raise ToolError(f"Oda {room['room_id']} bu tarihlerde dolu; rezervasyon yapılamadı.")

    items = _load_reservations()

    # Mevcut rezervasyon numaralarına göre yeni ve benzersiz bir rezervasyon numarası oluşturulur.
    new_id = f"R{max(int(r['reservation_id'][1:]) for r in items) + 1}" if items else "R1001"
    price = _price(room, d_in, d_out)

    # Yeni rezervasyona ait bilgiler bir sözlük içerisinde hazırlanır.
    rec = {
        "reservation_id": new_id,
        "room_id": room["room_id"],
        "guest_name": guest_name.strip(),
        "guests": guests,
        "check_in": check_in,
        "check_out": check_out,
        "total_price": price["total_price"],
    }
    items.append(rec)          # Yeni rezervasyon mevcut kayıt listesine eklenir.
    _save_reservations(items)  # Güncellenen rezervasyon listesi JSON dosyasına kaydedilir.
    return {"status": "onaylandı", **rec, "currency": "TL"}


@mcp.tool()
def cancel_reservation(reservation_id: str) -> dict:
    """Rezervasyon numarasıyla (ör. 'R1001') rezervasyonu iptal eder.

    Args:
        reservation_id: İptal edilecek rezervasyon numarası.
    """
    items = _load_reservations()
    rid = reservation_id.strip().upper()

    # Girilen numarayla eşleşen rezervasyon kaydı aranır.
    for r in items:
        if r["reservation_id"] == rid:
            items.remove(r)
            _save_reservations(items)
            return {"status": "iptal edildi", **r}
    raise ToolError(f"'{reservation_id}' numaralı rezervasyon bulunamadı.")


if __name__ == "__main__":
    mcp.run()  # varsayılan transport: stdio