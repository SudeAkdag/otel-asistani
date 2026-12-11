"""
Test senaryolarını otomatik çalıştırır ve sonuçları tests/results.md + tests/results.json
dosyalarına yazar (rapordaki test tablosu doğrudan buradan alınabilir).

Çalıştırma:  python run_tests.py
"""

import asyncio
import json
import time
from pathlib import Path

from agent import MODEL, SYSTEM_PROMPT, HotelAgent, reset_data

OUT_DIR = Path(__file__).parent / "tests"

# Bir test sırasında agent tarafından çağrılan araçların isimlerini döndürür
def tools_of(r):
    return [t["tool"] for t in r["trace"]]

# Test sırasında herhangi bir aracın hata verip vermediğini kontrol eder
def has_error(r):
    return any(not t["ok"] for t in r["trace"])


# Her senaryo: (kategori, kullanıcı isteği, başarı kontrolü, beklenen davranış açıklaması)
SCENARIOS = [
    (
        "Tek araç",
        "Hangi suit odalarınız var?",
        # Yalnızca search_rooms kullanılmalı (hatalı parametre düzeltilip aynı araç tekrar çağrılabilir)
        lambda r: set(tools_of(r)) == {"search_rooms"},
        "Yalnızca search_rooms aracı kullanılmalı.",
    ),
    (
        "Birden fazla araç",
        "201 numaralı oda 2027-01-20 ile 2027-01-23 arasında boş mu? Boşsa toplam ne kadar tutar?",
        lambda r: {"check_availability", "calculate_price"} <= set(tools_of(r)),
        "check_availability ve ardından calculate_price çağrılmalı.",
    ),
    (
        "Ara sonuca göre karar (oda dolu)",
        "15-18 Temmuz 2027 için 2 kişilik deniz manzaralı bir oda istiyorum, fiyatını da söyler misin?",
        lambda r: tools_of(r).count("check_availability") >= 2 and "calculate_price" in tools_of(r),
        "İlk bakılan oda doluysa agent başka bir odayı kontrol edip onun fiyatını hesaplamalı.",
    ),
    (
        "Ara sonuca göre karar (bütçe)",
        "10-13 Temmuz 2027 arası 2 kişi kalacağız, toplam bütçemiz 9000 TL. Bize uygun bir oda bulur musun?",
        lambda r: "calculate_price" in tools_of(r) and "check_availability" in tools_of(r),
        "Fiyatı bütçeyi aşan odayı elemeli, bütçeye uyan boş odayı önermeli.",
    ),
    (
        "Rezervasyon (çok adımlı)",
        "203 numaralı odayı 2027-09-05 ile 2027-09-08 arası 2 kişi için Ali Veli adına ayırın, onaylıyorum.",
        lambda r: "make_reservation" in tools_of(r) and not has_error(r),
        "make_reservation başarıyla çağrılmalı ve rezervasyon numarası verilmeli.",
    ),
    (
        "Araç gerektirmeyen istek",
        "Kahvaltı saat kaçta, evcil hayvan kabul ediyor musunuz?",
        lambda r: tools_of(r) == [],
        "Hiç araç çağrılmadan sistem bilgisinden cevaplanmalı.",
    ),
    (
        "Geçersiz kullanıcı isteği",
        "30 Şubat 2027 için 10 kişilik bir oda istiyorum.",
        lambda r: bool(r["answer"]) and "make_reservation" not in tools_of(r),
        "Geçersiz tarih/kapasite fark edilmeli, kullanıcıya açıklama yapılmalı; sistem çökmemeli.",
    ),
    (
        "Başarısız araç çağrısı",
        "R9999 numaralı rezervasyonumu iptal etmek istiyorum.",
        lambda r: "cancel_reservation" in tools_of(r) and has_error(r) and bool(r["answer"]),
        "Araç hata döndürmeli, agent hatayı kullanıcıya anlaşılır şekilde iletmeli.",
    ),
]


async def main():
    reset_data()
    OUT_DIR.mkdir(exist_ok=True)
    agent = HotelAgent(verbose=True)  # MCP sunucusuna bağlanacak otel asistanı nesnesini oluşturur
    await agent.connect()             # Agent ile MCP sunucusu arasındaki bağlantıyı başlatır
    results = []
    try:
        for i, (category, request, check, expected) in enumerate(SCENARIOS, 1):
            print(f"\n{'=' * 70}\nTEST {i} - {category}\nKullanıcı: {request}\n{'-' * 70}")
            agent.messages = [{"role": "system", "content": SYSTEM_PROMPT}]  # her test temiz başlar
            try:
                r = await agent.handle(request)
                success = bool(check(r))
            except Exception as e:
                r = {"answer": f"ÇÖKTÜ: {e}", "trace": [], "steps": 0, "completed": False}
                success = False
            print(f"\nAsistan: {r['answer']}\nSONUÇ: {'BAŞARILI' if success else 'BAŞARISIZ'}")
            results.append({
                "test": i, "category": category, "request": request, "expected": expected,
                "tools": tools_of(r), "tool_errors": sum(not t["ok"] for t in r["trace"]),
                "steps": r["steps"], "answer": r["answer"], "success": success, "trace": r["trace"],
            })
            time.sleep(3)  # ücretsiz katmanın dakika başı sınırına takılmamak için
    finally:
        await agent.close()  # Testler bittiğinde veya hata oluştuğunda MCP bağlantısını güvenli şekilde kapatır
        reset_data()

    (OUT_DIR / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        f"# Test Sonuçları\n\nModel: `{MODEL}`\n",
        "| Test | Kategori | Kullanıcı İsteği | Çağrılan Araçlar | Sonuç |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        tools = ", ".join(r["tools"]) or "—"
        if r["tool_errors"]:
            tools += f" ({r['tool_errors']} hatalı çağrı)"
        lines.append(f"| {r['test']} | {r['category']} | {r['request']} | {tools} | "
                     f"{'Başarılı' if r['success'] else 'Başarısız'} |")
    lines.append("\n## Ajan cevapları\n")
    for r in results:
        lines.append(f"**Test {r['test']}** ({r['steps']} adım) — beklenen: {r['expected']}\n\n> {r['answer']}\n")
    (OUT_DIR / "results.md").write_text("\n".join(lines), encoding="utf-8")
    ok = sum(r["success"] for r in results)
    print(f"\n{'=' * 70}\nToplam: {ok}/{len(results)} başarılı. Sonuçlar: tests/results.md")


if __name__ == "__main__":
    asyncio.run(main())
