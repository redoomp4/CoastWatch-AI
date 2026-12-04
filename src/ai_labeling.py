"""AI-assisted labeling daratan/perairan untuk titik kandidat Anggota 3.

Tujuan: mempercepat penyusunan KANDIDAT label dengan bukti spektral dan spasial yang
dapat direproduksi. Hasil modul ini SELALU berstatus ``AI_PROVISIONAL`` (atau
``UNCERTAIN``); tidak pernah otomatis menjadi ground truth penelitian.

Pendekatan (bukan hanya satu ambang MNDWI):
1. Nilai 8 fitur di pusat titik dan statistik jendela 3x3 / 5x5 / 7x7.
2. Bukti indeks air: MNDWI dan NDWI (pusat + median lokal).
3. Bukti reflektansi: NIR/SWIR1 rendah untuk air, brightness rendah, NDVI.
4. Bukti konteks spasial: fraksi piksel air/darat yang konsisten di 5x5, homogenitas.
5. Bukti klaster spektral tak terbimbing (KMeans pada 8 fitur, tanpa label).
6. Kualitas data: NoData/awan di sekitar titik dan jarak ke garis pantai (hanya
   untuk prioritas review, bukan penentu kelas).
7. Konsistensi temporal 2016 vs 2026 dicatat terpisah.

Kelas proyek: 0 = daratan, 1 = perairan, 255 = NoData. Untuk rekomendasi yang
tidak dapat diputuskan, ``recommended_label`` dikosongkan dan kelas = ``Uncertain``.

CLI:
    python -m src.ai_labeling build
    python -m src.ai_labeling validate
    python -m src.ai_labeling figures
    python -m src.ai_labeling template-human
    python -m src.ai_labeling apply-human dataset/labels/human_verification.csv
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from shapely.geometry import Point
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from . import classification as CL
from . import config as C
from . import figures as FIG

AI_RECOMMENDATIONS_CSV = C.LABELS_DIR / "ai_label_recommendations.csv"
AI_RECOMMENDATIONS_WIDE_CSV = C.LABELS_DIR / "ai_label_recommendations_wide.csv"
AI_REVIEW_QUEUE_CSV = C.LABELS_DIR / "ai_label_review_queue.csv"
AI_METADATA_JSON = C.LABELS_DIR / "ai_labeling_metadata.json"
HUMAN_TEMPLATE_CSV = C.LABELS_DIR / "human_verification_template.csv"

METHOD_VERSION = "ai-label-v1.0-evidence-rules-2026-12-03"
AI_STATUS = "AI_PROVISIONAL"
UNCERTAIN_STATUS = "UNCERTAIN"
ALLOWED_STATUS = {AI_STATUS, UNCERTAIN_STATUS, "HUMAN_VERIFIED", "REJECTED"}
ALLOWED_CONFIDENCE = {"High", "Medium", "Low", "Uncertain"}
CLASS_ID_TO_NAME = {0: "Land", 1: "Water"}
CLASS_NAME_TO_ID = {"Land": 0, "Water": 1}
CONF_RANK = {"High": 0, "Medium": 1, "Low": 2, "Uncertain": 3}


# --------------------------------------------------------------------------- util
def _nanmedian(a: np.ndarray) -> float:
    v = np.asarray(a, dtype="float64")
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else np.nan


def _nanpercentile(a: np.ndarray, q: float) -> float:
    v = np.asarray(a, dtype="float64")
    v = v[np.isfinite(v)]
    return float(np.percentile(v, q)) if v.size else np.nan


def _fmt(v, nd=3) -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "NA"
    return f"{v:.{nd}f}"


def _safe_div(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(b) > 1e-8, a / b, np.nan)


# --------------------------------------------------------------------------- scene
def scene_reference_stats(stack: np.ndarray) -> dict:
    """Kuantil scene untuk bukti reflektansi relatif (bukan ambang universal)."""
    valid = np.all(np.isfinite(stack), axis=0)
    v = stack[:, valid].astype("float64")
    if v.shape[1] == 0:
        raise ValueError("Feature stack tidak memiliki piksel valid.")
    ndvi = _safe_div(v[3] - v[2], v[3] + v[2])
    brightness = np.nanmean(v[:6], axis=0)
    qs = [10, 20, 30, 40, 50, 60, 70, 80, 90]
    out = {"n_valid_pixels": int(v.shape[1]), "quantiles": {}}
    for name, arr in [("NIR", v[3]), ("SWIR1", v[4]), ("SWIR2", v[5]),
                      ("brightness", brightness), ("NDVI", ndvi)]:
        out["quantiles"][name] = {str(q): float(np.nanpercentile(arr, q)) for q in qs}
    return out


def fit_spectral_clusters(stack: np.ndarray, year: int, n_clusters: int = 5,
                          max_samples: int = 50000, seed: int = C.RANDOM_STATE) -> tuple[np.ndarray, pd.DataFrame]:
    """Klaster spektral tak terbimbing pada 8 fitur. Tidak memakai label apa pun.

    Klaster hanya menjadi SATU bukti pendukung; kelas klaster ditentukan dari
    median MNDWI/NDWI/fraksi air di dalam klaster, lalu diverifikasi silang dengan
    bukti piksel. Klaster ambigu tidak memberi vote.
    """
    valid = np.all(np.isfinite(stack), axis=0)
    rr, cc = np.nonzero(valid)
    if len(rr) == 0:
        raise ValueError(f"Tidak ada piksel valid untuk klaster {year}.")
    rng = np.random.default_rng(seed)
    if len(rr) > max_samples:
        pick = rng.choice(len(rr), max_samples, replace=False)
        rr_s, cc_s = rr[pick], cc[pick]
    else:
        rr_s, cc_s = rr, cc
    X = stack[:, rr_s, cc_s].T.astype("float64")
    scaler = StandardScaler().fit(X)
    km = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10).fit(scaler.transform(X))
    cluster = np.full(valid.shape, -1, dtype="int16")
    cluster[valid] = km.predict(scaler.transform(stack[:, valid].T.astype("float64"))).astype("int16")

    rows = []
    for k in range(n_clusters):
        sel = cluster == k
        n = int(sel.sum())
        if n == 0:
            continue
        vals = stack[:, sel].astype("float64")
        med = np.nanmedian(vals, axis=1)
        mndwi = med[7]
        ndwi = med[6]
        ndvi = _safe_div(med[3] - med[2], med[3] + med[2])
        frac_mndwi_water = float(np.mean(vals[7] > 0))
        frac_ndwi_water = float(np.mean(vals[6] > 0))
        if mndwi > 0.05 and ndwi > 0.05 and frac_mndwi_water > 0.75:
            cls = "water"
        elif mndwi < -0.02 and frac_mndwi_water < 0.25:
            cls = "land"
        else:
            cls = "ambiguous"
        rows.append({
            "year": year, "cluster": k, "n_pixels": n,
            "median_SR_B2": med[0], "median_SR_B3": med[1], "median_SR_B4": med[2],
            "median_SR_B5_NIR": med[3], "median_SR_B6_SWIR1": med[4], "median_SR_B7_SWIR2": med[5],
            "median_NDWI": ndwi, "median_MNDWI": mndwi, "median_NDVI": ndvi,
            "fraction_MNDWI_water": frac_mndwi_water, "fraction_NDWI_water": frac_ndwi_water,
            "cluster_class": cls,
        })
    stats = pd.DataFrame(rows).sort_values("cluster").reset_index(drop=True)
    return cluster, stats


# --------------------------------------------------------------------------- context
def extract_point_context(stack: np.ndarray, transform, x: float, y: float,
                          scene: dict, cluster: np.ndarray, cluster_stats: pd.DataFrame) -> dict:
    """Ekstrak pusat + konteks 3x3/5x5/7x7 dan bukti untuk satu titik-tahun."""
    row, col = rasterio.transform.rowcol(transform, x, y)
    row, col = int(row), int(col)
    H, W = stack.shape[1], stack.shape[2]
    center = stack[:, row, col] if (0 <= row < H and 0 <= col < W) else np.full(stack.shape[0], np.nan)
    out = {"row": row, "col": col, "center_valid": bool(np.all(np.isfinite(center)))}

    def window(radius):
        r0, r1 = max(0, row - radius), min(H, row + radius + 1)
        c0, c1 = max(0, col - radius), min(W, col + radius + 1)
        return stack[:, r0:r1, c0:c1]

    for radius, label in [(1, "3x3"), (2, "5x5"), (3, "7x7")]:
        w = window(radius)
        valid = np.all(np.isfinite(w), axis=0)
        n = int(valid.sum())
        out[f"valid_fraction_{label}"] = float(n / valid.size) if valid.size else 0.0
        out[f"n_valid_{label}"] = n
        if n:
            v = w[:, valid].astype("float64")
            med = np.nanmedian(v, axis=1)
            out[f"mndwi_med_{label}"] = float(med[7])
            out[f"ndwi_med_{label}"] = float(med[6])
            if label == "5x5":
                out["mndwi_p10_5x5"] = _nanpercentile(v[7], 10)
                out["mndwi_p90_5x5"] = _nanpercentile(v[7], 90)
                out["ndwi_p10_5x5"] = _nanpercentile(v[6], 10)
                out["ndwi_p90_5x5"] = _nanpercentile(v[6], 90)
                out["mndwi_std_5x5"] = float(np.nanstd(v[7]))
                out["water_fraction_mndwi0_5x5"] = float(np.mean(v[7] > 0))
                out["water_fraction_ndwi0_5x5"] = float(np.mean(v[6] > 0))
                out["consensus_water_fraction_5x5"] = float(np.mean((v[7] > 0) & (v[6] > 0)))
                out["consensus_land_fraction_5x5"] = float(np.mean((v[7] < 0) & (v[6] < 0)))
                out["mixed_fraction_5x5"] = float(1.0 - out["consensus_water_fraction_5x5"]
                                                  - out["consensus_land_fraction_5x5"])
                for j, name in enumerate(CL.FEATURES):
                    out[f"{name}_med5"] = float(med[j])
                out["ndvi_med5"] = float(_safe_div(med[3] - med[2], med[3] + med[2]))
                out["brightness_med5"] = float(np.nanmean(med[:6]))
        else:
            for key in ["mndwi_med_" + label, "ndwi_med_" + label]:
                out[key] = np.nan
            if label == "5x5":
                for key in ["mndwi_p10_5x5", "mndwi_p90_5x5", "ndwi_p10_5x5", "ndwi_p90_5x5",
                            "mndwi_std_5x5", "water_fraction_mndwi0_5x5", "water_fraction_ndwi0_5x5",
                            "consensus_water_fraction_5x5", "consensus_land_fraction_5x5",
                            "mixed_fraction_5x5", "ndvi_med5", "brightness_med5"]:
                    out[key] = np.nan
                for name in CL.FEATURES:
                    out[f"{name}_med5"] = np.nan

    # Nilai pusat (untuk bukti piksel tunggal dan tabel)
    for j, name in enumerate(CL.FEATURES):
        out[f"{name}_center"] = float(center[j]) if np.isfinite(center[j]) else np.nan
    out["mndwi_center"] = out["MNDWI_center"]
    out["ndwi_center"] = out["NDWI_center"]

    # Klaster spektral
    if 0 <= row < H and 0 <= col < W and cluster[row, col] >= 0:
        k = int(cluster[row, col])
        out["spectral_cluster"] = k
        rowk = cluster_stats[cluster_stats.cluster == k]
        out["spectral_cluster_class"] = str(rowk.cluster_class.iloc[0]) if len(rowk) else "ambiguous"
    else:
        out["spectral_cluster"] = -1
        out["spectral_cluster_class"] = "ambiguous"

    # Kuantil scene untuk bukti relatif
    q = scene["quantiles"]
    for name in ["NIR", "SWIR1", "SWIR2", "brightness", "NDVI"]:
        for p in [20, 30, 40, 50, 60, 80]:
            out[f"scene_{name}_q{p}"] = q[name][str(p)]
    return out


def _vote(value, positive_if_gt, negative_if_lt) -> int | None:
    if value is None or not np.isfinite(value):
        return None
    if value > positive_if_gt:
        return 1
    if value < negative_if_lt:
        return 0
    return None


def classify_context(ctx: dict) -> dict:
    """Aturan keputusan berbasis bukti majemuk, dengan tingkat keyakinan eksplisit."""
    # Kualitas data
    valid5 = ctx.get("valid_fraction_5x5", 0.0)
    center_ok = bool(ctx.get("center_valid", False))
    if not center_ok or valid5 < 0.60:
        return {
            "recommended_label": pd.NA, "recommended_class": "Uncertain",
            "confidence": "Uncertain", "review_priority": "P1",
            "reason": "Piksel pusat atau konteks 5x5 sebagian besar NoData/awan; kelas tidak dapat ditentukan secara bertanggung jawab.",
            "uncertainty_notes": f"center_valid={center_ok}; valid_fraction_5x5={_fmt(valid5)}.",
            "votes": {}, "water_votes": 0, "land_votes": 0,
            "strong_water": False, "strong_land": False,
        }

    mndwi_c = ctx.get("mndwi_center", np.nan)
    ndwi_c = ctx.get("ndwi_center", np.nan)
    mndwi_5 = ctx.get("mndwi_med_5x5", np.nan)
    ndwi_5 = ctx.get("ndwi_med_5x5", np.nan)
    nir = ctx.get("SR_B5_med5", np.nan)
    swir1 = ctx.get("SR_B6_med5", np.nan)
    ndvi = ctx.get("ndvi_med5", np.nan)
    bright = ctx.get("brightness_med5", np.nan)
    cw = ctx.get("consensus_water_fraction_5x5", np.nan)
    cl = ctx.get("consensus_land_fraction_5x5", np.nan)
    mixed = ctx.get("mixed_fraction_5x5", np.nan)

    # Vote 1 = bukti air, 0 = bukti darat, None = tidak memberi vote.
    # NDVI tinggi = darat/vegetasi, NDVI rendah/negatif = air.
    vote_ndvi = None
    if np.isfinite(ndvi):
        if ndvi > 0.10:
            vote_ndvi = 0
        elif ndvi < -0.05:
            vote_ndvi = 1
    # Brightness rendah = air; tinggi = darat.
    vote_bright = None
    q_b30, q_b60 = ctx.get("scene_brightness_q30", np.nan), ctx.get("scene_brightness_q60", np.nan)
    if np.isfinite(bright) and np.isfinite(q_b30) and np.isfinite(q_b60):
        if bright < q_b30:
            vote_bright = 1
        elif bright > q_b60:
            vote_bright = 0
    votes = {
        "mndwi_center": _vote(mndwi_c, 0.02, -0.02),
        "mndwi_local": _vote(mndwi_5, 0.02, -0.02),
        "ndwi_center": _vote(ndwi_c, 0.02, -0.02),
        "ndwi_local": _vote(ndwi_5, 0.02, -0.02),
        "reflectance": None,
        "ndvi": vote_ndvi,
        "brightness": vote_bright,
        "context": None,
        "cluster": None,
    }
    # Reflektansi: air = NIR & SWIR1 rendah relatif terhadap scene; darat = keduanya tinggi.
    q_nir30, q_nir60 = ctx.get("scene_NIR_q30", np.nan), ctx.get("scene_NIR_q60", np.nan)
    q_sw30, q_sw60 = ctx.get("scene_SWIR1_q30", np.nan), ctx.get("scene_SWIR1_q60", np.nan)
    if np.isfinite(nir) and np.isfinite(swir1):
        if nir < q_nir30 and swir1 < q_sw30:
            votes["reflectance"] = 1
        elif nir > q_nir60 and swir1 > q_sw60:
            votes["reflectance"] = 0
    # Konteks spasial: hanya jika mayoritas 5x5 konsisten.
    if np.isfinite(cw) and cw >= 0.80:
        votes["context"] = 1
    elif np.isfinite(cl) and cl >= 0.80:
        votes["context"] = 0
    # Klaster tak terbimbing
    cc = ctx.get("spectral_cluster_class", "ambiguous")
    if cc == "water":
        votes["cluster"] = 1
    elif cc == "land":
        votes["cluster"] = 0

    water_votes = sum(1 for v in votes.values() if v == 1)
    land_votes = sum(1 for v in votes.values() if v == 0)
    n_votes = water_votes + land_votes

    strong_water = bool(
        np.isfinite(mndwi_5) and np.isfinite(ndwi_5) and np.isfinite(cw) and np.isfinite(nir)
        and mndwi_5 > 0.10 and ndwi_5 > 0.05 and cw >= 0.75
        and nir < ctx.get("scene_NIR_q50", np.nan)
    )
    strong_land = bool(
        np.isfinite(mndwi_5) and np.isfinite(ndwi_5) and np.isfinite(cl)
        and mndwi_5 < -0.05 and ndwi_5 < 0.05 and cl >= 0.75
        and ((np.isfinite(ndvi) and ndvi > 0.05) or (np.isfinite(nir) and nir > ctx.get("scene_NIR_q50", np.nan)))
    )

    # Keputusan kelas
    label = None
    if strong_water and not strong_land:
        label = 1
    elif strong_land and not strong_water:
        label = 0
    elif n_votes >= 4 and water_votes >= land_votes + 2:
        label = 1
    elif n_votes >= 4 and land_votes >= water_votes + 2:
        label = 0
    elif n_votes >= 4 and water_votes > land_votes:
        label = 1
    elif n_votes >= 4 and land_votes > water_votes:
        label = 0

    # Keyakinan: indikator prioritas review, bukan probabilitas terkalibrasi.
    confidence = "Low"
    if label is None:
        confidence = "Uncertain"
    else:
        homogeneous = max(cw if np.isfinite(cw) else 0.0, cl if np.isfinite(cl) else 0.0)
        margin = abs(water_votes - land_votes)
        if (strong_water or strong_land) and margin >= 3 and homogeneous >= 0.85 and valid5 >= 0.95:
            confidence = "High"
        elif ((strong_water or strong_land) and margin >= 2 and homogeneous >= 0.65 and valid5 >= 0.80) \
                or (margin >= 3 and homogeneous >= 0.80 and valid5 >= 0.80):
            confidence = "Medium"
        else:
            confidence = "Low"
        if mixed is not np.nan and mixed > 0.25:
            confidence = _min_conf(confidence, "Low")
        if homogeneous < 0.60:
            confidence = _min_conf(confidence, "Low")

    # Jarak garis pantai hanya untuk prioritas review, bukan penentu kelas.
    dist = ctx.get("distance_shoreline_m", np.nan)
    if label is not None and np.isfinite(dist):
        if dist < 30:
            confidence = _min_conf(confidence, "Low")
        elif dist < 60:
            confidence = _min_conf(confidence, "Medium")

    # Alasan ringkas + catatan ketidakpastian
    if label == 1:
        base = "Bukti dominan air"
    elif label == 0:
        base = "Bukti dominan darat"
    else:
        base = "Bukti tidak cukup/bertentangan"
    parts = []
    if np.isfinite(mndwi_5):
        parts.append(f"MNDWI 5x5={_fmt(mndwi_5)}")
    if np.isfinite(ndwi_5):
        parts.append(f"NDWI 5x5={_fmt(ndwi_5)}")
    if np.isfinite(cw) and np.isfinite(cl):
        parts.append(f"fraksi konsensus air/darat={_fmt(cw)}/{_fmt(cl)}")
    if np.isfinite(nir):
        parts.append(f"NIR={_fmt(nir)} (Q50 scene={_fmt(ctx.get('scene_NIR_q50'))})")
    if np.isfinite(dist):
        parts.append(f"jarak garis pantai={_fmt(dist, 1)} m")
    reason = f"{base}: " + "; ".join(parts) + "."
    notes = []
    if confidence == "Uncertain":
        notes.append("Kelas tidak ditetapkan; titik masuk antrean review P1.")
    if np.isfinite(mixed) and mixed > 0.25:
        notes.append(f"Konteks 5x5 campuran (mixed_fraction={_fmt(mixed)}); kemungkinan batas darat-air.")
    if np.isfinite(dist) and dist < 60:
        notes.append("Titik dekat garis pantai; label piksel tunggal rentan terhadap campuran 30 m.")
    if valid5 < 1.0:
        notes.append(f"Sebagian piksel 5x5 tidak valid (valid_fraction={_fmt(valid5)}).")
    if label is not None and confidence == "Low":
        notes.append("Keyakinan rendah; wajib diperiksa manusia sebelum dipakai sebagai label final.")
    if not notes:
        notes.append("Tidak ada anomali kualitas data yang mencolok; tetap provisional sampai diverifikasi manusia.")

    return {
        "recommended_label": (pd.NA if label is None else int(label)),
        "recommended_class": ("Uncertain" if label is None else CLASS_ID_TO_NAME[label]),
        "confidence": confidence,
        "review_priority": _review_priority(confidence),
        "reason": reason,
        "uncertainty_notes": " ".join(notes),
        "votes": votes, "water_votes": water_votes, "land_votes": land_votes,
        "strong_water": strong_water, "strong_land": strong_land,
    }


def _min_conf(a: str, b: str) -> str:
    return a if CONF_RANK[a] >= CONF_RANK[b] else b


def _review_priority(conf: str) -> str:
    return {"High": "P4", "Medium": "P3", "Low": "P2", "Uncertain": "P1"}[conf]


def _evidence_string(ctx: dict, votes: dict) -> str:
    """Bukti terperinci yang dapat diaudit ulang dari CSV."""
    items = [
        f"MNDWI pusat={_fmt(ctx.get('mndwi_center'))}",
        f"MNDWI 3x3={_fmt(ctx.get('mndwi_med_3x3'))}",
        f"MNDWI 5x5={_fmt(ctx.get('mndwi_med_5x5'))}",
        f"NDWI pusat={_fmt(ctx.get('ndwi_center'))}",
        f"NDWI 5x5={_fmt(ctx.get('ndwi_med_5x5'))}",
        f"NIR 5x5={_fmt(ctx.get('SR_B5_med5'))}",
        f"SWIR1 5x5={_fmt(ctx.get('SR_B6_med5'))}",
        f"NDVI 5x5={_fmt(ctx.get('ndvi_med5'))}",
        f"brightness 5x5={_fmt(ctx.get('brightness_med5'))}",
        f"fraksi air MNDWI>0 (5x5)={_fmt(ctx.get('water_fraction_mndwi0_5x5'))}",
        f"fraksi air NDWI>0 (5x5)={_fmt(ctx.get('water_fraction_ndwi0_5x5'))}",
        f"konsensus air/darat={_fmt(ctx.get('consensus_water_fraction_5x5'))}/{_fmt(ctx.get('consensus_land_fraction_5x5'))}",
        f"valid 5x5={_fmt(ctx.get('valid_fraction_5x5'))}",
        f"jarak garis pantai={_fmt(ctx.get('distance_shoreline_m'), 1)} m",
        f"klaster={ctx.get('spectral_cluster')} ({ctx.get('spectral_cluster_class')})",
    ]
    vote_names = {"mndwi_center": "MNDWI pusat", "mndwi_local": "MNDWI lokal",
                  "ndwi_center": "NDWI pusat", "ndwi_local": "NDWI lokal",
                  "reflectance": "reflektansi NIR/SWIR1", "ndvi": "NDVI",
                  "brightness": "brightness", "context": "konteks 5x5", "cluster": "klaster"}
    vv = []
    for k, v in votes.items():
        if v is None:
            continue
        vv.append(f"{vote_names.get(k, k)}={'air' if v == 1 else 'darat'}")
    return "; ".join(items) + ". Vote: " + (", ".join(vv) if vv else "tidak ada") + "."


# --------------------------------------------------------------------------- build
def _shoreline_union() -> object | None:
    paths = [C.SHORELINE_DIR / f"shoreline_{y}.geojson" for y in C.YEARS]
    if not all(p.exists() for p in paths):
        return None
    g = pd.concat([gpd.read_file(p) for p in paths])
    if g.empty:
        return None
    return g.to_crs(C.TARGET_CRS).geometry.union_all()


def build_ai_recommendations(labels_csv: Path = CL.LABELS_CSV,
                             out_csv: Path = AI_RECOMMENDATIONS_CSV,
                             write_wide: bool = True,
                             make_figures: bool = True) -> pd.DataFrame:
    """Bangun rekomendasi untuk seluruh titik kandidat x seluruh tahun."""
    C.ensure_dirs()
    labels = pd.read_csv(labels_csv)
    required = {"point_id", "strata", "x", "y", "lon", "lat"}
    missing = required - set(labels.columns)
    if missing:
        raise ValueError(f"Kolom titik kandidat tidak lengkap: {sorted(missing)}")

    shore_union = _shoreline_union()
    rows: list[dict] = []
    scene_meta: dict = {}
    cluster_meta: dict = {}

    for year in C.YEARS:
        stack, prof = CL.feature_stack(year)
        scene = scene_reference_stats(stack)
        cluster, cstats = fit_spectral_clusters(stack, year)
        scene_meta[str(year)] = scene
        cluster_meta[str(year)] = cstats
        cstats.to_csv(C.METRICS_DIR / f"member3_ai_cluster_stats_{year}.csv", index=False)

        points = gpd.GeoSeries(gpd.points_from_xy(labels.x, labels.y), crs=C.TARGET_CRS)
        if shore_union is not None:
            dist = points.distance(shore_union).values
        else:
            dist = np.full(len(labels), np.nan)

        for i, r in labels.iterrows():
            ctx = extract_point_context(stack, prof["transform"], float(r.x), float(r.y),
                                        scene, cluster, cstats)
            ctx["distance_shoreline_m"] = float(dist[i])
            dec = classify_context(ctx)
            ev = _evidence_string(ctx, dec["votes"])
            row = {
                "point_id": int(r.point_id), "strata": r.strata, "year": int(year),
                "x": float(r.x), "y": float(r.y), "lon": float(r.lon), "lat": float(r.lat),
                "recommended_label": dec["recommended_label"],
                "recommended_class": dec["recommended_class"],
                "confidence": dec["confidence"],
                "validation_status": (UNCERTAIN_STATUS if dec["recommended_class"] == "Uncertain" else AI_STATUS),
                "review_priority": dec["review_priority"],
                "label_source": METHOD_VERSION,
                "is_ground_truth": False,
                "reason": dec["reason"],
                "evidence": ev,
                "uncertainty_notes": dec["uncertainty_notes"],
                "temporal_consistency": "",
                "temporal_note": "",
                "water_votes": dec["water_votes"], "land_votes": dec["land_votes"],
                "vote_mndwi_center": dec["votes"].get("mndwi_center"),
                "vote_mndwi_local": dec["votes"].get("mndwi_local"),
                "vote_ndwi_center": dec["votes"].get("ndwi_center"),
                "vote_ndwi_local": dec["votes"].get("ndwi_local"),
                "vote_reflectance": dec["votes"].get("reflectance"),
                "vote_ndvi": dec["votes"].get("ndvi"),
                "vote_brightness": dec["votes"].get("brightness"),
                "vote_context": dec["votes"].get("context"),
                "vote_cluster": dec["votes"].get("cluster"),
                "strong_water_rule": dec["strong_water"], "strong_land_rule": dec["strong_land"],
                "human_label": pd.NA, "human_labeler": "", "human_confidence": "",
                "human_notes": "", "verified_at": "",
            }
            # simpan seluruh nilai fitur pusat & konteks
            for k, v in ctx.items():
                if k in {"votes", "row", "col"}:
                    continue
                if isinstance(v, (bool, np.bool_)):
                    row[k] = bool(v)
                elif isinstance(v, (int, np.integer)):
                    row[k] = int(v)
                elif isinstance(v, (float, np.floating)):
                    row[k] = float(v)
                else:
                    row[k] = v
            rows.append(row)

    df = pd.DataFrame(rows)

    # Konsistensi temporal per titik (bukan penentu kelas, hanya review flag)
    for pid, g in df.groupby("point_id"):
        if len(g) < 2:
            continue
        g = g.sort_values("year")
        classes = g.recommended_class.tolist()
        confs = g.confidence.tolist()
        idx = g.index
        if "Uncertain" in classes and all(c == "Uncertain" for c in classes):
            cons, note = "uncertain", "Kedua tahun Uncertain; tidak ada kelas yang dapat dibandingkan."
        elif "Uncertain" in classes:
            cons, note = "partial", "Satu tahun Uncertain; perbandingan temporal tidak lengkap."
        elif classes[0] == classes[1]:
            cons, note = "stable", f"Kelas sama di kedua tahun ({classes[0]})."
        else:
            cons, note = "change", f"Kelas berbeda ({classes[0]} 2016 -> {classes[1]} 2026); perubahan dapat nyata atau kesalahan label."
            # Perubahan jauh dari garis pantai dengan dua-duanya High perlu review ekstra.
            dist = float(g.distance_shoreline_m.min())
            if all(c == "High" for c in confs) and np.isfinite(dist) and dist > 120:
                cons = "change_suspicious"
                note += " Kedua label High tetapi titik jauh dari garis pantai (>120 m); prioritaskan review."
        df.loc[idx, "temporal_consistency"] = cons
        df.loc[idx, "temporal_note"] = note
        if cons == "change_suspicious":
            for j in idx:
                df.loc[j, "review_priority"] = "P2"
                df.loc[j, "uncertainty_notes"] = str(df.loc[j, "uncertainty_notes"]) + " Perubahan temporal mencurigakan; perlu review."

    df = df.sort_values(["point_id", "year"]).reset_index(drop=True)
    df.to_csv(out_csv, index=False, na_rep="")

    if write_wide:
        wide = _make_wide(df)
        wide.to_csv(AI_RECOMMENDATIONS_WIDE_CSV, index=False, na_rep="")
        review = df[(df.review_priority.isin(["P1", "P2"])) | (df.confidence == "Uncertain")].copy()
        review = review.sort_values(["review_priority", "point_id", "year"])
        review.to_csv(AI_REVIEW_QUEUE_CSV, index=False, na_rep="")

    summary = summarize_ai(df)
    meta = {
        "method_version": METHOD_VERSION,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_labels": str(labels_csv),
        "output_csv": str(out_csv),
        "years": C.YEARS,
        "n_candidate_points": int(labels.point_id.nunique()),
        "n_rows": int(len(df)),
        "class_codes": {"0": "Land/Daratan", "1": "Water/Perairan", "255": "NoData"},
        "status_policy": {
            "AI_PROVISIONAL": "Rekomendasi AI untuk Land/Water; belum ground truth.",
            "UNCERTAIN": "AI tidak menetapkan kelas; wajib review manusia.",
            "HUMAN_VERIFIED": "Hanya boleh diisi lewat apply_human_verification().",
            "REJECTED": "Hanya boleh diisi lewat apply_human_verification().",
        },
        "confidence_policy": "High/Medium/Low/Uncertain = prioritas review, bukan probabilitas terkalibrasi.",
        "scene_stats": scene_meta,
        "summary": summary,
        "scientific_caveat": (
            "Rekomendasi AI tidak otomatis menjadi ground truth. Tidak ada referensi independen "
            "yang tersedia pada sesi ini; seluruh label berstatus AI_PROVISIONAL/UNCERTAIN."
        ),
    }
    AI_METADATA_JSON.write_text(json.dumps(meta, indent=2, default=float), encoding="utf-8")
    (C.METRICS_DIR / "member3_ai_labeling_summary.json").write_text(
        json.dumps(summary, indent=2, default=float), encoding="utf-8")

    if make_figures:
        make_ai_figures(df, labels)
    return df


def _make_wide(df: pd.DataFrame) -> pd.DataFrame:
    base = df[df.year == C.YEARS[0]][["point_id", "strata", "x", "y", "lon", "lat"]].copy()
    for y in C.YEARS:
        g = df[df.year == y].set_index("point_id")
        base[f"ai_label_{y}"] = base.point_id.map(g.recommended_label)
        base[f"ai_class_{y}"] = base.point_id.map(g.recommended_class)
        base[f"ai_confidence_{y}"] = base.point_id.map(g.confidence)
        base[f"ai_status_{y}"] = base.point_id.map(g.validation_status)
        base[f"ai_review_priority_{y}"] = base.point_id.map(g.review_priority)
        base[f"ai_reason_{y}"] = base.point_id.map(g.reason)
    t = df[df.year == C.YEARS[0]].set_index("point_id")
    base["temporal_consistency"] = base.point_id.map(t.temporal_consistency)
    base["temporal_note"] = base.point_id.map(t.temporal_note)
    base["overall_review_priority"] = np.where(
        (base[[f"ai_review_priority_{y}" for y in C.YEARS]] == "P1").any(axis=1), "P1",
        np.where((base[[f"ai_review_priority_{y}" for y in C.YEARS]] == "P2").any(axis=1), "P2",
                 np.where((base[[f"ai_review_priority_{y}" for y in C.YEARS]] == "P3").any(axis=1), "P3", "P4")))
    return base


def summarize_ai(df: pd.DataFrame) -> dict:
    out = {"n_rows": int(len(df)), "n_points": int(df.point_id.nunique()),
           "by_year": {}, "status_counts": df.validation_status.value_counts().to_dict(),
           "confidence_counts": df.confidence.value_counts().to_dict(),
           "review_queue_rows": int((df.review_priority.isin(["P1", "P2"])).sum()),
           "human_verified_rows": int((df.validation_status == "HUMAN_VERIFIED").sum()),
           "rejected_rows": int((df.validation_status == "REJECTED").sum())}
    for y in C.YEARS:
        g = df[df.year == y]
        out["by_year"][str(y)] = {
            "n": int(len(g)),
            "land": int((g.recommended_class == "Land").sum()),
            "water": int((g.recommended_class == "Water").sum()),
            "uncertain": int((g.recommended_class == "Uncertain").sum()),
            "confidence": {k: int(v) for k, v in g.confidence.value_counts().items()},
            "review_priority": {k: int(v) for k, v in g.review_priority.value_counts().items()},
        }
    out["temporal_consistency"] = {k: int(v) for k, v in df.temporal_consistency.value_counts().items()}
    return out


# --------------------------------------------------------------------------- validation
def validate_ai_recommendations(df: pd.DataFrame | None = None,
                                labels_csv: Path = CL.LABELS_CSV) -> dict:
    """Validasi skema + integritas rekomendasi AI (bukan validasi ground truth)."""
    if df is None:
        df = pd.read_csv(AI_RECOMMENDATIONS_CSV)
    problems: list[str] = []
    warnings: list[str] = []
    labels = pd.read_csv(labels_csv)

    required = ["point_id", "year", "x", "y", "lon", "lat", "recommended_label",
                "recommended_class", "confidence", "validation_status", "review_priority",
                "reason", "evidence", "label_source", "is_ground_truth"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        problems.append(f"Kolom wajib tidak ada: {missing}")
    if problems:
        return {"status": "BLOCKED", "blocking_problems": problems, "warnings": warnings}

    expected_rows = len(labels) * len(C.YEARS)
    if len(df) != expected_rows:
        problems.append(f"Jumlah baris {len(df)} != {len(labels)} titik x {len(C.YEARS)} tahun = {expected_rows}.")
    if df.duplicated(["point_id", "year"]).any():
        problems.append("Duplikasi (point_id, year).")
    if df.point_id.nunique() != labels.point_id.nunique():
        problems.append("Jumlah point_id unik tidak sesuai reference_points.csv.")
    if set(df.point_id.unique()) != set(labels.point_id.unique()):
        problems.append("Ada point_id yang tidak cocok dengan reference_points.csv.")
    if not set(df.year.unique()).issubset(set(C.YEARS)):
        problems.append(f"Tahun tidak dikenal: {sorted(set(df.year.unique()) - set(C.YEARS))}.")
    if not df.recommended_class.isin(["Land", "Water", "Uncertain"]).all():
        problems.append("recommended_class berisi nilai di luar Land/Water/Uncertain.")
    if not df.confidence.isin(ALLOWED_CONFIDENCE).all():
        problems.append(f"confidence berisi nilai di luar {sorted(ALLOWED_CONFIDENCE)}.")
    if not df.validation_status.isin(ALLOWED_STATUS).all():
        problems.append(f"validation_status berisi nilai di luar {sorted(ALLOWED_STATUS)}.")
    if not df.review_priority.isin(["P1", "P2", "P3", "P4"]).all():
        problems.append("review_priority berisi nilai di luar P1-P4.")

    # Hubungan status <-> kelas <-> label
    is_unc = df.recommended_class == "Uncertain"
    if (df.loc[is_unc, "recommended_label"].notna()).any():
        problems.append("Baris Uncertain masih memiliki recommended_label.")
    if (df.loc[is_unc, "validation_status"] != UNCERTAIN_STATUS).any():
        problems.append("Baris Uncertain harus berstatus UNCERTAIN.")
    if (df.loc[~is_unc, "recommended_label"].isna()).any():
        problems.append("Baris Land/Water wajib memiliki recommended_label 0/1.")
    if (~df.loc[~is_unc, "recommended_label"].isin([0, 1])).any():
        problems.append("recommended_label harus 0 atau 1 untuk Land/Water.")
    if (df.loc[~is_unc, "validation_status"] != AI_STATUS).any():
        problems.append("Rekomendasi AI non-uncertain harus berstatus AI_PROVISIONAL pada tahap ini.")
    if (df.is_ground_truth.astype(str).str.lower() != "false").any():
        problems.append("is_ground_truth harus False; rekomendasi AI bukan ground truth.")

    # Koordinat dan feature values
    for col in ["x", "y", "lon", "lat"]:
        if not np.all(np.isfinite(df[col])):
            problems.append(f"Kolom {col} mengandung NaN/Inf.")
    feat_cols = [f"{f}_center" for f in CL.FEATURES]
    feat_cols = [c for c in feat_cols if c in df.columns]
    if len(feat_cols) != len(CL.FEATURES):
        problems.append("Kolom nilai 8 fitur pusat tidak lengkap.")
    else:
        n_bad = int((~np.isfinite(df[feat_cols].values)).any(axis=1).sum())
        if n_bad:
            problems.append(f"{n_bad} baris memiliki fitur pusat NaN/Inf.")

    # Kesesuaian titik dengan reference_points
    m = labels.set_index("point_id")
    for col in ["x", "y", "lon", "lat"]:
        d = np.abs(df[col].values - m.loc[df.point_id, col].values)
        if np.nanmax(d) > 1e-6:
            problems.append(f"Koordinat {col} tidak cocok dengan reference_points.csv (selisih maks {np.nanmax(d):.6g}).")

    # Kesesuaian label dengan feature stack (hanya baris berlabel)
    valid_feature_points = {}
    for y in C.YEARS:
        st, prof = CL.feature_stack(y)
        X = CL.sample_features(st, prof["transform"], df.x.values, df.y.values)
        fin = np.all(np.isfinite(X), axis=1)
        valid_feature_points[str(y)] = int(fin[df.year.values == y].sum())
        bad = (df.year.values == y) & (~fin) & df.recommended_label.notna().values
        if bad.any():
            problems.append(f"{int(bad.sum())} rekomendasi berlabel pada {y} jatuh di piksel NoData/awan.")

    # Distribusi kelas & blok spasial
    blocks = CL.spatial_groups(df.x, df.y)
    n_blocks = int(len(np.unique(blocks)))
    per_year = {}
    for y in C.YEARS:
        g = df[df.year == y]
        per_year[str(y)] = {
            "n": int(len(g)),
            "land": int((g.recommended_class == "Land").sum()),
            "water": int((g.recommended_class == "Water").sum()),
            "uncertain": int((g.recommended_class == "Uncertain").sum()),
            "confidence": {k: int(v) for k, v in g.confidence.value_counts().items()},
        }
    if (df.recommended_class == "Land").sum() == 0 or (df.recommended_class == "Water").sum() == 0:
        problems.append("Kedua kelas Land dan Water harus terwakili.")
    if n_blocks < 4:
        problems.append(f"Hanya {n_blocks} blok spasial 1 km; terlalu sedikit untuk split.")
    if len(df) and df.reason.fillna("").str.strip().eq("").any():
        problems.append("Ada baris tanpa alasan rekomendasi.")
    if len(df) and df.evidence.fillna("").str.strip().eq("").any():
        problems.append("Ada baris tanpa bukti rekomendasi.")
    if (df.validation_status == "HUMAN_VERIFIED").any():
        warnings.append("Terdapat baris HUMAN_VERIFIED; pastikan berasal dari proses verifikasi manusia yang sah.")

    return {
        "status": "PASS" if not problems else "BLOCKED",
        "n_rows": int(len(df)), "n_points": int(df.point_id.nunique()),
        "per_year": per_year,
        "class_counts": {k: int(v) for k, v in df.recommended_class.value_counts().items()},
        "confidence_counts": {k: int(v) for k, v in df.confidence.value_counts().items()},
        "status_counts": {k: int(v) for k, v in df.validation_status.value_counts().items()},
        "spatial_blocks_1km": n_blocks,
        "valid_feature_points": valid_feature_points,
        "review_queue_rows": int(df.review_priority.isin(["P1", "P2"]).sum()),
        "blocking_problems": problems, "warnings": warnings,
        "note": "PASS berarti skema/integritas rekomendasi valid, BUKAN berarti label telah tervalidasi manusia.",
    }


# --------------------------------------------------------------------------- human workflow
def make_human_verification_template(ai_csv: Path = AI_RECOMMENDATIONS_CSV,
                                     out_csv: Path = HUMAN_TEMPLATE_CSV) -> pd.DataFrame:
    """Template verifikasi manusia; tidak mengubah rekomendasi AI."""
    df = pd.read_csv(ai_csv)
    t = df[["point_id", "year", "strata", "x", "y", "recommended_class", "confidence",
            "recommended_label", "reason", "uncertainty_notes"]].copy()
    t = t.rename(columns={"recommended_class": "ai_class", "confidence": "ai_confidence",
                          "recommended_label": "ai_label", "reason": "ai_reason",
                          "uncertainty_notes": "ai_uncertainty_notes"})
    t["human_label"] = pd.NA
    t["human_confidence"] = ""
    t["human_labeler"] = ""
    t["human_notes"] = ""
    t["decision"] = ""  # ACCEPT / CORRECT / REJECT
    t["verified_at"] = ""
    t.to_csv(out_csv, index=False, na_rep="")
    return t


def apply_human_verification(ai_csv: Path = AI_RECOMMENDATIONS_CSV,
                             human_csv: Path = HUMAN_TEMPLATE_CSV,
                             out_csv: Path = C.LABELS_DIR / "ai_label_recommendations_verified.csv") -> pd.DataFrame:
    """Gabungkan keputusan manusia. Hanya baris dengan labeler + decision yang diubah statusnya.

    Aturan:
    - decision ACCEPT/CORRECT + human_label 0/1 + human_labeler -> HUMAN_VERIFIED.
    - decision REJECT -> REJECTED (label dikosongkan).
    - selain itu tetap AI_PROVISIONAL/UNCERTAIN.
    """
    ai = pd.read_csv(ai_csv)
    hum = pd.read_csv(human_csv)
    need = {"point_id", "year", "human_label", "human_labeler", "decision"}
    if not need.issubset(hum.columns):
        raise ValueError(f"Kolom verifikasi manusia tidak lengkap: {sorted(need - set(hum.columns))}")
    # Kolom teks di AI asli bertipe float karena kosong; cast agar penulisan tidak warning.
    for col in ["human_labeler", "human_confidence", "human_notes", "verified_at"]:
        if col not in ai.columns:
            ai[col] = ""
        ai[col] = ai[col].astype("object").where(ai[col].notna(), "")
    hum = hum.set_index(["point_id", "year"])
    for i, r in ai.iterrows():
        key = (r.point_id, r.year)
        if key not in hum.index:
            continue
        h = hum.loc[key]
        decision = str(h.get("decision", "")).strip().upper()
        labeler = str(h.get("human_labeler", "")).strip()
        if decision == "REJECT":
            ai.at[i, "validation_status"] = "REJECTED"
            ai.at[i, "recommended_label"] = pd.NA
            ai.at[i, "recommended_class"] = "Uncertain"
            ai.at[i, "human_labeler"] = labeler
            ai.at[i, "human_notes"] = str(h.get("human_notes", ""))
        elif decision == "UNCERTAIN" and labeler:
            ai.at[i, "validation_status"] = "UNCERTAIN"
            ai.at[i, "human_label"] = pd.NA
            ai.at[i, "human_labeler"] = labeler
            ai.at[i, "human_confidence"] = str(h.get("human_confidence", ""))
            ai.at[i, "human_notes"] = str(h.get("human_notes", ""))
            ai.at[i, "verified_at"] = str(h.get("verified_at", ""))
        elif decision in {"ACCEPT", "CORRECT"} and labeler and pd.notna(h.get("human_label")):
            hl = int(h.human_label)
            if hl not in (0, 1):
                raise ValueError(f"human_label tidak valid pada {key}: {hl}")
            ai.at[i, "validation_status"] = "HUMAN_VERIFIED"
            ai.at[i, "recommended_label"] = hl
            ai.at[i, "recommended_class"] = CLASS_ID_TO_NAME[hl]
            ai.at[i, "human_label"] = hl
            ai.at[i, "human_labeler"] = labeler
            ai.at[i, "human_confidence"] = str(h.get("human_confidence", ""))
            ai.at[i, "human_notes"] = str(h.get("human_notes", ""))
            ai.at[i, "verified_at"] = str(h.get("verified_at", ""))
    ai.to_csv(out_csv, index=False, na_rep="")
    return ai


# --------------------------------------------------------------------------- figures
def make_ai_figures(df: pd.DataFrame | None = None, labels: pd.DataFrame | None = None) -> list[Path]:
    if df is None:
        df = pd.read_csv(AI_RECOMMENDATIONS_CSV)
    if labels is None:
        labels = pd.read_csv(CL.LABELS_CSV)
    outdir = C.FIGURES_DIR / "ai_labeling"
    outdir.mkdir(parents=True, exist_ok=True)
    paths = []

    # 1) Peta titik per tahun: Land / Water / Uncertain
    colors = {"Land": "#1a9641", "Water": "#2b7bba", "Uncertain": "#f4a582"}
    for year in C.YEARS:
        g = df[df.year == year]
        img, prof = FIG.rgb(year)
        fig, ax = plt.subplots(figsize=(9, 9))
        ax.imshow(img, extent=FIG._extent(prof))
        for cls, col in colors.items():
            s = g[g.recommended_class == cls]
            ax.scatter(s.x, s.y, s=26 if cls != "Uncertain" else 42, c=col,
                       edgecolor="black" if cls == "Uncertain" else "white", lw=0.45,
                       label=f"{cls} (n={len(s)})", zorder=5, alpha=0.92)
        ax.set_xlim(FIG._extent(prof)[:2]); ax.set_ylim(FIG._extent(prof)[2:])
        FIG._km_axes(ax)
        ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
        ax.set_title(f"Rekomendasi AI-assisted labeling {year} - Timbulsloko, Demak\n"
                     f"status: AI_PROVISIONAL/UNCERTAIN (bukan ground truth); total titik={len(g)}", fontsize=10)
        fig.text(0.01, 0.008, f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.",
                 fontsize=7, color="0.35")
        p = outdir / f"ai_label_map_{year}.png"
        fig.savefig(p, dpi=160, bbox_inches="tight"); plt.close(fig)
        paths.append(p)

    # 2) Peta keyakinan (ukuran/ warna)
    conf_colors = {"High": "#1a9641", "Medium": "#ffcc00", "Low": "#f16913", "Uncertain": "#d7301f"}
    for year in C.YEARS:
        g = df[df.year == year]
        img, prof = FIG.rgb(year)
        fig, ax = plt.subplots(figsize=(9, 9))
        ax.imshow(img, extent=FIG._extent(prof))
        for conf in ["High", "Medium", "Low", "Uncertain"]:
            s = g[g.confidence == conf]
            if len(s) == 0:
                continue
            ax.scatter(s.x, s.y, s={"High": 28, "Medium": 34, "Low": 44, "Uncertain": 54}[conf],
                       c=conf_colors[conf], edgecolor="black", lw=0.4,
                       label=f"{conf} (n={len(s)})", zorder=5, alpha=0.9)
        ax.set_xlim(FIG._extent(prof)[:2]); ax.set_ylim(FIG._extent(prof)[2:])
        FIG._km_axes(ax); ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
        ax.set_title(f"Tingkat keyakinan rekomendasi AI {year} (indikator prioritas review, bukan probabilitas terkalibrasi)",
                     fontsize=10)
        fig.text(0.01, 0.008, f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.",
                 fontsize=7, color="0.35")
        p = outdir / f"ai_confidence_map_{year}.png"
        fig.savefig(p, dpi=160, bbox_inches="tight"); plt.close(fig)
        paths.append(p)

    # 3) Distribusi kelas & keyakinan
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6))
    tab = pd.crosstab(df.year, df.recommended_class).reindex(columns=["Land", "Water", "Uncertain"], fill_value=0)
    tab.plot(kind="bar", ax=axs[0], color=[colors[c] for c in tab.columns], edgecolor="black", lw=0.4)
    axs[0].set_title("Distribusi rekomendasi kelas per tahun")
    axs[0].set_xlabel("Tahun"); axs[0].set_ylabel("Jumlah titik"); axs[0].tick_params(axis="x", rotation=0)
    for cont in axs[0].containers:
        axs[0].bar_label(cont, fontsize=8, padding=2)
    tab2 = pd.crosstab(df.year, df.confidence).reindex(columns=["High", "Medium", "Low", "Uncertain"], fill_value=0)
    tab2.plot(kind="bar", ax=axs[1], color=[conf_colors[c] for c in tab2.columns], edgecolor="black", lw=0.4)
    axs[1].set_title("Distribusi tingkat keyakinan per tahun")
    axs[1].set_xlabel("Tahun"); axs[1].set_ylabel("Jumlah titik"); axs[1].tick_params(axis="x", rotation=0)
    for cont in axs[1].containers:
        axs[1].bar_label(cont, fontsize=8, padding=2)
    fig.suptitle("Ringkasan AI-assisted labeling - 200 titik kandidat x 2 tahun", y=1.02)
    p = outdir / "ai_label_class_confidence_distribution.png"
    fig.savefig(p, dpi=160, bbox_inches="tight"); plt.close(fig)
    paths.append(p)

    # 4) Lembar review: titik P1/P2 prioritas, crop 1.5 km x 1.5 km, 2016 & 2026
    review = df[df.review_priority.isin(["P1", "P2"])].drop_duplicates("point_id")
    review = review.sort_values(["review_priority", "point_id"]).head(24)
    if len(review):
        n = len(review)
        ncol = 4
        nrow = int(np.ceil(n / ncol))
        fig, axs = plt.subplots(nrow, ncol, figsize=(4.0 * ncol, 4.2 * nrow))
        axs = np.atleast_1d(axs).ravel()
        for ax, (_, r) in zip(axs, review.iterrows()):
            half = 750  # 1.5 km
            for year, ls in [(C.YEARS[0], "-"), (C.YEARS[1], "--")]:
                with rasterio.open(C.preprocessed_path(year)) as s:
                    sr = s.read(); prof = s.profile
                img = np.dstack([sr[2], sr[1], sr[0]])
                lo, hi = np.nanpercentile(img, (2, 98))
                img = np.nan_to_num(np.clip((img - lo) / (hi - lo), 0, 1), nan=1)
                ax.imshow(img, extent=FIG._extent(prof), alpha=0.55 if year == C.YEARS[0] else 1.0)
                ax.set_xlim(r.x - half, r.x + half); ax.set_ylim(r.y - half, r.y + half)
                ax.set_title(f"#{int(r.point_id)} {year} | AI={r.recommended_class} ({r.confidence})\n"
                             f"{r.review_priority}", fontsize=7)
                ax.scatter([r.x], [r.y], s=70, facecolor="none", edgecolor="red", lw=1.2)
                ax.tick_params(labelsize=5)
        for ax in axs[n:]:
            ax.axis("off")
        fig.suptitle("Lembar review titik prioritas P1/P2 (crop 1.5 x 1.5 km, RGB 2016/2026; label AI belum ground truth)", y=1.0)
        fig.text(0.01, 0.005, f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.",
                 fontsize=7, color="0.35")
        p = outdir / "ai_label_review_sheet_P1_P2.png"
        fig.savefig(p, dpi=150, bbox_inches="tight"); plt.close(fig)
        paths.append(p)

    # 5) Tabel ringkas disimpan juga sebagai CSV
    pd.crosstab([df.year, df.recommended_class], df.confidence).to_csv(
        C.METRICS_DIR / "member3_ai_labeling_crosstab.csv")
    return paths


# --------------------------------------------------------------------------- CLI
if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        d = build_ai_recommendations()
        print(json.dumps(summarize_ai(d), indent=2, default=float))
    elif cmd == "validate":
        if len(sys.argv) > 2:
            df = pd.read_csv(sys.argv[2])
            print(json.dumps(validate_ai_recommendations(df), indent=2, default=float))
        else:
            print(json.dumps(validate_ai_recommendations(), indent=2, default=float))
    elif cmd == "figures":
        print([str(p) for p in make_ai_figures()])
    elif cmd == "template-human":
        t = make_human_verification_template()
        print(f"Template verifikasi manusia: {HUMAN_TEMPLATE_CSV} ({len(t)} baris)")
    elif cmd == "apply-human":
        src = Path(sys.argv[2]) if len(sys.argv) > 2 else HUMAN_TEMPLATE_CSV
        d = apply_human_verification(human_csv=src)
        print(json.dumps(summarize_ai(d), indent=2, default=float))
    else:
        raise SystemExit(f"Perintah tidak dikenal: {cmd}")
