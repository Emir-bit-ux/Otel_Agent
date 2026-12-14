import os
import sys
import re
import math
import time
import json
import hashlib
import requests
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Literal, Tuple
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from crewai import Agent, Task, Crew, Process, LLM
from firecrawl import FirecrawlApp

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LABELING_GUIDE_PATH = os.path.join(BASE_DIR, "LABELING_GUIDE.md")

TR_MONTHS = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
    7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık",
}
TR_MONTH_MAP = {name.lower(): num for num, name in TR_MONTHS.items()}

# --- SABİT 8 KATEGORİ VE ÖNCELİK SKORLARI ---
SABIT_DEPARTMANLAR = [
    "Temizlik",
    "Yemek",
    "Personel",
    "Hizmet/Operasyon",
    "Konfor",
    "Tesis & Eğlence",
    "Konum",
    "Fiyat/Değer",
]
ONCELIK_SKORU = {
    "Yüksek": 4,
    "Orta": 3,
    "Düşük": 2,
    "İzleme (n<5)": 1,
}

# Dar ve spesifik bot/engel duvarı kalıpları ("robot" gibi geniş kelimeler hariç)
BOT_WALL_PATTERNS = (
    "verify you are human",
    "are you a human",
    "please verify you are not a robot",
    "attention required! | cloudflare",
    "just a moment...",
    "datadome",
    "captcha-delivery",
    "access to this page has been denied",
    "enable javascript and cookies to continue",
    "pardon our interruption",
)

DepartmanTipi = Literal[
    "Temizlik",
    "Yemek",
    "Personel",
    "Hizmet/Operasyon",
    "Konfor",
    "Tesis & Eğlence",
    "Konum",
    "Fiyat/Değer",
]
DuyguTipi = Literal["Olumlu", "Olumsuz"]
KaynakTipi = Literal["Google Haritalar", "TripAdvisor", "Şikayetvar", "Diğer"]


class YorumKaydi(BaseModel):
    kaynak_yorum_id: str = Field(
        description="Ham verideki [ID: ...] etiketi (ör. 'a1b2c3d4e5'). Eşleşmiyorsa 'YOK' yaz."
    )
    yorum: str = Field(
        description="Misafirin bu tek konudaki somut görüş kesiti. Boş giriş cümlelerini alma."
    )
    departman: DepartmanTipi = Field(description="Kılavuzdaki sabit 8 departmandan biri.")
    duygu: DuyguTipi = Field(description="Olumlu veya Olumsuz.")
    kaynak: KaynakTipi = Field(description="Yorumun alındığı platform.")
    tarih: str = Field(description="Varsa yorum tarihi, yoksa 'Belirtilmemiş'.")
    puan: str = Field(description="Varsa 1-5 arası puan, yoksa 'Belirtilmemiş'.")


class YorumListesi(BaseModel):
    kayitlar: List[YorumKaydi]


class DepartmanBulgu(BaseModel):
    departman: DepartmanTipi = Field(description="İncelenen sabit departman adı.")
    olumlu_temalar: str = Field(description="Sayı/yüzde içermeyen olumlu tema özeti.")
    olumsuz_beyanlar: str = Field(
        description="Sayı/yüzde içermeyen olumsuz misafir beyanları özeti. Ciddi/tekil şikayetleri 'misafir beyanı/iddiası' olarak ifade et."
    )
    olasi_nedenler_hipotez: str = Field(
        description="Yorumlarda geçen nedenler; çıkarım yapılıyorsa başına 'Olası hipotez:' yaz. Sayı/yüzde yazma."
    )


class AksiyonOgesi(BaseModel):
    departman: DepartmanTipi = Field(description="Sorunun ait olduğu sabit departman.")
    tespit_edilen_sorun: str = Field(description="Kayıtlara dayalı somut sorun başlığı (sayı/yüzde yazma).")
    sorumlu_birim: str = Field(description="Sorumlu operasyon birimi.")
    onerilen_aksiyon: str = Field(description="Uygulanabilir somut aksiyon (etki yüzdesi uydurma).")


class RaporNitelCikti(BaseModel):
    yonetici_ozeti_nitel: str = Field(
        description="Sayı, tarih veya yüzde içermeyen 2-3 cümlelik nitel genel özet."
    )
    departman_bulgulari: List[DepartmanBulgu]
    aksiyon_plani: List[AksiyonOgesi]


# --- YARDIMCI FONKSİYONLAR ---
def get_required_env(var_name: str) -> str:
    value = os.getenv(var_name)
    if not value:
        raise RuntimeError(f"Eksik ortam değişkeni: {var_name}")
    return value


def load_labeling_guide() -> str:
    if os.path.exists(LABELING_GUIDE_PATH):
        with open(LABELING_GUIDE_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    return (
        "Sabit 8 departman: Temizlik, Yemek, Personel, Hizmet/Operasyon, Konfor, "
        "Tesis & Eğlence, Konum, Fiyat/Değer. Çok yönlü yorumları atomik kayıtlara böl."
    )


def format_tr_date(dt: datetime) -> str:
    return f"{dt.day} {TR_MONTHS[dt.month]} {dt.year}"


def slugify_hotel(name: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = name.translate(tr_map).lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_") or "varsayilan_otel"


def norm_whitespace(text: str) -> str:
    return " ".join(str(text).lower().split())


def make_text_hash(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜİ", "cgiosucgiosui")
    norm = text.translate(tr_map).lower()
    norm = re.sub(r"[^\w\s]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return hashlib.md5(norm.encode("utf-8")).hexdigest()[:10]


def anonymize_pii(text: str) -> str:
    text = re.sub(r"[\w\.-]+@[\w\.-]+\.\w+", "[E-POSTA GİZLENDİ]", text)
    text = re.sub(
        r"(?:\+?90|0)?\s*\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}",
        "[TELEFON GİZLENDİ]",
        text,
    )
    text = re.sub(r"\b[1-9]\d{10}\b", "[NUMARA GİZLENDİ]", text)
    text = re.sub(r"(?<!\w)@[A-Za-z0-9_.]{3,}", "[KULLANICI GİZLENDİ]", text)
    return text.strip()


def strip_latex_artifacts(text: str) -> str:
    text = re.sub(r"\$\$(.*?)\$\$", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"\$([^$\n]+)\$", r"\1", text)
    return text.replace("$", "")


def wilson_lower_bound(k: int, n: int, z: float = 1.96) -> float:
    """Olumsuz oran için %95 Wilson alt sınırı (0-100 ölçeğinde)."""
    if n <= 0:
        return 0.0
    p = k / n
    denom = 1.0 + (z * z) / n
    center = p + (z * z) / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)
    return round(max(0.0, (center - margin) / denom) * 100.0, 1)


def compute_priority_tier(d_neg: int, d_tot: int) -> Tuple[str, float]:
    """
    Mutlak sayı yerine n<5 eşiği + Wilson %95 alt sınırı ile ölçeklenebilir öncelik belirler.
    """
    w_lb = wilson_lower_bound(d_neg, d_tot)
    if d_tot < 5:
        return "İzleme (n<5)", w_lb
    if d_neg <= 0:
        return "Düşük", w_lb
    if w_lb >= 35.0:
        return "Yüksek", w_lb
    if w_lb >= 15.0:
        return "Orta", w_lb
    return "Düşük", w_lb


def truncate_on_boundary(text: str, limit: int) -> str:
    """Metni yorum ortasından kesmez; limit içindeki son '\\n\\n' (veya '\\n') sınırından böler."""
    if len(text) <= limit:
        return text
    chunk = text[:limit]
    para_cut = chunk.rfind("\n\n")
    if para_cut >= int(limit * 0.4):
        return chunk[:para_cut].rstrip()
    line_cut = chunk.rfind("\n")
    if line_cut >= int(limit * 0.4):
        return chunk[:line_cut].rstrip()
    return chunk.rstrip()


def is_valid_scraped_text(md_text: str) -> Tuple[bool, str]:
    """
    Tüm metni tarayarak gerçek içerik ile bot/engel duvarını ayırır.
    Çerez/engel metni sonrasında bol gerçek içerik varsa sayfayı korur.
    """
    if not md_text:
        return False, "too_short"
    lower_full = md_text.lower()
    matched = [pat for pat in BOT_WALL_PATTERNS if pat in lower_full]
    if matched:
        # Engel kalıbı geçiyor ama sayfa çok uzunsa (çerez duvarı + gerçek içerik) gerçek satır yoğunluğuna bak
        if len(md_text) > 4500:
            long_lines = [ln for ln in md_text.splitlines() if len(ln.strip()) >= 80]
            if len(long_lines) >= 8:
                return True, "ok_with_banner"
        return False, f"bot_wall:{matched[0]}"
    if len(md_text.strip()) < 220:
        return False, "too_short"
    return True, "ok"


def subtract_months(ref: datetime, months: int) -> datetime:
    total_months = ref.year * 12 + (ref.month - 1) - months
    year, month_idx = divmod(total_months, 12)
    return datetime(year, month_idx + 1, min(ref.day, 28))


def normalize_relative_date(date_str: str, ref_date: datetime) -> Tuple[str, bool, bool]:
    if not date_str or str(date_str).strip().lower() in ("belirtilmemiş", "none", "null", ""):
        return "Belirtilmemiş", False, False

    raw = str(date_str).strip()
    lower = raw.lower()
    duzenlendi = ("düzenlendi" in lower) or ("edited" in lower)

    iso_match = re.search(r"(20\d{2})[-/.](\d{1,2})", lower)
    if iso_match:
        y, m = int(iso_match.group(1)), int(iso_match.group(2))
        if 1 <= m <= 12:
            return f"{y:04d}-{m:02d}", duzenlendi, False

    tr_full = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})", lower)
    if tr_full:
        m, y = int(tr_full.group(2)), int(tr_full.group(3))
        if 1 <= m <= 12:
            return f"{y:04d}-{m:02d}", duzenlendi, False

    for m_name, m_num in TR_MONTH_MAP.items():
        if m_name in lower:
            year_m = re.search(r"(20\d{2})", lower)
            y = int(year_m.group(1)) if year_m else ref_date.year
            return f"{y:04d}-{m_num:02d}", duzenlendi, False

    rel_match = re.search(
        r"(\d+|bir|a|an)\s*(yıl|sene|year|years|ay|month|months|hafta|week|weeks|gün|day|days)\s*(önce|ago)",
        lower,
    )
    if rel_match:
        qty_raw, unit = rel_match.group(1), rel_match.group(2)
        qty = 1 if qty_raw in ("bir", "a", "an") else int(qty_raw)
        if unit in ("yıl", "sene|year", "year", "years"):
            dt = subtract_months(ref_date, qty * 12)
        elif unit in ("ay", "month", "months"):
            dt = subtract_months(ref_date, qty)
        elif unit in ("hafta", "week", "weeks"):
            dt = ref_date - timedelta(days=qty * 7)
        else:
            dt = ref_date - timedelta(days=qty)
        return f"{dt.year:04d}-{dt.month:02d}", duzenlendi, True

    if any(k in lower for k in ("dün", "yesterday", "bugün", "today")):
        return f"{ref_date.year:04d}-{ref_date.month:02d}", duzenlendi, True

    return "Belirtilmemiş", duzenlendi, False


# --- SAF PYTHON VERİ TOPLAYICI (BÜTÇELİ + ID ETİKETLİ + BOT LOGLU) ---
def collect_all_reviews(target_hotel: str, output_dir: str, serper_key: str) -> Tuple[str, dict, dict, dict, List[str]]:
    headers = {"X-API-KEY": serper_key, "Content-Type": "application/json"}
    source_warnings = []
    raw_source_counts = {"Google Haritalar": 0, "Şikayetvar": 0, "TripAdvisor": 0}
    blocks_by_source = {"Google Haritalar": [], "Şikayetvar": [], "TripAdvisor": []}
    raw_reviews_index = {}
    scrape_telemetry = {"bot_wall_filtered_count": 0, "bot_wall_filtered_urls": []}

    # 1. GOOGLE HARİTALAR
    target_cid = "8099537008884918685" if "long beach" in target_hotel.lower() else None
    if not target_cid:
        try:
            place_resp = requests.post(
                "https://google.serper.dev/places",
                headers=headers,
                json={"q": target_hotel, "gl": "tr", "hl": "tr"},
                timeout=10,
            ).json()
            places = place_resp.get("places", [])
            if places:
                target_cid = places[0].get("cid")
        except Exception as e:
            source_warnings.append(f"Google Haritalar: CID bulunamadı ({e})")

    if target_cid:
        try:
            rev_resp = requests.post(
                "https://google.serper.dev/reviews",
                headers=headers,
                json={"cid": target_cid, "gl": "tr", "hl": "tr"},
                timeout=15,
            ).json()
            reviews = rev_resp.get("reviews", [])
            for r in reviews[:30]:
                text = (r.get("snippet") or r.get("text") or "").replace("\n", " ").strip()
                if not text:
                    continue
                clean_raw = anonymize_pii(text[:600])
                rid = make_text_hash(clean_raw)
                rating = str(r.get("rating", "Belirtilmemiş"))
                date_str = str(r.get("date", "Belirtilmemiş"))

                raw_source_counts["Google Haritalar"] += 1
                raw_reviews_index[rid] = {
                    "kaynak_yorum_id": rid,
                    "kaynak": "Google Haritalar",
                    "tarih": date_str,
                    "puan": rating,
                    "ham_metin": clean_raw,
                }
                blocks_by_source["Google Haritalar"].append(
                    f"[ID: {rid} | Kaynak: Google Haritalar | Puan: {rating} | Tarih: {date_str}]\n{clean_raw}"
                )
            if raw_source_counts["Google Haritalar"] == 0:
                source_warnings.append("Google Haritalar: veri alınamadı (boş liste).")
        except Exception as e:
            source_warnings.append(f"Google Haritalar: veri alınamadı ({e})")
    else:
        source_warnings.append("Google Haritalar: otel CID eşleşmesi bulunamadı.")

    # 2. ŞİKAYETVAR VE TRIPADVISOR + FİRECRAWL V2
    firecrawl_key = os.environ.get("FIRECRAWL_API_KEY")
    fc_app = FirecrawlApp(api_key=firecrawl_key) if firecrawl_key else None

    search_configs = [
        (
            "Şikayetvar",
            [
                f"{target_hotel} şikayet site:sikayetvar.com",
                f"{target_hotel} site:sikayetvar.com",
            ],
        ),
        (
            "TripAdvisor",
            [
                f"{target_hotel} site:tripadvisor.com.tr/Hotel_Review",
                f"{target_hotel} site:tripadvisor.com.tr/ShowUserReviews",
                f"{target_hotel} (site:tripadvisor.com.tr OR site:tripadvisor.com)",
            ],
        ),
    ]

    for kaynak_adi, query_list in search_configs:
        organics = []
        last_err = None
        for q in query_list:
            try:
                resp = requests.post(
                    "https://google.serper.dev/search",
                    headers=headers,
                    json={"q": q, "gl": "tr", "hl": "tr", "num": 8},
                    timeout=12,
                ).json()
                organics = resp.get("organic", [])
                if organics:
                    break
            except Exception as e:
                last_err = e

        if not organics:
            detail = f" ({last_err})" if last_err else " (arama sonucu boş)"
            source_warnings.append(f"{kaynak_adi}: veri alınamadı{detail}.")
            continue

        for idx, item in enumerate(organics[:6], 1):
            title = (item.get("title") or "").strip()
            link = (item.get("link") or "").strip()
            snippet = (item.get("snippet") or "").strip()
            date_info = str(item.get("date") or "Belirtilmemiş")

            base_text = anonymize_pii(f"{title} — {snippet}".strip(" —"))
            rid = make_text_hash(base_text)
            raw_source_counts[kaynak_adi] += 1

            entry_parts = [f"[ID: {rid} | Kaynak: {kaynak_adi} | Tarih: {date_info}]\n{base_text}"]
            full_text = base_text

            if fc_app and link and idx <= 2:
                try:
                    scraped = fc_app.scrape(link, formats=["markdown"])
                    md_text = scraped.markdown if hasattr(scraped, "markdown") else scraped.get("markdown", "")
                    is_ok, reason = is_valid_scraped_text(md_text)
                    if is_ok:
                        clean_md = anonymize_pii(truncate_on_boundary(md_text, 2200))
                        entry_parts.append(f"[Derin İçerik]:\n{clean_md}")
                        full_text = f"{base_text}\n{clean_md}"
                    else:
                        scrape_telemetry["bot_wall_filtered_count"] += 1
                        scrape_telemetry["bot_wall_filtered_urls"].append({"url": link, "reason": reason})
                except Exception as e:
                    scrape_telemetry["bot_wall_filtered_count"] += 1
                    scrape_telemetry["bot_wall_filtered_urls"].append({"url": link, "reason": f"scrape_err:{str(e)[:80]}"})

            raw_reviews_index[rid] = {
                "kaynak_yorum_id": rid,
                "kaynak": kaynak_adi,
                "tarih": date_info,
                "puan": "Belirtilmemiş",
                "ham_metin": full_text[:1500],
            }
            blocks_by_source[kaynak_adi].append("\n".join(entry_parts))

    # Platform başına bütçeyi '\n\n' sınırından uygula (TripAdvisor kesilmez)
    source_budgets = {
        "Google Haritalar": 8500,
        "Şikayetvar": 5000,
        "TripAdvisor": 5000,
    }
    final_sections = []
    source_char_counts = {}
    for src_name, items in blocks_by_source.items():
        if not items:
            source_char_counts[src_name] = 0
            continue
        joined = f"=== {src_name.upper()} VERİLERİ ===\n\n" + "\n\n".join(items)
        trimmed = truncate_on_boundary(joined, source_budgets[src_name])
        source_char_counts[src_name] = len(trimmed)
        final_sections.append(trimmed)

    ham_veri = "\n\n".join(final_sections)
    with open(os.path.join(output_dir, "kanitlar.txt"), "w", encoding="utf-8") as f:
        f.write(ham_veri)

    with open(os.path.join(output_dir, "raw_reviews.json"), "w", encoding="utf-8") as f:
        json.dump(list(raw_reviews_index.values()), f, ensure_ascii=False, indent=2)

    scrape_telemetry["source_char_counts"] = source_char_counts
    return ham_veri, raw_reviews_index, raw_source_counts, scrape_telemetry, source_warnings


# --- DETERMINİSTİK PANDAS ANALİZ MOTORU ---
def compute_pandas_analytics(
    raw_records: List[dict],
    raw_reviews_index: dict,
    output_dir: str,
    ref_date: datetime,
) -> dict:
    seen_hashes = set()
    cleaned_records = []
    dropped_records = []
    dropped_short = 0
    dropped_duplicate = 0

    for rec in raw_records:
        yorum = anonymize_pii(strip_latex_artifacts(str(rec.get("yorum", ""))))
        if len(yorum) < 18:
            dropped_short += 1
            dropped_records.append({"sebep": "kisa_metin", "ham_kayit": rec})
            continue

        departman = rec.get("departman", "Hizmet/Operasyon")
        if departman not in SABIT_DEPARTMANLAR:
            departman = "Hizmet/Operasyon"

        duygu = rec.get("duygu", "Olumsuz")
        if duygu not in ("Olumlu", "Olumsuz"):
            duygu = "Olumsuz"

        # Orijinal yorum metnini ve metin-hash tabanlı kaynak_yorum_id'yi bağla
        parent_id = str(rec.get("kaynak_yorum_id", "")).strip()
        parent_obj = raw_reviews_index.get(parent_id)
        if parent_obj:
            kaynak_yorum = parent_obj["ham_metin"]
            kaynak = parent_obj["kaynak"]
            ham_tarih = parent_obj["tarih"] if str(rec.get("tarih", "")).strip() in ("", "Belirtilmemiş") else str(rec.get("tarih"))
            puan = parent_obj["puan"] if str(rec.get("puan", "")).strip() in ("", "Belirtilmemiş") else str(rec.get("puan"))
        else:
            kaynak_yorum = yorum
            kaynak = rec.get("kaynak", "Diğer")
            ham_tarih = str(rec.get("tarih") or "Belirtilmemiş").strip()
            puan = str(rec.get("puan") or "Belirtilmemiş").strip()

        kaynak_yorum_id = make_text_hash(kaynak_yorum)
        mutlak_ay, tarih_duzenlendi, yaklasik_mi = normalize_relative_date(ham_tarih, ref_date)

        # Aynı orijinal yorum + aynı departman + aynı duygu tekrarlarını tekilleştir
        rec_hash = make_text_hash(f"{kaynak_yorum_id}|{departman}|{duygu}|{yorum[:60]}")
        if rec_hash in seen_hashes:
            dropped_duplicate += 1
            dropped_records.append({"sebep": "tekillestirme_tekrar", "ham_kayit": rec})
            continue
        seen_hashes.add(rec_hash)

        cleaned_records.append(
            {
                "yorum_id": rec_hash,
                "kaynak_yorum_id": kaynak_yorum_id,
                "kaynak_yorum": kaynak_yorum,
                "yorum": yorum,
                "departman": departman,
                "duygu": duygu,
                "kaynak": kaynak,
                "ham_tarih": ham_tarih,
                "mutlak_ay": mutlak_ay,
                "tarih_duzenlendi": tarih_duzenlendi,
                "tarih_yaklasik": yaklasik_mi,
                "puan": puan,
            }
        )

    with open(os.path.join(output_dir, "structured_comments.json"), "w", encoding="utf-8") as f:
        json.dump(cleaned_records, f, ensure_ascii=False, indent=2)

    with open(os.path.join(output_dir, "dropped_records.json"), "w", encoding="utf-8") as f:
        json.dump(dropped_records, f, ensure_ascii=False, indent=2)

    df = pd.DataFrame(cleaned_records)
    unique_reviews = int(df["kaynak_yorum_id"].nunique()) if not df.empty else 0

    funnel = {
        "llm_extracted": len(raw_records),
        "dropped_short": dropped_short,
        "dropped_duplicate": dropped_duplicate,
        "unique_source_reviews": unique_reviews,
        "final_n_aspects": len(cleaned_records),
    }

    if df.empty:
        with open(os.path.join(output_dir, "chart_data.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
        return {
            "total": 0,
            "unique_reviews": 0,
            "positive": 0,
            "negative": 0,
            "pos_pct": 0.0,
            "neg_pct": 0.0,
            "non_sik_total": 0,
            "non_sik_neg": 0,
            "non_sik_neg_pct": 0.0,
            "source_counts": {},
            "dept_breakdown": {},
            "neg_dept_counts": {},
            "neg_dept_pcts": {},
            "cleaned_records": [],
            "funnel": funnel,
        }

    total = len(df)
    neg_df = df[df["duygu"] == "Olumsuz"]
    pos_count = int((df["duygu"] == "Olumlu").sum())
    neg_count = int(len(neg_df))
    pos_pct = round(pos_count / total * 100, 1)
    neg_pct = round(neg_count / total * 100, 1)

    non_sik_df = df[df["kaynak"] != "Şikayetvar"]
    non_sik_total = int(len(non_sik_df))
    non_sik_neg = int((non_sik_df["duygu"] == "Olumsuz").sum()) if non_sik_total > 0 else 0
    non_sik_neg_pct = round(non_sik_neg / non_sik_total * 100, 1) if non_sik_total > 0 else 0.0

    source_counts = df["kaynak"].value_counts().to_dict()

    dept_breakdown = {}
    for dept in SABIT_DEPARTMANLAR:
        sub = df[df["departman"] == dept]
        if sub.empty:
            continue
        d_tot = int(len(sub))
        d_pos = int((sub["duygu"] == "Olumlu").sum())
        d_neg = int((sub["duygu"] == "Olumsuz").sum())
        within_neg_rate = round(d_neg / d_tot * 100, 1)
        share_of_neg = round(d_neg / neg_count * 100, 1) if neg_count > 0 else 0.0
        oncelik, w_lb = compute_priority_tier(d_neg, d_tot)
        dept_breakdown[dept] = {
            "toplam": d_tot,
            "olumlu": d_pos,
            "olumsuz": d_neg,
            "departman_ici_olumsuz_oran": within_neg_rate,
            "wilson_alt_sinir": w_lb,
            "oncelik": oncelik,
            "oncelik_skoru": ONCELIK_SKORU[oncelik],
            "olumsuzlar_icindeki_pay": share_of_neg,
        }

    neg_dept_counts = {
        d: v["olumsuz"]
        for d, v in sorted(dept_breakdown.items(), key=lambda kv: (kv[1]["oncelik_skoru"], kv[1]["wilson_alt_sinir"], kv[1]["olumsuz"]), reverse=True)
        if v["olumsuz"] > 0
    }
    neg_dept_pcts = {d: dept_breakdown[d]["olumsuzlar_icindeki_pay"] for d in neg_dept_counts}

    with open(os.path.join(output_dir, "chart_data.json"), "w", encoding="utf-8") as f:
        json.dump(neg_dept_pcts, f, ensure_ascii=False, indent=2)

    return {
        "total": total,
        "unique_reviews": unique_reviews,
        "positive": pos_count,
        "negative": neg_count,
        "pos_pct": pos_pct,
        "neg_pct": neg_pct,
        "non_sik_total": non_sik_total,
        "non_sik_neg": non_sik_neg,
        "non_sik_neg_pct": non_sik_neg_pct,
        "source_counts": source_counts,
        "dept_breakdown": dept_breakdown,
        "neg_dept_counts": neg_dept_counts,
        "neg_dept_pcts": neg_dept_pcts,
        "cleaned_records": cleaned_records,
        "funnel": funnel,
    }


# --- TAM HİBRİT RAPOR BİRLEŞTİRİCİ ---
def assemble_full_hybrid_report(
    target_hotel: str,
    stats: dict,
    qual_output: RaporNitelCikti,
    ref_date: datetime,
    raw_source_counts: dict,
    source_warnings: List[str],
    used_models: dict,
    output_dir: str,
) -> str:
    tarih_str = format_tr_date(ref_date)
    total = stats["total"]
    uniq_rev = stats["unique_reviews"]
    pos = stats["positive"]
    neg = stats["negative"]
    funnel = stats["funnel"]
    raw_total = sum(raw_source_counts.values())

    lines = [
        f"# {target_hotel.upper()} - OPERASYONEL İTİBAR ANALİZ RAPORU",
        f"**Rapor Tarihi:** {tarih_str} | **Benzersiz Yorum:** {uniq_rev} | **Atomik Görüş Kaydı (N):** {total}",
        "",
        "---",
        "",
        "## 1. Yönetici Özeti ve Veri Kapsamı (Deterministik Pandas)",
        strip_latex_artifacts(qual_output.yonetici_ozeti_nitel).strip(),
        "",
        f"- **Birim ve Dönüşüm Hunisi:** {raw_total} ham kaynak kaydı -> {uniq_rev} benzersiz yorumdan {funnel['llm_extracted']} atomik görüş ayrıştırıldı -> "
        f"{funnel['dropped_short']} kısa ve {funnel['dropped_duplicate']} tekrar elendi -> **N={total} net görüş kaydı**.",
        f"- **Genel Dağılım (Tüm Kaynaklar):** Olumlu: {pos} (%{stats['pos_pct']}) | Olumsuz: {neg} (%{stats['neg_pct']})",
        f"- **Kaynak Dengesi (Şikayetvar Hariç — Google + TripAdvisor, n={stats['non_sik_total']}):** "
        f"Olumsuz: {stats['non_sik_neg']} kayıt (%{stats['non_sik_neg_pct']}) — *(Şikayetvar yalnızca şikayet içerdiği için genel olumsuz oranı yukarı çeker)*",
        "",
    ]

    if total < 30 or neg < 30:
        lines.append(
            f"> **İstatistiksel Sınırlılık Uyarısı:** Analiz birimi atomik görüş kaydıdır (N={total}, olumsuz={neg}). "
            "Küçük örneklemlerde yüzdeler istatistiksel genelleme değil örneklem eğilimidir; her oran ham adetle birlikte değerlendirilmelidir."
        )
        lines.append("")

    lines.append("### Kaynak Durumu ve Dağılımı")
    lines.append("| Platform | Ham Toplanan | Ayrıştırılan Görüş | Toplam Payı | Durum |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for platform in ["Google Haritalar", "TripAdvisor", "Şikayetvar"]:
        raw_c = raw_source_counts.get(platform, 0)
        ext_c = stats["source_counts"].get(platform, 0)
        share = round(ext_c / total * 100, 1) if total > 0 else 0.0
        durum = "Aktif" if ext_c > 0 else ("Ham veri var, ayrıştırılan yok" if raw_c > 0 else "Veri alınamadı")
        lines.append(f"| {platform} | {raw_c} | {ext_c} | %{share} | {durum} |")

    if stats["source_counts"].get("Diğer", 0) > 0:
        ext_c = stats["source_counts"]["Diğer"]
        share = round(ext_c / total * 100, 1) if total > 0 else 0.0
        lines.append(f"| Diğer | - | {ext_c} | %{share} | Aktif |")

    lines.append("")
    lines.append(
        "> **Metodoloji Notu:** Şikayetvar yalnızca şikayet odaklıdır (%100 olumsuz dağılım platformun doğasıdır). "
        "Yorum metinleri hukuki belge değil misafir beyanıdır."
    )
    lines.append("")

    if source_warnings:
        lines.append("### Veri Toplama Uyarıları")
        for w in source_warnings:
            lines.append(f"- {w}")
        lines.append("")

    # BÖLÜM 2: PANDAS DEPARTMAN TABLOSU (WILSON ALT SINIRI DAHİL)
    lines.append("## 2. Departman Bazlı Sayısal Dağılım ve Öncelik (Pandas)")
    if stats["dept_breakdown"]:
        lines.append(
            "| Departman | Toplam | Olumlu | Olumsuz | Departman İçi Olumsuz | Wilson %95 Alt Sınır | Öncelik |"
        )
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        sorted_depts = sorted(
            stats["dept_breakdown"].items(),
            key=lambda kv: (kv[1]["oncelik_skoru"], kv[1]["wilson_alt_sinir"], kv[1]["olumsuz"]),
            reverse=True,
        )
        for dept, d in sorted_depts:
            lines.append(
                f"| {dept} | {d['toplam']} | {d['olumlu']} | {d['olumsuz']} | "
                f"%{d['departman_ici_olumsuz_oran']} ({d['olumsuz']}/{d['toplam']}) | "
                f"%{d['wilson_alt_sinir']} | {d['oncelik']} |"
            )
    else:
        lines.append("Departman dağılımı oluşturulamadı.")
    lines.append("")

    # BÖLÜM 3: HİBRİT NİTEL BULGULAR + LLM ÇIKARIM UYARISI
    lines.append("## 3. Departman Bazlı Nitel Bulgular ve Olası Nedenler (Hipotez)")
    lines.append(
        "> **Önemli Uyarı:** Bu bölümdeki 'Olası Nedenler (Hipotez)' maddeleri dil modeli (LLM) çıkarımıdır ve "
        "doğrulanmamıştır. Kesin kök neden olarak değil, saha incelemesi için başlangıç hipotezi olarak değerlendirilmelidir."
    )
    lines.append("")

    bulgu_map = {b.departman: b for b in qual_output.departman_bulgulari}
    for dept, d in sorted(
        stats["dept_breakdown"].items(),
        key=lambda kv: (kv[1]["oncelik_skoru"], kv[1]["wilson_alt_sinir"], kv[1]["olumsuz"]),
        reverse=True,
    ):
        b = bulgu_map.get(dept)
        lines.append(
            f"### {dept} — {d['toplam']} Kayıt "
            f"(Olumlu: {d['olumlu']}, Olumsuz: {d['olumsuz']} | Öncelik: {d['oncelik']})"
        )
        if b:
            lines.append(f"- **Olumlu Temalar:** {strip_latex_artifacts(b.olumlu_temalar).strip()}")
            lines.append(f"- **Olumsuz Misafir Beyanları:** {strip_latex_artifacts(b.olumsuz_beyanlar).strip()}")
            lines.append(f"- **Olası Nedenler (Hipotez):** {strip_latex_artifacts(b.olasi_nedenler_hipotez).strip()}")
        else:
            lines.append("- Bu departman için nitel özet üretilmedi.")
        lines.append("")

    # BÖLÜM 4: HİBRİT AKSİYON PLANI (WILSON + n<5 EŞİKLİ)
    lines.append("## 4. Öncelikli Aksiyon Planı")
    action_rows = []
    for item in qual_output.aksiyon_plani:
        d_info = stats["dept_breakdown"].get(item.departman)
        if not d_info or d_info["olumsuz"] == 0:
            continue
        action_rows.append(
            {
                "Öncelik": d_info["oncelik"],
                "Departman": item.departman,
                "Tespit Edilen Sorun": strip_latex_artifacts(item.tespit_edilen_sorun).strip(),
                "Olumsuz / Toplam": f"{d_info['olumsuz']}/{d_info['toplam']} (%{d_info['departman_ici_olumsuz_oran']})",
                "Wilson %95 Alt Sınır": f"%{d_info['wilson_alt_sinir']}",
                "Sorumlu Birim": strip_latex_artifacts(item.sorumlu_birim).strip(),
                "Önerilen Aksiyon": strip_latex_artifacts(item.onerilen_aksiyon).strip(),
                "_sort_key": (d_info["oncelik_skoru"], d_info["wilson_alt_sinir"], d_info["olumsuz"]),
            }
        )

    action_rows.sort(key=lambda r: r["_sort_key"], reverse=True)
    clean_action_json = [{k: v for k, v in r.items() if k != "_sort_key"} for r in action_rows]

    with open(os.path.join(output_dir, "action_plan.json"), "w", encoding="utf-8") as f:
        json.dump(clean_action_json, f, ensure_ascii=False, indent=2)

    if clean_action_json:
        lines.append(
            "| Öncelik | Departman | Tespit Edilen Sorun | Olumsuz / Toplam | Wilson Alt Sınır | Sorumlu Birim | Önerilen Aksiyon |"
        )
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for row in clean_action_json:
            def safe_cell(val: str) -> str:
                return val.replace("|", "/").replace("\n", " ").strip()

            lines.append(
                f"| {safe_cell(row['Öncelik'])} | {safe_cell(row['Departman'])} | "
                f"{safe_cell(row['Tespit Edilen Sorun'])} | {safe_cell(row['Olumsuz / Toplam'])} | "
                f"{safe_cell(row['Wilson %95 Alt Sınır'])} | {safe_cell(row['Sorumlu Birim'])} | "
                f"{safe_cell(row['Önerilen Aksiyon'])} |"
            )
    else:
        lines.append("Bu örneklemde aksiyon gerektiren olumsuz kayıt bulunmamaktadır.")

    lines.extend(
        [
            "",
            "---",
            f"**Teknik İzlenebilirlik:** Toplama: {ref_date.strftime('%Y-%m-%d %H:%M')} | "
            f"Ayrıştırma: `{used_models.get('extraction', '-')}` | Raporlama: `{used_models.get('reporting', '-')}` | "
            f"Huni: {raw_total} ham -> {uniq_rev} yorum -> N={total} atomik görüş",
        ]
    )

    return "\n".join(lines)


# --- ANA ÇALIŞTIRMA AKIŞI ---
def start_analysis(target_hotel: str = "Long Beach Alanya"):
    serper_key = get_required_env("SERPER_API_KEY")
    gemini_key = get_required_env("GEMINI_API_KEY")
    labeling_guide_text = load_labeling_guide()

    now = datetime.now()
    date_folder = now.strftime("%Y-%m-%d")
    hotel_slug = slugify_hotel(target_hotel)
    output_dir = os.path.join(BASE_DIR, "outputs", hotel_slug, date_folder)
    os.makedirs(output_dir, exist_ok=True)

    print(f"\n{'='*60}\nOTEL AGENT ANALİZİ: {target_hotel} -> {output_dir}\n{'='*60}")

    model_pool = [
        "gemini/gemini-2.5-flash",
        "gemini/gemini-2.5-flash-lite",
        "gemini/gemini-3.1-flash-lite-preview",
    ]

    def build_llm(model_name: str) -> LLM:
        return LLM(model=model_name, api_key=gemini_key, temperature=0.1)

    def run_with_fallback(crew_obj: Crew, inputs: dict) -> Tuple[object, str, List[str]]:
        wait_times = [4, 10, 18]
        failed_models = []
        last_error = None

        for idx, model_name in enumerate(model_pool):
            try:
                current_llm = build_llm(model_name)
                for ag in crew_obj.agents:
                    ag.llm = current_llm
                result = crew_obj.kickoff(inputs=inputs)
                return result, model_name, failed_models
            except Exception as e:
                last_error = e
                err_text = str(e)
                failed_models.append(f"{model_name}: {err_text[:120]}")
                recoverable = any(
                    token in err_text
                    for token in ("503", "UNAVAILABLE", "429", "404", "NOT_FOUND", "no longer available")
                )
                if recoverable and idx < len(model_pool) - 1:
                    bekle = wait_times[min(idx, len(wait_times) - 1)]
                    print(f"\n[Uyarı] {model_name} başarısız, {bekle} sn beklenip sıradaki model deneniyor...")
                    time.sleep(bekle)
                    continue
                if idx == len(model_pool) - 1:
                    raise last_error
                raise
        raise last_error

    # 1. AŞAMA: VERİ TOPLAMA
    ham_veri, raw_reviews_index, raw_source_counts, scrape_telemetry, source_warnings = collect_all_reviews(
        target_hotel, output_dir, serper_key
    )

    # 2. AŞAMA: KILAVUZA SADIK ATOMİK AYRIŞTIRMA
    data_manager = Agent(
        role="Aspect-Based Veri Mühendisi",
        goal="Ham yorumları Türkçeye çevirip etiketleme kılavuzuna %100 uygun atomik (departman, duygu) kayıtlarına bölmek.",
        backstory="Tek kaynak etiketleme kılavuzuna sadık, her kaydı orijinal [ID: ...] etiketiyle eşleyen NLP uzmanı.",
        llm=build_llm(model_pool[0]),
        allow_delegation=False,
        verbose=True,
    )

    yapilandirma_gorevi = Task(
        description=(
            "Aşağıdaki ETİKETLEME KILAVUZU'na harfiyen uyarak ham misafir yorumlarını YorumListesi şemasına dönüştür:\n\n"
            f"{labeling_guide_text}\n\n"
            "EK TEKNİK KURALLAR:\n"
            "- Her kaydın 'kaynak_yorum_id' alanına ait olduğu bloğun başındaki [ID: ...] değerini aynen yaz.\n"
            "- Yabancı dildeki yorumları doğal Türkçeye çevir.\n"
            "- Kişi isimlerini anonimleştir ('bir çalışan', 'misafir').\n"
            "- Kaynak, tarih ve puanı ham bloktan aynen aktar; uydurma.\n\n"
            f"HAM MİSAFİR YORUMLARI:\n{ham_veri}"
        ),
        expected_output="YorumListesi Pydantic şemasına tam uyumlu atomik kayıtlar.",
        agent=data_manager,
        output_pydantic=YorumListesi,
    )

    extraction_crew = Crew(
        agents=[data_manager],
        tasks=[yapilandirma_gorevi],
        process=Process.sequential,
        verbose=True,
    )

    extraction_result, ext_model, ext_failures = run_with_fallback(
        extraction_crew, {"hotel_name": target_hotel}
    )

    raw_records = []
    if yapilandirma_gorevi.output and yapilandirma_gorevi.output.pydantic:
        raw_records = [item.model_dump() for item in yapilandirma_gorevi.output.pydantic.kayitlar]
    else:
        try:
            parsed = json.loads(str(extraction_result))
            raw_records = parsed.get("kayitlar", parsed) if isinstance(parsed, dict) else parsed
        except Exception:
            raw_records = []

    # 3. AŞAMA: PANDAS DETERMINİSTİK ANALİZ
    stats = compute_pandas_analytics(raw_records, raw_reviews_index, output_dir, now)

    # 4. AŞAMA: PYDANTIC NİTEL YORUMLAMA VE AKSİYON PLANI (0 RAKAM)
    mevcut_deptler = list(stats["dept_breakdown"].keys())
    olumsuz_deptler = list(stats["neg_dept_counts"].keys())

    ornek_yorumlar = "\n".join(
        f"- [{r['departman']} | {r['duygu']} | {r['kaynak']}]: {r['yorum']}"
        for r in stats["cleaned_records"][:75]
    )

    consultant_agent = Agent(
        role="Otel Operasyon ve İtibar Danışmanı",
        goal="Yalnızca doğrulanmış kayıtlardaki temaları özetlemek, hipotezleri işaretlemek ve yapısal aksiyon planı üretmek.",
        backstory="Asla sayı/yüzde yazmayan, tekil şikayetleri kanıt değil misafir beyanı olarak aktaran nesnel danışman.",
        llm=build_llm(model_pool[0]),
        allow_delegation=False,
        verbose=True,
    )

    qualitative_task = Task(
        description=(
            f"Otel: {target_hotel}\n"
            f"Veri bulunan departmanlar: {', '.join(mevcut_deptler)}\n"
            f"Olumsuz kaydı bulunan departmanlar: {', '.join(olumsuz_deptler) or 'Yok'}\n\n"
            f"AYRIŞTIRILMIŞ MİSAFİR BEYANLARI:\n{ornek_yorumlar}\n\n"
            "KESİN KURALLAR:\n"
            "1) Metinlerin HİÇBİR YERİNDE kayıt sayısı, yüzde, tarih veya puan tahmini YAZMA.\n"
            "2) LaTeX veya '$' işareti KULLANMA.\n"
            "3) 'Belgeler niteliktedir', 'kanıtlamaktadır' ifadeleri YASAK; 'misafir beyanı' / 'iddia' de.\n"
            "4) 'olasi_nedenler_hipotez' alanında yorumda geçmeyen her çıkarımın başına 'Olası hipotez:' yaz.\n"
            "5) 'aksiyon_plani' listesinde yalnızca olumsuz kaydı bulunan departmanlar için somut aksiyon öner."
        ),
        expected_output="RaporNitelCikti Pydantic şemasına tam uyumlu yapısal çıktı.",
        agent=consultant_agent,
        output_pydantic=RaporNitelCikti,
    )

    reporting_crew = Crew(
        agents=[consultant_agent],
        tasks=[qualitative_task],
        process=Process.sequential,
        verbose=True,
    )

    qual_result, rep_model, rep_failures = run_with_fallback(
        reporting_crew, {"hotel_name": target_hotel}
    )

    if qualitative_task.output and qualitative_task.output.pydantic:
        qual_obj = qualitative_task.output.pydantic
    else:
        qual_obj = RaporNitelCikti.model_validate_json(str(qual_result))

    used_models = {"extraction": ext_model, "reporting": rep_model}

    # 5. AŞAMA: HİBRİT RAPOR + METADATA
    final_md = assemble_full_hybrid_report(
        target_hotel=target_hotel,
        stats=stats,
        qual_output=qual_obj,
        ref_date=now,
        raw_source_counts=raw_source_counts,
        source_warnings=source_warnings,
        used_models=used_models,
        output_dir=output_dir,
    )
    with open(os.path.join(output_dir, "final_report.txt"), "w", encoding="utf-8") as f:
        f.write(final_md)

    metadata = {
        "hotel_name": target_hotel,
        "hotel_slug": hotel_slug,
        "analysis_date": date_folder,
        "analysis_date_tr": format_tr_date(now),
        "generated_at": now.isoformat(timespec="seconds"),
        "unit": "atomic_aspect_record",
        "raw_source_counts": raw_source_counts,
        "scrape_telemetry": scrape_telemetry,
        "funnel": stats["funnel"],
        "unique_source_reviews": stats["unique_reviews"],
        "total_records": stats["total"],
        "positive_records": stats["positive"],
        "negative_records": stats["negative"],
        "non_sikayetvar": {
            "total": stats["non_sik_total"],
            "negative": stats["non_sik_neg"],
            "neg_pct": stats["non_sik_neg_pct"],
        },
        "source_counts": stats["source_counts"],
        "dept_breakdown": stats["dept_breakdown"],
        "used_models": used_models,
        "failed_attempts": {"extraction": ext_failures, "reporting": rep_failures},
        "source_warnings": source_warnings,
    }
    with open(os.path.join(output_dir, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    print(f"\nBaşarılı! Çıktılar '{output_dir}' klasörüne kaydedildi.")


if __name__ == "__main__":
    otel_adi = sys.argv[1] if len(sys.argv) > 1 else "Long Beach Alanya"
    start_analysis(otel_adi)