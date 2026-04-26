import streamlit as st
import subprocess
import os
import sys
import json
import plotly.express as px
import pandas as pd
from fpdf import FPDF

# Sayfa Ayarları (Tam ekran ve şık görünüm için)
st.set_page_config(page_title="Otel İtibar Analizi", page_icon="🏨", layout="wide")

# Başlık ve Açıklama
st.title("🏨 Yapay Zeka Destekli Otel İtibar Analizi")
st.markdown("TripAdvisor, Şikayetvar ve Google verilerini saniyeler içinde analiz edin.")

# Sol Menü (Sidebar)
st.sidebar.header("⚙️ Kontrol Paneli")
hotel_name = st.sidebar.text_input("Analiz Edilecek Otel:", value="Long Beach Alanya")
baslat_butonu = st.sidebar.button("🚀 Analizi Başlat")

st.sidebar.markdown("---")
st.sidebar.info("Bu sistem **CrewAI** ajanları tarafından yönetilmektedir. Ajanlar internette canlı arama yaparak verileri toplar ve analiz eder.")

# Butona basıldığında olacaklar
if baslat_butonu:
    with st.spinner(f"Ajanlar {hotel_name} için verileri topluyor... Lütfen bekleyin (1-2 dakika sürebilir)."):
        try:
            # app.py dosyasının bulunduğu klasörü bulur ve main.py'yi ona göre arar
            script_path = os.path.join(os.path.dirname(__file__), 'main.py')
            
            # sys.executable, sistemdeki rastgele Python'u değil, senin aktif (venv) Python'unu kullanmayı garanti eder
            subprocess.run([sys.executable, script_path], check=True)
            
            st.success("✨ Analiz başarıyla tamamlandı! Sayfayı yenileyebilirsiniz.")
        except Exception as e:
            st.error(f"Bir hata oluştu: İşlem tamamlanamadı. Klasör yolunu kontrol edin.")

# Alt Kısım: Raporu Ekranda Gösterme
st.markdown("---")
st.subheader("📊 Güncel Analiz Raporu")

# Senin ajanlarının ürettiği txt dosyasını okuyup ekrana yazar
rapor_yolu = "final_report.txt" 

if os.path.exists(rapor_yolu):
    with open(rapor_yolu, "r", encoding="utf-8") as file:
        rapor_icerigi = file.read()
    
    # Raporu şık bir kutu içinde gösterir
    st.info(rapor_icerigi)

    # --- NÜKLEER ÇÖZÜM v2: MASKELİ İNDİRİCİ VE KALKAN ---
    def create_pdf(text_content):
        from fpdf import FPDF
        import markdown
        import urllib.request
        import os
        
        font_reg = "Roboto-Regular.ttf"
        font_bold = "Roboto-Bold.ttf"
        
        # 1. GitHub'ı kandırmak için "Tarayıcı Maskesi" takıyoruz
        opener = urllib.request.build_opener()
        opener.addheaders = [('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')]
        urllib.request.install_opener(opener)
        
        # Daha stabil "Raw" indirme linkleri
        url_reg = "https://raw.githubusercontent.com/google/fonts/main/ofl/roboto/Roboto-Regular.ttf"
        url_bold = "https://raw.githubusercontent.com/google/fonts/main/ofl/roboto/Roboto-Bold.ttf"
        
        # 2. İndirme Denemesi (Hata olursa Kalkan devreye girecek)
        try:
            if not os.path.exists(font_reg):
                urllib.request.urlretrieve(url_reg, font_reg)
            if not os.path.exists(font_bold):
                urllib.request.urlretrieve(url_bold, font_bold)
        except Exception as e:
            st.warning("Font indirilemedi, yedek sistemle (güvenli mod) PDF oluşturuluyor...")
            
        pdf = FPDF()
        pdf.add_page()
        
        # 3. Kalkan Kontrolü: Fontlar gerçekten inmiş mi?
        if os.path.exists(font_reg) and os.path.exists(font_bold):
            pdf.add_font("Roboto", style="", fname=font_reg)
            pdf.add_font("Roboto", style="B", fname=font_bold)
            font_family = "Roboto"
        else:
            # İndirme engellenirse sistemi ÇÖKERTME, karakterleri düzelt ve devam et!
            font_family = "helvetica"
            tr_to_eng = str.maketrans("ıİşŞğĞçÇöÖüÜ", "iIsSgGcCooUU")
            text_content = text_content.translate(tr_to_eng)

        # --- BAŞLIK TASARIMI ---
        pdf.set_font(font_family, style="B", size=16)
        pdf.set_text_color(0, 51, 102)
        baslik = "YÖNETİM KURULU - OTEL İTİBAR RAPORU"
        
        if font_family == "helvetica":
             baslik = baslik.translate(tr_to_eng)
             
        pdf.cell(0, 10, txt=baslik, ln=True, align='C')
        
        pdf.set_draw_color(0, 51, 102)
        pdf.set_line_width(0.5)
        pdf.line(10, 22, 200, 22) 
        pdf.ln(10)
        
        # --- METİN TASARIMI ---
        pdf.set_font(font_family, size=11)
        pdf.set_text_color(30, 30, 30)
        
        html_content = markdown.markdown(text_content, extensions=['tables'])
        html_content = f"<font face='{font_family}'>{html_content}</font>"
        
        pdf.write_html(html_content)
        
        return bytes(pdf.output())

    # Butonu tasarla ve veriyi içine koy
    st.markdown("<br>", unsafe_allow_html=True)
    pdf_data = create_pdf(rapor_icerigi)
    
    col_btn, empty_col = st.columns([1, 2])
    with col_btn:
        st.download_button(
            label="📄 Yönetim Kurulu Raporunu İndir (PDF)",
            data=pdf_data,
            file_name=f"{hotel_name}_Analiz_Raporu.pdf",
            mime="application/pdf",
            type="primary"
        )
else:
    st.warning("Henüz bir analiz raporu bulunamadı. Lütfen sol menüden analizi başlatın.")

# --- GRAFİK BÖLÜMÜ ---
st.markdown("---")
st.subheader("📈 Departman Bazlı Şikayet Dağılımı")

json_yolu = "chart_data.json"

if os.path.exists(json_yolu):
    try:
        with open(json_yolu, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        # JSON verisini Pandas tablosuna çevir
        df = pd.DataFrame(list(data.items()), columns=['Departman', 'Şikayet Oranı (%)'])
        
        # Plotly ile harika bir Pasta (Donut) Grafik çiz
        fig = px.pie(df, values='Şikayet Oranı (%)', names='Departman', hole=0.4, 
                     color_discrete_sequence=px.colors.sequential.RdBu)
        fig.update_traces(textposition='inside', textinfo='percent+label')
        
        # Grafiği Streamlit'e bas
        st.plotly_chart(fig, use_container_width=True)
        
    except Exception as e:
        st.warning(f"Grafik verisi henüz tam oluşmadı veya formatı işleniyor... (Hata: {e})")

# --- GELİŞMİŞ YORUM KAŞİFİ ---
st.markdown("---")
st.subheader("🕵️ Misafir Yorumu Kaşifi")

structured_json_yolu = "structured_comments.json"

if os.path.exists(structured_json_yolu):
    try:
        with open(structured_json_yolu, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
            df_comments = pd.DataFrame(raw_data)

        # Filtreleme Seçenekleri (Yan yana 2 kolon)
        col1, col2 = st.columns(2)
        with col1:
            kat_filtre = st.multiselect("Departman Seçin:", options=df_comments['departman'].unique(), default=df_comments['departman'].unique())
        with col2:
            duygu_filtre = st.multiselect("Duygu Durumu:", options=df_comments['duygu'].unique(), default=df_comments['duygu'].unique())

        # Veriyi Filtrele
        filtered_df = df_comments[
            (df_comments['departman'].isin(kat_filtre)) & 
            (df_comments['duygu'].isin(duygu_filtre))
        ]

        # Sonuçları Kartlar Şeklinde Göster
        st.write(f"🔍 Toplam {len(filtered_df)} kayıt listeleniyor.")
        
        for index, row in filtered_df.iterrows():
            with st.container():
                icon = "🟢" if row['duygu'] == "Olumlu" else "🔴"
                
                # HATALI KISIM DÜZELTİLDİ: Sadece unsafe_allow_html=True kaldı
                st.markdown(f"""
                <div style="border: 1px solid #555; border-radius: 8px; padding: 15px; margin-bottom: 12px; background-color: transparent;">
                    <strong style="color: #e0e0e0; font-size: 16px;">{icon} {row['departman']}</strong><br><br>
                    <span style="color: #cccccc; font-size: 14px; line-height: 1.5;">{row['yorum']}</span>
                </div>
                """, unsafe_allow_html=True)
                
    except Exception as e:
        # Hatayı ekrana da yazdıralım ki bir daha olursa tam nerede koptuğunu görelim
        st.error(f"Kartlar çizilirken bir hata oluştu: {e}")
else:
    st.warning("Henüz yapısal veri bulunamadı.")
