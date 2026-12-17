"""Tahap 3 (Anggota 3): Random Forest daratan/perairan + evaluasi + perbandingan dengan MNDWI.

Label referensi WAJIB dari interpretasi visual manusia (lihat documentation/labeling_guide.md).
File label: dataset/labels/reference_points.csv  (dibuat sebagai template oleh make_label_template()).
Kolom wajib diisi tim: label_2016, label_2026 (0 = daratan, 1 = perairan, kosong = ragu/tidak dipakai),
labeler, confidence (tinggi/sedang/rendah).

    python -m src.classification template   # buat template titik kandidat + lembar bantu label
    python -m src.classification train      # training & evaluasi (hanya jika label sudah terisi)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import Point
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score, classification_report, confusion_matrix,
                             f1_score, jaccard_score, precision_score, recall_score)
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold

from . import config as C

LABELS_CSV = C.LABELS_DIR / "reference_points.csv"
DEFAULT_HOLDOUT_PLAN = C.LABELS_DIR / "verification_plan.csv"
FEATURES = C.SR_BANDS + ["NDWI", "MNDWI"]
MIN_LABELS = 100


# ---------------------------------------------------------------- fitur
def feature_stack(year: int) -> tuple[np.ndarray, dict]:
    with rasterio.open(C.preprocessed_path(year)) as s:
        sr = s.read(); prof = s.profile
    idx = []
    for name in ["NDWI", "MNDWI"]:
        with rasterio.open(C.INDICES_DIR / f"landsat_{year}_{name}.tif") as s:
            idx.append(s.read(1))
    return np.concatenate([sr, np.stack(idx)]).astype("float32"), prof  # (8, H, W)


def sample_features(stack, transform, xs, ys) -> np.ndarray:
    rows, cols = rasterio.transform.rowcol(transform, xs, ys)
    rows, cols = np.asarray(rows), np.asarray(cols)
    ok = (rows >= 0) & (rows < stack.shape[1]) & (cols >= 0) & (cols < stack.shape[2])
    out = np.full((len(xs), stack.shape[0]), np.nan, "float32")
    out[ok] = stack[:, rows[ok], cols[ok]].T
    return out


# ---------------------------------------------------------------- template label
def make_label_template(n_random: int = 140, n_coastal: int = 60, seed: int = C.RANDOM_STATE) -> pd.DataFrame:
    """Titik kandidat TANPA label: 140 acak seragam di AOI valid + 60 acak dalam 300 m dari garis pantai
    2016/2026 (zona yang paling menentukan). Pemilihan lokasi tidak memakai hasil klasifikasi kelas,
    agar evaluasi tidak bias ke metode MNDWI."""
    if LABELS_CSV.exists():
        existing = pd.read_csv(LABELS_CSV)
        if existing[["label_2016", "label_2026"]].notna().any().any():
            raise FileExistsError(f"{LABELS_CSV} sudah berisi label. Tidak ditimpa.")
    rng = np.random.default_rng(seed)
    with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{C.YEARS[0]}_valid_mask.tif") as s:
        v0 = s.read(1).astype(bool); prof = s.profile
    with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{C.YEARS[-1]}_valid_mask.tif") as s:
        valid = v0 & s.read(1).astype(bool)
    t = prof["transform"]
    rr, cc = np.nonzero(valid)
    pick = rng.choice(len(rr), n_random, replace=False)
    xs, ys = rasterio.transform.xy(t, rr[pick], cc[pick])
    pts = [("acak", x, y) for x, y in zip(xs, ys)]
    shore = pd.concat([gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson") for y in C.YEARS])
    zone = shore.buffer(300).union_all()
    while sum(p[0] == "pesisir" for p in pts) < n_coastal:
        i = rng.integers(len(rr))
        x, y = rasterio.transform.xy(t, rr[i], cc[i])
        if zone.contains(Point(x, y)):
            pts.append(("pesisir", x, y))
    g = gpd.GeoDataFrame({"strata": [p[0] for p in pts]},
                         geometry=[Point(p[1], p[2]) for p in pts], crs=prof["crs"])
    ll = g.to_crs("EPSG:4326")
    df = pd.DataFrame({
        "point_id": np.arange(1, len(g) + 1), "strata": g.strata,
        "x": g.geometry.x.round(1), "y": g.geometry.y.round(1),
        "lon": ll.geometry.x.round(6), "lat": ll.geometry.y.round(6),
        "label_2016": pd.NA, "label_2026": pd.NA, "labeler": "", "confidence": "", "notes": ""})
    C.LABELS_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(LABELS_CSV, index=False)
    gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs="EPSG:4326").to_file(
        C.LABELS_DIR / "reference_points_TEMPLATE.geojson", driver="GeoJSON")
    _labeling_sheets(df)
    return df


def _labeling_sheets(df: pd.DataFrame):
    """Lembar bantu: komposit RGB dan false color (NIR-SWIR) tiap tahun dengan nomor titik."""
    from .figures import _extent
    for y in C.YEARS:
        with rasterio.open(C.preprocessed_path(y)) as s:
            sr = s.read(); prof = s.profile
        fig, axs = plt.subplots(1, 2, figsize=(20, 10))
        for ax, (bands, title) in zip(axs, [((2, 1, 0), "True color R-G-B"), ((4, 3, 2), "False color SWIR1-NIR-Red (air = gelap)")]):
            img = np.dstack([sr[b] for b in bands])
            lo, hi = np.nanpercentile(img, (2, 98))
            img = np.nan_to_num(np.clip((img - lo) / (hi - lo), 0, 1), nan=1)
            ax.imshow(img, extent=_extent(prof))
            ax.scatter(df.x, df.y, s=14, facecolor="none", edgecolor="red", lw=0.8)
            for _, r in df.iterrows():
                ax.annotate(str(r.point_id), (r.x, r.y), fontsize=5.5, color="yellow", xytext=(2, 2), textcoords="offset points")
            ax.set_title(f"{title} {y} - titik kandidat label (isi label_{y} di reference_points.csv)")
        fig.text(0.01, 0.01, C.ATTRIBUTION, fontsize=7)
        fig.savefig(C.LABELS_DIR / f"labeling_sheet_{y}.png", dpi=170, bbox_inches="tight")
        plt.close(fig)


# ---------------------------------------------------------------- dataset & split
def load_labeled_samples(labels: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for y in C.YEARS:
        col = f"label_{y}"
        lab = labels[labels[col].notna()].copy()
        if lab.empty:
            continue
        stack, prof = feature_stack(y)
        X = sample_features(stack, prof["transform"], lab.x.values, lab.y.values)
        d = pd.DataFrame(X, columns=FEATURES)
        d["label"] = lab[col].astype(int).values
        d["year"] = y
        d["point_id"] = lab.point_id.values
        d["x"], d["y"] = lab.x.values, lab.y.values
        rows.append(d)
    df = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return df.dropna(subset=FEATURES)


def spatial_groups(x, y, block=C.SPATIAL_BLOCK_M):
    """ID blok spasial (block x block m). Titik yang sama di dua tahun berada di blok yang sama,
    sehingga tidak bisa muncul sekaligus di train dan test (mencegah leakage)."""
    return (np.floor(np.asarray(x) / block).astype(int) * 100000 + np.floor(np.asarray(y) / block).astype(int))


def load_holdout_plan(path) -> pd.DataFrame:
    """Muat rencana split TRAIN/TEST independen dari `verification_plan.csv`.

    Rencana harus berisi satu baris unik per (point_id, year). Bila kolom x/y ada,
    fungsi juga menolak blok 1 km yang muncul di TRAIN dan TEST sekaligus.
    """
    path = Path(path)
    plan = pd.read_csv(path)
    need = {"point_id", "year", "split_role"}
    missing = need - set(plan.columns)
    if missing:
        raise ValueError(f"Rencana holdout tidak lengkap: {sorted(missing)}")
    plan = plan.copy()
    plan["point_id"] = pd.to_numeric(plan["point_id"], errors="raise").astype(int)
    plan["year"] = pd.to_numeric(plan["year"], errors="raise").astype(int)
    plan["split_role"] = plan["split_role"].astype(str).str.strip().str.upper()
    bad = ~plan["split_role"].isin(["TRAIN", "TEST"])
    if bad.any():
        raise ValueError(f"split_role harus TRAIN/TEST; nilai tidak valid: {sorted(plan.loc[bad, 'split_role'].unique())}")
    if plan.duplicated(["point_id", "year"]).any():
        raise ValueError("Rencana holdout memiliki duplikat (point_id, year).")
    if {"x", "y"}.issubset(plan.columns):
        block = spatial_groups(plan.x, plan.y)
        roles_per_block = plan.assign(_block=block).groupby("_block")["split_role"].nunique()
        leak = roles_per_block[roles_per_block > 1]
        if len(leak):
            raise ValueError(f"{len(leak)} blok 1 km muncul di TRAIN dan TEST; rencana tidak independen.")
    return plan


def holdout_split(df: pd.DataFrame, plan: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, dict]:
    """Filter baris berlabel ke rencana dan kembalikan indeks TRAIN/TEST.

    Baris berlabel di luar rencana tidak dipakai pada mode holdout. Blok spasial
    TRAIN dan TEST diverifikasi tidak bertumpang tindih.
    """
    merged = df.merge(plan[["point_id", "year", "split_role"]], on=["point_id", "year"],
                      how="inner", validate="many_to_one").reset_index(drop=True)
    if merged.empty:
        raise ValueError("Tidak ada baris berlabel yang cocok dengan rencana holdout.")
    tr = np.flatnonzero(merged["split_role"].to_numpy() == "TRAIN")
    te = np.flatnonzero(merged["split_role"].to_numpy() == "TEST")
    if len(tr) == 0 or len(te) == 0:
        raise ValueError(f"Rencana holdout harus memiliki label di TRAIN dan TEST; train={len(tr)}, test={len(te)}.")
    groups = spatial_groups(merged.x, merged.y)
    overlap = set(groups[tr]) & set(groups[te])
    if overlap:
        raise ValueError(f"Kebocoran blok spasial antara TRAIN dan TEST: {sorted(overlap)[:5]}")
    if merged.label.iloc[tr].nunique() < 2 or merged.label.iloc[te].nunique() < 2:
        raise ValueError("TRAIN dan TEST masing-masing harus memuat LAND dan WATER.")
    info = {
        "n_labeled_used": int(len(merged)),
        "n_labeled_outside_plan": int(len(df) - len(merged)),
        "n_train": int(len(tr)), "n_test": int(len(te)),
        "n_train_blocks": int(len(np.unique(groups[tr]))),
        "n_test_blocks": int(len(np.unique(groups[te]))),
        "class_counts_train": {C.CLASS_NAMES[k]: int(v) for k, v in merged.label.iloc[tr].value_counts().items()},
        "class_counts_test": {C.CLASS_NAMES[k]: int(v) for k, v in merged.label.iloc[te].value_counts().items()},
    }
    return merged, tr, te, info


def spatial_split(df: pd.DataFrame, test_size=C.TEST_FRACTION, seed=C.RANDOM_STATE, tries=200):
    """GroupShuffleSplit berbasis blok; ulangi seed sampai kedua kelas ada di train & test."""
    groups = spatial_groups(df.x, df.y)
    for k in range(tries):
        gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed + k)
        tr, te = next(gss.split(df, df.label, groups))
        if df.label.iloc[tr].nunique() == 2 and df.label.iloc[te].nunique() == 2:
            return tr, te, seed + k
    raise ValueError("Tidak menemukan split spasial dengan dua kelas di train dan test; tambah label.")


# ---------------------------------------------------------------- training & evaluasi
def metrics_dict(y_true, y_pred) -> dict:
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision_perairan": precision_score(y_true, y_pred, pos_label=1, zero_division=0),
        "recall_perairan": recall_score(y_true, y_pred, pos_label=1, zero_division=0),
        "f1_perairan": f1_score(y_true, y_pred, pos_label=1, zero_division=0),
        "precision_daratan": precision_score(y_true, y_pred, pos_label=0, zero_division=0),
        "recall_daratan": recall_score(y_true, y_pred, pos_label=0, zero_division=0),
        "f1_daratan": f1_score(y_true, y_pred, pos_label=0, zero_division=0),
        "f1_macro": f1_score(y_true, y_pred, average="macro", zero_division=0),
        "f1_weighted": f1_score(y_true, y_pred, average="weighted", zero_division=0),
        "iou_perairan": jaccard_score(y_true, y_pred, pos_label=1, zero_division=0),
        "iou_daratan": jaccard_score(y_true, y_pred, pos_label=0, zero_division=0),
        "iou_macro": jaccard_score(y_true, y_pred, average="macro", zero_division=0),
    }


def check_labels(labels: pd.DataFrame) -> list[str]:
    """Kembalikan daftar masalah pemblokir (blocking) pada label referensi."""
    return validate_labels(labels)["blocking_problems"]


def validate_labels(labels: pd.DataFrame) -> dict:
    """Validasi komprehensif label referensi Anggota 3 (8 kriteria kesiapan & integritas)."""
    problems: list[str] = []
    warnings: list[str] = []

    # 1. Duplikasi ID dan koordinat
    dup_id = int(labels["point_id"].duplicated().sum()) if "point_id" in labels else 0
    dup_xy = int(labels.duplicated(subset=["x", "y"]).sum()) if {"x", "y"}.issubset(labels.columns) else 0
    if dup_id:
        problems.append(f"Terdapat {dup_id} point_id duplikat.")
    if dup_xy:
        problems.append(f"Terdapat {dup_xy} koordinat (x, y) duplikat.")

    # 2. Koordinat valid & berada pada piksel fitur valid
    coord_ok = bool(
        {"x", "y", "lon", "lat"}.issubset(labels.columns)
        and np.all(np.isfinite(labels[["x", "y", "lon", "lat"]].values))
    )
    if not coord_ok:
        problems.append("Koordinat x/y/lon/lat tidak lengkap atau mengandung NaN/Inf.")

    # 3. Kelas yang diperbolehkan (0/1) & jumlah label lengkap
    per_year_counts = {}
    labeled_any = pd.Series(False, index=labels.index)
    for y in C.YEARS:
        col = f"label_{y}"
        if col not in labels.columns:
            problems.append(f"Kolom {col} tidak ditemukan.")
            continue
        non_na = labels[col].notna()
        labeled_any |= non_na
        bad = non_na & ~labels[col].isin([0, 1])
        if bad.any():
            problems.append(f"{col} berisi nilai selain 0/1 pada point_id {labels.point_id[bad].tolist()[:10]}")
        vals = labels.loc[non_na & ~bad, col].astype(int)
        per_year_counts[str(y)] = {
            "total": int(len(vals)),
            "daratan_0": int((vals == 0).sum()),
            "perairan_1": int((vals == 1).sum()),
        }

    total_labels = sum(v["total"] for v in per_year_counts.values())
    if total_labels < MIN_LABELS:
        problems.append(f"Baru {total_labels} label terisi; minimal {MIN_LABELS} (brief: 100-200 titik/poligon).")

    # 4. Nilai kosong pada kolom penelusuran (labeler, confidence, notes)
    if "labeler" not in labels.columns:
        problems.append("Kolom 'labeler' tidak ada.")
    else:
        lbl_str = labels["labeler"].astype("string").fillna("").str.strip()
        if lbl_str.eq("").all():
            problems.append("Kolom 'labeler' kosong; label harus dapat ditelusuri ke anggota yang membuatnya.")
        elif labeled_any.any() and lbl_str[labeled_any].eq("").any():
            n_miss_lbl = int(lbl_str[labeled_any].eq("").sum())
            problems.append(f"Ada {n_miss_lbl} baris berlabel yang kolom 'labeler'-nya masih kosong.")

    if "confidence" in labels.columns and labeled_any.any():
        conf_empty = int(labels.loc[labeled_any, "confidence"].astype("string").fillna("").str.strip().eq("").sum())
        if conf_empty:
            warnings.append(f"{conf_empty} baris berlabel belum mengisi kolom 'confidence' (tinggi/sedang/rendah).")

    # 5. Konsistensi antar-tahun & validitas piksel fitur pada baris berlabel
    both_mask = labels["label_2016"].isin([0, 1]) & labels["label_2026"].isin([0, 1]) if {"label_2016", "label_2026"}.issubset(labels.columns) else pd.Series(False, index=labels.index)
    transitions = {}
    if both_mask.any():
        l16 = labels.loc[both_mask, "label_2016"].astype(int)
        l26 = labels.loc[both_mask, "label_2026"].astype(int)
        transitions = {
            "both_years_labeled": int(both_mask.sum()),
            "tetap_daratan_0_0": int(((l16 == 0) & (l26 == 0)).sum()),
            "tetap_perairan_1_1": int(((l16 == 1) & (l26 == 1)).sum()),
            "daratan_ke_perairan_0_1": int(((l16 == 0) & (l26 == 1)).sum()),
            "perairan_ke_daratan_1_0": int(((l16 == 1) & (l26 == 0)).sum()),
        }

    # 6. Keterwakilan kedua kelas & potensi kebocoran spasial
    total_0 = sum(v["daratan_0"] for v in per_year_counts.values())
    total_1 = sum(v["perairan_1"] for v in per_year_counts.values())
    if total_labels >= MIN_LABELS and (total_0 == 0 or total_1 == 0):
        problems.append("Hanya satu kelas yang terisi; kedua kelas (0=Daratan, 1=Perairan) wajib terwakili.")
    elif total_labels >= MIN_LABELS and min(total_0, total_1) < 10:
        warnings.append(f"Ketidakseimbangan kelas ekstrem: Daratan={total_0}, Perairan={total_1}.")

    n_blocks_total = int(len(np.unique(spatial_groups(labels.x, labels.y)))) if coord_ok else 0
    n_blocks_labeled = int(len(np.unique(spatial_groups(labels.loc[labeled_any, "x"], labels.loc[labeled_any, "y"])))) if (coord_ok and labeled_any.any()) else 0
    if total_labels >= MIN_LABELS and n_blocks_labeled < 4:
        problems.append(f"Label hanya tersebar pada {n_blocks_labeled} blok spasial 1 km; terlalu sedikit untuk split train/test tanpa kebocoran.")

    # 7. Validasi piksel fitur pada koordinat kandidat (pastikan bukan NoData)
    valid_feature_points = {}
    if coord_ok and all(C.preprocessed_path(y).exists() and (C.INDICES_DIR / f"landsat_{y}_MNDWI.tif").exists() for y in C.YEARS):
        for y in C.YEARS:
            st, prof = feature_stack(y)
            X = sample_features(st, prof["transform"], labels.x.values, labels.y.values)
            fin = np.all(np.isfinite(X), axis=1)
            valid_feature_points[str(y)] = int(fin.sum())
            col = f"label_{y}"
            if col in labels.columns:
                bad_px = labels[col].notna() & (~fin)
                if bad_px.any():
                    problems.append(f"{int(bad_px.sum())} titik berlabel pada {y} jatuh di piksel NoData/awan.")

    return {
        "status": "READY" if not problems else "BLOCKED",
        "total_candidate_points": int(len(labels)),
        "total_labels_filled": int(total_labels),
        "per_year_counts": per_year_counts,
        "class_totals": {"daratan_0": total_0, "perairan_1": total_1},
        "year_transitions": transitions,
        "duplicates": {"point_id": dup_id, "xy": dup_xy},
        "spatial_blocks_1km": {"total_candidate_blocks": n_blocks_total, "labeled_blocks": n_blocks_labeled},
        "valid_feature_points": valid_feature_points,
        "blocking_problems": problems,
        "warnings": warnings,
    }


def train_and_evaluate(labels_csv=LABELS_CSV, out_dir=None, predict_rasters=True, tag="", holdout_plan=None) -> dict:
    out_dir = out_dir or C.METRICS_DIR
    labels = pd.read_csv(labels_csv)
    problems = check_labels(labels)
    if problems:
        return {"status": "BLOCKED", "problems": problems, "holdout_plan": str(holdout_plan) if holdout_plan else None}
    df = load_labeled_samples(labels)
    holdout_info = None
    if holdout_plan:
        try:
            holdout_plan_df = load_holdout_plan(holdout_plan)
            df, tr, te, holdout_info = holdout_split(df, holdout_plan_df)
        except ValueError as exc:
            return {"status": "BLOCKED", "problems": [str(exc)],
                    "holdout_plan": str(holdout_plan)}
        used_seed = None
        split_text = (f"Holdout rencana: {holdout_info['n_train']} TRAIN / {holdout_info['n_test']} TEST "
                      f"({holdout_info['n_train_blocks']} vs {holdout_info['n_test_blocks']} blok "
                      f"{C.SPATIAL_BLOCK_M} m, tanpa tumpang tindih)")
    else:
        tr, te, used_seed = spatial_split(df)
        split_text = (f"GroupShuffleSplit blok spasial {C.SPATIAL_BLOCK_M} m, "
                      f"test {C.TEST_FRACTION:.0%}, seed {used_seed}")
    groups = spatial_groups(df.x, df.y)
    assert len(set(groups[tr]) & set(groups[te])) == 0, "Kebocoran blok spasial terdeteksi antara train dan test!"
    Xtr, ytr, Xte, yte = df[FEATURES].iloc[tr], df.label.iloc[tr], df[FEATURES].iloc[te], df.label.iloc[te]
    rf = RandomForestClassifier(**C.RF_PARAMS).fit(Xtr, ytr)
    pred = rf.predict(Xte)
    # Diagnostik overfitting / underfitting (train vs test gap, OOB, & Spatial CV di dalam TRAIN)
    m_train = metrics_dict(ytr, rf.predict(Xtr))
    oob_acc = float(rf.oob_score_) if hasattr(rf, "oob_score_") else None
    cv_scores = []
    tr_groups = groups[tr]
    n_tr_blocks = int(len(np.unique(tr_groups)))
    if n_tr_blocks >= 3 and int(ytr.value_counts().min()) >= 3:
        n_splits = min(3, n_tr_blocks, int(ytr.value_counts().min()))
        sgkf = StratifiedGroupKFold(n_splits=n_splits)
        cv_params = {k: v for k, v in C.RF_PARAMS.items() if k != "oob_score"}
        for cv_tr, cv_va in sgkf.split(Xtr, ytr, tr_groups):
            if ytr.iloc[cv_tr].nunique() < 2 or ytr.iloc[cv_va].nunique() < 2:
                continue
            m_cv = RandomForestClassifier(**cv_params).fit(Xtr.iloc[cv_tr], ytr.iloc[cv_tr])
            cv_scores.append(float(f1_score(ytr.iloc[cv_va], m_cv.predict(Xtr.iloc[cv_va]), average="macro", zero_division=0)))
    # Baseline pembanding pada titik uji yang SAMA: MNDWI > 0, NDWI > 0, serta Otsu jika tersedia
    m = metrics_dict(yte, pred)
    gap_f1 = round(float(m_train["f1_macro"] - m["f1_macro"]), 4)
    gap_acc = round(float(m_train["accuracy"] - m["accuracy"]), 4)
    if m_train["f1_macro"] < 0.75 and m["f1_macro"] < 0.75:
        fit_diag = "PERINGATAN_UNDERFITTING"
    elif gap_f1 > 0.10:
        fit_diag = "PERINGATAN_OVERFITTING"
    else:
        fit_diag = "SEHAT (Generalisasi Baik)"
    gen_diag = {
        "fit_diagnosis": fit_diag,
        "train_f1_macro": round(float(m_train["f1_macro"]), 4),
        "test_f1_macro": round(float(m["f1_macro"]), 4),
        "train_test_f1_macro_gap": gap_f1,
        "train_accuracy": round(float(m_train["accuracy"]), 4),
        "test_accuracy": round(float(m["accuracy"]), 4),
        "train_test_accuracy_gap": gap_acc,
        "oob_accuracy": round(oob_acc, 4) if oob_acc is not None else None,
        "spatial_cv_folds": len(cv_scores),
        "spatial_cv_f1_macro_mean": round(float(np.mean(cv_scores)), 4) if cv_scores else None,
        "spatial_cv_f1_macro_std": round(float(np.std(cv_scores)), 4) if cv_scores else None,
    }
    base_mndwi = metrics_dict(yte, (Xte["MNDWI"] > 0).astype(int))
    base_ndwi = metrics_dict(yte, (Xte["NDWI"] > 0).astype(int))

    seg_csv = C.METRICS_DIR / "segmentation_thresholds.csv"
    base_mndwi_otsu, base_ndwi_otsu = None, None
    otsu_maps: dict[str, dict[int, float]] = {}
    if seg_csv.exists():
        seg_df = pd.read_csv(seg_csv)
        te_years = df["year"].iloc[te].values
        for idx_name, target_dict in [("MNDWI", "mndwi_otsu"), ("NDWI", "ndwi_otsu")]:
            th_map = dict(zip(seg_df.loc[(seg_df["index"] == idx_name) & (seg_df["method"] == "otsu"), "year"],
                              seg_df.loc[(seg_df["index"] == idx_name) & (seg_df["method"] == "otsu"), "threshold"]))
            otsu_maps[idx_name] = {int(k): float(v) for k, v in th_map.items()}
            if all(int(y) in otsu_maps[idx_name] for y in np.unique(te_years)):
                th_vec = np.array([otsu_maps[idx_name][int(y)] for y in te_years])
                yp = (Xte[idx_name].values > th_vec).astype(int)
                if target_dict == "mndwi_otsu":
                    base_mndwi_otsu = metrics_dict(yte, yp)
                else:
                    base_ndwi_otsu = metrics_dict(yte, yp)

    per_year_test = {}
    per_year_rows = []
    te_df = df.iloc[te].copy()
    te_df["pred"] = pred
    for y, gy in te_df.groupby("year"):
        y_int = int(y)
        cls_counts = {C.CLASS_NAMES[k]: int(v) for k, v in gy["label"].value_counts().items()}
        rf_m = metrics_dict(gy["label"], gy["pred"])
        m0_m = metrics_dict(gy["label"], (gy["MNDWI"] > 0).astype(int))
        n0_m = metrics_dict(gy["label"], (gy["NDWI"] > 0).astype(int))
        entry = {
            "n_test": int(len(gy)),
            "class_counts_test": cls_counts,
            "rf": rf_m,
            "mndwi0": m0_m,
            "ndwi0": n0_m,
        }
        per_year_rows.append({"year": y_int, "method": "Random Forest (gabungan 2016+2026)", "n_test": int(len(gy)), **rf_m})
        per_year_rows.append({"year": y_int, "method": "MNDWI > 0", "n_test": int(len(gy)), **m0_m})
        per_year_rows.append({"year": y_int, "method": "NDWI > 0", "n_test": int(len(gy)), **n0_m})
        if y_int in otsu_maps.get("MNDWI", {}):
            mo_m = metrics_dict(gy["label"], (gy["MNDWI"] > otsu_maps["MNDWI"][y_int]).astype(int))
            entry["mndwi_otsu"] = mo_m
            per_year_rows.append({"year": y_int, "method": "MNDWI Otsu", "n_test": int(len(gy)), **mo_m})
        if y_int in otsu_maps.get("NDWI", {}):
            no_m = metrics_dict(gy["label"], (gy["NDWI"] > otsu_maps["NDWI"][y_int]).astype(int))
            entry["ndwi_otsu"] = no_m
            per_year_rows.append({"year": y_int, "method": "NDWI Otsu", "n_test": int(len(gy)), **no_m})
        per_year_test[str(y_int)] = entry

    cm = confusion_matrix(yte, pred, labels=[0, 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {
        "status": "DONE", "tag": tag,
        "n_samples": int(len(df)), "n_train": int(len(tr)), "n_test": int(len(te)),
        "class_counts_train": {C.CLASS_NAMES[k]: int(v) for k, v in ytr.value_counts().items()},
        "class_counts_test": {C.CLASS_NAMES[k]: int(v) for k, v in yte.value_counts().items()},
        "split": split_text,
        "split_seed": used_seed,
        "holdout_plan": str(holdout_plan) if holdout_plan else None,
        "holdout_info": holdout_info,
        "rf_params": C.RF_PARAMS, "features": FEATURES,
        "metrics_rf_train": m_train,
        "generalization_diagnostics": gen_diag,
        "metrics_rf_test": m, "metrics_mndwi0_test": base_mndwi, "metrics_ndwi0_test": base_ndwi,
        "metrics_mndwi_otsu_test": base_mndwi_otsu, "metrics_ndwi_otsu_test": base_ndwi_otsu,
        "metrics_per_year_test": per_year_test,
        "confusion_matrix_rf_test": cm.tolist(),
        "feature_importance": dict(zip(FEATURES, rf.feature_importances_.round(4).tolist())),
        "classification_report": classification_report(yte, pred, target_names=["Daratan", "Perairan"], output_dict=True),
    }
    (out_dir / f"rf_evaluation{tag}.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")

    # Tabel perbandingan CSV: Random Forest vs MNDWI > 0, MNDWI Otsu, NDWI > 0, NDWI Otsu
    comp_rows = [{"method": "Random Forest", **m}, {"method": "MNDWI > 0", **base_mndwi}, {"method": "NDWI > 0", **base_ndwi}]
    if base_mndwi_otsu:
        comp_rows.append({"method": "MNDWI Otsu", **base_mndwi_otsu})
    if base_ndwi_otsu:
        comp_rows.append({"method": "NDWI Otsu", **base_ndwi_otsu})
    comp_df = pd.DataFrame(comp_rows)
    comp_df.to_csv(out_dir / f"rf_method_comparison{tag}.csv", index=False)
    if per_year_rows:
        pd.DataFrame(per_year_rows).to_csv(out_dir / f"rf_per_year_test_comparison{tag}.csv", index=False)

    # Confusion matrix & feature importance PNG
    fig, ax = plt.subplots(figsize=(5, 4.5))
    ConfusionMatrixDisplay(cm, display_labels=["Daratan", "Perairan"]).plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(f"Confusion matrix Random Forest (data uji, n={len(te)}){tag}")
    ax.set_xlabel("Prediksi"); ax.set_ylabel("Label referensi")
    fig.text(0.01, 0.005, f"Sumber: {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.", fontsize=6.5, color="0.35")
    fig.savefig(out_dir / f"rf_confusion_matrix{tag}.png", dpi=150, bbox_inches="tight"); plt.close(fig)

    fi = pd.Series(rf.feature_importances_, index=FEATURES).sort_values(ascending=True)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    fi.plot(kind="barh", ax=ax, color="#2563eb", edgecolor="black", linewidth=0.4)
    ax.set_title(f"Feature importance Random Forest (8 fitur Landsat 8){tag}")
    ax.set_xlabel("Mean decrease in impurity (tanpa satuan)")
    ax.set_ylabel("Fitur")
    ax.grid(axis="x", alpha=0.3)
    fig.text(0.01, 0.005, f"Sumber: {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.", fontsize=6.5, color="0.35")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out_dir / f"rf_feature_importance{tag}.png", dpi=150, bbox_inches="tight"); plt.close(fig)

    if predict_rasters:
        C.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(rf, C.MODEL_DIR / "random_forest.joblib")
        res["raster_comparison"] = predict_and_compare(rf, out_dir=out_dir, tag=tag)
        (out_dir / f"rf_evaluation{tag}.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    return res


def predict_and_compare(rf, out_dir: Path | None = None, tag: str = "", fig_dir: Path | None = None) -> list[dict]:
    """Prediksi raster per tahun dan bandingkan piksel-per-piksel dengan MNDWI > 0, MNDWI Otsu, & NDWI > 0."""
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    out_dir = Path(out_dir or C.METRICS_DIR)
    fig_dir = Path(fig_dir or C.FIGURES_DIR)
    C.CLASSIFICATION_DIR.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    out = []
    fig, axs = plt.subplots(len(C.YEARS), 4, figsize=(16, 4.85 * len(C.YEARS)))
    if len(C.YEARS) == 1:
        axs = np.atleast_2d(axs)
    cmap_cls = ListedColormap(["#c9a96e", "#2b7bba"])
    cmap_diff = ListedColormap(["#e5e7eb", "#ef4444", "#22c55e"])  # 0=sama, 1=RF air/MNDWI darat, 2=RF darat/MNDWI air

    for r_i, y in enumerate(C.YEARS):
        stack, prof = feature_stack(y)
        flat = stack.reshape(stack.shape[0], -1).T
        ok = np.all(np.isfinite(flat), axis=1)
        pred = np.full(flat.shape[0], 255, "uint8")
        pred[ok] = rf.predict(pd.DataFrame(flat[ok], columns=FEATURES)).astype("uint8")
        pred = pred.reshape(stack.shape[1:])
        p = prof.copy(); p.update(count=1, dtype="uint8", nodata=255, compress="deflate")
        with rasterio.open(C.CLASSIFICATION_DIR / f"rf_landwater_{y}.tif", "w", **p) as d:
            d.write(pred, 1); d.update_tags(classes="0=daratan,1=perairan,255=NoData", model="RandomForestClassifier")
        with rasterio.open(C.MASKS_DIR / f"landsat_{y}_MNDWI_zero_water.tif") as s:
            mn0 = s.read(1)
        with rasterio.open(C.MASKS_DIR / f"landsat_{y}_MNDWI_otsu_water.tif") as s:
            mno = s.read(1)
        with rasterio.open(C.MASKS_DIR / f"landsat_{y}_NDWI_zero_water.tif") as s:
            nd0 = s.read(1)

        v = (pred != 255) & (mn0 != 255)
        vo = (pred != 255) & (mno != 255)
        vn = (pred != 255) & (nd0 != 255)
        out.append({
            "year": y,
            "valid_pixels": int(v.sum()),
            "pixel_agreement_rf_vs_mndwi0": round(float((pred[v] == mn0[v]).mean()), 4),
            "pixel_agreement_rf_vs_mndwi_otsu": round(float((pred[vo] == mno[vo]).mean()), 4),
            "pixel_agreement_rf_vs_ndwi0": round(float((pred[vn] == nd0[vn]).mean()), 4),
            "rf_water_ha": round(float((pred == 1).sum() * 0.09), 2),
            "mndwi0_water_ha": round(float((mn0 == 1).sum() * 0.09), 2),
            "mndwi_otsu_water_ha": round(float((mno == 1).sum() * 0.09), 2),
            "ndwi0_water_ha": round(float((nd0 == 1).sum() * 0.09), 2),
        })

        tr = prof["transform"]
        ext = [tr.c, tr.c + tr.a * prof["width"], tr.f + tr.e * prof["height"], tr.f]
        diff = np.full(pred.shape, np.nan, dtype=float)
        diff[v] = 0.0
        diff[v & (pred == 1) & (mn0 == 0)] = 1.0
        diff[v & (pred == 0) & (mn0 == 1)] = 2.0
        panels = [
            (np.where(pred == 255, np.nan, pred.astype(float)), cmap_cls, 1, f"{y}: Prediksi Random Forest"),
            (np.where(mn0 == 255, np.nan, mn0.astype(float)), cmap_cls, 1, f"{y}: MNDWI > 0"),
            (np.where(mno == 255, np.nan, mno.astype(float)), cmap_cls, 1, f"{y}: MNDWI Otsu"),
            (diff, cmap_diff, 2, f"{y}: Beda RF vs MNDWI > 0"),
        ]
        for c_i, (arr, cm, vmax, ttl) in enumerate(panels):
            cm_use = cm.copy(); cm_use.set_bad("0.88")
            axs[r_i, c_i].imshow(arr, cmap=cm_use, vmin=0, vmax=vmax, extent=ext, interpolation="nearest")
            axs[r_i, c_i].set_title(ttl, fontsize=9.5, fontweight="bold", pad=7)
            axs[r_i, c_i].set_xlabel("Easting (m)", fontsize=7.5)
            if c_i == 0:
                axs[r_i, c_i].set_ylabel("Northing (m)", fontsize=7.5)
            else:
                axs[r_i, c_i].set_ylabel("")
            axs[r_i, c_i].ticklabel_format(style="plain"); axs[r_i, c_i].tick_params(labelsize=6.5)

    pd.DataFrame(out).to_csv(out_dir / f"rf_raster_comparison{tag}.csv", index=False)
    handles = [
        Patch(color="#c9a96e", label="Daratan (0)"),
        Patch(color="#2b7bba", label="Perairan (1)"),
        Patch(color="#ef4444", label="RF Air / MNDWI Darat"),
        Patch(color="#22c55e", label="RF Darat / MNDWI Air"),
        Patch(color="0.88", label="NoData (255)"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.038), ncol=5, fontsize=8.5, frameon=True)
    fig.suptitle(f"Perbandingan Peta Klasifikasi Random Forest vs MNDWI > 0 & MNDWI Otsu{tag}", fontsize=11.5, fontweight="bold", y=0.97)
    fig.text(0.01, 0.008, f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.", fontsize=7, color="0.35")
    fig.subplots_adjust(left=0.055, right=0.985, top=0.90, bottom=0.115, hspace=0.36, wspace=0.22)
    fig.savefig(fig_dir / f"10_rf_prediction_comparison{tag}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Random Forest daratan/perairan CoastWatch AI.")
    parser.add_argument("command", nargs="?", default="train", choices=["template", "validate", "train"])
    parser.add_argument("--labels", type=Path, default=LABELS_CSV, help="CSV label referensi.")
    parser.add_argument("--holdout-plan", type=Path, default=None,
                        help="CSV rencana split TRAIN/TEST independen (mis. verification_plan.csv).")
    parser.add_argument("--tag", default="", help="Sufiks nama output, mis. '_final'.")
    parser.add_argument("--no-rasters", action="store_true",
                        help="Jangan prediksi raster / simpan model final (evaluasi saja).")
    args = parser.parse_args()
    if args.command == "template":
        print(make_label_template().head())
    elif args.command == "validate":
        print(json.dumps(validate_labels(pd.read_csv(args.labels)), indent=2, default=float))
    else:
        print(json.dumps(train_and_evaluate(labels_csv=args.labels, tag=args.tag,
                                            predict_rasters=not args.no_rasters,
                                            holdout_plan=args.holdout_plan),
                         indent=2, default=float))
