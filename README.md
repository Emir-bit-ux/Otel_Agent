# Long Beach Agent

Bu proje, otel yorumlarını toplayıp analiz eden bir Python uygulamasıdır.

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
