# OtelAgent — Hibrit Yapay Zeka Tabanlı Otel İtibar ve Operasyonel Analiz Sistemi

Google Haritalar, TripAdvisor ve Şikayetvar kaynaklarından toplanan misafir yorumlarını **8 sabit departman** altında atomik **Aspect-Based Duygu Analizi** ile ayrıştıran, sayısal metrikleri **Pandas** ile deterministik olarak hesaplayan ve yönetim kurulu düzeyinde PDF raporları üreten hibrit analiz aracı.

## Mimari Yaklaşım (Neden Hibrit?)
Dil modellerinin sayısal halüsinasyon ve yüzde uydurma riskini ortadan kaldırmak için görevler kesin olarak ayrılmıştır:
- **Saf Python Veri Toplayıcı:** Serper API (Google Reviews & Search) ve Firecrawl v2 üzerinden platform bazlı karakter bütçesi ve bot duvarı filtresiyle veri toplar.
- **Pydantic Zorlamalı LLM Katmanı (CrewAI + Gemini API):** Yabancı dil çevirisi, tek kaynak `LABELING_GUIDE.md` kurallarına göre atomik ayrıştırma, nitel tema özeti ve doğrulanmamış hipotez/aksiyon önerisi üretir.
- **Deterministik Analitik Motor (Pandas):** Tüm adet, yüzde, Şikayetvar hariç oran, normalize metin tabanlı MD5 tekilleştirme, göreli tarih normalizasyonu (`YYYY-MM`) ve `n<5` eşikli Wilson %95 güven aralığı önceliklendirmesi Python tarafında hesaplanır.
- **KVKK / Gizlilik Katmanı:** E-posta, telefon, kimlik numarası ve kullanıcı adları regex tabanlı PII filtresiyle otomatik maskelenir.

## Özellikler
- **Tam Hibrit Yönetim Raporu & Yerel PDF Motoru (`FPDF2`):** Türkçe karakter destekli, dinamik tarihli ve tablo tabanlı PDF raporu.
- **Kaynak Yanlılığı Kontrolü:** Şikayetvar'ın yapısal olarak %100 olumsuz doğasını dengelemek için hem tüm kaynaklar hem de "Şikayetvar Hariç" oranları ayrı raporlanır.
- **Rakip Kıyaslama & Gözlemsel Dağılım:** Varsayılan olarak yalnızca Google Haritalar üzerinden yanlılık kontrollü iki otel kıyaslaması ve kategorik aylık dağılım grafikleri.
- **İzlenebilirlik ve Doğrulama:** `metadata.json` ile model fallback geçmişi, veri dönüşüm hunisi (`ham -> ayrıştırılan -> elenen -> N`) ve `evaluate_accuracy.py` ile kör çoklu-etiket değerlendirmesi.

## Kurulum ve Çalıştırma
```bash
git clone [https://github.com/Emir-bit-ux/](https://github.com/Emir-bit-ux/)<REPO_ADIN>.git
cd Otel_Agent
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt