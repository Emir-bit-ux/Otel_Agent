import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from main import (
    YorumKaydi,
    anonymize_pii,
    compute_priority_tier,
    compute_pandas_analytics,
    is_valid_scraped_text,
    normalize_relative_date,
    strip_latex_artifacts,
    truncate_on_boundary,
)


def test_relative_date_conversion():
    ref = datetime(2026, 12, 7)
    ay, edited, approximate = normalize_relative_date("2 ay önce (düzenlendi)", ref)
    assert ay == "2026-10"
    assert edited is True
    assert approximate is True

    ay2, edited2, approximate2 = normalize_relative_date("1 yıl önce", ref)
    assert ay2 == "2025-12"
    assert edited2 is False
    assert approximate2 is True

    ay3, _, approximate3 = normalize_relative_date("Eylül 2026", ref)
    assert ay3 == "2026-09"
    assert approximate3 is False


def test_pii_anonymization():
    sample = "Bana 0532 123 45 67 veya ahmet.yilmaz@example.com adresinden ulaşın @ahmety"
    cleaned = anonymize_pii(sample)
    assert "0532" not in cleaned
    assert "ahmet.yilmaz@example.com" not in cleaned
    assert "@ahmety" not in cleaned


def test_strip_latex():
    assert strip_latex_artifacts("Toplam $N = 23$ kayıt incelendi.") == "Toplam N = 23 kayıt incelendi."


def test_pydantic_rejects_invalid_department():
    with pytest.raises(ValidationError):
        YorumKaydi(
            kaynak_yorum_id="yorum-1",
            yorum="Oda temizliği gayet başarılıydı ve memnunduk.",
            departman="BilinmeyenKategori",
            duygu="Olumlu",
            kaynak="Google Haritalar",
            tarih="2 ay önce",
            puan="5",
        )


def test_pandas_percentages_and_deduplication(tmp_path):
    ref = datetime(2026, 12, 7)
    records = [
        {
            "yorum": "Restoran sırası çok uzundu, check-in yarım saat sürdü.",
            "departman": "Hizmet/Operasyon",
            "duygu": "Olumsuz",
            "kaynak": "Google Haritalar",
            "tarih": "2 ay önce",
        },
        # Noktalama ve büyük/küçük harf farkıyla yinelenen kayıt (tekilleştirilmeli)
        {
            "yorum": "restoran sırası çok uzundu check-in yarım saat sürdü",
            "departman": "Hizmet/Operasyon",
            "duygu": "Olumsuz",
            "kaynak": "Google Haritalar",
            "tarih": "2 ay önce",
        },
        {
            "yorum": "Odadaki banyo temizliği yetersizdi ve koku vardı.",
            "departman": "Temizlik",
            "duygu": "Olumsuz",
            "kaynak": "Şikayetvar",
            "tarih": "1 ay önce",
        },
        {
            "yorum": "Çalışanlar her konuda çok güler yüzlü ve hızlıydı.",
            "departman": "Personel",
            "duygu": "Olumlu",
            "kaynak": "TripAdvisor",
            "tarih": "3 ay önce",
        },
    ]

    stats = compute_pandas_analytics(records, {}, str(tmp_path), ref)
    assert stats["total"] == 3
    assert stats["negative"] == 2
    assert stats["positive"] == 1
    assert stats["neg_dept_pcts"]["Hizmet/Operasyon"] == 50.0
    assert stats["neg_dept_pcts"]["Temizlik"] == 50.0

    chart_file = json.loads((tmp_path / "chart_data.json").read_text(encoding="utf-8"))
    assert sum(chart_file.values()) == pytest.approx(100.0)


def test_truncate_on_boundary_does_not_split_review():
    text = "Yorum 1 uzun metin.\n\nYorum 2 uzun metin.\n\nYorum 3 kesilmemeli."
    res = truncate_on_boundary(text, 42)
    assert res == "Yorum 1 uzun metin.\n\nYorum 2 uzun metin."


def test_bot_wall_filter_narrow_matching():
    valid_review = "Otelde çocuklara yönelik robot dans gösterisi ve havuz eğlencesi harikaydı. " * 6
    ok, _ = is_valid_scraped_text(valid_review)
    assert ok is True

    blocked = "Access to this page has been denied. Please verify you are human. DataDome." + (" " * 200)
    ok_b, reason = is_valid_scraped_text(blocked)
    assert ok_b is False
    assert reason.startswith("bot_wall:")


def test_priority_tier_uses_n5_and_wilson():
    tier_small, _ = compute_priority_tier(1, 1)
    assert tier_small == "İzleme (n<5)"

    tier_high, lb_high = compute_priority_tier(8, 10)
    assert tier_high == "Yüksek" and lb_high >= 35.0

    tier_low, lb_low = compute_priority_tier(1, 11)
    assert tier_low == "Düşük" and lb_low < 15.0

    tier_zero, lb_zero = compute_priority_tier(0, 10)
    assert tier_zero == "Düşük" and lb_zero == 0.0


def test_pandas_analytics_tracks_non_sikayetvar_and_source_reviews(tmp_path):
    ref = datetime(2026, 12, 9)
    raw_idx = {
        "rev1": {
            "kaynak_yorum_id": "rev1",
            "kaynak": "Google Haritalar",
            "tarih": "2 ay önce",
            "puan": "5",
            "ham_metin": "Girişte güzel karşılandık, temizlik harikaydı.",
        },
        "rev2": {
            "kaynak_yorum_id": "rev2",
            "kaynak": "Şikayetvar",
            "tarih": "1 ay önce",
            "puan": "Belirtilmemiş",
            "ham_metin": "Odada koku vardı ve temizlik yetersizdi.",
        },
    }
    recs = [
        {
            "kaynak_yorum_id": "rev1",
            "yorum": "Girişte güzel karşılandık, personel güler yüzlüydü.",
            "departman": "Personel",
            "duygu": "Olumlu",
            "kaynak": "Google Haritalar",
            "tarih": "2 ay önce",
            "puan": "5",
        },
        {
            "kaynak_yorum_id": "rev1",
            "yorum": "Odamız ve genel temizlik çok iyiydi.",
            "departman": "Temizlik",
            "duygu": "Olumlu",
            "kaynak": "Google Haritalar",
            "tarih": "2 ay önce",
            "puan": "5",
        },
        {
            "kaynak_yorum_id": "rev2",
            "yorum": "Odada ağır koku vardı ve temizlik yetersizdi.",
            "departman": "Temizlik",
            "duygu": "Olumsuz",
            "kaynak": "Şikayetvar",
            "tarih": "1 ay önce",
            "puan": "Belirtilmemiş",
        },
    ]
    stats = compute_pandas_analytics(recs, raw_idx, str(tmp_path), ref)
    assert stats["unique_reviews"] == 2
    assert stats["total"] == 3
    assert stats["non_sik_total"] == 2
    assert stats["non_sik_neg"] == 0
