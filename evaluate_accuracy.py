import argparse
import glob
import json
import math
import os
import pandas as pd

LABEL_CANON = {
    "temizlik": "Temizlik",
    "yemek": "Yemek",
    "personel": "Personel",
    "hizmet/operasyon": "Hizmet/Operasyon",
    "konfor": "Konfor",
    "tesis & eğlence": "Tesis & Eğlence",
    "tesis/eğlence": "Tesis & Eğlence",
    "konum": "Konum",
    "fiyat/değer": "Fiyat/Değer",
    "olumlu": "Olumlu",
    "olumsuz": "Olumsuz",
}


def norm_text(t: str) -> str:
    return " ".join(str(t).lower().split())


def canon(val: str) -> str:
    s = str(val).strip()
    return LABEL_CANON.get(s.lower(), s)


def read_table(path: str) -> pd.DataFrame:
    if path.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    return pd.read_csv(path, sep=";", encoding="utf-8-sig")


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + (z * z) / n
    center = (p + (z * z) / (2 * n)) / denom
    margin = (z * math.sqrt((p * (1 - p) + (z * z) / (4 * n)) / n)) / denom
    return round(max(0.0, center - margin) * 100, 1), round(min(1.0, center + margin) * 100, 1)


def parse_multilabel_cell(cell_val: str) -> set[tuple[str, str]]:
    """
    'Personel:Olumlu; Konfor:Olumlu; Temizlik:Olumlu' -> {('Personel', 'Olumlu'), ...}
    'YOK' veya boş -> set()
    """
    raw = str(cell_val).strip()
    if not raw or raw.lower() in ("nan", "yok", "none", "-"):
        return set()
    pairs = set()
    for part in raw.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        dept_raw, sent_raw = part.split(":", 1)
        pairs.add((canon(dept_raw), canon(sent_raw)))
    return pairs


def load_excluded_texts(exclude_paths: list[str]) -> set[str]:
    excluded = set()
    for p in exclude_paths:
        if not p or not os.path.exists(p):
            continue
        ex_df = read_table(p)
        for col in ("kaynak_yorum", "yorum"):
            if col in ex_df.columns:
                excluded.update(ex_df[col].dropna().map(norm_text))
    return excluded


def export_blind_template(
    outputs_root: str,
    out_csv: str,
    limit: int = 50,
    exclude_paths: list[str] | None = None,
):
    """
    Orijinal tam yorum bazında KÖR etiketleme şablonu (sistem sütunları YOK)
    ve değerlendirmede eşleştirilecek sistem tahmin snapshot'ı üretir.
    """
    excluded_texts = load_excluded_texts(exclude_paths or [])
    grouped = {}  # norm_full_text -> {kaynak_yorum_id, kaynak, kaynak_yorum, sys_pairs}

    for path in sorted(glob.glob(os.path.join(outputs_root, "**", "structured_comments.json"), recursive=True)):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            full_text = str(item.get("kaynak_yorum") or item.get("yorum") or "").strip()
            if not full_text:
                continue
            nt = norm_text(full_text)
            if nt in excluded_texts:
                continue
            # Parça metin de dev setinde geçtiyse sızıntıyı engelle
            if norm_text(item.get("yorum", "")) in excluded_texts:
                continue

            yid = str(item.get("kaynak_yorum_id") or item.get("yorum_id") or "").strip()
            pair = (canon(item.get("departman", "")), canon(item.get("duygu", "")))

            if nt not in grouped:
                grouped[nt] = {
                    "kaynak_yorum_id": yid,
                    "kaynak": item.get("kaynak", ""),
                    "kaynak_yorum": full_text,
                    "sys_pairs": set(),
                }
            grouped[nt]["sys_pairs"].add(pair)

    selected = list(grouped.values())[:limit]

    blind_rows = [
        {
            "kaynak_yorum_id": r["kaynak_yorum_id"],
            "kaynak": r["kaynak"],
            "kaynak_yorum": r["kaynak_yorum"],
            "gercek_etiketler": "",  # Format: Personel:Olumlu; Temizlik:Olumsuz (yoksa YOK)
        }
        for r in selected
    ]
    pd.DataFrame(blind_rows).to_csv(out_csv, index=False, sep=";", encoding="utf-8-sig")

    # Sistem tahminlerini ayrı snapshot dosyasına kaydet (etiketleyici görmez)
    snap_path = os.path.splitext(out_csv)[0] + "_sys_snapshot.json"
    snapshot = {
        norm_text(r["kaynak_yorum"]): {
            "kaynak_yorum_id": r["kaynak_yorum_id"],
            "sys_pairs": sorted([list(p) for p in r["sys_pairs"]]),
        }
        for r in selected
    }
    with open(snap_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)

    print(f"Kör şablon oluşturuldu: {out_csv} (Toplam {len(blind_rows)} benzersiz yorum).")
    print(f"Sistem tahmin snapshot'ı kaydedildi (gizli): {snap_path}")
    print(f"Metin eşleşmesiyle hariç tutulan eski kayıt sayısı: {len(excluded_texts)}")
    print("Etiket formatı: 'Personel:Olumlu; Konfor:Olumlu; Temizlik:Olumlu' (görüş yoksa 'YOK').")


def load_system_predictions(snapshot_path: str | None, outputs_root: str) -> dict[str, set[tuple[str, str]]]:
    preds = {}
    if snapshot_path and os.path.exists(snapshot_path):
        with open(snapshot_path, "r", encoding="utf-8") as f:
            snap = json.load(f)
        for nt, info in snap.items():
            preds[nt] = {(canon(p[0]), canon(p[1])) for p in info.get("sys_pairs", [])}
        return preds

    # Snapshot verilmezse outputs/ altından topla
    for path in sorted(glob.glob(os.path.join(outputs_root, "**", "structured_comments.json"), recursive=True)):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            full_text = str(item.get("kaynak_yorum") or item.get("yorum") or "").strip()
            if not full_text:
                continue
            nt = norm_text(full_text)
            preds.setdefault(nt, set()).add((canon(item.get("departman", "")), canon(item.get("duygu", ""))))
    return preds


def evaluate(file_path: str, snapshot_path: str | None, outputs_root: str):
    df = read_table(file_path)
    if "gercek_etiketler" not in df.columns:
        raise ValueError("Dosyada 'gercek_etiketler' sütunu bulunamadı. Yeni çoklu-etiket şablonunu kullanın.")

    df = df.dropna(subset=["gercek_etiketler"]).copy()
    text_col = "kaynak_yorum" if "kaynak_yorum" in df.columns else "yorum"

    auto_snap = snapshot_path or (os.path.splitext(file_path)[0] + "_sys_snapshot.json")
    sys_preds_map = load_system_predictions(auto_snap if os.path.exists(auto_snap) else None, outputs_root)

    tp_joint = fp_joint = fn_joint = 0
    tp_dept = fp_dept = fn_dept = 0
    exact_matches = 0
    sent_matched_total = 0
    sent_matched_correct = 0

    per_dept = {}  # dept -> {tp, fp, fn}
    mismatches = []

    evaluated_n = 0
    for _, row in df.iterrows():
        full_text = str(row[text_col]).strip()
        nt = norm_text(full_text)
        gold_pairs = parse_multilabel_cell(row["gercek_etiketler"])
        pred_pairs = sys_preds_map.get(nt, set())
        evaluated_n += 1

        # (Departman, Duygu) küme metrikleri
        inter = gold_pairs & pred_pairs
        fp_set = pred_pairs - gold_pairs
        fn_set = gold_pairs - pred_pairs

        tp_joint += len(inter)
        fp_joint += len(fp_set)
        fn_joint += len(fn_set)

        if gold_pairs == pred_pairs:
            exact_matches += 1
        else:
            mismatches.append(
                {
                    "yorum": full_text[:110],
                    "gold": "; ".join(f"{d}:{s}" for d, s in sorted(gold_pairs)) or "YOK",
                    "sistem": "; ".join(f"{d}:{s}" for d, s in sorted(pred_pairs)) or "YOK",
                    "fazla_FP": "; ".join(f"{d}:{s}" for d, s in sorted(fp_set)) or "-",
                    "kacirilan_FN": "; ".join(f"{d}:{s}" for d, s in sorted(fn_set)) or "-",
                }
            )

        # Sadece Departman küme metrikleri
        gold_depts = {d for d, _ in gold_pairs}
        pred_depts = {d for d, _ in pred_pairs}
        tp_dept += len(gold_depts & pred_depts)
        fp_dept += len(pred_depts - gold_depts)
        fn_dept += len(gold_depts - pred_depts)

        for d in gold_depts | pred_depts:
            per_dept.setdefault(d, {"tp": 0, "fp": 0, "fn": 0})
            if d in gold_depts and d in pred_depts:
                per_dept[d]["tp"] += 1
            elif d in pred_depts:
                per_dept[d]["fp"] += 1
            else:
                per_dept[d]["fn"] += 1

        # Eşleşen departmanlarda duygu doğruluğu
        gold_by_d = {}
        for d, s in gold_pairs:
            gold_by_d.setdefault(d, set()).add(s)
        pred_by_d = {}
        for d, s in pred_pairs:
            pred_by_d.setdefault(d, set()).add(s)
        for d in gold_depts & pred_depts:
            sent_matched_total += 1
            if gold_by_d[d] == pred_by_d[d]:
                sent_matched_correct += 1

    if evaluated_n == 0:
        print("Değerlendirilecek etiketli satır bulunamadı.")
        return

    def prf(tp: int, fp: int, fn: int):
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        return p, r, f1

    j_p, j_r, j_f1 = prf(tp_joint, fp_joint, fn_joint)
    d_p, d_r, d_f1 = prf(tp_dept, fp_dept, fn_dept)
    ex_lo, ex_hi = wilson_ci(exact_matches, evaluated_n)
    s_lo, s_hi = wilson_ci(sent_matched_correct, sent_matched_total)

    print("\n=== ÇOKLU-ETİKET KÜME TABANLI DOĞRULAMA METRİKLERİ ===")
    print(f"Değerlendirilen Yorum: N={evaluated_n} (Kör etiketleme, tek etiketleyici, ikili duygu)")
    print(f"- Tam Küme Eşleşmesi (Exact Match): {exact_matches}/{evaluated_n} (%{exact_matches/evaluated_n*100:.1f} | Wilson %95 GA: %{ex_lo} - %{ex_hi})")
    print(f"- (Departman, Duygu) Micro Precision: {j_p:.2f} | Recall: {j_r:.2f} | F1: {j_f1:.2f}  [TP={tp_joint}, FP={fp_joint}, FN={fn_joint}]")
    print(f"- Departman-Bazlı Micro Precision: {d_p:.2f} | Recall: {d_r:.2f} | F1: {d_f1:.2f}")
    if sent_matched_total:
        print(
            f"- Eşleşen Departmanlarda Duygu Doğruluğu: {sent_matched_correct}/{sent_matched_total} "
            f"(%{sent_matched_correct/sent_matched_total*100:.1f} | Wilson %95 GA: %{s_lo} - %{s_hi})"
        )

    f1_list = []
    print("\n| Departman | Destek (Gerçek) | Precision | Recall | F1 | Not |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for lbl in sorted(per_dept.keys()):
        c = per_dept[lbl]
        support = c["tp"] + c["fn"]
        p, r, f1 = prf(c["tp"], c["fp"], c["fn"])
        if support > 0:
            f1_list.append(f1)
        note = "destek < 5, güvenilmez" if support < 5 else "-"
        print(f"| {lbl} | {support} | {p:.2f} | {r:.2f} | {f1:.2f} | {note} |")

    macro_f1 = sum(f1_list) / len(f1_list) if f1_list else 0.0
    print(f"\nDepartman Macro F1: {macro_f1:.2f}")

    if mismatches:
        print(f"\nUyumsuz Yorum Sayısı: {len(mismatches)}/{evaluated_n}")
        print(pd.DataFrame(mismatches).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OtelAgent Kör Çoklu-Etiket Doğrulama Aracı")
    parser.add_argument("--export", action="store_true", help="Kör şablon CSV ve gizli sistem snapshot'ı üretir.")
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="Hariç tutulacak eski dev/validation dosyaları (metin eşleşmesiyle sızıntı engeli).",
    )
    parser.add_argument("--evaluate", type=str, help="Etiketlenmiş CSV/XLSX dosyasını değerlendirir.")
    parser.add_argument("--snapshot", type=str, default=None, help="Opsiyonel sistem snapshot JSON yolu.")
    parser.add_argument("--out", type=str, default="test_set_blind.csv", help="Şablon çıktı yolu.")
    parser.add_argument("--limit", type=int, default=50, help="Maksimum yorum sayısı.")
    args = parser.parse_args()

    outputs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")

    if args.export:
        export_blind_template(outputs_dir, args.out, args.limit, args.exclude)
    elif args.evaluate:
        evaluate(args.evaluate, args.snapshot, outputs_dir)
    else:
        parser.print_help()