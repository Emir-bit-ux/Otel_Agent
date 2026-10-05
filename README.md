# Long Beach Agent

# OtelAgent – Yapay Zeka Destekli CRM & Misafir Deneyimi Analiz Ajanı

OtelAgent; oteller hakkında farklı platformlarda (Google Haritalar, TripAdvisor, Şikayetvar) yer alan misafir yorumlarını ve şikayetlerini çoklu yapay zeka ajanları (Multi-Agent Architecture) ile otonom olarak toplayan, temizleyen, duygu ve departman analizine tabi tutan yeni nesil bir CRM analiz sistemidir.

## Öne Çıkan Özellikler

- **Çoklu Ajan (Multi-Agent) Sistemi:** `CrewAI` ve Google `Gemini LLM` altyapısı kullanılarak yapılandırılmış 5 uzman ajan:
  - **Veri Madencisi:** Google Maps, TripAdvisor ve Şikayetvar üzerinden verileri ve web linklerini otonom toplar.
  - **Veri Düzenleyici:** Gelen ham metinleri gürültüden arındırır ve yapısal formata dönüştürür.
  - **Çevirmen:** Yabancı turist yorumlarını dil bariyeri olmadan analiz için Türkçeye normalize eder.
  - **Analist:** Yorumları F&B (Yiyecek/İçecek), Temizlik, Personel ve Konfor kategorilerine göre puanlar ve departman bazlı etki analizi yapar.
  - **Danışman / Raporlayıcı:** Otel yönetimi için aksiyon alınabilir yönetici özeti ve stratejik öneriler üretir.
- **Kapsamlı Veri Entegrasyonu:** Serper API (Google Search & Google Maps CID) ve web scraping araçlarıyla gerçek zamanlı veri toplama.
- **İnteraktif Görselleştirme:** Toplanan verilerin departman bazlı dağılımını gösteren JSON çıktıları ve Streamlit tabanlı yönetim paneli.
- **Derin Metin Taraması:** Web sayfalarındaki derin misafir yorumlarını okumak için Firecrawl entegrasyonu.

## Kullanılan Teknolojiler

- **Dil & Çatı:** Python 3.12+
- **Yapay Zeka & Ajanlar:** CrewAI, Google Gemini LLM, LangChain/Tools
- **Veri Toplama & API:** Serper API (Search & Maps), Firecrawl, Requests
- **Arayüz & Raporlama:** Streamlit, Pandas, Matplotlib / JSON Veri Yapıları

## Kurulum

1. Python 3.12+ kurulu olduğundan emin olun.
2. Projeyi indirin veya klonlayın.
3. Proje klasöründe sanal ortam oluşturun:

```bash
python3 -m venv venv
```

4. Sanal ortamı aktifleştirin:

```bash
source venv/bin/activate
```

5. Bağımlılıkları kurun:

```bash
pip install -r requirements.txt
```

6. `.env.example` dosyasını `.env` olarak kopyalayın ve kendi anahtarlarınızı girin:

```bash
cp .env.example .env
```

Gerekli değişkenler:
- `SERPER_API_KEY`
- `GEMINI_API_KEY`

7. Uygulamayı çalıştırın:

```bash
python main.py
```

## Notlar

- `.env` dosyası Git'e dahil edilmez.
- Anahtarları kod içine yazmayın; sadece `.env` içinde saklayın.
- `main.py` çalışma sırasında `.env` dosyasını otomatik okur.
