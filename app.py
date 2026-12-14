import streamlit as st
import subprocess
import os
import sys
import re
import json
from datetime import datetime
import plotly.express as px
import pandas as pd

st.set_page_config(page_title="Otel İtibar Analizi", page_icon="🏨", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUTS_ROOT = os.path.join(BASE_DIR, "outputs")
os.makedirs(OUTPUTS_ROOT, exist_ok=True)


def slugify_hotel(name: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = name.translate(tr_map).lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_") or "varsayilan_otel"


def discover_hotel_runs(root: str) -> dict:
    catalog = {}
    if not os.path.exists(root):
        return catalog

    for hotel_slug in sorted(os.listdir(root)):
        hotel_path = os.path.join(root, hotel_slug)
        if not os.path.isdir(hotel_path):
            continue

        runs = []
        for sub in sorted(os.listdir(hotel_path), reverse=True):
            sub_path = os.path.join(hotel_path, sub)
            if os.path.isdir(sub_path) and os.path.exists(os.path.join(sub_path, "final_report.txt")):
                runs.append((sub, sub_path))

        if os.path.exists(os.path.join(hotel_path, "final_report.txt")):
            runs.append(("Eski Kayıt", hotel_path))

        if runs:
            catalog[hotel_slug] = runs
    return catalog


def load_json_safe(path: str, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def create_pdf(text_content: str, title_hotel: str, report_date_str: str) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    def clean_md(s: str) -> str:
        s = re.sub(r"\$\$(.*?)\$\$", r"\1", s, flags=re.DOTALL)
        s = re.sub(r"\$([^$\n]+)\$", r"\1", s)
        s = s.replace("$", "")
        s = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]", "", s)
        s = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
        s = re.sub(r"\*(.*?)\*", r"\1", s)
        s = re.sub(r"`(.*?)`", r"\1", s)
        return s.strip()

    def get_font_path(filename: str) -> str:
        local_path = os.path.join(BASE_DIR, filename)
        if os.path.exists(local_path):
            return local_path
        return os.path.join(r"C:\Windows\Fonts", filename)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.add_font("ArialTR", "", get_font_path("arial.ttf"))
    pdf.add_font("ArialTR", "B", get_font_path("arialbd.ttf"))
    pdf.add_font("ArialTR", "I", get_font_path("ariali.ttf"))
    pdf.add_font("ArialTR", "BI", get_font_path("arialbi.ttf"))

    pdf.set_font("ArialTR", style="B", size=14)
    pdf.set_text_color(0, 51, 102)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        w=pdf.epw,
        h=8,
        text=f"YÖNETİM KURULU - {title_hotel.replace('_', ' ').upper()} İTİBAR RAPORU",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("ArialTR", style="I", size=9.5)
    pdf.set_text_color(90, 90, 90)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        w=pdf.epw,
        h=5.5,
        text=f"Oluşturulma Tarihi: {report_date_str}",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_draw_color(0, 51, 102)
    pdf.set_line_width(0.5)
    pdf.line(pdf.l_margin, pdf.get_y() + 2, pdf.w - pdf.r_margin, pdf.get_y() + 2)
    pdf.ln(7)

    def render_table(table_lines: list[str]):
        rows = []
        for raw_line in table_lines:
            stripped = raw_line.strip()
            if re.match(r"^\|?[\s:\-\|]+\|?$", stripped):
                continue
            cells = [clean_md(c) for c in stripped.strip("|").split("|")]
            if any(cells):
                rows.append(cells)
        if not rows:
            return

        col_count = max(len(r) for r in rows)
        normalized = [r + [""] * (col_count - len(r)) for r in rows]

        pdf.ln(2)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("ArialTR", size=8.5)
        pdf.set_text_color(30, 30, 30)

        try:
            with pdf.table(
                width=int(pdf.epw),
                line_height=5.0,
                padding=2,
                text_align="LEFT",
                headings_style=FontFace(
                    emphasis="BOLD",
                    color=(255, 255, 255),
                    fill_color=(0, 51, 102),
                ),
            ) as table:
                for row_data in normalized:
                    row = table.row()
                    for cell_text in row_data:
                        row.cell(cell_text)
        except Exception:
            for row_data in normalized:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(
                    w=pdf.epw,
                    h=5.5,
                    text=" | ".join(c for c in row_data if c),
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
        pdf.ln(3)

    lines = text_content.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        if line.startswith("|") and "|" in line[1:]:
            table_block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_block.append(lines[i])
                i += 1
            render_table(table_block)
            continue

        i += 1

        if not line:
            pdf.ln(2.5)
            continue

        if re.match(r"^[-_*]{3,}$", line):
            pdf.set_draw_color(180, 180, 180)
            pdf.set_line_width(0.2)
            pdf.line(pdf.l_margin, pdf.get_y() + 2, pdf.w - pdf.r_margin, pdf.get_y() + 2)
            pdf.ln(5)
            continue

        heading_match = re.match(r"^(#{1,4})\s+(.*)", line)
        if heading_match:
            level = len(heading_match.group(1))
            title_text = clean_md(heading_match.group(2))
            font_size = {1: 13, 2: 11.5, 3: 10.5, 4: 10}.get(level, 10)
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("ArialTR", style="B", size=font_size)
            pdf.set_text_color(0, 51, 102)
            pdf.multi_cell(w=pdf.epw, h=6.5, text=title_text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
            continue

        if line.startswith(">"):
            quote_text = clean_md(line.lstrip("> "))
            pdf.set_x(pdf.l_margin + 3)
            pdf.set_font("ArialTR", style="I", size=9.5)
            pdf.set_text_color(80, 80, 80)
            pdf.multi_cell(w=pdf.epw - 3, h=5.5, text=quote_text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
            continue

        bullet_match = re.match(r"^[-*•]\s+(.*)", line)
        if bullet_match:
            text_out = f"•  {clean_md(bullet_match.group(1))}"
            pdf.set_x(pdf.l_margin + 3)
            pdf.set_font("ArialTR", size=10)
            pdf.set_text_color(30, 30, 30)
            pdf.multi_cell(w=pdf.epw - 3, h=5.8, text=text_out, new_x="LMARGIN", new_y="NEXT")
            continue

        pdf.set_x(pdf.l_margin)
        pdf.set_font("ArialTR", size=10)
        pdf.set_text_color(30, 30, 30)
        pdf.multi_cell(w=pdf.epw, h=5.8, text=clean_md(line), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


# --- BAŞLIK ---
st.title("🏨 Yapay Zeka Destekli Otel İtibar Analizi")
st.markdown("Google Haritalar, TripAdvisor ve Şikayetvar verileriyle **Tam Hibrit (Pandas + Pydantic Aspect-Based LLM)** operasyonel analiz.")

# --- SOL MENÜ ---
st.sidebar.header("⚙️ Kontrol Paneli")
hotel_name = st.sidebar.text_input("Analiz Edilecek Otel:", value="Long Beach Alanya")
baslat_butonu = st.sidebar.button("🚀 Yeni Analizi Başlat", type="primary")

catalog = discover_hotel_runs(OUTPUTS_ROOT)
aktif_slug = slugify_hotel(hotel_name)

secili_otel = None
secili_tarih_etiketi = None
aktif_output_dir = None

if catalog:
    st.sidebar.markdown("---")
    st.sidebar.subheader("📂 Analiz Geçmişi")
    otel_listesi = list(catalog.keys())
    varsayilan_otel_idx = otel_listesi.index(aktif_slug) if aktif_slug in otel_listesi else 0
    secili_otel = st.sidebar.selectbox("Otel Seçin:", options=otel_listesi, index=varsayilan_otel_idx)

    tarih_secenekleri = catalog[secili_otel]
    etiketler = [t[0] for t in tarih_secenekleri]
    secili_tarih_etiketi = st.sidebar.selectbox("Analiz Tarihi:", options=etiketler, index=0)
    aktif_output_dir = dict(tarih_secenekleri)[secili_tarih_etiketi]

st.sidebar.markdown("---")
st.sidebar.info("Tüm sayılar ve yüzdeler **Pandas** tarafından hesaplanır; LLM yalnızca nitel temalar, olası hipotezler ve aksiyon maddeleri üretir.")

# --- ANALİZ TETİKLEME ---
if baslat_butonu:
    with st.status(f"'{hotel_name}' için canlı veriler toplanıyor ve tam hibrit analiz çalışıyor...", expanded=True) as status:
        script_path = os.path.join(BASE_DIR, "main.py")
        st.write("🔍 Google Haritalar, TripAdvisor (.com.tr/.com) ve Şikayetvar taranıyor...")
        st.write("🧠 8 kategorili Few-Shot ayrıştırma, KVKK maskeleme ve Pandas istatistik motoru çalışıyor...")

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        result = subprocess.run(
            [sys.executable, script_path, hotel_name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )

        if result.returncode == 0:
            status.update(label="✨ Analiz tamamlandı!", state="complete", expanded=False)
            st.rerun()
        else:
            status.update(label="❌ Analiz sırasında hata oluştu.", state="error", expanded=True)
            st.error("Hata Çıktısı:")
            st.code(result.stderr or result.stdout)

if not aktif_output_dir:
    st.warning("Henüz kayıtlı bir analiz bulunamadı. Sol menüden bir otel adı yazıp analizi başlatın.")
    st.stop()

# --- VERİLERİ YÜKLE ---
rapor_yolu = os.path.join(aktif_output_dir, "final_report.txt")
raw_comments = load_json_safe(os.path.join(aktif_output_dir, "structured_comments.json"), [])
action_plan_data = load_json_safe(os.path.join(aktif_output_dir, "action_plan.json"), [])
metadata = load_json_safe(os.path.join(aktif_output_dir, "metadata.json"), {})
dropped_data = load_json_safe(os.path.join(aktif_output_dir, "dropped_records.json"), [])
df_comments = pd.DataFrame(raw_comments) if raw_comments else pd.DataFrame()

# Üst KPI Şeridi
total_n = len(df_comments)
pos_n = int((df_comments["duygu"] == "Olumlu").sum()) if not df_comments.empty else 0
neg_n = int((df_comments["duygu"] == "Olumsuz").sum()) if not df_comments.empty else 0
pos_rate = round(pos_n / total_n * 100, 1) if total_n else 0.0
neg_rate = round(neg_n / total_n * 100, 1) if total_n else 0.0
rapor_tarih_etiket = metadata.get("analysis_date_tr") or datetime.now().strftime("%Y-%m-%d")

non_sik_df = (
    df_comments[df_comments["kaynak"] != "Şikayetvar"]
    if not df_comments.empty and "kaynak" in df_comments.columns
    else pd.DataFrame()
)
ns_tot = len(non_sik_df)
ns_neg = int((non_sik_df["duygu"] == "Olumsuz").sum()) if ns_tot else 0
ns_rate = round(ns_neg / ns_tot * 100, 1) if ns_tot else 0.0

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Net Görüş (N)", f"{total_n}")
m2.metric("Olumlu", f"{pos_n} (%{pos_rate})")
m3.metric("Olumsuz (Tümü)", f"{neg_n} (%{neg_rate})")
m4.metric("Olumsuz (hariç: Şikayetvar)", f"{ns_neg}/{ns_tot} (%{ns_rate})")
m5.metric("Rapor Tarihi", rapor_tarih_etiket)

if total_n < 30:
    st.warning(
        f"⚠️ Örneklem uyarısı: Mevcut analiz N={total_n} net kayıt ({neg_n} olumsuz) üzerinden yapılmıştır. "
        "N<30 örneklemlerde yüzdeleri ham kayıt adetleriyle birlikte değerlendirin."
    )

# Eksik kaynak uyarıları
if metadata.get("source_warnings"):
    st.info("📡 **Kaynak Durumu Uyarıları:** " + " | ".join(metadata["source_warnings"]))

# İzlenebilirlik + Huni Satırı
if metadata:
    um = metadata.get("used_models", {})
    fn = metadata.get("funnel", {})
    raw_sum = sum(metadata.get("raw_source_counts", {}).values())
    st.caption(
        f"🔧 İzlenebilirlik — Toplama: `{metadata.get('generated_at', '-')}` | "
        f"Huni: `{raw_sum} ham -> {fn.get('llm_extracted', '-')} ayrıştırılan -> "
        f"{fn.get('dropped_short', 0)} kısa / {fn.get('dropped_duplicate', 0)} tekrar elenen -> N={total_n}` | "
        f"Modeller: `{um.get('extraction', '-')}` / `{um.get('reporting', '-')}`"
    )

# --- SEKMELER ---
tab_rapor, tab_kasif, tab_trend, tab_rakip = st.tabs(
    ["📊 Rapor & Grafikler", "🕵️ Yorum Kaşifi", "📈 Zaman Trendi", "⚔️ Rakip Kıyaslama"]
)

# SEKME 1: RAPOR, PYDANTIC AKSİYON TABLOSU & GRAFİKLER
with tab_rapor:
    if os.path.exists(rapor_yolu):
        with open(rapor_yolu, "r", encoding="utf-8") as f:
            rapor_icerigi = f.read()

        # Ekranda Bölüm 4'ü kırık Markdown yerine yapısal st.dataframe ile bas
        if action_plan_data and "## 4. Öncelikli Aksiyon Planı" in rapor_icerigi:
            before_sec4 = rapor_icerigi.split("## 4. Öncelikli Aksiyon Planı")[0]
            st.markdown(before_sec4)
            st.markdown("## 4. Öncelikli Aksiyon Planı")
            st.dataframe(pd.DataFrame(action_plan_data), use_container_width=True, hide_index=True)
        else:
            st.markdown(rapor_icerigi)

        pdf_data = create_pdf(rapor_icerigi, secili_otel, rapor_tarih_etiket)
        st.download_button(
            label="📄 Yönetim Kurulu Raporunu İndir (PDF)",
            data=pdf_data,
            file_name=f"{secili_otel}_{secili_tarih_etiketi}_Rapor.pdf",
            mime="application/pdf",
            type="primary",
        )

    st.markdown("---")
    g1, g2 = st.columns(2)
    with g1:
        if not df_comments.empty and neg_n > 0:
            neg_counts = df_comments[df_comments["duygu"] == "Olumsuz"]["departman"].value_counts().reset_index()
            neg_counts.columns = ["Departman", "Adet"]
            fig_pie = px.pie(
                neg_counts,
                values="Adet",
                names="Departman",
                hole=0.45,
                title=f"Olumsuz Kayıtların Departman Dağılımı (n={neg_n})",
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig_pie.update_traces(
                textposition="inside",
                texttemplate="%{label}<br>%{value} kayıt (%{percent})",
            )
            st.plotly_chart(fig_pie, use_container_width=True)
        else:
            st.info("Grafik oluşturmak için yeterli olumsuz kayıt bulunamadı.")

    with g2:
        if not df_comments.empty and "kaynak" in df_comments.columns:
            kaynak_ozet = df_comments.groupby(["kaynak", "duygu"]).size().reset_index(name="Adet")
            fig_bar = px.bar(
                kaynak_ozet,
                x="kaynak",
                y="Adet",
                color="duygu",
                barmode="group",
                text_auto=True,
                title="Platform Bazlı Olumlu / Olumsuz Kayıt Sayısı",
                color_discrete_map={"Olumlu": "#2ecc71", "Olumsuz": "#e74c3c"},
            )
            st.plotly_chart(fig_bar, use_container_width=True)
            st.caption(
                "ℹ️ Not: Şikayetvar yalnızca şikayet odaklı bir platformdur; %100 olumsuz görünmesi platformun yapısal özelliğidir."
            )

# SEKME 2: YORUM KAŞİFİ (+ ELENEN KAYITLAR GÖZLEMİ)
with tab_kasif:
    if not df_comments.empty:
        c1, c2, c3 = st.columns(3)
        with c1:
            kat_filtre = st.multiselect(
                "Departman:",
                options=sorted(df_comments["departman"].unique()),
                default=sorted(df_comments["departman"].unique()),
            )
        with c2:
            duygu_filtre = st.multiselect(
                "Duygu Durumu:",
                options=df_comments["duygu"].unique(),
                default=df_comments["duygu"].unique(),
            )
        with c3:
            kaynak_opts = df_comments["kaynak"].unique() if "kaynak" in df_comments.columns else []
            kaynak_filtre = st.multiselect("Kaynak Platform:", options=kaynak_opts, default=kaynak_opts)

        filtered_df = df_comments[
            (df_comments["departman"].isin(kat_filtre))
            & (df_comments["duygu"].isin(duygu_filtre))
            & (df_comments["kaynak"].isin(kaynak_filtre))
        ]

        st.write(f"🔍 Toplam **{len(filtered_df)}** ayrıştırılmış görüş kaydı listeleniyor.")
        for _, row in filtered_df.iterrows():
            icon = "🟢" if row["duygu"] == "Olumlu" else "🔴"
            kaynak_etiket = row.get("kaynak", "Diğer")
            mutlak_ay = row.get("mutlak_ay") or row.get("tarih", "Belirtilmemiş")
            ham_tarih = row.get("ham_tarih", "")
            yaklasik_not = " ~yaklaşık" if row.get("tarih_yaklasik") else ""
            duzenlendi_not = " (düzenlendi)" if row.get("tarih_duzenlendi") else ""
            tarih_gosterim = (
                f"{mutlak_ay}{yaklasik_not} [{ham_tarih}]{duzenlendi_not}"
                if ham_tarih and ham_tarih != mutlak_ay
                else f"{mutlak_ay}{yaklasik_not}{duzenlendi_not}"
            )

            st.markdown(
                f"""
                <div style="border: 1px solid rgba(128, 128, 128, 0.35); border-radius: 8px; padding: 14px; margin-bottom: 10px; background-color: rgba(128, 128, 128, 0.05);">
                    <strong style="color: inherit; font-size: 15px;">{icon} {row['departman']}</strong>
                    <span style="float: right; font-size: 12px; opacity: 0.78;">📌 {kaynak_etiket} | 🗓️ {tarih_gosterim}</span><br><br>
                    <span style="color: inherit; font-size: 14px; line-height: 1.55; opacity: 0.92;">{row['yorum']}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if dropped_data:
            with st.expander(f"🧹 Filtre / Tekilleştirme ile Elenen Kayıtları İncele ({len(dropped_data)} kayıt)"):
                st.json(dropped_data)
    else:
        st.warning("Yapısal yorum verisi bulunamadı.")

# SEKME 3: ZAMAN TRENDİ (KATEGORİK ÇUBUK GRAFİK + YAKLAŞIK TARİH NOTU)
with tab_trend:
    st.subheader("📊 Aylık Görüş Dağılımı (Gözlemsel)")
    if not df_comments.empty and "mutlak_ay" in df_comments.columns:
        valid_dates = df_comments[df_comments["mutlak_ay"].str.match(r"^20\d{2}-\d{2}$", na=False)].copy()
        if not valid_dates.empty:
            trend_df = (
                valid_dates.groupby(["mutlak_ay", "duygu"])
                .size()
                .reset_index(name="Adet")
                .sort_values("mutlak_ay")
            )
            fig_trend = px.bar(
                trend_df,
                x="mutlak_ay",
                y="Adet",
                color="duygu",
                barmode="group",
                text_auto=True,
                title="Aylara Göre Görüş Sayısı (Gözlemsel Dağılım)",
                labels={"mutlak_ay": "Ay (YYYY-AA)", "Adet": "Görüş Sayısı", "duygu": "Duygu"},
                color_discrete_map={"Olumlu": "#2ecc71", "Olumsuz": "#e74c3c"},
            )
            fig_trend.update_xaxes(type="category", categoryorder="category ascending")
            st.plotly_chart(fig_trend, use_container_width=True)

            monthly_totals = valid_dates.groupby("mutlak_ay").size()
            min_monthly = int(monthly_totals.min())
            low_months = [f"{m} (n={c})" for m, c in monthly_totals.items() if c < 10]
            if min_monthly < 10:
                st.warning(
                    f"⚠️ Düşük aylık örneklem: {', '.join(low_months)}. "
                    "Bu grafik istatistiksel bir trend değil, örneklem içi gözlemsel dağılımdır."
                )

            yaklasik_sayisi = int(valid_dates.get("tarih_yaklasik", pd.Series([True] * len(valid_dates))).sum())
            st.info(
                f"⚠️ **Tarih Hassasiyeti Notu:** Tarihler yaklaşıktır (±1 ay belirsizlik taşır). "
                f"Belirlenebilen {len(valid_dates)}/{len(df_comments)} kaydın {yaklasik_sayisi} adedi "
                "göreli ifadelerden analiz tarihine göre geriye hesaplanmıştır."
            )
        else:
            st.info("Bu analizde mutlak aya çevrilebilen tarihli yorum bulunamadı.")
    else:
        st.info("Zaman trendi için yeni sürümle analiz çalıştırın.")

# SEKME 4: RAKİP KIYASLAMA (ÇİFT METRİK + PLATFORM KONTROLÜ + N UYARISI)
with tab_rakip:
    st.subheader("⚔️ İki Otelin Departman Bazlı Karşılaştırması")
    tum_oteller = list(catalog.keys())
    if len(tum_oteller) < 2:
        st.info(
            "Rakip kıyaslama için en az 2 farklı otel analiz edilmelidir. "
            "Sol menüden ikinci bir otel ekleyip analiz başlattığınızda bu sekme aktif olur."
        )
    else:
        rk1, rk2, rk3 = st.columns([2, 2, 2])
        with rk1:
            otel_a = st.selectbox("1. Otel:", options=tum_oteller, index=0, key="rakip_a")
        with rk2:
            otel_b = st.selectbox("2. Otel:", options=tum_oteller, index=1, key="rakip_b")
        with rk3:
            kaynak_modu = st.radio(
                "Kaynak Kapsamı:",
                options=["Sadece Google Haritalar (Yanlılık Kontrolü)", "Tüm Kaynaklar"],
                index=0,
            )

        dir_a = catalog[otel_a][0][1]
        dir_b = catalog[otel_b][0][1]
        df_a = pd.DataFrame(load_json_safe(os.path.join(dir_a, "structured_comments.json"), []))
        df_b = pd.DataFrame(load_json_safe(os.path.join(dir_b, "structured_comments.json"), []))

        if kaynak_modu.startswith("Sadece Google"):
            if not df_a.empty and "kaynak" in df_a.columns:
                df_a = df_a[df_a["kaynak"] == "Google Haritalar"]
            if not df_b.empty and "kaynak" in df_b.columns:
                df_b = df_b[df_b["kaynak"] == "Google Haritalar"]

        n_a, n_b = len(df_a), len(df_b)
        min_n, max_n = min(n_a, n_b), max(n_a, n_b)
        if min_n < 30 or (min_n > 0 and (max_n / min_n) >= 1.5):
            st.warning(
                f"⚠️ **Örneklem Dengesizliği Uyarısı:** `{otel_a}` (N={n_a}) ile `{otel_b}` (N={n_b}) "
                "örneklem büyüklükleri farklı veya 30'un altındadır. Küçük örneklemlerde tek bir kayıt oranı ciddi ölçüde değiştirebilir."
            )

        # Genel + Kaynak Dağılımı Özeti
        summary_rows = []
        within_rows = []
        share_rows = []

        for label, dfa in [(otel_a, df_a), (otel_b, df_b)]:
            if dfa.empty:
                continue
            neg_sub = dfa[dfa["duygu"] == "Olumsuz"]
            sikayetvar_pay = (
                round((dfa["kaynak"] == "Şikayetvar").mean() * 100, 1) if "kaynak" in dfa.columns else 0.0
            )
            summary_rows.append(
                {
                    "Otel": label,
                    "Toplam Görüş (N)": len(dfa),
                    "Olumlu (%)": round((dfa["duygu"] == "Olumlu").mean() * 100, 1),
                    "Olumsuz (%)": round((dfa["duygu"] == "Olumsuz").mean() * 100, 1),
                    "Şikayetvar Payı (%)": sikayetvar_pay,
                }
            )

            # 1) Departman içi olumsuz oran: departmandaki olumsuz / departmandaki toplam
            for dept, grp in dfa.groupby("departman"):
                d_tot = len(grp)
                d_neg = int((grp["duygu"] == "Olumsuz").sum())
                within_rate = round(d_neg / d_tot * 100, 1) if d_tot else 0.0
                within_rows.append(
                    {
                        "Otel": label,
                        "Departman": dept,
                        "Departman İçi Olumsuz Oran (%)": within_rate,
                        "Etiket": f"%{within_rate} ({d_neg}/{d_tot})",
                    }
                )

            # 2) Olumsuzlar içindeki pay
            if not neg_sub.empty:
                neg_total = len(neg_sub)
                for dept, cnt in neg_sub["departman"].value_counts().items():
                    pct = round(cnt / neg_total * 100, 1)
                    share_rows.append(
                        {
                            "Otel": label,
                            "Departman": dept,
                            "Olumsuzlar İçindeki Pay (%)": pct,
                            "Etiket": f"%{pct} ({cnt})",
                        }
                    )

        if summary_rows:
            st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        c_left, c_right = st.columns(2)
        with c_left:
            if within_rows:
                fig_within = px.bar(
                    pd.DataFrame(within_rows),
                    x="Departman",
                    y="Departman İçi Olumsuz Oran (%)",
                    color="Otel",
                    barmode="group",
                    text="Etiket",
                    title="Departman İçi Olumsuz Oran (Olumsuz / Departman Toplamı)",
                )
                fig_within.update_traces(textposition="outside")
                fig_within.update_yaxes(range=[0, 115])
                st.plotly_chart(fig_within, use_container_width=True)

        with c_right:
            if share_rows:
                fig_share = px.bar(
                    pd.DataFrame(share_rows),
                    x="Departman",
                    y="Olumsuzlar İçindeki Pay (%)",
                    color="Otel",
                    barmode="group",
                    text="Etiket",
                    title="Şikayet Yoğunlaşma Payı (Departman Olumsuz / Toplam Olumsuz)",
                )
                fig_share.update_traces(textposition="outside")
                fig_share.update_yaxes(range=[0, 115])
                st.plotly_chart(fig_share, use_container_width=True)