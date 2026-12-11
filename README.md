# Mavi Koy Otel Asistanı — MCP Tabanlı Agentic AI

BYM452 Doğal Dil İşleme dersi projesi. Kullanıcının doğal dildeki konaklama isteklerini anlayan,
MCP sunucusundaki araçları keşfedip gerektiğinde çağıran ve ara sonuçlara göre (oda dolu, bütçe aşıldı,
hatalı tarih vb.) yeni kararlar alan bir otel rezervasyon ajanı.

## Mimari

```
Kullanıcı ──► Agent (agent.py) ──► LLM (Groq / Ollama, OpenAI uyumlu API)
                  │   ▲                 │
                  │   └── nihai cevap ◄─┘ (araç çağrısı yoksa görev tamam)
                  ▼
             MCP Client ──stdio / MCP protokolü──► MCP Server (server/hotel_server.py)
                  ▲                                    ├─ search_rooms
                  └────────── araç sonuçları ◄─────────├─ check_availability
                            (observation)              ├─ calculate_price
                                                       ├─ make_reservation
                                                       └─ cancel_reservation
```

| Gereksinim | Karşılandığı yer |
|---|---|
| MCP Server + ≥3 araç | `server/hotel_server.py` (FastMCP, 5 araç) |
| MCP Client / Tool Discovery | `HotelAgent.connect()` → `session.list_tools()` |
| Dynamic Tool Selection / Planning | LLM'e araç listesi verilir, araçları kendisi seçer |
| Agent Loop | `HotelAgent.handle()` — en fazla `MAX_STEPS` adımlık döngü |
| State Management | `self.messages` (sohbet + araç sonuçları), `trace` (çağrı kaydı) |
| Termination | LLM araç çağırmadan cevap verince / adım sınırı aşılınca |
| Error Handling | Araçlar `ToolError` döndürür; agent bilinmeyen araç, bozuk JSON, LLM hız sınırı ve bağlantı hatalarını yönetir |

## Kurulum

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # Windows: copy .env.example .env
```

`.env` içine https://console.groq.com/keys adresinden alınan ücretsiz anahtarı yazın.
Proje `openai/gpt-oss-120b` modeliyle (Groq) test edilmiştir.

## Çalıştırma

```bash
python agent.py            # etkileşimli sohbet
python agent.py --reset    # rezervasyon verisini başlangıç haline getirip başlat
python run_tests.py        # 8 test senaryosunu çalıştırır → tests/results.md
```

MCP sunucusu agent tarafından otomatik başlatılır (stdio). Sunucuyu ayrıca MCP Inspector ile
denemek için (isteğe bağlı, Node.js gerektirir):

```bash
pip install "mcp[cli]"
mcp dev server/hotel_server.py
```

## Örnek istekler

- `Hangi suit odalarınız var?`
- `15-18 Temmuz 2027 için 2 kişilik deniz manzaralı oda istiyorum, fiyatı ne?`
- `10-13 Temmuz 2027 arası 2 kişiyiz, bütçemiz 9000 TL`
- `203 numaralı odayı 5-8 Eylül 2027 arası Ali Veli adına ayırın, onaylıyorum`
- `Kahvaltı saat kaçta?`
- `R9999 numaralı rezervasyonumu iptal edin`

## Fiyat kuralları

Haziran–Ağustos geceleri %50 zamlıdır; 7 gece ve üzeri konaklamalarda toplamdan %10 indirim yapılır.

## Dosya yapısı

```
agent.py                  MCP client + agent döngüsü
run_tests.py              test senaryoları
server/hotel_server.py    MCP server ve araçlar
server/data/rooms.json    oda verisi
server/data/reservations_seed.json   başlangıç rezervasyonları
```