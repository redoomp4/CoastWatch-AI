"""Tahap 3 (Anggota 3): Random Forest daratan/perairan + evaluasi + perbandingan dengan MNDWI.

Label referensi WAJIB dari interpretasi visual manusia (lihat documentation/labeling_guide.md).
File label: dataset/labels/reference_points.csv  (dibuat sebagai template oleh make_label_template()).
Kolom wajib diisi tim: label_2016, label_2026 (0 = daratan, 1 = perairan, kosong = ragu/tidak dipakai),
labeler, confidence (tinggi/sedang/rendah).

    python -m src.classification template   # buat template titik kandidat + lembar bantu label
    python -m src.classification train      # training & evaluasi (hanya jika label sudah terisi)
"""
from __future__ import annotations

import json
import sys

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
                             f1_score, precision_score, recall_score)
from sklearn.model_selection import GroupShuffleSplit

from . import config as C

LABELS_CSV = C.LABELS_DIR / "reference_points.csv"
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
    }


def check_labels(labels: pd.DataFrame) -> list[str]:
    problems = []
    for y in C.YEARS:
        col = f"label_{y}"
        bad = labels[col].notna() & ~labels[col].isin([0, 1])
        if bad.any():
            problems.append(f"{col} berisi nilai selain 0/1 pada point_id {labels.point_id[bad].tolist()[:10]}")
    n = int(labels[[f"label_{y}" for y in C.YEARS]].notna().sum().sum())
    if n < MIN_LABELS:
        problems.append(f"Baru {n} label terisi; minimal {MIN_LABELS} (brief: 100-200 titik/poligon).")
    if labels.labeler.astype("string").fillna("").str.strip().eq("").all():
        problems.append("Kolom 'labeler' kosong; label harus dapat ditelusuri ke anggota yang membuatnya.")
    return problems


def train_and_evaluate(labels_csv=LABELS_CSV, out_dir=None, predict_rasters=True, tag="") -> dict:
    out_dir = out_dir or C.METRICS_DIR
    labels = pd.read_csv(labels_csv)
    problems = check_labels(labels)
    if problems:
        return {"status": "BLOCKED", "problems": problems}
    df = load_labeled_samples(labels)
    tr, te, used_seed = spatial_split(df)
    Xtr, ytr, Xte, yte = df[FEATURES].iloc[tr], df.label.iloc[tr], df[FEATURES].iloc[te], df.label.iloc[te]
    rf = RandomForestClassifier(**C.RF_PARAMS).fit(Xtr, ytr)
    pred = rf.predict(Xte)
    # Baseline pembanding pada titik uji yang SAMA: MNDWI > 0 dan NDWI > 0
    m = metrics_dict(yte, pred)
    base_mndwi = metrics_dict(yte, (Xte["MNDWI"] > 0).astype(int))
    base_ndwi = metrics_dict(yte, (Xte["NDWI"] > 0).astype(int))
    cm = confusion_matrix(yte, pred, labels=[0, 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {
        "status": "DONE", "tag": tag,
        "n_samples": int(len(df)), "n_train": int(len(tr)), "n_test": int(len(te)),
        "class_counts_train": {C.CLASS_NAMES[k]: int(v) for k, v in ytr.value_counts().items()},
        "class_counts_test": {C.CLASS_NAMES[k]: int(v) for k, v in yte.value_counts().items()},
        "split": f"GroupShuffleSplit blok spasial {C.SPATIAL_BLOCK_M} m, test {C.TEST_FRACTION:.0%}, seed {used_seed}",
        "rf_params": C.RF_PARAMS, "features": FEATURES,
        "metrics_rf_test": m, "metrics_mndwi0_test": base_mndwi, "metrics_ndwi0_test": base_ndwi,
        "confusion_matrix_rf_test": cm.tolist(),
        "feature_importance": dict(zip(FEATURES, rf.feature_importances_.round(4).tolist())),
        "classification_report": classification_report(yte, pred, target_names=["Daratan", "Perairan"], output_dict=True),
    }
    (out_dir / f"rf_evaluation{tag}.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    fig, ax = plt.subplots(figsize=(5, 4.5))
    ConfusionMatrixDisplay(cm, display_labels=["Daratan", "Perairan"]).plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(f"Confusion matrix Random Forest (data uji, n={len(te)}){tag}")
    ax.set_xlabel("Prediksi"); ax.set_ylabel("Label referensi")
    fig.savefig(out_dir / f"rf_confusion_matrix{tag}.png", dpi=150, bbox_inches="tight"); plt.close(fig)
    if predict_rasters:
        C.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(rf, C.MODEL_DIR / "random_forest.joblib")
        res["raster_comparison"] = predict_and_compare(rf)
        (out_dir / f"rf_evaluation{tag}.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    return res


def predict_and_compare(rf) -> list[dict]:
    """Prediksi raster per tahun dan bandingkan piksel-per-piksel dengan mask MNDWI > 0."""
    out = []
    for y in C.YEARS:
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
            mn = s.read(1)
        v = (pred != 255) & (mn != 255)
        out.append({"year": y, "pixel_agreement_rf_vs_mndwi0": float((pred[v] == mn[v]).mean()),
                    "rf_water_ha": float((pred == 1).sum() * 0.09), "mndwi_water_ha": float((mn == 1).sum() * 0.09)})
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "train"
    if cmd == "template":
        print(make_label_template().head())
    else:
        print(json.dumps(train_and_evaluate(), indent=2, default=float))
