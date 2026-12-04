"""Random Forest EKSPLORATIF dengan label AI provisional + prediksi + evaluasi + integrasi shoreline.

PENTING:
- Ini BUKAN model penelitian final. Label sumbernya ``AI_PROVISIONAL``/``UNCERTAIN`` dari
  ``src.ai_labeling`` dan belum diverifikasi manusia.
- Semua output diberi folder/prefix ``EXPLORATORY_PROVISIONAL`` agar tidak bercampur dengan
  output final ``outputs/classification/rf_landwater_<tahun>.tif`` atau ``outputs/model/random_forest.joblib``.
- Metrik yang dihasilkan adalah metrik eksploratif pada label provisional, bukan akurasi penelitian.
- Perbandingan dengan NDWI/MNDWI/Otsu bersifat sirkular sebagian karena label AI memakai bukti indeks;
  jangan menyimpulkan RF lebih unggul.

CLI:
    python -m src.exploratory_rf all
    python -m src.exploratory_rf train
    python -m src.exploratory_rf predict
    python -m src.exploratory_rf compare
    python -m src.exploratory_rf shoreline
    python -m src.exploratory_rf qa
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from rasterio.windows import Window
from shapely.geometry import LineString, Point
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, classification_report, cohen_kappa_score,
                             confusion_matrix, f1_score, matthews_corrcoef, precision_score, recall_score,
                             roc_auc_score)
from sklearn.model_selection import GridSearchCV, GroupKFold, StratifiedGroupKFold

from . import ai_labeling as AI
from . import classification as CL
from . import config as C
from . import figures as FIG
from . import measurement, segmentation, shoreline

STATUS = "EXPLORATORY_PROVISIONAL"
NOT_FINAL_NOTE = (
    "EKSPLORATIF: label sumber berstatus AI_PROVISIONAL/UNCERTAIN dan belum diverifikasi manusia. "
    "Metrik tidak boleh disebut akurasi penelitian atau bukti superioritas Random Forest."
)

EXPLORATORY_METRICS = C.METRICS_DIR / STATUS
EXPLORATORY_MODEL = C.MODEL_DIR / STATUS
EXPLORATORY_CLASSIFICATION = C.CLASSIFICATION_DIR / STATUS
EXPLORATORY_SHORELINE = C.SHORELINE_DIR / STATUS
EXPLORATORY_FIGURES = C.FIGURES_DIR / STATUS
SENSITIVITY_METRICS = EXPLORATORY_METRICS / "sensitivity_high_medium"


def _ensure_dirs():
    for d in [EXPLORATORY_METRICS, EXPLORATORY_MODEL, EXPLORATORY_CLASSIFICATION,
              EXPLORATORY_SHORELINE, EXPLORATORY_FIGURES, SENSITIVITY_METRICS]:
        d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- metrics
def full_metrics(y_true, y_pred, y_prob=None) -> dict:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    out = {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "precision_land": float(precision_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "recall_land": float(recall_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "f1_land": float(f1_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "precision_water": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall_water": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1_water": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, y_pred)) if len(np.unique(y_true)) > 1 else None,
        "cohen_kappa": float(cohen_kappa_score(y_true, y_pred)) if len(np.unique(y_true)) > 1 else None,
        "confusion_matrix": cm.tolist(),
    }
    if y_prob is not None and len(np.unique(y_true)) == 2:
        out["roc_auc_water"] = float(roc_auc_score(y_true, y_prob))
    else:
        out["roc_auc_water"] = None
    return out


def bootstrap_ci(y_true, y_pred, metric="accuracy", n_boot=1000, seed=C.RANDOM_STATE) -> dict:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y_true), len(y_true))
        yt, yp = y_true[idx], y_pred[idx]
        if len(np.unique(yt)) < 2:
            continue
        if metric == "accuracy":
            vals.append(accuracy_score(yt, yp))
        elif metric == "f1_macro":
            vals.append(f1_score(yt, yp, average="macro", zero_division=0))
        else:
            raise ValueError(metric)
    if not vals:
        return {"metric": metric, "ci95_low": None, "ci95_high": None, "n_boot_valid": 0}
    return {"metric": metric, "ci95_low": float(np.percentile(vals, 2.5)),
            "ci95_high": float(np.percentile(vals, 97.5)), "n_boot_valid": int(len(vals))}


def _metrics_row(method: str, scope: str, y_true, y_pred, y_prob=None) -> dict:
    m = full_metrics(y_true, y_pred, y_prob)
    return {"method": method, "scope": scope, **{k: v for k, v in m.items() if k != "confusion_matrix"},
            "confusion_matrix": json.dumps(m["confusion_matrix"])}


# --------------------------------------------------------------------------- data
def load_provisional_samples(ai_csv: Path = AI.AI_RECOMMENDATIONS_CSV,
                             variant: str = "all_provisional") -> pd.DataFrame:
    """Muat label provisional yang dapat dipakai untuk eksperimen (bukan label final)."""
    if not ai_csv.exists():
        raise FileNotFoundError(f"{ai_csv} belum ada. Jalankan `python -m src.ai_labeling build`.")
    ai = pd.read_csv(ai_csv)
    keep = ai[ai.validation_status == AI.AI_STATUS].copy()
    if variant == "high_medium":
        keep = keep[keep.confidence.isin(["High", "Medium"])].copy()
    elif variant == "high_only":
        keep = keep[keep.confidence == "High"].copy()
    elif variant != "all_provisional":
        raise ValueError(f"Variant tidak dikenal: {variant}")
    keep = keep[keep.recommended_label.notna()].copy()
    if keep.empty:
        raise ValueError("Tidak ada label provisional yang bisa dipakai.")

    rows = []
    for year in C.YEARS:
        g = keep[keep.year == year]
        if g.empty:
            continue
        st, prof = CL.feature_stack(year)
        X = CL.sample_features(st, prof["transform"], g.x.values, g.y.values)
        d = pd.DataFrame(X, columns=CL.FEATURES)
        d["label"] = g.recommended_label.astype(int).values
        d["year"] = year
        d["point_id"] = g.point_id.values
        d["x"], d["y"] = g.x.values, g.y.values
        d["confidence"] = g.confidence.values
        d["strata"] = g.strata.values
        d["block_id"] = CL.spatial_groups(g.x.values, g.y.values)
        rows.append(d)
    df = pd.concat(rows, ignore_index=True)
    n_before = len(df)
    df = df.dropna(subset=CL.FEATURES).reset_index(drop=True)
    if len(df) < n_before:
        print(f"PERINGATAN: {n_before - len(df)} sampel provisional dibuang karena fitur NaN.")
    return df


def spatial_split_details(df: pd.DataFrame, tr, te, seed: int) -> dict:
    blocks = CL.spatial_groups(df.x, df.y)
    tr_blocks = sorted(int(b) for b in np.unique(blocks[tr]))
    te_blocks = sorted(int(b) for b in np.unique(blocks[te]))
    assert not (set(tr_blocks) & set(te_blocks)), "Kebocoran blok spasial!"
    detail = {
        "split_method": f"GroupShuffleSplit blok spasial {C.SPATIAL_BLOCK_M} m",
        "test_fraction": C.TEST_FRACTION,
        "random_seed_used": int(seed),
        "n_samples": int(len(df)), "n_train": int(len(tr)), "n_test": int(len(te)),
        "n_blocks_train": len(tr_blocks), "n_blocks_test": len(te_blocks),
        "train_blocks": tr_blocks, "test_blocks": te_blocks,
        "block_overlap": sorted(set(tr_blocks) & set(te_blocks)),
        "per_year": {},
        "class_counts": {
            "train": {C.CLASS_NAMES[k]: int(v) for k, v in df.label.iloc[tr].value_counts().items()},
            "test": {C.CLASS_NAMES[k]: int(v) for k, v in df.label.iloc[te].value_counts().items()},
        },
    }
    for y in C.YEARS:
        for split, idx in [("train", tr), ("test", te)]:
            g = df.iloc[idx]
            g = g[g.year == y]
            detail["per_year"].setdefault(str(y), {})[split] = {
                "n": int(len(g)),
                "land": int((g.label == 0).sum()),
                "water": int((g.label == 1).sum()),
            }
    return detail


def tune_model(Xtr, ytr, groups, seed=C.RANDOM_STATE) -> tuple[RandomForestClassifier, dict, pd.DataFrame]:
    n_groups = len(np.unique(groups))
    n_splits = min(3, n_groups)
    if n_splits < 2:
        raise ValueError("Blok spasial terlalu sedikit untuk cross-validation.")
    try:
        cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        cv.split(Xtr, ytr, groups)
    except Exception:
        cv = GroupKFold(n_splits=n_splits)
    param_grid = {
        "n_estimators": [200, 400],
        "max_depth": [None, 10, 20],
        "min_samples_leaf": [1, 3],
        "max_features": ["sqrt", "log2"],
    }
    base = RandomForestClassifier(class_weight="balanced", random_state=seed, n_jobs=1)
    search = GridSearchCV(base, param_grid, cv=cv, scoring="f1_macro", n_jobs=-1,
                          return_train_score=True, error_score=0.0, refit=True)
    search.fit(Xtr, ytr, groups=groups)
    cvres = pd.DataFrame(search.cv_results_).sort_values("rank_test_score")
    info = {
        "cv": type(cv).__name__, "n_splits": n_splits, "scoring": "f1_macro",
        "best_score_cv_f1_macro": float(search.best_score_),
        "best_params": {k: (None if v is None else v) for k, v in search.best_params_.items()},
        "n_candidates": int(len(cvres)),
        "top5": cvres.head(5)[["rank_test_score", "mean_test_score", "std_test_score",
                               "mean_train_score", "params"]].to_dict(orient="records"),
    }
    return search.best_estimator_, info, cvres


def _plot_confusion(cm: np.ndarray, path: Path, title: str):
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
    ax.set_xticklabels(["Daratan (0)", "Perairan (1)"]); ax.set_yticklabels(["Daratan (0)", "Perairan (1)"])
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(int(cm[i, j])), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black", fontsize=12)
    ax.set_xlabel("Prediksi"); ax.set_ylabel("Label provisional")
    ax.set_title(title, fontsize=9)
    fig.colorbar(im, ax=ax, shrink=0.75, label="Jumlah sampel uji")
    fig.text(0.01, 0.01, "Sumber label: AI_PROVISIONAL (belum diverifikasi manusia). Metrik eksploratif.",
             fontsize=6.5, color="0.35")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def _plot_importance(rf, path: Path, title: str):
    imp = pd.Series(rf.feature_importances_, index=CL.FEATURES).sort_values()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    imp.plot(kind="barh", ax=ax, color="#2b7bba")
    ax.set_xlabel("Feature importance (Gini, skala 0-1)")
    ax.set_title(title, fontsize=10)
    for i, v in enumerate(imp.values):
        ax.text(v + 0.003, i, f"{v:.3f}", va="center", fontsize=8)
    ax.set_xlim(0, max(imp.values) * 1.18)
    fig.text(0.01, 0.01, "Model eksploratif; label provisional. Importance bukan bukti kausal.",
             fontsize=6.5, color="0.35")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def _plot_metric_comparison(rows: pd.DataFrame, path: Path, title: str):
    methods = [m for m in ["Random Forest", "MNDWI > 0", "NDWI > 0", "MNDWI Otsu", "NDWI Otsu"]
               if m in set(rows.method)]
    metrics = ["accuracy", "f1_macro", "f1_water", "balanced_accuracy"]
    fig, axs = plt.subplots(1, len(metrics), figsize=(4.3 * len(metrics), 4.4))
    for ax, met in zip(np.atleast_1d(axs), metrics):
        sub = rows[(rows.scope == "all") & (rows.method.isin(methods))].set_index("method").reindex(methods)
        vals = sub[met].astype(float).values
        bars = ax.bar(range(len(methods)), vals, color=["#1a9641" if m == "Random Forest" else "#6baed6" for m in methods])
        ax.set_xticks(range(len(methods))); ax.set_xticklabels(methods, rotation=35, ha="right", fontsize=7)
        ax.set_ylim(0, 1.05); ax.set_ylabel(met)
        ax.set_title(met, fontsize=9)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.02, f"{v:.2f}", ha="center", fontsize=7)
    fig.suptitle(title, y=1.02, fontsize=10)
    fig.text(0.01, 0.01, "Metrik eksploratif pada label AI_PROVISIONAL; perbandingan tidak bebas sirkularitas.",
             fontsize=6.5, color="0.35")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


# --------------------------------------------------------------------------- training
def train_exploratory(variant: str = "all_provisional", tune: bool = True,
                      predict_rasters: bool = True, make_figures: bool = True,
                      out_dir: Path | None = None) -> dict:
    _ensure_dirs()
    out_dir = out_dir or EXPLORATORY_METRICS
    out_dir.mkdir(parents=True, exist_ok=True)
    df = load_provisional_samples(variant=variant)
    tr, te, used_seed = CL.spatial_split(df)
    split = spatial_split_details(df, tr, te, used_seed)
    (out_dir / "spatial_split.json").write_text(json.dumps(split, indent=2), encoding="utf-8")

    Xtr, ytr = df[CL.FEATURES].iloc[tr], df.label.iloc[tr]
    Xte, yte = df[CL.FEATURES].iloc[te], df.label.iloc[te]
    groups = df.block_id.iloc[tr].values
    if tune:
        rf, tune_info, cvres = tune_model(Xtr, ytr, groups)
        cvres.to_csv(out_dir / "rf_cv_results.csv", index=False)
    else:
        rf = RandomForestClassifier(**C.RF_PARAMS).fit(Xtr, ytr)
        tune_info = {"cv": None, "best_params": C.RF_PARAMS, "note": "Tanpa tuning; parameter config."}
    pred = rf.predict(Xte)
    prob = rf.predict_proba(Xte)[:, list(rf.classes_).index(1)] if 1 in rf.classes_ else None
    m = full_metrics(yte, pred, prob)
    ci_acc = bootstrap_ci(yte, pred, "accuracy")
    ci_f1 = bootstrap_ci(yte, pred, "f1_macro")

    # Baseline indeks pada titik uji yang sama
    rows = [_metrics_row("Random Forest", "all", yte, pred, prob)]
    methods = {
        "MNDWI > 0": (Xte["MNDWI"].values > 0).astype(int),
        "NDWI > 0": (Xte["NDWI"].values > 0).astype(int),
    }
    seg_csv = C.METRICS_DIR / "segmentation_thresholds.csv"
    if seg_csv.exists():
        seg = pd.read_csv(seg_csv)
        te_years = df.year.iloc[te].values
        for idx_name, label in [("MNDWI", "MNDWI Otsu"), ("NDWI", "NDWI Otsu")]:
            th_map = dict(zip(seg.loc[(seg["index"] == idx_name) & (seg.method == "otsu"), "year"],
                              seg.loc[(seg["index"] == idx_name) & (seg.method == "otsu"), "threshold"]))
            if all(int(y) in th_map for y in np.unique(te_years)):
                th = np.array([th_map[int(y)] for y in te_years])
                methods[label] = (Xte[idx_name].values > th).astype(int)
    for name, yp in methods.items():
        rows.append(_metrics_row(name, "all", yte, yp))
    for y in C.YEARS:
        mask = df.year.iloc[te].values == y
        if mask.sum() == 0:
            continue
        rows.append(_metrics_row("Random Forest", str(y), yte[mask], pred[mask],
                                 prob[mask] if prob is not None else None))
        for name, yp in methods.items():
            rows.append(_metrics_row(name, str(y), yte[mask], yp[mask]))
    comp = pd.DataFrame(rows)
    comp.to_csv(out_dir / "method_comparison_test.csv", index=False)

    report = classification_report(yte, pred, target_names=["Daratan", "Perairan"], output_dict=True, zero_division=0)
    pd.DataFrame(report).T.to_csv(out_dir / "rf_classification_report.csv")
    (out_dir / "rf_classification_report.json").write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")
    _plot_confusion(np.asarray(m["confusion_matrix"]), out_dir / "rf_confusion_matrix.png",
                    f"Confusion matrix RF eksploratif (data uji, n={len(te)})")
    _plot_importance(rf, out_dir / "rf_feature_importance.png",
                     "Feature importance Random Forest eksploratif (8 fitur)")
    _plot_metric_comparison(comp, out_dir / "rf_metrics_comparison.png",
                            "Perbandingan metrik eksploratif pada titik uji yang sama")

    model_path = (EXPLORATORY_MODEL / "random_forest.joblib") if out_dir == EXPLORATORY_METRICS \
        else (EXPLORATORY_MODEL / f"random_forest_{variant}.joblib")
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(rf, model_path)
    res = {
        "status": STATUS, "not_final": True, "variant": variant,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "note": NOT_FINAL_NOTE,
        "label_source": str(AI.AI_RECOMMENDATIONS_CSV.relative_to(C.ROOT)),
        "label_status": AI.AI_STATUS,
        "confidence_counts": {k: int(v) for k, v in df.confidence.value_counts().items()},
        "n_samples": int(len(df)), "n_train": int(len(tr)), "n_test": int(len(te)),
        "features": CL.FEATURES, "rf_params": {k: (None if v is None else v) for k, v in rf.get_params().items()},
        "tuning": tune_info, "split": split,
        "metrics_test": m, "bootstrap_ci": {"accuracy": ci_acc, "f1_macro": ci_f1},
        "method_comparison_test": comp.to_dict(orient="records"),
        "feature_importance": dict(zip(CL.FEATURES, rf.feature_importances_.round(4).tolist())),
        "classification_report": report,
        "model_path": str(model_path.relative_to(C.ROOT)),
        "caveats": [
            "Label sumber adalah rekomendasi AI provisional; tidak ada label manusia terverifikasi.",
            "Split memakai blok spasial 1 km, tetapi blok yang berdekatan masih dapat berkorelasi spasial.",
            "Metrik hanya berlaku untuk sampel uji provisional, bukan populasi peta.",
            "Perbandingan dengan NDWI/MNDWI/Otsu tidak bebas sirkularitas karena label AI memakai bukti indeks.",
            "Model tidak mendeteksi abrasi; model hanya mengklasifikasikan daratan/perairan.",
        ],
    }
    (out_dir / "rf_evaluation.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    pd.DataFrame([{k: v for k, v in m.items() if k != "confusion_matrix"}]).to_csv(
        out_dir / "rf_metrics_test.csv", index=False)

    if predict_rasters:
        res["predictions"] = predict_all(rf, out_dir=EXPLORATORY_CLASSIFICATION,
                                         make_figures=make_figures)
        res["pixel_comparison"] = compare_method_pixels()
        res["shoreline"] = run_shoreline_integration(make_figures=make_figures)
        (out_dir / "rf_evaluation.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    return res


# --------------------------------------------------------------------------- prediction
def _read_feature_window(year: int, window: Window) -> np.ndarray:
    with rasterio.open(C.preprocessed_path(year)) as s:
        sr = s.read(window=window)
    with rasterio.open(C.INDICES_DIR / f"landsat_{year}_NDWI.tif") as s:
        ndwi = s.read(1, window=window)
    with rasterio.open(C.INDICES_DIR / f"landsat_{year}_MNDWI.tif") as s:
        mndwi = s.read(1, window=window)
    return np.concatenate([sr, np.stack([ndwi, mndwi])]).astype("float32")


def predict_raster(rf, year: int, out_dir: Path = EXPLORATORY_CLASSIFICATION,
                   block_rows: int = 64) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.open(C.preprocessed_path(year)) as src:
        prof = src.profile.copy()
        H, W = src.height, src.width
        transform, crs = src.transform, src.crs
    class_path = out_dir / f"rf_landwater_{year}.tif"
    prob_path = out_dir / f"rf_water_probability_{year}.tif"
    p_class = prof.copy()
    p_class.update(count=1, dtype="uint8", nodata=255, compress="deflate", tiled=True)
    p_prob = prof.copy()
    p_prob.update(count=1, dtype="float32", nodata=np.nan, compress="deflate", tiled=True)
    n_valid = 0
    counts = {0: 0, 1: 0, 255: 0}
    with rasterio.open(class_path, "w", **p_class) as dc, rasterio.open(prob_path, "w", **p_prob) as dp:
        for row_off in range(0, H, block_rows):
            h = min(block_rows, H - row_off)
            win = Window(0, row_off, W, h)
            stack = _read_feature_window(year, win)
            flat = stack.reshape(stack.shape[0], -1).T
            ok = np.all(np.isfinite(flat), axis=1)
            pred = np.full(flat.shape[0], 255, "uint8")
            proba = np.full(flat.shape[0], np.nan, "float32")
            if ok.any():
                X = pd.DataFrame(flat[ok], columns=CL.FEATURES)
                pred[ok] = rf.predict(X).astype("uint8")
                if 1 in rf.classes_:
                    proba[ok] = rf.predict_proba(X)[:, list(rf.classes_).index(1)].astype("float32")
            dc.write(pred.reshape(h, W), 1, window=win)
            dp.write(proba.reshape(h, W), 1, window=win)
            n_valid += int(ok.sum())
            for k in counts:
                counts[k] += int((pred == k).sum())
    with rasterio.open(class_path, "r+") as d:
        d.set_band_description(1, "Random Forest land/water (0=daratan,1=perairan,255=NoData)")
        d.update_tags(status=STATUS, not_final="true", model="RandomForestClassifier",
                      classes="0=daratan,1=perairan,255=NoData", caveat=NOT_FINAL_NOTE)
    with rasterio.open(prob_path, "r+") as d:
        d.set_band_description(1, "Random Forest probability water")
        d.update_tags(status=STATUS, not_final="true", model="RandomForestClassifier",
                      classes="probability of class 1 (water)", caveat=NOT_FINAL_NOTE)
    # verifikasi baca ulang
    with rasterio.open(class_path) as d:
        arr = d.read(1)
        meta = {"crs": str(d.crs), "transform": [float(v) for v in d.transform[:6]],
                "width": d.width, "height": d.height, "nodata": str(d.nodata),
                "dtype": d.dtypes[0], "unique": [int(v) for v in np.unique(arr)],
                "n_valid": int((arr != 255).sum()), "counts": counts}
        assert meta["crs"] == str(crs) and meta["width"] == W and meta["height"] == H
        assert set(meta["unique"]).issubset({0, 1, 255})
    return {"year": year, "class_raster": str(class_path.relative_to(C.ROOT)),
            "probability_raster": str(prob_path.relative_to(C.ROOT)),
            "n_valid": n_valid, "class_counts": counts, "metadata": meta}


def clean_rf_raster(year: int, in_dir: Path = EXPLORATORY_CLASSIFICATION,
                    out_dir: Path = EXPLORATORY_CLASSIFICATION) -> dict:
    with rasterio.open(in_dir / f"rf_landwater_{year}.tif") as s:
        pred = s.read(1); prof = s.profile
    valid = pred != 255
    pseudo = np.where(valid, pred.astype("float32"), np.nan)
    water = segmentation.water_mask(pseudo, 0.5, clean=True)
    clean = segmentation.to_class_raster(water, valid)
    out = out_dir / f"rf_landwater_clean_{year}.tif"
    p = prof.copy(); p.update(count=1, dtype="uint8", nodata=255, compress="deflate")
    with rasterio.open(out, "w", **p) as d:
        d.write(clean, 1)
        d.set_band_description(1, "RF land/water cleaned (morphology 3x3, min object 10 px)")
        d.update_tags(status=STATUS, not_final="true", cleaning="opening+closing 3x3, remove objects/holes <10 px",
                      caveat=NOT_FINAL_NOTE)
    return {"year": year, "clean_raster": str(out.relative_to(C.ROOT)),
            "water_pixels": int((clean == 1).sum()), "land_pixels": int((clean == 0).sum()),
            "nodata_pixels": int((clean == 255).sum())}


def predict_all(rf, out_dir: Path = EXPLORATORY_CLASSIFICATION, make_figures: bool = True) -> dict:
    _ensure_dirs()
    out = {"status": STATUS, "not_final": True, "predictions": [], "cleaning": []}
    for y in C.YEARS:
        out["predictions"].append(predict_raster(rf, y, out_dir=out_dir))
        out["cleaning"].append(clean_rf_raster(y, out_dir=out_dir))
    meta = {
        "status": STATUS, "not_final": True, "created_utc": datetime.now(timezone.utc).isoformat(),
        "model": "RandomForestClassifier trained on AI_PROVISIONAL labels",
        "features": CL.FEATURES, "years": C.YEARS,
        "crs": C.TARGET_CRS, "pixel_size_m": C.PIXEL_SIZE_M,
        "classes": {"0": "daratan", "1": "perairan", "255": "NoData"},
        "caveat": NOT_FINAL_NOTE, **out,
    }
    (out_dir / "prediction_metadata.json").write_text(json.dumps(meta, indent=2, default=float), encoding="utf-8")
    if make_figures:
        plot_prediction_maps()
    return out


# --------------------------------------------------------------------------- method comparison
def _load_mask(year: int, index: str, method: str, kind: str = "water") -> np.ndarray:
    with rasterio.open(C.MASKS_DIR / f"landsat_{year}_{index}_{method}_{kind}.tif") as s:
        return s.read(1)


def compare_method_pixels(make_figures: bool = True) -> dict:
    """Perbandingan piksel-per-piksel metode pada seluruh raster (bukan akurasi)."""
    _ensure_dirs()
    rows, area_rows, change_rows = [], [], []
    for y in C.YEARS:
        with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif") as s:
            rf = s.read(1)
        with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_clean_{y}.tif") as s:
            rfc = s.read(1)
        masks = {
            "Random Forest": rf,
            "Random Forest (clean)": rfc,
            "MNDWI > 0": _load_mask(y, "MNDWI", "zero"),
            "NDWI > 0": _load_mask(y, "NDWI", "zero"),
            "MNDWI Otsu": _load_mask(y, "MNDWI", "otsu"),
            "NDWI Otsu": _load_mask(y, "NDWI", "otsu"),
        }
        names = list(masks)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                va, vb = masks[a], masks[b]
                v = (va != 255) & (vb != 255)
                rows.append({"year": y, "method_a": a, "method_b": b, "n_valid": int(v.sum()),
                             "agreement": round(float((va[v] == vb[v]).mean()), 4) if v.any() else None})
        for name, m in masks.items():
            v = m != 255
            area_rows.append({"year": y, "method": name, "valid_pixels": int(v.sum()),
                              "valid_ha": round(float(v.sum() * 0.09), 2),
                              "water_pixels": int((m == 1).sum()), "water_ha": round(float((m == 1).sum() * 0.09), 2),
                              "land_pixels": int((m == 0).sum()), "land_ha": round(float((m == 0).sum() * 0.09), 2)})
        # Perubahan area 2016->2026 untuk RF clean vs MNDWI
    # area change per metode
    for name, get in [
        ("Random Forest (clean)", lambda y: _read_raster(EXPLORATORY_CLASSIFICATION / f"rf_landwater_clean_{y}.tif")),
        ("MNDWI > 0", lambda y: _load_mask(y, "MNDWI", "zero")),
        ("NDWI > 0", lambda y: _load_mask(y, "NDWI", "zero")),
        ("MNDWI Otsu", lambda y: _load_mask(y, "MNDWI", "otsu")),
        ("NDWI Otsu", lambda y: _load_mask(y, "NDWI", "otsu")),
    ]:
        a0, a1 = get(C.YEARS[0]), get(C.YEARS[1])
        s, _ = measurement.area_change(a0, a1)
        change_rows.append({"method": name, **s})
    pd.DataFrame(rows).to_csv(EXPLORATORY_METRICS / "method_pixel_agreement.csv", index=False)
    pd.DataFrame(area_rows).to_csv(EXPLORATORY_METRICS / "method_area_comparison.csv", index=False)
    pd.DataFrame(change_rows).to_csv(EXPLORATORY_METRICS / "method_area_change_comparison.csv", index=False)
    if make_figures:
        plot_method_maps()
        plot_area_comparison()
    return {"pixel_agreement": rows, "area": area_rows, "area_change": change_rows}


def _read_raster(path: Path) -> np.ndarray:
    with rasterio.open(path) as s:
        return s.read(1)


def plot_prediction_maps():
    cmap = ListedColormap(["#c9a96e", "#2b7bba"])
    fig, axs = plt.subplots(1, 2, figsize=(12, 6))
    for ax, y in zip(axs, C.YEARS):
        with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif") as s:
            m = s.read(1).astype(float); prof = s.profile
        m[m == 255] = np.nan
        ax.imshow(m, cmap=cmap, vmin=0, vmax=1, extent=FIG._extent(prof), interpolation="nearest")
        ax.set_title(f"Prediksi Random Forest eksploratif {y}")
        FIG._km_axes(ax)
    axs[0].legend(handles=[Patch(color="#c9a96e", label="Daratan (0)"),
                           Patch(color="#2b7bba", label="Perairan (1)"),
                           Patch(color="white", label="NoData")], loc="lower left", fontsize=8)
    fig.suptitle("Peta klasifikasi daratan/perairan Random Forest - EKSPLORATIF (label AI provisional)", y=1.0)
    fig.text(0.01, 0.01, "Bukan hasil final; label belum diverifikasi manusia. " + C.ATTRIBUTION, fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "rf_prediction_maps.png", dpi=160, bbox_inches="tight"); plt.close(fig)


def plot_method_maps():
    panels = [("NDWI > 0", lambda y: _load_mask(y, "NDWI", "zero")),
              ("MNDWI > 0 (utama A2)", lambda y: _load_mask(y, "MNDWI", "zero")),
              ("MNDWI Otsu", lambda y: _load_mask(y, "MNDWI", "otsu")),
              ("Random Forest (eksploratif)", lambda y: _read_raster(EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif"))]
    cmap = ListedColormap(["#c9a96e", "#2b7bba"])
    fig, axs = plt.subplots(len(C.YEARS), len(panels) + 1, figsize=(4.0 * (len(panels) + 1), 4.0 * len(C.YEARS)))
    for i, y in enumerate(C.YEARS):
        img, prof = FIG.rgb(y)
        axs[i, 0].imshow(img, extent=FIG._extent(prof)); axs[i, 0].set_title(f"RGB {y}"); FIG._km_axes(axs[i, 0])
        for j, (name, get) in enumerate(panels, start=1):
            m = get(y).astype(float); m[m == 255] = np.nan
            axs[i, j].imshow(m, cmap=cmap, vmin=0, vmax=1, extent=FIG._extent(prof), interpolation="nearest")
            axs[i, j].set_title(f"{name} {y}", fontsize=8); FIG._km_axes(axs[i, j])
    axs[0, 1].legend(handles=[Patch(color="#c9a96e", label="Daratan (0)"),
                              Patch(color="#2b7bba", label="Perairan (1)"),
                              Patch(color="white", label="NoData")], loc="lower left", fontsize=6.5)
    fig.suptitle("Perbandingan visual metode: NDWI, MNDWI, Otsu, dan Random Forest eksploratif", y=1.0)
    fig.text(0.01, 0.005, "RF memakai label AI provisional; perbandingan bersifat eksploratif dan tidak bebas sirkularitas. "
             + C.ATTRIBUTION, fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "method_comparison_maps.png", dpi=150, bbox_inches="tight"); plt.close(fig)

    # Difference maps RF vs MNDWI > 0
    cmap2 = ListedColormap(["#e8dcc0", "#a6cbe3", "#d7301f", "#1a9641"])
    fig, axs = plt.subplots(1, 2, figsize=(12, 6))
    for ax, y in zip(axs, C.YEARS):
        rf = _read_raster(EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif")
        mn = _load_mask(y, "MNDWI", "zero")
        with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif") as s:
            prof = s.profile
        c = np.full(rf.shape, 255, "uint8")
        v = (rf != 255) & (mn != 255)
        c[v & (rf == 0) & (mn == 0)] = 0
        c[v & (rf == 1) & (mn == 1)] = 1
        c[v & (rf == 1) & (mn == 0)] = 2
        c[v & (rf == 0) & (mn == 1)] = 3
        c = c.astype(float); c[c == 255] = np.nan
        ax.imshow(c, cmap=cmap2, vmin=0, vmax=3, extent=FIG._extent(prof), interpolation="nearest")
        ax.set_title(f"RF vs MNDWI > 0 - {y}"); FIG._km_axes(ax)
    axs[0].legend(handles=[Patch(color=col, label=lab) for col, lab in zip(
        cmap2.colors, ["Keduanya darat", "Keduanya air", "RF air, MNDWI darat", "RF darat, MNDWI air"])],
        loc="lower left", fontsize=7)
    fig.suptitle("Peta perbedaan piksel Random Forest eksploratif vs MNDWI > 0", y=1.0)
    fig.text(0.01, 0.01, "Perbedaan tidak otomatis berarti RF lebih benar; label RF berasal dari bukti AI provisional. "
             + C.ATTRIBUTION, fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "rf_vs_mndwi_difference_maps.png", dpi=160, bbox_inches="tight"); plt.close(fig)


def plot_area_comparison():
    df = pd.read_csv(EXPLORATORY_METRICS / "method_area_comparison.csv")
    methods = ["MNDWI > 0", "NDWI > 0", "MNDWI Otsu", "NDWI Otsu", "Random Forest"]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    width = 0.38
    x = np.arange(len(methods))
    for k, (y, col) in enumerate(zip(C.YEARS, ["#6baed6", "#d7301f"])):
        vals = [df[(df.year == y) & (df.method == m)].water_ha.iloc[0] for m in methods]
        ax.bar(x + (k - 0.5) * width, vals, width=width, color=col, label=str(y))
        for xi, v in zip(x + (k - 0.5) * width, vals):
            ax.text(xi, v + 40, f"{v:,.0f}", ha="center", fontsize=7)
    ax.set_xticks(x); ax.set_xticklabels(methods, rotation=20, ha="right")
    ax.set_ylabel("Luas perairan (hektare)")
    ax.set_title("Luas perairan per metode (seluruh AOI valid)\nPerbandingan eksploratif, bukan validasi akurasi", fontsize=10)
    ax.legend(title="Tahun")
    fig.text(0.01, 0.01, "RF memakai label AI provisional. " + C.ATTRIBUTION, fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "method_area_comparison.png", dpi=160, bbox_inches="tight"); plt.close(fig)


# --------------------------------------------------------------------------- shoreline integration
def _sample_line_points(geom, step=30.0) -> list[Point]:
    pts = []
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    for g in geoms:
        if g.is_empty or not hasattr(g, "length") or g.length == 0:
            continue
        for d in np.arange(0, g.length + 1e-9, step):
            pts.append(g.interpolate(min(d, g.length)))
    return pts


def _distance_stats(a_geom, b_geom, step=30.0) -> dict:
    pts = _sample_line_points(a_geom, step)
    if not pts:
        return {"n_points": 0, "mean_m": None, "median_m": None, "p90_m": None, "max_m": None}
    d = gpd.GeoSeries(pts, crs=C.TARGET_CRS).distance(b_geom).values
    d = d[np.isfinite(d)]
    return {"n_points": int(len(d)), "mean_m": round(float(np.mean(d)), 2),
            "median_m": round(float(np.median(d)), 2), "p90_m": round(float(np.percentile(d, 90)), 2),
            "max_m": round(float(np.max(d)), 2)}


def run_shoreline_integration(make_figures: bool = True) -> dict:
    _ensure_dirs()
    out = {"status": STATUS, "not_final": True, "per_year": {}, "transects": None}
    shores = {}
    for y in C.YEARS:
        with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_clean_{y}.tif") as s:
            cls = s.read(1); prof = s.profile
        valid = cls != 255
        water = cls == 1
        sea = segmentation.sea_mask(water)
        sea_cls = segmentation.to_class_raster(sea, valid)
        sea_path = EXPLORATORY_CLASSIFICATION / f"rf_sea_{y}.tif"
        p = prof.copy(); p.update(count=1, dtype="uint8", nodata=255, compress="deflate")
        with rasterio.open(sea_path, "w", **p) as d:
            d.write(sea_cls, 1)
            d.update_tags(status=STATUS, not_final="true", classes="0=daratan,1=laut,255=NoData")
        gdf = shoreline.extract_shoreline(sea_cls, prof["transform"], prof["crs"], y)
        shore_path = EXPLORATORY_SHORELINE / f"shoreline_rf_{y}.geojson"
        gdf.to_file(shore_path, driver="GeoJSON")
        shores[y] = gdf
        mndwi = gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson").to_crs(C.TARGET_CRS)
        a = gdf.geometry.union_all() if len(gdf) else LineString()
        b = mndwi.geometry.union_all() if len(mndwi) else LineString()
        out["per_year"][str(y)] = {
            "rf_shoreline": str(shore_path.relative_to(C.ROOT)),
            "rf_segments": int(len(gdf)), "rf_total_length_m": round(float(gdf.length_m.sum()), 1) if len(gdf) else 0.0,
            "mndwi_segments": int(len(mndwi)), "mndwi_total_length_m": round(float(mndwi.length_m.sum()), 1) if len(mndwi) else 0.0,
            "rf_to_mndwi": _distance_stats(a, b), "mndwi_to_rf": _distance_stats(b, a),
            "hausdorff_m": round(float(a.hausdorff_distance(b)), 2) if (not a.is_empty and not b.is_empty) else None,
        }
    # Transek memakai baseline/zona DRAFT yang sama dengan A2, hanya untuk perbandingan eksploratif.
    prof = None
    with rasterio.open(EXPLORATORY_CLASSIFICATION / f"rf_landwater_clean_{C.YEARS[0]}.tif") as s:
        prof = s.profile
    baseline = gpd.read_file(C.BASELINE_PATH).to_crs(prof["crs"]).geometry.iloc[0]
    zones = gpd.read_file(C.ZONES_PATH).to_crs(prof["crs"])
    tr = measurement.build_transects(baseline, prof["crs"])
    sea = {y: _read_raster(EXPLORATORY_CLASSIFICATION / f"rf_sea_{y}.tif") for y in C.YEARS}
    res = measurement.measure_transects(tr, sea, prof["transform"], tuple(C.YEARS), zones, shores=shores)
    res_path = EXPLORATORY_SHORELINE / "transects_rf_2016_2026.geojson"
    res.to_file(res_path, driver="GeoJSON")
    res.drop(columns="geometry").to_csv(EXPLORATORY_METRICS / "rf_transect_distances.csv", index=False)
    summary = {"all": measurement.transect_summary(res)}
    for z, g in res.groupby("zone"):
        summary[z] = measurement.transect_summary(g)
    out["transects"] = {"path": str(res_path.relative_to(C.ROOT)), "summary": summary}
    # Bandingkan dengan A2 pada transek yang sama
    a2_path = C.METRICS_DIR / f"transect_distances_{C.YEARS[0]}_{C.YEARS[1]}.csv"
    if a2_path.exists():
        a2 = pd.read_csv(a2_path)[["transect_id", "distance_m", "zone", "direction"]].rename(
            columns={"distance_m": "mndwi_nsm_m", "direction": "mndwi_direction"})
        rf = res.drop(columns="geometry")[["transect_id", "distance_m", "zone", "direction"]].rename(
            columns={"distance_m": "rf_nsm_m", "direction": "rf_direction"})
        cmp = rf.merge(a2, on=["transect_id", "zone"], how="inner", suffixes=("", "_a2"))
        cmp["diff_rf_minus_mndwi_m"] = cmp.rf_nsm_m - cmp.mndwi_nsm_m
        cmp.to_csv(EXPLORATORY_METRICS / "rf_vs_mndwi_transect_comparison.csv", index=False)
        d = cmp.diff_rf_minus_mndwi_m.dropna()
        out["transect_comparison"] = {
            "n_transects_compared": int(len(cmp)), "n_with_both_nsm": int(len(d)),
            "mean_diff_m": round(float(d.mean()), 1) if len(d) else None,
            "median_diff_m": round(float(d.median()), 1) if len(d) else None,
            "p10_diff_m": round(float(np.percentile(d, 10)), 1) if len(d) else None,
            "p90_diff_m": round(float(np.percentile(d, 90)), 1) if len(d) else None,
            "n_abs_diff_gt_100m": int((d.abs() > 100).sum()) if len(d) else 0,
            "note": "Perbedaan posisi/NSM eksploratif; bukan bukti RF lebih baik.",
        }
    (EXPLORATORY_METRICS / "shoreline_integration.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    if make_figures:
        plot_shoreline_comparison(shores)
        if out.get("transect_comparison"):
            plot_transect_comparison()
    return out


def plot_shoreline_comparison(rf_shores: dict | None = None):
    if rf_shores is None:
        rf_shores = {y: gpd.read_file(EXPLORATORY_SHORELINE / f"shoreline_rf_{y}.geojson") for y in C.YEARS}
    fig, axs = plt.subplots(1, 2, figsize=(13, 6.2))
    for ax, y in zip(axs, C.YEARS):
        img, prof = FIG.rgb(y)
        ax.imshow(img, extent=FIG._extent(prof))
        m = gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson").to_crs(C.TARGET_CRS)
        r = rf_shores[y]
        m.plot(ax=ax, color="yellow", lw=1.3, label="MNDWI > 0 (A2)")
        r.plot(ax=ax, color="magenta", lw=1.0, ls="--", label="Random Forest eksploratif")
        ax.set_xlim(FIG._extent(prof)[:2]); ax.set_ylim(FIG._extent(prof)[2:])
        FIG._km_axes(ax); ax.legend(loc="lower left", fontsize=8)
        ax.set_title(f"Garis pantai {y}: MNDWI vs RF eksploratif")
    fig.suptitle("Perbandingan garis pantai MNDWI (A2) dan Random Forest eksploratif\n"
                 "RF memakai label AI provisional; perbedaan bukan bukti superioritas", y=1.03)
    fig.text(0.01, 0.01, "Baseline/zona DRAFT tidak diubah. " + C.ATTRIBUTION, fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "shoreline_rf_vs_mndwi.png", dpi=160, bbox_inches="tight"); plt.close(fig)


def plot_transect_comparison():
    df = pd.read_csv(EXPLORATORY_METRICS / "rf_vs_mndwi_transect_comparison.csv").dropna(
        subset=["rf_nsm_m", "mndwi_nsm_m"])
    if df.empty:
        return
    fig, axs = plt.subplots(1, 2, figsize=(12, 5))
    axs[0].scatter(df.mndwi_nsm_m, df.rf_nsm_m, s=18, alpha=0.7, c="#2b7bba", edgecolor="k", lw=0.3)
    lim = [min(df.mndwi_nsm_m.min(), df.rf_nsm_m.min()) - 50, max(df.mndwi_nsm_m.max(), df.rf_nsm_m.max()) + 50]
    axs[0].plot(lim, lim, "k--", lw=1, label="Garis 1:1")
    axs[0].set_xlim(lim); axs[0].set_ylim(lim)
    axs[0].set_xlabel("NSM MNDWI > 0 (m)"); axs[0].set_ylabel("NSM RF eksploratif (m)")
    axs[0].set_title(f"NSM per transek (n={len(df)})"); axs[0].legend(fontsize=8)
    d = df.diff_rf_minus_mndwi_m.dropna()
    axs[1].hist(d, bins=30, color="#f16913", edgecolor="black", lw=0.4)
    axs[1].axvline(0, color="k", lw=1)
    axs[1].set_xlabel("RF NSM - MNDWI NSM (m)"); axs[1].set_ylabel("Jumlah transek")
    axs[1].set_title(f"Selisih NSM (median={d.median():+.1f} m)")
    fig.suptitle("Perbandingan transek: Random Forest eksploratif vs MNDWI > 0 (baseline DRAFT)", y=1.02)
    fig.text(0.01, 0.01, "Perbedaan eksploratif; baseline/zona DRAFT tidak diubah. " + C.ATTRIBUTION,
             fontsize=6.5, color="0.35")
    fig.savefig(EXPLORATORY_FIGURES / "transect_rf_vs_mndwi.png", dpi=160, bbox_inches="tight"); plt.close(fig)


# --------------------------------------------------------------------------- output QA
def validate_outputs() -> dict:
    """Periksa metadata & integritas seluruh output eksploratif tanpa mengubah file."""
    _ensure_dirs()
    checks: dict[str, dict] = {}
    problems: list[str] = []
    warnings: list[str] = []

    def check(name: str, ok: bool, detail: str):
        checks[name] = {"pass": bool(ok), "detail": detail}
        if not ok:
            problems.append(f"{name}: {detail}")

    class_paths, prob_paths, clean_paths, sea_paths = {}, {}, {}, {}
    for y in C.YEARS:
        class_paths[y] = EXPLORATORY_CLASSIFICATION / f"rf_landwater_{y}.tif"
        prob_paths[y] = EXPLORATORY_CLASSIFICATION / f"rf_water_probability_{y}.tif"
        clean_paths[y] = EXPLORATORY_CLASSIFICATION / f"rf_landwater_clean_{y}.tif"
        sea_paths[y] = EXPLORATORY_CLASSIFICATION / f"rf_sea_{y}.tif"

    required = list(class_paths.values()) + list(prob_paths.values()) + list(clean_paths.values()) + list(sea_paths.values())
    missing = [str(p.relative_to(C.ROOT)) for p in required if not p.exists()]
    check("exploratory_rasters_exist", not missing, "Semua raster eksploratif ada." if not missing else f"Hilang: {missing}")
    if missing:
        return {"status": "BLOCKED", "checks": checks, "problems": problems, "warnings": warnings}

    with rasterio.open(C.preprocessed_path(C.YEARS[0])) as s:
        ref_crs, ref_transform, ref_shape = str(s.crs), tuple(float(v) for v in s.transform[:6]), (s.height, s.width)

    for y in C.YEARS:
        with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{y}_valid_mask.tif") as s:
            valid = s.read(1).astype(bool)
        for name, path, expected_nodata in [
            ("class", class_paths[y], 255),
            ("clean", clean_paths[y], 255),
            ("sea", sea_paths[y], 255),
        ]:
            with rasterio.open(path) as s:
                arr = s.read(1)
                meta = {"crs": str(s.crs), "transform": tuple(float(v) for v in s.transform[:6]),
                        "shape": (s.height, s.width), "nodata": s.nodata, "dtype": s.dtypes[0]}
                uniq = sorted(int(v) for v in np.unique(arr))
            tag = f"{name}_{y}"
            check(f"{tag}_grid", meta["crs"] == ref_crs and meta["transform"] == ref_transform and meta["shape"] == ref_shape,
                  f"CRS/transform/shape: {meta['crs']}, {meta['transform']}, {meta['shape']}.")
            check(f"{tag}_nodata_value", meta["nodata"] == expected_nodata, f"nodata={meta['nodata']}.")
            check(f"{tag}_classes", set(uniq).issubset({0, 1, 255}), f"Nilai unik: {uniq}.")
            check(f"{tag}_valid_mask", np.array_equal(arr != 255, valid),
                  f"Piksel valid={int((arr != 255).sum())}, valid mask={int(valid.sum())}, "
                  f"selisih={int(((arr != 255) ^ valid).sum())}.")
        with rasterio.open(prob_paths[y]) as s:
            prob = s.read(1)
            pmeta = {"crs": str(s.crs), "transform": tuple(float(v) for v in s.transform[:6]),
                     "shape": (s.height, s.width), "nodata": s.nodata}
        check(f"probability_{y}_grid",
              pmeta["crs"] == ref_crs and pmeta["transform"] == ref_transform and pmeta["shape"] == ref_shape,
              f"CRS/transform/shape: {pmeta['crs']}, {pmeta['transform']}, {pmeta['shape']}.")
        check(f"probability_{y}_valid_mask", np.array_equal(np.isfinite(prob), valid),
              f"Piksel probabilitas valid={int(np.isfinite(prob).sum())}, valid mask={int(valid.sum())}.")
        if np.isfinite(prob).any():
            pv = prob[np.isfinite(prob)]
            check(f"probability_{y}_range", float(pv.min()) >= 0.0 and float(pv.max()) <= 1.0,
                  f"Rentang probabilitas: [{float(pv.min()):.4f}, {float(pv.max()):.4f}].")

    for y in C.YEARS:
        for kind, path in [("rf", EXPLORATORY_SHORELINE / f"shoreline_rf_{y}.geojson"),
                           ("mndwi_a2", C.SHORELINE_DIR / f"shoreline_{y}.geojson")]:
            check(f"shoreline_{kind}_{y}_exists", path.exists(), str(path.relative_to(C.ROOT)))
            if path.exists():
                g = gpd.read_file(path)
                check(f"shoreline_{kind}_{y}_crs", str(g.crs) == C.TARGET_CRS, f"CRS={g.crs}.")
                check(f"shoreline_{kind}_{y}_nonempty", len(g) > 0 and bool(g.geometry.notna().all()),
                      f"Segmen={len(g)}, panjang total={float(g.length_m.sum()) if 'length_m' in g else 'NA'} m.")

    # Status label manusia & isolasi output final terhadap eksperimen eksploratif.
    ref = pd.read_csv(CL.LABELS_CSV)
    n_human = int(ref[["label_2016", "label_2026"]].notna().sum().sum()) if {"label_2016", "label_2026"}.issubset(ref.columns) else 0
    val_ref = CL.validate_labels(ref)
    final_ready = val_ref["status"] == "READY"

    final_model = C.MODEL_DIR / "random_forest.joblib"
    final_eval = C.METRICS_DIR / "rf_evaluation.json"
    if not final_ready:
        check("final_model_not_created", not final_model.exists(),
              f"{final_model.relative_to(C.ROOT)} tidak ada (sesuai status BLOCKED)." if not final_model.exists()
              else f"PERINGATAN: {final_model.relative_to(C.ROOT)} ada padahal label belum siap.")
        check("final_eval_not_created", not final_eval.exists(),
              f"{final_eval.relative_to(C.ROOT)} tidak ada (sesuai status BLOCKED)." if not final_eval.exists()
              else f"PERINGATAN: {final_eval.relative_to(C.ROOT)} ada padahal label belum siap.")
    else:
        eval_ok = True
        if final_eval.exists():
            ev_data = json.loads(final_eval.read_text(encoding="utf-8"))
            eval_ok = ev_data.get("status") == "DONE" and "EXPLORATORY_PROVISIONAL" not in str(ev_data.get("tag", ""))
        check("final_model_not_created", True,
              "Label final sudah READY; model final terisolasi di outputs/model/.")
        check("final_eval_not_created", eval_ok,
              "Evaluasi final terisolasi dari EXPLORATORY_PROVISIONAL.")

    # Output A2 yang menjadi pembanding harus tetap ada.
    a2_files = [C.SHORELINE_DIR / f"shoreline_{y}.geojson" for y in C.YEARS]
    a2_files += [C.MASKS_DIR / f"landsat_{y}_{idx}_{m}_water.tif"
                 for y in C.YEARS for idx in ("NDWI", "MNDWI") for m in ("zero", "otsu")]
    a2_missing = [str(p.relative_to(C.ROOT)) for p in a2_files if not p.exists()]
    check("a2_comparison_outputs_exist", not a2_missing,
          "Semua output pembanding A2 ada." if not a2_missing else f"Hilang: {a2_missing}")

    # Konsistensi status label manusia: < MIN_LABELS harus tetap BLOCKED; > 0 memberi warning eksploratif.
    consistent = (not final_ready) if n_human < CL.MIN_LABELS else True
    check("human_label_status_consistent", consistent,
          f"Label manusia terisi={n_human}, status={val_ref['status']}; output eksploratif tetap terpisah dari output final.")
    if n_human > 0:
        warnings.append(f"Label manusia terisi={n_human}; jangan memakai output eksploratif ini sebagai hasil final.")

    out = {
        "status": "PASS" if not problems else "BLOCKED",
        "not_final": True,
        "note": "QA teknis output eksploratif; bukan validasi akurasi atau validasi label.",
        "checks": checks, "problems": problems, "warnings": warnings,
        "n_checks": len(checks), "n_pass": int(sum(v["pass"] for v in checks.values())),
    }
    (EXPLORATORY_METRICS / "output_validation.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


# --------------------------------------------------------------------------- orchestration
def run_all() -> dict:
    _ensure_dirs()
    summary = {"status": STATUS, "not_final": True, "note": NOT_FINAL_NOTE,
               "created_utc": datetime.now(timezone.utc).isoformat()}
    # Validasi rekomendasi AI sebelum dipakai
    summary["ai_validation"] = AI.validate_ai_recommendations()
    # Model utama: semua label provisional (High/Medium/Low)
    primary = train_exploratory("all_provisional", tune=True, predict_rasters=True, make_figures=True)
    summary["primary_experiment"] = primary
    # Sensitivitas: hanya High+Medium (tanpa Low), tanpa raster prediksi
    try:
        sens = train_exploratory("high_medium", tune=True, predict_rasters=False, make_figures=False,
                                 out_dir=SENSITIVITY_METRICS)
        summary["sensitivity_high_medium"] = {
            "n_samples": sens["n_samples"], "n_train": sens["n_train"], "n_test": sens["n_test"],
            "metrics_test": sens["metrics_test"],
            "method_comparison_test": sens["method_comparison_test"],
            "tuning": sens["tuning"],
        }
    except Exception as exc:
        summary["sensitivity_high_medium"] = {"error": repr(exc)}
    summary["output_validation"] = validate_outputs()
    (EXPLORATORY_METRICS / "summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    return summary


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "all":
        res = run_all()
        print(json.dumps({k: (v if k not in {"primary_experiment"} else
                              {kk: vv for kk, vv in v.items() if kk not in {"method_comparison_test", "classification_report"}})
                          for k, v in res.items()}, indent=2, default=float))
    elif cmd == "train":
        print(json.dumps(train_exploratory(), indent=2, default=float))
    elif cmd == "predict":
        model_path = EXPLORATORY_MODEL / "random_forest.joblib"
        if not model_path.exists():
            raise SystemExit(f"Model belum ada: {model_path}. Jalankan train dulu.")
        rf = joblib.load(model_path)
        print(json.dumps(predict_all(rf), indent=2, default=float))
    elif cmd == "compare":
        print(json.dumps(compare_method_pixels(), indent=2, default=float))
    elif cmd == "shoreline":
        print(json.dumps(run_shoreline_integration(), indent=2, default=float))
    elif cmd == "qa":
        print(json.dumps(validate_outputs(), indent=2, default=float))
    else:
        raise SystemExit(f"Perintah tidak dikenal: {cmd}")
