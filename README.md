# Long Beach Agent

# OtelAgent – Çoklu Ajan Destekli Misafir Yorum Analiz Sistemi

OtelAgent; oteller hakkında internette (Google Haritalar, TripAdvisor, Şikayetvar) yer alan misafir yorumlarını ve şikayetlerini CrewAI ajanları aracılığıyla toplayan, sınıflandıran ve departman bazlı analiz eden bir Python uygulamasıdır.

## Proje İşleyişi

- **Veri Madencisi (Agent):** Serper API üzerinden Google Maps ve web kaynaklarındaki misafir yorumlarını tarar.
- **Veri Düzenleyici & Çevirmen (Agents):** Ham metinleri temizler, yabancı yorumları analiz için Türkçeye çevirir ve yapısal JSON formatına dönüştürür.
- **Analist & Danışman (Agents):** Yorumları F&B, Temizlik, Hizmet gibi departmanlara göre ayrıştırır; otel yönetimi için özet ve aksiyon raporu üretir.
- **Yönetim Paneli:** Toplanan verileri ve departman dağılımını Streamlit arayüzünde görüntüler.

## Kullanılan Teknolojiler

- **Dil:** Python 3.12+
- **Yapay Zeka:** CrewAI, Google Gemini
- **Veri & API:** Serper API (Google Maps & Search), Requests
- **Arayüz:** Streamlit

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
