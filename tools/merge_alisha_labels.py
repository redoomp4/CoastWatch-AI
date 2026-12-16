"""Gabungkan label manual Alisha (#68-#134) dari dataset/labels/submissions/alisha.csv
ke dataset/labels/reference_points.csv dan dataset/labels/human_verification.csv
tanpa menimpa label Thopan (#1-#67) maupun Ridho (#135-#200).
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REF_CSV = ROOT / "dataset" / "labels" / "reference_points.csv"
HV_CSV = ROOT / "dataset" / "labels" / "human_verification.csv"
ALISHA_CSV = ROOT / "dataset" / "labels" / "submissions" / "alisha.csv"


def _norm_conf(val) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip().lower()
    mapping = {"high": "tinggi", "medium": "sedang", "low": "rendah", "tinggi": "tinggi", "sedang": "sedang", "rendah": "rendah"}
    return mapping.get(s, str(val).strip())


def merge_alisha() -> dict:
    ref = pd.read_csv(REF_CSV)
    hv = pd.read_csv(HV_CSV)
    alisha = pd.read_csv(ALISHA_CSV)

    # Pastikan kolom teks bertipe object/string agar aman diisi
    for col in ("labeler", "confidence", "notes"):
        if col in ref.columns:
            ref[col] = ref[col].fillna("").astype(str)

    sub = alisha[(alisha["point_id"] >= 68) & (alisha["point_id"] <= 134)].copy()
    filled_2016 = 0
    filled_2026 = 0
    uncertain_skipped = 0

    for _, row in sub.iterrows():
        pid = int(row["point_id"])
        yr = int(row["year"])
        dec = str(row.get("decision", "")).strip().upper()
        hl = row.get("human_label")
        idx = ref.index[ref["point_id"] == pid]
        if len(idx) == 0:
            continue
        i = idx[0]

        if dec == "UNCERTAIN" or pd.isna(hl):
            uncertain_skipped += 1
        else:
            col = f"label_{yr}"
            if pd.isna(ref.at[i, col]):
                ref.at[i, col] = int(round(float(hl)))
                if yr == 2016:
                    filled_2016 += 1
                else:
                    filled_2026 += 1
            cur_lbl = ref.at[i, "labeler"].strip()
            if not cur_lbl:
                ref.at[i, "labeler"] = "Alisha"
            elif "Alisha" not in cur_lbl:
                ref.at[i, "labeler"] = f"{cur_lbl}; Alisha"

            conf = _norm_conf(row.get("human_confidence"))
            if conf and not ref.at[i, "confidence"].strip():
                ref.at[i, "confidence"] = conf

            note = "" if pd.isna(row.get("human_notes")) else str(row.get("human_notes")).strip()
            if note and note not in ref.at[i, "notes"]:
                ref.at[i, "notes"] = f"{ref.at[i, 'notes']}; {note}".strip("; ")

    # Sinkronkan juga baris 68-134 di human_verification.csv dari alisha.csv
    hv_key = hv.set_index(["point_id", "year"])
    al_key = sub.set_index(["point_id", "year"])
    common_cols = [c for c in hv.columns if c in alisha.columns and c not in ("point_id", "year")]
    hv_updated = 0
    for key, arow in al_key.iterrows():
        if key in hv_key.index:
            cur_dec = hv_key.at[key, "decision"]
            if pd.isna(cur_dec) or str(cur_dec).strip() == "":
                for c in common_cols:
                    hv_key.at[key, c] = arow[c]
                hv_updated += 1

    ref.to_csv(REF_CSV, index=False)
    hv_key.reset_index().to_csv(HV_CSV, index=False)

    return {
        "filled_2016_from_alisha": filled_2016,
        "filled_2026_from_alisha": filled_2026,
        "uncertain_skipped": uncertain_skipped,
        "hv_rows_updated": hv_updated,
        "total_2016": int(ref["label_2016"].notna().sum()),
        "total_2026": int(ref["label_2026"].notna().sum()),
        "total_labels": int(ref["label_2016"].notna().sum() + ref["label_2026"].notna().sum()),
    }


if __name__ == "__main__":
    print(merge_alisha())
