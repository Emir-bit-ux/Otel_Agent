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

    # --- NÜKLEER ÇÖZÜM: %100 GARANTİLİ PDF MOTORU ---
    def create_pdf(text_content):
        from fpdf import FPDF
        import markdown
        import urllib.request
        import os
        
        # 1. Fontları İnternetten (Google'dan) Canlı Olarak İndir
        font_reg = "Roboto-Regular.ttf"
        font_bold = "Roboto-Bold.ttf"
        
        # Eğer font sunucuda yoksa anında indir (Sadece saniyeler sürer)
        if not os.path.exists(font_reg):
            urllib.request.urlretrieve("https://github.com/google/fonts/raw/main/ofl/roboto/Roboto-Regular.ttf", font_reg)
        if not os.path.exists(font_bold):
            urllib.request.urlretrieve("https://github.com/google/fonts/raw/main/ofl/roboto/Roboto-Bold.ttf", font_bold)

        # 2. PDF Motorunu Başlat ve İndirilen Yeni Fontları Tanıt
        pdf = FPDF()
        pdf.add_page()
        
        pdf.add_font("Roboto", style="", fname=font_reg)
        pdf.add_font("Roboto", style="B", fname=font_bold)
        
        # 3. Kurumsal Başlık Tasarımı (Artık Roboto Fontuyla)
        pdf.set_font("Roboto", style="B", size=16)
        pdf.set_text_color(0, 51, 102)
        pdf.cell(0, 10, txt="YÖNETİM KURULU - OTEL İTİBAR RAPORU", ln=True, align='C')
        
        # Başlığın Altına Çizgi
        pdf.set_draw_color(0, 51, 102)
        pdf.set_line_width(0.5)
        pdf.line(10, 22, 200, 22) 
        pdf.ln(10)
        
        # 4. Metni HTML'e Çevir ve PDF'e Bas
        pdf.set_font("Roboto", size=11)
        pdf.set_text_color(30, 30, 30)
        
        html_content = markdown.markdown(text_content, extensions=['tables'])
        
        # Tüm metnin fontunu Roboto yap
        html_content = f"<font face='Roboto'>{html_content}</font>"
        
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
