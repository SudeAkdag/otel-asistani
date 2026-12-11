"""
Otel Asistanı - MCP Client + Agent Loop
---------------------------------------
Akış (her kullanıcı isteği için):
  1. MCP server'a stdio ile bağlan, araçları list_tools() ile KEŞFET.
  2. Kullanıcı isteği + sohbet geçmişi + araç listesi LLM'e gönderilir.
  3. LLM ya araç çağırır (tool_calls) ya da nihai cevabı yazar.
  4. Araç çağrısı varsa MCP üzerinden call_tool() ile çalıştırılır, sonuç
     (gözlem / observation) mesaj geçmişine eklenir ve 2. adıma dönülür.
  5. LLM araç çağırmadan cevap verdiğinde görev TAMAMLANMIŞ sayılır.
     MAX_STEPS aşılırsa döngü güvenli şekilde sonlandırılır.

Çalıştırma:  python agent.py          (etkileşimli sohbet)
             python agent.py --reset  (rezervasyon verisini başlangıç haline döndürür)
"""

import asyncio
import json
import os
import re
import shutil
import sys
import time
from contextlib import AsyncExitStack
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from openai import APIConnectionError, BadRequestError, OpenAI, RateLimitError

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Proje dizinleri ve yapılandırma bilgileri belirlenir.
# API anahtarı ve model ayarları .env dosyasından okunur.

ROOT = Path(__file__).parent
SERVER_PATH = ROOT / "server" / "hotel_server.py"
DATA_DIR = ROOT / "server" / "data"
LOG_DIR = ROOT / "logs"

load_dotenv(ROOT / ".env")
API_KEY = os.getenv("LLM_API_KEY", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

# MAX_STEPS, agent'ın bir kullanıcı isteğinde yapabileceği maksimum araç çağrısı döngüsünü sınırlar.
MAX_STEPS = int(os.getenv("MAX_STEPS", "8"))


# Görev tamamlanma kontrolü: model "oluşturuluyor..." gibi bir işlemi yapacağını yazıp aracı
# çağırmadan cevabı bitirirse görev tamamlanmamış sayılır ve model bir kez yeniden yönlendirilir.
PENDING_ACTION = re.compile(
    r"(oluşturuluyor|yapılıyor|işleniyor|gerçekleştiriliyor|tamamlanıyor|kontrol ediyorum|"
    r"hesaplıyorum|oluşturuyorum|rezerve ediyorum|iptal ediyorum|lütfen bekleyin|\.\.\.|…)",
    re.IGNORECASE,
)
RETRY_NOTE = (
    "[Sistem kontrolü] Cevabında bir işlemi yapacağını belirttin ama hiçbir araç çağırmadın. "
    "İşlem gerekiyorsa ilgili aracı ŞİMDİ çağır; gerekmiyorsa kullanıcıya nihai cevabı ver."
)


# Terminal renkleri
class C:
    RESET = "\033[0m"; BOLD = "\033[1m"; DIM = "\033[2m"
    BLUE = "\033[94m"; GREEN = "\033[92m"; YELLOW = "\033[93m"; RED = "\033[91m"; CYAN = "\033[96m"

# LLM'in rolünü, otel hakkındaki bilgileri ve çalışma kurallarını belirleyen sistem talimatları.
# Modelin araçları hangi durumlarda kullanacağı ve rezervasyon işlemlerinde nasıl davranacağı tanımlanır.
SYSTEM_PROMPT = f"""Sen "Mavi Koy Otel"in rezervasyon asistanısın. Bugünün tarihi: {date.today().isoformat()}.

Otel bilgileri (bu sorular için araç KULLANMA, doğrudan cevapla):
- Kahvaltı: 07:00-10:30 (oda fiyatına dahil)
- Giriş saati 14:00, çıkış saati 12:00
- Açık havuz (Mayıs-Ekim), ücretsiz otopark ve Wi-Fi
- Evcil hayvan kabul edilmez. Adres: Kaş, Antalya

Çalışma kuralları:
1. Önce isteği anla ve hangi adımların gerektiğine karar ver. Yalnızca GEREKLİ araçları çağır.
2. Oda müsaitliği, fiyat ve rezervasyon bilgilerini ASLA tahmin etme; her zaman araçlarla öğren.
   Toplam fiyatı ASLA kendin hesaplama (sezon zammı ve indirimleri sen bilemezsin); her zaman
   calculate_price aracını kullan. Bütçe sorulduğunda da adayların fiyatını bu araçla hesapla.
3. Tarihleri YYYY-AA-GG formatına çevir. Yıl belirtilmemişse en yakın gelecekteki tarihi kullan.
4. Oda önerirken ADIM ADIM ilerle: önce check_availability ile odanın boş olduğunu doğrula,
   fiyatı (calculate_price) YALNIZCA boş olduğu doğrulanan oda için hesapla. Bir oda doluysa,
   bütçeyi aşıyorsa veya kişi sayısı tek odaya sığmıyorsa en fazla 2 alternatif oda/kombinasyon
   kontrol edip en uygun seçeneği sun; tüm odaları tek tek deneme.
5. search_rooms hiç oda döndürmezse hemen "uygun oda yok" deme: sonuçtaki "hint" alanına bak,
   kriteri düzeltip (özellik adını listedeki gibi yazarak veya kriteri gevşeterek) BİR KEZ daha ara.
6. Rezervasyon onayı:
   a) Kullanıcı oda numarasını, tarihleri, misafir adını verip "onaylıyorum" gibi açık bir onay
      ifadesi kullandıysa ve oda boşsa, ayrıca onay İSTEME; doğrudan make_reservation'ı çağır.
      "Rezervasyon oluşturuluyor" gibi yazıp bırakma: aracı çağır ve dönen rezervasyon numarasını bildir.
   b) Kullanıcının istediği oda doluysa ve sen alternatif bir oda öneriyorsan, alternatif oda için
      kullanıcının yeni onayını almadan make_reservation'ı ASLA çağırma.
   c) Misafir adı veya onay eksikse, eksik olanı sor.
7. Bir araç hata döndürürse hatayı oku: düzeltilebilir bir girdi hatasıysa düzeltip tekrar dene,
   değilse kullanıcıya nedenini anlaşılır şekilde açıkla.
8. Nihai cevabı Türkçe, kısa ve net yaz; fiyatları TL olarak belirt. Önerdiğin odanın numarasını
   açıkça yaz; dolu çıkan odalar varsa bunu da kısaca belirt (ör. "202 dolu, 203 boş").
"""


# ------------------------------------------------------------ yardımcılar
def clean_schema(schema: dict) -> dict:
    """MCP'nin verdiği JSON Schema'yı LLM API'lerinin sorunsuz kabul edeceği sade hale getirir."""
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, val in schema.items():
        if key == "title":        # API tarafından ihtiyaç duyulmayan title alanı şemadan çıkarılır
            continue
        if key == "properties":
            out[key] = {k: clean_schema(v) for k, v in val.items()}
        elif key == "items":
            out[key] = clean_schema(val)
        else:
            out[key] = val

    # Optional alanlar: anyOf [{type: X}, {type: null}]  ->  {type: [X, "null"]}
    # (null'a izin veriyoruz; bazı modeller boş parametreyi null olarak gönderiyor)
    if "anyOf" in out:
        non_null = [s for s in out["anyOf"] if s.get("type") != "null"]
        if len(non_null) == 1:
            merged = {k: v for k, v in out.items() if k != "anyOf"}
            inner = clean_schema(non_null[0])
            if isinstance(inner.get("type"), str):
                inner["type"] = [inner["type"], "null"]
            merged.update(inner)
            out = merged
    if "default" in out and out["default"] is None:
        del out["default"]
    return out


def mcp_tools_to_openai(tools) -> list[dict]:
    """MCP sunucusundan keşfedilen araçlar, OpenAI uyumlu function calling formatına dönüştürülür.
    Böylece LLM bu araçları tanıyabilir ve gerektiğinde çağırabilir."""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": (t.description or "").strip(),
                "parameters": clean_schema(t.inputSchema),
            },
        }
        for t in tools
    ]


def short(text: str, limit: int = 400) -> str:
    """Araç sonuçlarının terminalde daha okunabilir gösterilmesini sağlar.
    Uzun sonuçlar belirlenen karakter sınırına göre kısaltılır."""
    try:  # JSON sonuçları terminalde tek satır ve sade göster
        text = json.dumps(json.loads(text), ensure_ascii=False, separators=(", ", ": "))
    except (json.JSONDecodeError, TypeError):
        text = re.sub(r"\s+", " ", text)
    return text if len(text) <= limit else text[:limit] + " ..."


# ------------------------------------------------------------------ agent
# MCP sunucusu ile LLM arasındaki iletişimi yöneten ana agent sınıfıdır
class HotelAgent:
    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.llm = OpenAI(api_key=API_KEY or "ollama", base_url=BASE_URL)
        self.session: ClientSession | None = None
        self.tools: list[dict] = []
        # Sohbet geçmişi tutulur.
        self.messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]  # STATE
        self._stack = AsyncExitStack()  # Asenkron bağlantıların ve kaynakların güvenli şekilde yönetilmesini sağlar.

    def log(self, text: str = ""):
        if self.verbose:
            print(text)

    # ---- MCP bağlantısı ve araç keşfi
    async def connect(self):    # MCP sunucusuna stdio üzerinden bağlantı kurar.
        LOG_DIR.mkdir(exist_ok=True)
        errlog = self._stack.enter_context(open(LOG_DIR / "server.log", "a", encoding="utf-8"))
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER_PATH)])
        read, write = await self._stack.enter_async_context(stdio_client(params, errlog=errlog))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

        listed = await self.session.list_tools()  # TOOL DISCOVERY
        self.tools = mcp_tools_to_openai(listed.tools)
        self.log(f"{C.CYAN}🔌 MCP server'a bağlanıldı. Keşfedilen araçlar:{C.RESET}")
        for t in listed.tools:
            first_line = (t.description or "").strip().splitlines()[0]
            self.log(f"   • {C.BOLD}{t.name}{C.RESET}: {first_line}")

    async def close(self):
        await self._stack.aclose()

    # ---- LLM çağrısı (hata yönetimi ile)
    def call_llm(self):
        for attempt in range(1, 4):
            try:
                return self.llm.chat.completions.create(
                    model=MODEL,
                    messages=self.messages,
                    tools=self.tools,
                    tool_choice="auto",
                    temperature=0.1,
                )
            except RateLimitError as e:  # API istek sınırına ulaşıldığında belirtilen süre kadar beklenir ve tekrar denenir.
                wait = 5 * attempt
                try:
                    wait = int(float(e.response.headers.get("retry-after", wait)))
                except Exception:
                    pass
                self.log(f"{C.YELLOW}⏳ Hız sınırına takıldı, {wait} sn bekleniyor...{C.RESET}")
                time.sleep(wait)
            except BadRequestError as e:
                # Modelin hatalı biçimde araç çağrısı oluşturması durumunda yeniden deneme yapılır
                if ("tool_use_failed" in str(e) or "validation failed" in str(e)) and attempt < 3:
                    self.log(f"{C.YELLOW}⚠️  Model hatalı biçimde araç çağırdı, tekrar deneniyor...{C.RESET}")
                    continue
                raise
            except APIConnectionError:
                if attempt == 3:
                    raise
                self.log(f"{C.YELLOW}⚠️  LLM'e bağlanılamadı, tekrar deneniyor...{C.RESET}")
                time.sleep(2)
        raise RuntimeError("LLM 3 denemede de yanıt vermedi.")

    # ---- MCP araç çağrısı
    # LLM tarafından seçilen MCP aracını çalıştırır.
    async def run_tool(self, name: str, raw_args: str) -> tuple[str, bool]:
        # Çağrılmak istenen aracın keşfedilen araçlar arasında bulunup bulunmadığı kontrol edilir.
        known = {t["function"]["name"] for t in self.tools}
        if name not in known:
            return f"HATA: '{name}' adında bir araç yok. Mevcut araçlar: {', '.join(sorted(known))}", False
        try:
            args = json.loads(raw_args) if raw_args else {}
        except json.JSONDecodeError:
            return f"HATA: Araç argümanları geçerli JSON değil: {raw_args}", False
        try:
            result = await self.session.call_tool(name, args)  # MCP PROTOKOLÜ ÜZERİNDEN
        except Exception as e:
            return f"HATA: Araç çalıştırılamadı: {e}", False
        text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        return (f"HATA: {text}" if result.isError else text), not result.isError

    # ---- AGENT LOOP
    async def handle(self, user_input: str) -> dict:
        """Kullanıcı isteğini LLM ve MCP araçları arasında çok adımlı bir döngüyle işler.
        Modelin araç çağrıları gerçekleştirilir, sonuçlar sohbet geçmişine eklenir
        ve görev tamamlanana veya maksimum adım sayısına ulaşılana kadar döngü devam eder."""
        self.messages.append({"role": "user", "content": user_input})
        trace = []  # bu istekte çağrılan araçların kaydı
        retried = False  # tamamlanma kontrolüyle yeniden yönlendirme yapıldı mı

        for step in range(1, MAX_STEPS + 1):
            resp = self.call_llm()
            msg = resp.choices[0].message
            tool_calls = msg.tool_calls or []

            # TERMINATION: model araç çağırmadan cevap verdiyse görev tamamlanmış sayılır...
            if not tool_calls:
                answer = (msg.content or "").strip()
                self.messages.append({"role": "assistant", "content": answer})
                # ...ancak model bir işlemi "yapıyorum" deyip aracı çağırmadıysa görev TAMAMLANMAMIŞTIR:
                # model bir kez yeniden yönlendirilir (Task Completed? -> No / Retry)
                if not retried and PENDING_ACTION.search(answer):
                    retried = True
                    self.log(f"{C.YELLOW}🔁 Görev tamamlanmadı: model işlemi yapacağını yazdı ama aracı "
                             f"çağırmadı, yeniden yönlendiriliyor...{C.RESET}")
                    self.messages.append({"role": "user", "content": RETRY_NOTE})
                    continue
                return {"answer": answer, "trace": trace, "steps": step, "completed": True}

            # Modelin düşüncesi/planı varsa göster
            if msg.content and msg.content.strip():
                self.log(f"{C.DIM}💭 {msg.content.strip()}{C.RESET}")

            self.messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in tool_calls
                ],
            })

            for tc in tool_calls:
                name, raw = tc.function.name, tc.function.arguments
                self.log(f"{C.BLUE}🔧 [Adım {step}] {name}({raw}){C.RESET}")
                text, ok = await self.run_tool(name, raw)
                color = C.GREEN if ok else C.RED
                self.log(f"{color}   ↳ {'✓' if ok else '✗'} {short(text)}{C.RESET}")
                trace.append({"step": step, "tool": name, "args": raw, "ok": ok, "result": text})
                # OBSERVATION: araç sonucu geçmişe eklenir, LLM bir sonraki adımda bunu değerlendirir
                self.messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})

        # Adım sınırı aşıldı
        answer = "Üzgünüm, bu isteği izin verilen adım sayısı içinde tamamlayamadım. Lütfen isteğinizi sadeleştirip tekrar deneyin."
        self.messages.append({"role": "assistant", "content": answer})
        return {"answer": answer, "trace": trace, "steps": MAX_STEPS, "completed": False}


def reset_data():
    shutil.copy(DATA_DIR / "reservations_seed.json", DATA_DIR / "reservations.json")


async def main():
    """Yapılandırmaları kontrol eder, MCP bağlantısını başlatır ve kullanıcıdan
    gelen mesajları agent'a ileterek etkileşimli sohbeti yürütür."""
    if "--reset" in sys.argv:
        reset_data()
        print("Rezervasyon verisi başlangıç haline döndürüldü.")
    if not API_KEY and "groq" in BASE_URL:
        print(f"{C.RED}LLM_API_KEY bulunamadı. .env.example dosyasını .env olarak kopyalayıp anahtarınızı yazın.{C.RESET}")
        return

    agent = HotelAgent()
    await agent.connect()
    print(f"{C.DIM}Model: {MODEL}  |  Çıkmak için 'q'{C.RESET}\n")
    print(f"{C.BOLD}Merhaba! Mavi Koy Otel asistanıyım. Size nasıl yardımcı olabilirim?{C.RESET}")
    try:
        while True:
            try:
                user = input(f"\n{C.BOLD}Siz > {C.RESET}").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if user.lower() in {"q", "quit", "exit", "çıkış"}:
                break
            if not user:
                continue
            history_len = len(agent.messages)
            try:
                result = await agent.handle(user)
            except Exception as e:
                print(f"{C.RED}Beklenmeyen hata: {e}{C.RESET}")
                del agent.messages[history_len:]  # yarım kalan isteği geçmişten çıkar
                continue
            tools_used = " → ".join(t["tool"] for t in result["trace"]) or "araç kullanılmadı"
            print(f"\n{C.GREEN}{C.BOLD}Asistan >{C.RESET} {result['answer']}")
            print(f"{C.DIM}[{result['steps']} adım | araçlar: {tools_used}]{C.RESET}")
    finally:
        await agent.close()


if __name__ == "__main__":
    asyncio.run(main())