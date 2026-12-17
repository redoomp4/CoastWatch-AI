"""Membangun 1 folder ringkasan hasil final terkurasi (`outputs/FINAL_SUMMARY/`)
dan 1 dashboard visual 2x2 Random Forest (`rf_dashboard_ringkasan.png`) agar hasil
analisis PCD & Random Forest terbaca jelas dalam sekali lihat tanpa berhamburan.

Tidak menghapus/memindah file asli di `outputs/` sehingga seluruh test suite tetap lulus.

Jalankan:
    .venv\\Scripts\\python.exe tools\\build_final_summary.py
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, jaccard_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
FINAL_DIR = ROOT / "outputs" / "FINAL_SUMMARY"
PCD_DIR = FINAL_DIR / "01_hasil_pcd"
RF_DIR = FINAL_DIR / "02_hasil_random_forest"


def build_rf_dashboard() -> Path:
    """Membuat 1 gambar dashboard 2x2 Random Forest Final beresolusi tinggi."""
    ev = json.loads((ROOT / "outputs" / "metrics" / "rf_evaluation.json").read_text(encoding="utf-8"))
    comp = pd.read_csv(ROOT / "outputs" / "metrics" / "rf_method_comparison.csv")
    per_yr = pd.read_csv(ROOT / "outputs" / "metrics" / "rf_per_year_test_comparison.csv")

    fig, axs = plt.subplots(2, 2, figsize=(14.5, 9.5), dpi=180)
    fig.patch.set_facecolor("#F7F5F0")
    for ax in axs.ravel():
        ax.set_facecolor("#FFFEFA")

    # Panel A — Confusion Matrix
    cm = np.array(ev["confusion_matrix_rf_test"])
    im = axs[0, 0].imshow(cm, cmap="Blues")
    axs[0, 0].set_xticks([0, 1])
    axs[0, 0].set_yticks([0, 1])
    axs[0, 0].set_xticklabels(["Pred: Daratan (0)", "Pred: Perairan (1)"], fontsize=9.5)
    axs[0, 0].set_yticklabels(["Aktual: Daratan (0)", "Aktual: Perairan (1)"], fontsize=9.5)
    m_rf = ev["metrics_rf_test"]
    axs[0, 0].set_title(
        f"A. Confusion Matrix Uji Independen (n={ev['n_test']}, 25 Blok 1 km)\n"
        f"Accuracy = {m_rf['accuracy']*100:.2f}%  |  F1-macro = {m_rf['f1_macro']:.4f}  |  IoU-macro = {m_rf['iou_macro']:.4f}",
        fontsize=10.5, fontweight="bold", color="#0F2937", pad=10,
    )
    thresh = cm.max() / 2.0
    for i in range(2):
        for j in range(2):
            axs[0, 0].text(
                j, i, f"{cm[i, j]}",
                ha="center", va="center", fontsize=16, fontweight="bold",
                color="white" if cm[i, j] > thresh else "#1C252C",
            )
    fig.colorbar(im, ax=axs[0, 0], fraction=0.046, pad=0.04)

    # Panel B — Perbandingan Metode (RF vs MNDWI > 0 vs MNDWI Otsu)
    sub_methods = comp[comp["method"].isin(["Random Forest", "MNDWI > 0", "MNDWI Otsu"])].copy()
    x = np.arange(len(sub_methods))
    w = 0.25
    b1 = axs[0, 1].bar(x - w, sub_methods["f1_daratan"], width=w, color="#C84B31", label="F1-Daratan (Minoritas)")
    b2 = axs[0, 1].bar(x, sub_methods["f1_macro"], width=w, color="#0E6B6E", label="F1-macro")
    b3 = axs[0, 1].bar(x + w, sub_methods["iou_macro"], width=w, color="#0F2937", label="IoU-macro")
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            axs[0, 1].text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.3f}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    axs[0, 1].set_xticks(x)
    axs[0, 1].set_xticklabels(sub_methods["method"], fontsize=10, fontweight="bold")
    axs[0, 1].set_ylim(0.55, 1.02)
    axs[0, 1].set_ylabel("Skor Metrik (0–1)")
    axs[0, 1].set_title("B. Random Forest Mengungguli MNDWI > 0 & MNDWI Otsu\n(Recall Daratan melonjak: 57,9% → 84,2%)", fontsize=10.5, fontweight="bold", color="#0F2937", pad=10)
    axs[0, 1].grid(axis="y", alpha=0.3, linestyle="--")
    axs[0, 1].legend(fontsize=8.5, loc="lower right")

    # Panel C — Evaluasi Terpisah Per Tahun (2016 vs 2026)
    rf_yr = per_yr[per_yr["method"].str.contains("Random Forest")].sort_values("year")
    yx = np.arange(len(rf_yr))
    w2 = 0.22
    c1 = axs[1, 0].bar(yx - w2, rf_yr["accuracy"], width=w2, color="#0F2937", label="Accuracy")
    c2 = axs[1, 0].bar(yx, rf_yr["f1_macro"], width=w2, color="#0E6B6E", label="F1-macro")
    c3 = axs[1, 0].bar(yx + w2, rf_yr["iou_macro"], width=w2, color="#C84B31", label="IoU-macro")
    for bars in (c1, c2, c3):
        for bar in bars:
            h = bar.get_height()
            axs[1, 0].text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.3f}", ha="center", va="bottom", fontsize=9, fontweight="bold")
    axs[1, 0].set_xticks(yx)
    axs[1, 0].set_xticklabels([f"Uji Tahun {int(r.year)}\n(n={int(r.n_test)})" for _, r in rf_yr.iterrows()], fontsize=10, fontweight="bold")
    axs[1, 0].set_ylim(0.60, 1.05)
    axs[1, 0].set_ylabel("Skor Metrik (0–1)")
    axs[1, 0].set_title("C. Stabilitas Model Gabungan Saat Diuji Per Tahun\n(Latih 2016+2026 → Uji Terpisah 2016 & 2026)", fontsize=10.5, fontweight="bold", color="#0F2937", pad=10)
    axs[1, 0].grid(axis="y", alpha=0.3, linestyle="--")
    axs[1, 0].legend(fontsize=8.5, loc="lower right")

    # Panel D — Feature Importance + Kotak Diagnostik Anti-Overfitting
    fi = pd.Series(ev["feature_importance"]).sort_values(ascending=True)
    bars_fi = axs[1, 1].barh(fi.index, fi.values, color="#0E6B6E", edgecolor="#0F2937", linewidth=0.5)
    for bar in bars_fi:
        wv = bar.get_width()
        axs[1, 1].text(wv + 0.004, bar.get_y() + bar.get_height() / 2, f"{wv:.4f}", va="center", fontsize=8.5, fontweight="bold")
    axs[1, 1].set_xlim(0, fi.max() + 0.055)
    axs[1, 1].set_xlabel("Feature Importance (Mean Decrease in Impurity)")
    axs[1, 1].set_title("D. Kontribusi 8 Fitur & Diagnosis Anti-Overfitting", fontsize=10.5, fontweight="bold", color="#0F2937", pad=10)
    axs[1, 1].grid(axis="x", alpha=0.3, linestyle="--")

    gd = ev["generalization_diagnostics"]
    diag_box = (
        f"Diagnosis: {gd['fit_diagnosis']}\n"
        f"Train Acc: {gd['train_accuracy']*100:.1f}% vs Test Acc: {gd['test_accuracy']*100:.1f}% (gap {gd['train_test_accuracy_gap']*100:.1f}%)\n"
        f"Train F1: {gd['train_f1_macro']:.3f} vs Test F1: {gd['test_f1_macro']:.3f} (gap {gd['train_test_f1_macro_gap']:.3f})\n"
        f"OOB Acc: {gd['oob_accuracy']*100:.1f}% | 3-Fold Spatial CV: {gd['spatial_cv_f1_macro_mean']:.3f} ± {gd['spatial_cv_f1_macro_std']:.3f}"
    )
    axs[1, 1].text(
        0.98, 0.06, diag_box,
        transform=axs[1, 1].transAxes, ha="right", va="bottom", fontsize=8.0,
        bbox={"boxstyle": "round,pad=0.45", "facecolor": "#E3F1F1", "edgecolor": "#0E6B6E", "linewidth": 1.0},
    )

    fig.suptitle(
        "RINGKASAN HASIL FINAL RANDOM FOREST — COASTWATCH AI (386 LABEL MANUSIA VALID: THOPAN, ALISHA, RIDHO)",
        fontsize=13, fontweight="bold", color="#0F2937", y=0.98,
    )
    fig.text(
        0.5, 0.01,
        "Landsat imagery courtesy of the U.S. Geological Survey | Holdout Spasial 25 Blok 1 km (287 Train / 99 Test, 0 Leakage) | class_weight='balanced'",
        ha="center", fontsize=8.5, color="#52606D",
    )
    fig.tight_layout(rect=[0.01, 0.03, 0.99, 0.94])

    RF_DIR.mkdir(parents=True, exist_ok=True)
    out_rf = RF_DIR / "rf_dashboard_ringkasan.png"
    out_fig = ROOT / "outputs" / "figures" / "11_rf_dashboard_ringkasan.png"
    fig.savefig(out_rf, dpi=180, bbox_inches="tight")
    fig.savefig(out_fig, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return out_rf


def build_pcd_386_eval() -> pd.DataFrame:
    """Evaluasi metode segmentasi PCD (Landsat 8 & Sentinel-2) terhadap 386 titik referensi manusia."""
    src_csv = ROOT / "outputs" / "stage9_ai_verification" / "ai_verification_results.csv"
    df = pd.read_csv(src_csv)
    hv = df[df["human_status"] == "HUMAN_VERIFIED"].copy()

    methods = [
        ("Landsat 8 (30 m)", "MNDWI > 0 (Utama)", "ext_ls_mndwi_zero_water"),
        ("Landsat 8 (30 m)", "MNDWI Otsu", "ext_ls_mndwi_otsu_water"),
        ("Landsat 8 (30 m)", "NDWI > 0", "ext_ls_ndwi_zero_water"),
        ("Sentinel-2 (10/20 m)", "MNDWI > 0 (Utama)", "ext_s2_mndwi_zero_clean"),
        ("Sentinel-2 (10/20 m)", "MNDWI Otsu", "ext_s2_mndwi_otsu_clean"),
        ("Sentinel-2 (10/20 m)", "NDWI > 0", "ext_s2_ndwi_zero_clean"),
    ]
    scopes = [
        ("Gabungan 2016+2026", hv),
        ("2016", hv[hv["year"] == 2016]),
        ("2026", hv[hv["year"] == 2026]),
    ]
    rows = []
    for scope_name, sub_df in scopes:
        for sensor, method_label, col in methods:
            valid = sub_df[sub_df[col].isin([0, 1, 0.0, 1.0]) & sub_df["human_label_code"].isin([0, 1, 0.0, 1.0])]
            y_true = valid["human_label_code"].astype(int).to_numpy()
            y_pred = valid[col].astype(int).to_numpy()
            rows.append({
                "scope": scope_name,
                "sensor": sensor,
                "method": method_label,
                "n_valid": int(len(valid)),
                "n_daratan_ref": int((y_true == 0).sum()),
                "n_perairan_ref": int((y_true == 1).sum()),
                "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
                "precision_daratan": round(float(precision_score(y_true, y_pred, pos_label=0, zero_division=0)), 4),
                "recall_daratan": round(float(recall_score(y_true, y_pred, pos_label=0, zero_division=0)), 4),
                "f1_daratan": round(float(f1_score(y_true, y_pred, pos_label=0, zero_division=0)), 4),
                "f1_perairan": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
                "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
                "iou_daratan": round(float(jaccard_score(y_true, y_pred, pos_label=0, zero_division=0)), 4),
                "iou_perairan": round(float(jaccard_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
                "iou_macro": round(float(jaccard_score(y_true, y_pred, average="macro", zero_division=0)), 4),
            })

    eval_df = pd.DataFrame(rows)
    out_csv = ROOT / "outputs" / "metrics" / "segmentation_evaluation_386_human_points.csv"
    eval_df.to_csv(out_csv, index=False)
    return eval_df


def copy_curated_files(seg_eval_df: pd.DataFrame | None = None) -> None:
    PCD_DIR.mkdir(parents=True, exist_ok=True)
    RF_DIR.mkdir(parents=True, exist_ok=True)

    pcd_files = [
        ROOT / "outputs" / "sentinel2" / "figures" / "s2_01_rgb_2016_2026.png",
        ROOT / "outputs" / "figures" / "asis2_02_true_vs_false_color.png",
        ROOT / "outputs" / "figures" / "asis2_03_histogram_diagnosis_ndwi_mndwi.png",
        ROOT / "outputs" / "figures" / "04_mask_MNDWI_zero.png",
        ROOT / "outputs" / "figures" / "05_shoreline_2016_2026.png",
        ROOT / "outputs" / "figures" / "07_transect_distance_2016_2026.png",
        ROOT / "outputs" / "figures" / "stage8" / "03_landsat_vs_sentinel2_transects.png",
        ROOT / "outputs" / "figures" / "stage8" / "04_landsat_vs_sentinel2_area_change.png",
        ROOT / "outputs" / "metrics" / "area_change_2016_2026.csv",
        ROOT / "outputs" / "metrics" / "transect_distances_2016_2026.csv",
        ROOT / "outputs" / "metrics" / "segmentation_evaluation_386_human_points.csv",
    ]
    for src in pcd_files:
        if src.exists():
            shutil.copy2(src, PCD_DIR / src.name)

    rf_files = [
        ROOT / "outputs" / "metrics" / "rf_confusion_matrix.png",
        ROOT / "outputs" / "metrics" / "rf_feature_importance.png",
        ROOT / "outputs" / "figures" / "10_rf_prediction_comparison.png",
        ROOT / "outputs" / "metrics" / "rf_method_comparison.csv",
        ROOT / "outputs" / "metrics" / "rf_per_year_test_comparison.csv",
        ROOT / "outputs" / "metrics" / "rf_evaluation.json",
    ]
    for src in rf_files:
        if src.exists():
            shutil.copy2(src, RF_DIR / src.name)

    summary_md = """# Ringkasan Satu Pintu Hasil Final — CoastWatch AI

Folder ini merangkum **seluruh hasil final yang bersih dan siap pakai** (dipisahkan dari file sementara/eksploratif agar mudah dibaca ketua, tim, dan dosen).

---

## 1. Hasil Utama Pengolahan Citra Digital (`01_hasil_pcd/`)
- **Indeks & Ambang Utama:** **`MNDWI > 0`** (dipilih karena `NDWI` menumpuk 53–60% di angka `1,0` akibat `SR_B5/NIR < 0` LaSRC, sedangkan `Otsu` bergeser ke `0,27–0,32`).
- **Pesisir Alami (utara–tengah, 2016 → 2026):** mundur rata-rata **`−315,6 m`** (Landsat) / **`−689,8 m`** (Sentinel-2); kehilangan daratan bersih **`−36,45 ha`** (Landsat) hingga **`−83,87 ha`** (Sentinel-2 valid-bersama).
- **Zona Tanggul Laut / Tol Semarang–Demak (barat daya):** maju rata-rata **`+1.315,0 m`** (Landsat) / **`+1.134,9 m`** (Sentinel-2); tambah daratan **`+191,07` s/d `+210,51 ha`**.
- **Konsistensi Lintas Sensor (Landsat vs Sentinel-2):** korelasi Pearson **`r = 0,9638`**, kesesuaian arah **`88,73%`**, median selisih kontur **`~15,0 m`**.
- **Evaluasi Segmentasi Terhadap Seluruh 386 Titik Referensi Manusia:** tersimpan lengkap di [`01_hasil_pcd/segmentation_evaluation_386_human_points.csv`](01_hasil_pcd/segmentation_evaluation_386_human_points.csv) (Landsat 8 & Sentinel-2, gabungan dan per tahun).

---

## 2. Hasil Final Random Forest (`02_hasil_random_forest/`)
![Ringkasan Dashboard Random Forest Final](02_hasil_random_forest/rf_dashboard_ringkasan.png)

- **Dataset Referensi Manusia:** **386 label valid** (Thopan `#1–#67`, Alisha `#68–#134`, Ridho `#135–#200`; `14` baris `UNCERTAIN` dikecualikan secara jujur).
- **Pembagian Data Anti-Leakage:** **`287 TRAIN`** (`60` blok 1 km) / **`99 TEST`** (`25` blok 1 km independen, `0` tumpang tindih).
- **Status Generalisasi:** **`SEHAT (Generalisasi Baik)`** — `Train Acc 96,52%` vs `Test Acc 91,92%` (gap `4,6%`), `Train F1 0,9532` vs `Test F1 0,8747` (gap `0,0785`), `OOB Acc 82,93%`, `3-Fold Spatial CV 0,7659 ± 0,0270`.

### Perbandingan Metode pada Data Uji Independen (`n = 99`)
| Metode | Accuracy | Recall Daratan | F1-Daratan | F1-Perairan | **F1-macro** | **IoU-macro** |
|---|---:|---:|---:|---:|---:|---:|
| **Random Forest Final (8 fitur)** | **91,92%** | **84,21%** | **0,8000** | 0,9494 | **0,8747** | **0,7851** |
| `MNDWI > 0` | 91,92% | 57,89% | 0,7333 | 0,9524 | 0,8429 | 0,7440 |
| `MNDWI Otsu` | 90,91% | 84,21% | 0,7805 | 0,9427 | 0,8616 | 0,7658 |

### Evaluasi Random Forest Terpisah Per Tahun
| Tahun Uji | `n_test` | Accuracy | F1-Daratan | F1-Perairan | **F1-macro** | **IoU-macro** |
|---|---:|---:|---:|---:|---:|---:|
| **2016** | 48 | **93,75%** | 0,8421 | 0,9610 | **0,9016** | **0,8261** |
| **2026** | 51 | **90,20%** | 0,7619 | 0,9383 | **0,8501** | **0,7496** |
"""
    (FINAL_DIR / "README.md").write_text(summary_md, encoding="utf-8")


if __name__ == "__main__":
    p = build_rf_dashboard()
    seg_eval = build_pcd_386_eval()
    copy_curated_files(seg_eval)
    print(f"FINAL_SUMMARY_READY: {FINAL_DIR} | dashboard={p} | pcd_386_rows={len(seg_eval)}")
