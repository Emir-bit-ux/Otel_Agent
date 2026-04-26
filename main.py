import os
import requests
import json
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process, LLM
from pydantic import Field
from crewai.tools import BaseTool
from firecrawl import FirecrawlApp

load_dotenv()

# Genel arama fonksiyonumuz aynı
def perform_site_search(query: str, site: str) -> str:
    url = "https://google.serper.dev/search"
    payload = {
        "q": f"{query} yorumlar site:{site}", 
        "gl": "tr", 
        "hl": "tr"
    }
    headers = {
        'X-API-KEY': os.environ['SERPER_API_KEY'],
        'Content-Type': 'application/json'
    }
    
    try:
        response = requests.post(url, json=payload, headers=headers)
        data = response.json()
        
        results = []
        if 'organic' in data:
            for item in data['organic'][:5]:
                if 'snippet' in item:
                    results.append(item['snippet'])
        
        if not results:
            return f"{site} üzerinde {query} için yorum bulunamadı."
            
        return " --- ".join(results)
    except Exception as e:
        return f"Arama sırasında hata oluştu: {str(e)}"

# KESİN ÇÖZÜM: Araçları tam donanımlı Sınıflar (Class) haline getirdik.
class SikayetvarTool(BaseTool):
    name: str = "Sikayetvar_Araci"
    description: str = "Sadece sikayetvar.com sitesindeki müşteri şikayetlerini ve yorumlarını bulmak için bu aracı kullan. Parametre olarak otel adını girmelisin."

    def _run(self, query: str) -> str:
        return perform_site_search(query, "sikayetvar.com")

class TripAdvisorTool(BaseTool):
    name: str = "TripAdvisor_Araci"
    description: str = "Sadece tripadvisor.com.tr sitesindeki detaylı turist yorumlarını ve otel değerlendirmelerini bulmak için bu aracı kullan. Parametre olarak otel adını girmelisin."

    def _run(self, query: str) -> str:
        return perform_site_search(query, "tripadvisor.com.tr")

# YENİ CANAVAR: FİRECRAWL DERİN OKUMA ARACI
class DerinOkumaAraci(BaseTool):
    name: str = "Derin_Okuma_Araci"
    description: str = "Bir web sitesinin (URL) içindeki tüm metni, yorumları ve detayları eksiksiz okumak için bu aracı kullan. Parametre olarak SADECE geçerli bir tam URL (http ile başlayan) girmelisin."

    def _run(self, url: str) -> str:
        try:
            # Firecrawl'ı başlat
            app = FirecrawlApp(api_key=os.environ.get('FIRECRAWL_API_KEY'))
            
            # Sadece Markdown formatında, tertemiz metni çek
            scrape_result = app.scrape_url(url, params={'formats': ['markdown']})
            
            # Çekilen metni al (Token patlaması olmaması için ilk 5000 karakteri alıyoruz)
            tam_metin = scrape_result.get('markdown', '')
            
            if not tam_metin:
                return f"{url} adresinden veri çekilemedi."
                
            return tam_metin[:5000] 
            
        except Exception as e:
            return f"Site okunurken hata oluştu: {str(e)}"

# Sınıfları ajanların kullanabileceği objelere dönüştürüyoruz
sikayetvar_tool = SikayetvarTool()
tripadvisor_tool = TripAdvisorTool()
derin_okuma_araci = DerinOkumaAraci()

def get_required_env(var_name: str) -> str:
    value = os.getenv(var_name)
    if not value:
        raise RuntimeError(f"Eksik ortam değişkeni: {var_name}")
    return value


# --- API ANAHTARLARI (ORTAM DEĞİŞKENLERİNDEN) ---
SERPER_API_KEY = get_required_env("SERPER_API_KEY")
GEMINI_API_KEY = get_required_env("GEMINI_API_KEY")

# --- ÖZEL ARAÇ: SERPER GOOGLE MAPS ANALYSER ---
class SerperMapsTool(BaseTool):
    name: str = "google_maps_reviews"
    description: str = "Google CID veya Web Arama üzerinden otel yorumlarını çeker."
    
    def _run(self, input_data: str) -> str:
        target_cid = "8099537008884918685"
        headers = {'X-API-KEY': SERPER_API_KEY, 'Content-Type': 'application/json'}
        
        # --- A PLANI: CID ÜZERİNDEN MAPS API ---
        print(f"\n[Sistem] A Planı: CID ({target_cid}) üzerinden Maps verisi deneniyor...")
        try:
            maps_url = "https://google.serper.dev/maps"
            maps_payload = json.dumps({"cid": target_cid, "gl": "tr", "hl": "tr"})
            response = requests.post(maps_url, headers=headers, data=maps_payload, timeout=10)
            data = response.json()
            
            reviews = data.get('reviews') or (data.get('place', {}).get('reviews')) or (data.get('places', [{}])[0].get('reviews'))
            
            if reviews:
                print(f"[Sistem] Maps API üzerinden {len(reviews)} yorum bulundu.")
                return self._format_reviews(reviews[:20])
        except Exception as e:
            print(f"[Uyarı] Maps API başarısız oldu: {e}")

        # --- B PLANI: GENEL WEB ARAMA (Snippet'lardan Yorum Toplama) ---
        print(f"[Sistem] B Planı: Web Arama üzerinden yorum parçaları toplanıyor...")
        try:
            search_url = "https://google.serper.dev/search"
            # Otel adını ve "yorumlar" kelimesini aratıyoruz
            search_payload = json.dumps({
                "q": "Long Beach Alanya Google yorumlar şikayet", 
                "gl": "tr", 
                "hl": "tr",
                "num": 10
            })
            response = requests.post(search_url, headers=headers, data=search_payload, timeout=10)
            search_data = response.json()
            
            # Web sonuçlarındaki 'snippet'ları (açıklama metinlerini) birleştiriyoruz
            organic_results = search_data.get('organic', [])
            web_reviews = ""
            for i, res in enumerate(organic_results, 1):
                snippet = res.get('snippet', '')
                if snippet:
                    web_reviews += f"{i}. Kaynak: {snippet}\n\n"
            
            if web_reviews:
                return f"--- Web Kaynaklarından Derlenen Misafir Geribildirimleri ---\n{web_reviews}"
                
        except Exception as e:
            return f"Sistem hatası: Hiçbir kaynaktan veri çekilemedi. {str(e)}"

        return "Analiz edilecek veri hiçbir kanaldan bulunamadı."

    def _format_reviews(self, reviews_list):
        formatted = "--- Long Beach Alanya Misafir Yorumları ---\n"
        for i, r in enumerate(reviews_list, 1):
            comment = r.get('text', 'Metin yok').replace('\n', ' ')
            rating = r.get('rating', '5')
            formatted += f"{i}. [{rating}*]: {comment[:300]}...\n"
        return formatted


class SerperTripAdvisorTool(BaseTool):
    name: str = "tripadvisor_reviews"
    description: str = "TripAdvisor üzerinden otel yorumlarını arar ve özetleri getirir. Otel adını input olarak almalıdır."
    
    def _run(self, input_data: str) -> str:
        headers = {'X-API-KEY': SERPER_API_KEY, 'Content-Type': 'application/json'}
        print(f"\n[Sistem] TripAdvisor üzerinde '{input_data}' için yorumlar aranıyor...")
        try:
            search_url = "https://google.serper.dev/search"
            # TripAdvisor aramasını belirliyoruz
            query = f"site:tripadvisor.com.tr {input_data} yorumlar"
            search_payload = json.dumps({"q": query, "gl": "tr", "hl": "tr", "num": 10})
            
            response = requests.post(search_url, headers=headers, data=search_payload, timeout=10)
            search_data = response.json()
            
            organic_results = search_data.get('organic', [])
            web_reviews = ""
            for i, res in enumerate(organic_results, 1):
                snippet = res.get('snippet', '')
                title = res.get('title', '')
                if snippet:
                    web_reviews += f"{i}. [TripAdvisor - {title}]: {snippet}\n\n"
            
            if web_reviews:
                return f"--- TripAdvisor Yorumları ---\n{web_reviews}"
            return "TripAdvisor kaynağında yorum bulunamadı."
        except Exception as e:
            return f"TripAdvisor araması başarısız: {str(e)}"


class SerperSikayetvarTool(BaseTool):
    name: str = "sikayetvar_reviews"
    description: str = "Şikayetvar üzerinden otel şikayetlerini arar ve özetleri getirir. Otel adını input olarak almalıdır."
    
    def _run(self, input_data: str) -> str:
        headers = {'X-API-KEY': SERPER_API_KEY, 'Content-Type': 'application/json'}
        print(f"\n[Sistem] Şikayetvar üzerinde '{input_data}' için şikayetler aranıyor...")
        try:
            search_url = "https://google.serper.dev/search"
            # Şikayetvar aramasını belirliyoruz
            query = f"site:sikayetvar.com {input_data} şikayet"
            search_payload = json.dumps({"q": query, "gl": "tr", "hl": "tr", "num": 10})
            
            response = requests.post(search_url, headers=headers, data=search_payload, timeout=10)
            search_data = response.json()
            
            organic_results = search_data.get('organic', [])
            web_reviews = ""
            for i, res in enumerate(organic_results, 1):
                snippet = res.get('snippet', '')
                title = res.get('title', '')
                if snippet:
                    web_reviews += f"{i}. [Şikayetvar - {title}]: {snippet}\n\n"
            
            if web_reviews:
                return f"--- Şikayetvar Şikayetleri ---\n{web_reviews}"
            return "Şikayetvar kaynağında sonuç bulunamadı."
        except Exception as e:
            return f"Şikayetvar araması başarısız: {str(e)}"


# --- LLM YAPILANDIRMASI ---
# Lite modeli için en güncel ve stabil isim budur. Eğer '2.5' hata verirse 'gemini-1.5-flash' yapın.
gemini_llm = LLM(
    model="gemini/gemini-3.1-flash-lite-preview", 
    api_key=GEMINI_API_KEY, 
    temperature=0.1 # Analiz için daha düşük yaratıcılık (daha tutarlı sonuç)
)

# --- AJANLAR ---
# max_iter=3 ekleyerek donma/sonsuz döngü ihtimalini kestik.
# Güncellenmiş Ajan (Google Maps geri eklendi)
veri_madencisi = Agent(
    role='Veri Madencisi',
    goal='Hedef otel hakkında internetten linkler bulmak ve bu linklerin İÇİNE GİREREK tüm detayları okumak. Ayrıca Google Haritalar yorumlarını da toplamak.',
    backstory='Arama motorlarından link bulan, Firecrawl ile derin okuma yapan ve Google Maps verilerini toplayan uzman araştırmacı.',
    verbose=True,
    allow_delegation=False,
    llm=gemini_llm,
    # DİKKAT: google_maps_reviews aracını listeye geri ekledik! 
    # (Eğer sende ad kodu farklıysa, kendi dosyasındaki adını yaz, örn: SerperMapsTool())
    tools=[sikayetvar_tool, tripadvisor_tool, derin_okuma_araci, SerperMapsTool()],
    max_iter=3
)

data_manager = Agent(
    role='Veri Düzenleyici',
    goal='Yorumları temizle ve yapılandır.',
    backstory='Veri temizleme uzmanı.',
    llm=gemini_llm,
    verbose=True,
    allow_delegation=False
)

translator_agent = Agent(
    role='Çevirmen', 
    goal='Yorumları Türkçeye çevir.', 
    backstory='Dil uzmanı.', 
    llm=gemini_llm, 
    verbose=True,
    allow_delegation=False
)

analyst_agent = Agent(
    role='Analist', 
    goal='Departman bazlı analiz ve % artış tahmini yap.', 
    backstory='Strateji uzmanı.', 
    llm=gemini_llm, 
    verbose=True,
    allow_delegation=False
)

reporter_agent = Agent(
    role='Danışman', 
    goal='Final raporu oluştur.', 
    backstory='Yönetim danışmanı.', 
    llm=gemini_llm, 
    verbose=True,
    allow_delegation=False
)

# --- GÖREVLER ---
# Güncellenmiş Görev (Ajana Maps'e bakmasını da söylüyoruz)
veri_toplama_gorevi = Task(
    description='Arama yapacağın otel: Long Beach Alanya. 1. ADIM: "Sikayetvar_Araci" ve "TripAdvisor_Araci" kullanarak otel hakkındaki şikayetlerin ve yorumların URL linklerini bul. 2. ADIM: Bulduğun bu detaylı URL linklerini tek tek "Derin_Okuma_Araci"na (Firecrawl) göndererek detayları oku. 3. ADIM: Elindeki Google Haritalar aracını kullanarak Google yorumlarını da çek. Sonuç olarak Şikayetvar, TripAdvisor VE Google Haritalar kaynaklı verileri birleştir.',
    expected_output='Şikayetvar, TripAdvisor ve Google Haritalar kaynaklı, detaylı vakalar içeren en az 12 farklı misafir yorumu metni.',
    agent=veri_madencisi,
    output_file='kanitlar.txt'
)

prep_task = Task(
    description="Gelen veriyi temizle, gereksiz boşlukları sil.", 
    expected_output="Temizlenmiş liste.", 
    agent=data_manager, 
    context=[veri_toplama_gorevi]
)

translate_task = Task(
    description="Tüm yorumları Türkçeye çevir.", 
    expected_output="Türkçe yorumlar.", 
    agent=translator_agent, 
    context=[prep_task]
)

analysis_task = Task(
    description="Yorumları oku; F&B, Temizlik ve Hizmet kalitesini analiz et. Puan artış tahmini yap.", 
    expected_output="Detaylı departman analizi.", 
    agent=analyst_agent, 
    context=[translate_task]
)

final_reporting_task = Task(
    description="Yönetim için profesyonel bir rapor oluştur.", 
    expected_output="Markdown formatında rapor.", 
    agent=reporter_agent, 
    context=[analysis_task],
    output_file='final_report.txt'
)

# YENİ: YORUM KAŞİFİ İÇİN YAPISAL VERİ GÖREVİ
yorum_yapilastirma_gorevi = Task(
    description="""Toplanan tüm misafir yorumlarını analiz et ve her birini şu formatta bir JSON listesine dönüştür:
    [
      {"yorum": "Yorum metni...", "departman": "Temizlik/Yemek/Personel/Konfor", "duygu": "Olumlu/Olumsuz"},
      ...
    ]
    SADECE saf JSON formatında çıktı ver. Markdown işaretleri (```json gibi) kullanma.""",
    expected_output="Yapısal JSON formatında yorum listesi.",
    agent=data_manager, # Veri düzenleyici ajanı kullanıyoruz
    output_file='structured_comments.json'
)

# GRAFİK İÇİN YENİ GÖREV (JSON ÜRETİMİ)
grafik_gorevi = Task(
    description="""Tüm analiz tamamlandıktan sonra, şikayetlerin ve sorunların departmanlara göre dağılımını (toplam %100 olacak şekilde) oranla.
    Çıktı SADECE VE SADECE geçerli bir JSON nesnesi olmalıdır. Başına veya sonuna ```json gibi markdown işaretleri KOYMA. Sadece süslü parantezlerle başla ve bitir.
    Örnek format:
    {
      "Yiyecek ve İçecek": 45,
      "Temizlik": 30,
      "Personel Tutumu": 15,
      "Oda Konforu": 10
    }""",
    expected_output="Sadece saf JSON formatında veri.",
    agent=analyst_agent, # Analist ajanını kullanıyoruz
    output_file='chart_data.json' # Bu veriyi grafik çizmek için kaydedecek
)

# --- EKİP ---
hotel_crew = Crew(
    agents=[veri_madencisi, data_manager, translator_agent, analyst_agent, reporter_agent],
    # grafik_gorevi'ni en sona ekledik:
    tasks=[veri_toplama_gorevi, prep_task, translate_task, analysis_task, final_reporting_task, grafik_gorevi, yorum_yapilastirma_gorevi], 
    process=Process.sequential,
    verbose=True
)

def start_analysis():
    target_hotel = "Long Beach Alanya" 

    print("\n" + "="*50 + "\nPROFESYONEL API ANALİZİ BAŞLATILDI\n" + "="*50)
    
    try:
        hotel_crew.kickoff(inputs={'hotel_name': target_hotel})
        
        print("\nBaşarılı! Analiz tamamlandı, raporlar oluşturuldu.")
    except Exception as e:
        print(f"Sistem Hatası: {e}")

if __name__ == "__main__":
    start_analysis()
