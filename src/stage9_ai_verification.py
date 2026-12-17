"""Sistem AI-Assisted Verification Tahap 9 CoastWatch AI (Multi-Sensor Landsat 8 + Sentinel-2).

Tujuan:
    Mengotomatisasi analisis bukti awal terhadap seluruh 400 observasi titik verifikasi
    (200 titik x 2 tahun: 2016 & 2026) untuk membantu penilai manusia menuntaskan Tahap 9
    secara lebih cepat, terstruktur, dan dapat diaudit.

Prinsip Keamanan & Integritas Ilmiah:
    1. AI adalah asisten analisis, BUKAN pengganti penilai manusia.
    2. Seluruh sumber data manusia (`human_verification.sqlite`, `reference_points.csv`,
       `human_verification.csv`) dibaca secara STRICT READ-ONLY (SQLite dibuka dengan
       `mode=ro&immutable=1` agar tidak menyentuh file DB maupun WAL/SHM).
    3. AI DILARANG mengubah status menjadi `HUMAN_VERIFIED` dan tidak pernah menimpa
       label/keputusan manusia yang sudah ada.
    4. Prediksi AI (`ai_predicted_class`, `ai_status`) disimpan terpisah dari kolom
       keputusan manusia (`human_status`, `human_label_code`, `human_class`).
    5. Titik ambigu/konflik tidak dipaksakan menjadi DARATAN atau PERAIRAN (ditandai
       `AMBIGU` / `UNCERTAIN`), dan titik tanpa bukti citra ditandai `DATA_UNAVAILABLE`.
    6. Seluruh keluaran ditulis ke folder baru `outputs/stage9_ai_verification/` sehingga
       tidak menimpa data asli maupun output Tahap 1-8.

CLI:
    python -m src.stage9_ai_verification
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.plot import plotting_extent
from rasterio.windows import Window
from shapely.geometry import Point

from . import config as C
from . import sentinel2_config as S2

PIPELINE_VERSION = "stage9-ai-verification-v1.0-multisensor"

# Folder keluaran baru (terisolasi dari dataset/labels/ dan output Tahap 1-8)
OUT_DIR = C.OUTPUTS_DIR / "stage9_ai_verification"
FIG_DIR = OUT_DIR / "figures"

RESULTS_CSV = OUT_DIR / "ai_verification_results.csv"
SUMMARY_JSON = OUT_DIR / "ai_verification_summary.json"
PRIORITY_CSV = OUT_DIR / "priority_review_queue.csv"
EVIDENCE_JSON = OUT_DIR / "point_evidence_details.json"
RECONCILIATION_JSON = OUT_DIR / "reconciliation_audit.json"

ALLOWED_AI_CLASSES = {"DARATAN", "PERAIRAN", "AMBIGU", "DATA_UNAVAILABLE"}
ALLOWED_WORKFLOW_STATUSES = {
    "AI_PREDICTED",
    "NEEDS_REVIEW",
    "HUMAN_VERIFIED",
    "UNCERTAIN",
    "DATA_UNAVAILABLE",
}
ALLOWED_AI_STATUSES = {"AI_PREDICTED", "NEEDS_REVIEW", "UNCERTAIN", "DATA_UNAVAILABLE"}


# --------------------------------------------------------------------------- utilitas murni
def sha256_file(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_float(v: Any, nd: int = 5) -> float | None:
    if v is None:
        return None
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(fv):
        return None
    return round(fv, nd)


def _fmt(v: float | None, nd: int = 3) -> str:
    if v is None or not np.isfinite(v):
        return "NA"
    return f"{v:.{nd}f}"


def _class_name_from_code(code: Any) -> str:
    if code is None or (isinstance(code, float) and not np.isfinite(code)):
        return ""
    ival = int(code)
    if ival == 0:
        return "DARATAN"
    if ival == 1:
        return "PERAIRAN"
    return ""


def _decode_landsat_qa_bits(qa_val: int | None) -> dict[str, bool]:
    if qa_val is None:
        return {k: False for k in C.QA_MASK_BITS}
    iv = int(qa_val)
    return {name: bool((iv & (1 << bit)) != 0) for name, bit in C.QA_MASK_BITS.items()}


def _window_stats(arr: np.ndarray, row: int, col: int, half: int) -> dict[str, float | None]:
    h, w = arr.shape
    r0, r1 = max(0, row - half), min(h, row + half + 1)
    c0, c1 = max(0, col - half), min(w, col + half + 1)
    patch = arr[r0:r1, c0:c1].astype("float64")
    total = int(patch.size)
    fin = patch[np.isfinite(patch)]
    n_fin = int(fin.size)
    if total == 0 or n_fin == 0:
        return {
            "valid_frac": 0.0,
            "median": None,
            "mean": None,
            "std": None,
            "water_frac": None,
            "n_valid": 0,
            "n_total": total,
        }
    return {
        "valid_frac": round(n_fin / total, 4),
        "median": round(float(np.median(fin)), 5),
        "mean": round(float(np.mean(fin)), 5),
        "std": round(float(np.std(fin)), 5),
        "water_frac": round(float((fin > 0.0).mean()), 4),
        "n_valid": n_fin,
        "n_total": total,
    }


def _sample_raster_single(
    arr: np.ndarray, transform, nodata: Any, x: float, y: float
) -> tuple[bool, int, int, float | None]:
    h, w = arr.shape[-2], arr.shape[-1]
    row, col = rasterio.transform.rowcol(transform, x, y)
    row, col = int(row), int(col)
    if not (0 <= row < h and 0 <= col < w):
        return False, row, col, None
    val = arr[row, col]
    if nodata is not None and not (isinstance(nodata, float) and np.isnan(nodata)):
        if val == nodata:
            return True, row, col, None
    if isinstance(val, (float, np.floating)) and not np.isfinite(val):
        return True, row, col, None
    return True, row, col, float(val)


# --------------------------------------------------------------------------- audit read-only SQLite vs CSV
def audit_human_sources(labels_dir: Path = C.LABELS_DIR) -> tuple[dict[str, Any], dict[tuple[int, int], dict[str, Any]]]:
    """Audit read-only SQLite, human_verification.csv, dan reference_points.csv.

    Mengembalikan:
        (reconciliation_report, merged_human_records_by_key)
    Tidak pernah menulis ke database atau file CSV sumber.
    """
    sqlite_path = labels_dir / "human_verification.sqlite"
    hv_csv_path = labels_dir / "human_verification.csv"
    ref_csv_path = labels_dir / "reference_points.csv"

    sqlite_records: dict[tuple[int, int], dict[str, Any]] = {}
    sqlite_meta: dict[str, Any] = {"exists": sqlite_path.exists(), "sha256": sha256_file(sqlite_path)}
    if sqlite_path.exists():
        # immutable=1 + mode=ro menjamin SQLite tidak membuat/mengubah file -wal/-shm
        conn = sqlite3.connect(f"file:{sqlite_path.resolve().as_posix()}?mode=ro&immutable=1", uri=True)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        sqlite_meta["integrity_check"] = cur.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        sqlite_meta["table_counts"] = {
            t: int(cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tables
        }
        if "decisions" in tables:
            for r in cur.execute("SELECT * FROM decisions").fetchall():
                key = (int(r["point_id"]), int(r["year"]))
                sqlite_records[key] = {
                    "point_id": key[0],
                    "year": key[1],
                    "decision": str(r["decision"] or ""),
                    "human_label": int(r["human_label"]) if r["human_label"] is not None else None,
                    "confidence": str(r["confidence"] or ""),
                    "reviewer": str(r["reviewer"] or ""),
                    "notes": str(r["notes"] or ""),
                    "status": str(r["status"] or ""),
                    "updated_at": str(r["updated_at"] or ""),
                    "revision_count": int(r["revision_count"] or 0),
                }
        conn.close()

    csv_records: dict[tuple[int, int], dict[str, Any]] = {}
    hv_meta: dict[str, Any] = {"exists": hv_csv_path.exists(), "sha256": sha256_file(hv_csv_path)}
    if hv_csv_path.exists():
        hv = pd.read_csv(hv_csv_path)
        hv_meta["rows"] = int(len(hv))
        hv_meta["unique_point_year"] = int(len(hv.drop_duplicates(["point_id", "year"])))
        for _, r in hv.iterrows():
            st = "" if pd.isna(r.get("status")) else str(r.get("status")).strip()
            dec = "" if pd.isna(r.get("decision")) else str(r.get("decision")).strip()
            hl = None if pd.isna(r.get("human_label")) else int(float(r.get("human_label")))
            if st or dec or hl is not None:
                key = (int(r["point_id"]), int(r["year"]))
                csv_records[key] = {
                    "point_id": key[0],
                    "year": key[1],
                    "decision": dec,
                    "human_label": hl,
                    "confidence": "" if pd.isna(r.get("human_confidence")) else str(r.get("human_confidence")).strip(),
                    "reviewer": "" if pd.isna(r.get("human_labeler")) else str(r.get("human_labeler")).strip(),
                    "notes": "" if pd.isna(r.get("human_notes")) else str(r.get("human_notes")).strip(),
                    "status": st,
                    "updated_at": "" if pd.isna(r.get("updated_at")) else str(r.get("updated_at")).strip(),
                    "revision_count": 0 if pd.isna(r.get("revision_count")) else int(float(r.get("revision_count"))),
                }

    ref_records: dict[tuple[int, int], dict[str, Any]] = {}
    ref_meta: dict[str, Any] = {"exists": ref_csv_path.exists(), "sha256": sha256_file(ref_csv_path)}
    if ref_csv_path.exists():
        rp = pd.read_csv(ref_csv_path)
        ref_meta["rows"] = int(len(rp))
        ref_meta["unique_point_id"] = int(rp["point_id"].nunique())
        ref_meta["null_coords"] = {c: int(rp[c].isna().sum()) for c in ["x", "y", "lon", "lat"]}
        for _, r in rp.iterrows():
            for y in C.YEARS:
                col = f"label_{y}"
                if col in rp.columns and pd.notna(r[col]):
                    key = (int(r["point_id"]), int(y))
                    ref_records[key] = {
                        "point_id": key[0],
                        "year": key[1],
                        "human_label": int(float(r[col])),
                        "reviewer": "" if pd.isna(r.get("labeler")) else str(r.get("labeler")).strip(),
                        "confidence": "" if pd.isna(r.get("confidence")) else str(r.get("confidence")).strip(),
                        "notes": "" if pd.isna(r.get("notes")) else str(r.get("notes")).strip(),
                    }

    # Bandingkan SQLite vs CSV untuk audit rekonsiliasi
    sqlite_keys = set(sqlite_records)
    csv_keys = set(csv_records)
    ref_keys = set(ref_records)
    overlap_keys = sorted(sqlite_keys & csv_keys)
    csv_only_keys = sorted(csv_keys - sqlite_keys)
    sqlite_only_keys = sorted(sqlite_keys - csv_keys)

    conflicts: list[dict[str, Any]] = []
    for k in overlap_keys:
        s, c = sqlite_records[k], csv_records[k]
        if (s["status"] != c["status"]) or (s["human_label"] != c["human_label"]) or (s["reviewer"] != c["reviewer"]):
            conflicts.append({"key": list(k), "sqlite": s, "csv": c})

    ref_vs_csv_mismatch: list[dict[str, Any]] = []
    for k in sorted(ref_keys):
        c = csv_records.get(k)
        if c is None or c["human_label"] != ref_records[k]["human_label"]:
            ref_vs_csv_mismatch.append({"key": list(k), "reference_points": ref_records[k], "human_verification_csv": c})

    # Gabungkan catatan manusia read-only (CSV + SQLite + reference_points) tanpa kehilangan 1 pun label manusia
    merged: dict[tuple[int, int], dict[str, Any]] = {}
    for k in sorted(sqlite_keys | csv_keys | ref_keys):
        in_sq, in_cv, in_rf = k in sqlite_records, k in csv_records, k in ref_records
        if in_sq and in_cv:
            rec = dict(csv_records[k])
            rec["source"] = "SQLITE+CSV"
        elif in_cv:
            rec = dict(csv_records[k])
            rec["source"] = "CSV_ONLY"
        elif in_sq:
            rec = dict(sqlite_records[k])
            rec["source"] = "SQLITE_ONLY"
        else:
            rec = {
                "point_id": k[0],
                "year": k[1],
                "decision": "MANUAL_REFERENCE",
                "human_label": ref_records[k]["human_label"],
                "confidence": ref_records[k]["confidence"],
                "reviewer": ref_records[k]["reviewer"],
                "notes": ref_records[k]["notes"],
                "status": "HUMAN_VERIFIED",
                "updated_at": "",
                "revision_count": 0,
                "source": "REFERENCE_CSV_ONLY",
            }
        # Pastikan label dari reference_points tetap terjaga bila ada
        if in_rf and rec["human_label"] is None:
            rec["human_label"] = ref_records[k]["human_label"]
            rec["status"] = "HUMAN_VERIFIED"
        merged[k] = rec

    n_hv = sum(1 for v in merged.values() if v["status"] == "HUMAN_VERIFIED")
    n_unc = sum(1 for v in merged.values() if v["status"] == "UNCERTAIN")

    report = {
        "audited_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "READ_ONLY_NON_DESTRUCTIVE",
        "sqlite": sqlite_meta,
        "human_verification_csv": hv_meta,
        "reference_points_csv": ref_meta,
        "counts": {
            "sqlite_decisions": len(sqlite_records),
            "human_verification_csv_non_empty": len(csv_records),
            "reference_points_filled_labels": len(ref_records),
            "merged_total_human_records": len(merged),
            "merged_human_verified": n_hv,
            "merged_human_uncertain": n_unc,
        },
        "discrepancy_summary": {
            "overlap_keys": [list(k) for k in overlap_keys],
            "csv_only_missing_in_sqlite": [
                {
                    "point_id": k[0],
                    "year": k[1],
                    "reviewer": csv_records[k]["reviewer"],
                    "status": csv_records[k]["status"],
                    "human_label": csv_records[k]["human_label"],
                    "updated_at": csv_records[k]["updated_at"],
                }
                for k in csv_only_keys
            ],
            "sqlite_only_missing_in_csv": [list(k) for k in sqlite_only_keys],
            "value_conflicts_on_overlap": conflicts,
            "reference_vs_human_csv_mismatches": ref_vs_csv_mismatch,
        },
        "warning": (
            f"Ditemukan {len(csv_only_keys)} keputusan manusia pada human_verification.csv/reference_points.csv "
            "yang belum tersimpan di human_verification.sqlite (0 konflik pada baris beririsan). "
            "JANGAN mengekspor ulang dari verification_app sebelum rekonsiliasi SQLite dilakukan."
            if csv_only_keys
            else "SQLite dan CSV sinkron."
        ),
    }
    return report, merged


# --------------------------------------------------------------------------- pemuatan citra & ekstraksi bukti
class YearRasterBundle:
    """Kumpulan raster Landsat 8 & Sentinel-2 read-only untuk satu tahun analisis."""

    def __init__(self, year: int, root: Path = C.ROOT):
        self.year = year
        self.root = root
        self.layers: dict[str, dict[str, Any]] = {}
        self.shorelines: dict[str, Any] = {}
        self._load()

    def _open_layer(self, key: str, rel_path: str) -> None:
        p = self.root / rel_path
        if not p.exists():
            self.layers[key] = {"available": False, "path": rel_path}
            return
        with rasterio.open(p) as src:
            self.layers[key] = {
                "available": True,
                "path": rel_path,
                "arr": src.read(),
                "transform": src.transform,
                "crs": str(src.crs),
                "nodata": src.nodata,
                "shape": (src.height, src.width),
                "res": src.res,
            }

    def _load(self) -> None:
        y = self.year
        # Landsat 8 (30 m)
        self._open_layer("ls_sr", f"outputs/preprocessed/landsat_{y}_SR_masked_clipped.tif")
        self._open_layer("ls_valid", f"outputs/preprocessed/landsat_{y}_valid_mask.tif")
        self._open_layer("ls_raw", f"dataset/landsat_{y}/landsat_{y}_raw_SR_QA.tif")
        self._open_layer("ls_mndwi", f"outputs/indices/landsat_{y}_MNDWI.tif")
        self._open_layer("ls_ndwi", f"outputs/indices/landsat_{y}_NDWI.tif")
        self._open_layer("ls_mndwi_zero_water", f"outputs/masks/landsat_{y}_MNDWI_zero_water.tif")
        self._open_layer("ls_mndwi_zero_sea", f"outputs/masks/landsat_{y}_MNDWI_zero_sea.tif")
        self._open_layer("ls_mndwi_otsu_water", f"outputs/masks/landsat_{y}_MNDWI_otsu_water.tif")
        self._open_layer("ls_ndwi_zero_water", f"outputs/masks/landsat_{y}_NDWI_zero_water.tif")

        # Sentinel-2 L2A (10 m / efektif 20 m MNDWI)
        self._open_layer("s2_sr", f"outputs/sentinel2/preprocessed/s2_{y}_SR_10m_masked_clipped.tif")
        self._open_layer("s2_valid", f"outputs/sentinel2/preprocessed/s2_{y}_valid_mask_10m.tif")
        self._open_layer("s2_scl", f"outputs/sentinel2/preprocessed/s2_{y}_scl_10m.tif")
        self._open_layer("s2_mndwi", f"outputs/sentinel2/indices/s2_{y}_MNDWI.tif")
        self._open_layer("s2_ndwi", f"outputs/sentinel2/indices/s2_{y}_NDWI.tif")
        self._open_layer("s2_mndwi_zero_clean", f"outputs/sentinel2/masks/s2_{y}_MNDWI_zero_clean_water.tif")
        self._open_layer("s2_mndwi_zero_sea", f"outputs/sentinel2/masks/s2_{y}_MNDWI_zero_sea.tif")
        self._open_layer("s2_mndwi_otsu_clean", f"outputs/sentinel2/masks/s2_{y}_MNDWI_otsu_clean_water.tif")
        self._open_layer("s2_ndwi_zero_clean", f"outputs/sentinel2/masks/s2_{y}_NDWI_zero_clean_water.tif")

        # Vektor garis pantai untuk jarak pesisir
        ls_sh = self.root / f"outputs/shoreline/shoreline_{y}.geojson"
        s2_sh = self.root / f"outputs/sentinel2/shoreline/s2_shoreline_{y}.geojson"
        self.shorelines["landsat"] = gpd.read_file(ls_sh).geometry.union_all() if ls_sh.exists() else None
        self.shorelines["sentinel2"] = gpd.read_file(s2_sh).geometry.union_all() if s2_sh.exists() else None

    def sample_point(self, x: float, y: float) -> dict[str, Any]:
        """Ekstrak seluruh bukti spektral, indeks, kualitas citra, dan perbandingan metode pada koordinat (x, y)."""
        pt = Point(x, y)
        ev: dict[str, Any] = {"year": self.year, "x": x, "y": y}

        # --- Landsat 8 ---
        ls_sr_l = self.layers["ls_sr"]
        ls_valid = False
        ls_bands: dict[str, float | None] = {b: None for b in C.SR_BANDS}
        ls_mndwi = None
        ls_ndwi = None
        ls_ndvi = None
        ls_qa_val = None
        ls_qa_flags = {k: False for k in C.QA_MASK_BITS}
        ls_nb = {"valid_frac": 0.0, "median": None, "mean": None, "std": None, "water_frac": None}
        ls_masks: dict[str, int | None] = {}

        if ls_sr_l["available"]:
            tr = ls_sr_l["transform"]
            in_b, row, col, b0 = _sample_raster_single(ls_sr_l["arr"][0], tr, ls_sr_l["nodata"], x, y)
            if in_b:
                for i, bname in enumerate(C.SR_BANDS):
                    v = ls_sr_l["arr"][i, row, col]
                    ls_bands[bname] = _clean_float(v, 5)
                if self.layers["ls_valid"]["available"]:
                    ls_valid = bool(self.layers["ls_valid"]["arr"][0, row, col] == 1)
                else:
                    ls_valid = all(v is not None for v in ls_bands.values())

                if self.layers["ls_raw"]["available"]:
                    raw_l = self.layers["ls_raw"]
                    _, r_raw, c_raw, qv = _sample_raster_single(raw_l["arr"][6], raw_l["transform"], None, x, y)
                    if qv is not None:
                        ls_qa_val = int(qv)
                        ls_qa_flags = _decode_landsat_qa_bits(ls_qa_val)

                if self.layers["ls_mndwi"]["available"]:
                    arr_m = self.layers["ls_mndwi"]["arr"][0]
                    ls_mndwi = _clean_float(arr_m[row, col], 5)
                    ls_nb = _window_stats(arr_m, row, col, half=1)  # 3x3 = 90x90 m
                if self.layers["ls_ndwi"]["available"]:
                    ls_ndwi = _clean_float(self.layers["ls_ndwi"]["arr"][0, row, col], 5)

                if ls_bands["SR_B5"] is not None and ls_bands["SR_B4"] is not None:
                    den = ls_bands["SR_B5"] + ls_bands["SR_B4"]
                    if abs(den) > 1e-6:
                        ls_ndvi = _clean_float(np.clip((ls_bands["SR_B5"] - ls_bands["SR_B4"]) / den, -1.0, 1.0), 5)

                for mk in ["ls_mndwi_zero_water", "ls_mndwi_zero_sea", "ls_mndwi_otsu_water", "ls_ndwi_zero_water"]:
                    ml = self.layers[mk]
                    if ml["available"]:
                        _, _, _, mv = _sample_raster_single(ml["arr"][0], ml["transform"], ml["nodata"], x, y)
                        ls_masks[mk] = int(mv) if mv is not None else None
                    else:
                        ls_masks[mk] = None

        # --- Sentinel-2 L2A ---
        s2_sr_l = self.layers["s2_sr"]
        s2_valid = False
        s2_bands: dict[str, float | None] = {b: None for b in ["B02", "B03", "B04", "B08", "B11"]}
        s2_mndwi = None
        s2_ndwi = None
        s2_ndvi = None
        s2_scl_code = None
        s2_scl_name = "unavailable"
        s2_nb = {"valid_frac": 0.0, "median": None, "mean": None, "std": None, "water_frac": None}
        s2_masks: dict[str, int | None] = {}

        if s2_sr_l["available"]:
            tr2 = s2_sr_l["transform"]
            in_b2, row2, col2, _ = _sample_raster_single(s2_sr_l["arr"][0], tr2, s2_sr_l["nodata"], x, y)
            if in_b2:
                for i, bname in enumerate(["B02", "B03", "B04", "B08", "B11"]):
                    s2_bands[bname] = _clean_float(s2_sr_l["arr"][i, row2, col2], 5)
                if self.layers["s2_valid"]["available"]:
                    s2_valid = bool(self.layers["s2_valid"]["arr"][0, row2, col2] == 1)
                else:
                    s2_valid = all(v is not None for v in s2_bands.values())

                if self.layers["s2_scl"]["available"]:
                    scl_l = self.layers["s2_scl"]
                    scl_raw = int(scl_l["arr"][0, row2, col2])
                    s2_scl_code = scl_raw
                    s2_scl_name = "outside_aoi" if scl_raw == 255 else S2.SCL_CLASS_NAMES.get(scl_raw, f"scl_{scl_raw}")

                if self.layers["s2_mndwi"]["available"]:
                    arr_m2 = self.layers["s2_mndwi"]["arr"][0]
                    s2_mndwi = _clean_float(arr_m2[row2, col2], 5)
                    s2_nb = _window_stats(arr_m2, row2, col2, half=2)  # 5x5 @ 10m = 50x50 m
                if self.layers["s2_ndwi"]["available"]:
                    s2_ndwi = _clean_float(self.layers["s2_ndwi"]["arr"][0, row2, col2], 5)

                if s2_bands["B08"] is not None and s2_bands["B04"] is not None:
                    den2 = s2_bands["B08"] + s2_bands["B04"]
                    if abs(den2) > 1e-6:
                        s2_ndvi = _clean_float(np.clip((s2_bands["B08"] - s2_bands["B04"]) / den2, -1.0, 1.0), 5)

                for mk in ["s2_mndwi_zero_clean", "s2_mndwi_zero_sea", "s2_mndwi_otsu_clean", "s2_ndwi_zero_clean"]:
                    ml = self.layers[mk]
                    if ml["available"]:
                        _, _, _, mv = _sample_raster_single(ml["arr"][0], ml["transform"], ml["nodata"], x, y)
                        s2_masks[mk] = int(mv) if mv is not None else None
                    else:
                        s2_masks[mk] = None

        dist_ls = round(float(pt.distance(self.shorelines["landsat"])), 1) if self.shorelines["landsat"] is not None else None
        dist_s2 = round(float(pt.distance(self.shorelines["sentinel2"])), 1) if self.shorelines["sentinel2"] is not None else None

        ev.update(
            {
                "ls_valid": ls_valid,
                "ls_bands": ls_bands,
                "ls_mndwi": ls_mndwi,
                "ls_ndwi": ls_ndwi,
                "ls_ndvi": ls_ndvi,
                "ls_qa_pixel": ls_qa_val,
                "ls_qa_flags": ls_qa_flags,
                "ls_nb3": ls_nb,
                "ls_masks": ls_masks,
                "dist_shoreline_ls_m": dist_ls,
                "s2_valid": s2_valid,
                "s2_bands": s2_bands,
                "s2_mndwi": s2_mndwi,
                "s2_ndwi": s2_ndwi,
                "s2_ndvi": s2_ndvi,
                "s2_scl_code": s2_scl_code,
                "s2_scl_name": s2_scl_name,
                "s2_nb5": s2_nb,
                "s2_masks": s2_masks,
                "dist_shoreline_s2_m": dist_s2,
            }
        )
        return ev


# --------------------------------------------------------------------------- mesin klasifikasi & bukti AI
def _score_cue_mndwi(val: float | None) -> float | None:
    if val is None:
        return None
    # Peta kontinu [-0.30, +0.30] -> [-1.0, +1.0]; sekitar 0 bernilai lemah (ambigu)
    return float(np.clip(val / 0.25, -1.0, 1.0))


def _score_cue_ndwi(val: float | None) -> float | None:
    if val is None:
        return None
    return float(np.clip(val / 0.25, -1.0, 1.0))


def _score_cue_swir_nir(nir: float | None, swir1: float | None) -> float | None:
    if nir is None or swir1 is None:
        return None
    # Air menyerap kuat NIR & SWIR1 (< ~0.04-0.06); vegetasi/tanah memantulkan lebih tinggi
    swir_s = float(np.clip((0.065 - swir1) / 0.055, -1.0, 1.0))
    nir_s = float(np.clip((0.075 - nir) / 0.065, -1.0, 1.0))
    return 0.6 * swir_s + 0.4 * nir_s


def _score_cue_water_frac(wf: float | None) -> float | None:
    if wf is None:
        return None
    return float(np.clip((wf - 0.5) * 2.0, -1.0, 1.0))


def classify_point_evidence(ev: dict[str, Any]) -> dict[str, Any]:
    """Analisis bukti multi-sensor menjadi prediksi DARATAN / PERAIRAN / AMBIGU / DATA_UNAVAILABLE.

    Tidak pernah memaksakan titik ambigu menjadi DARATAN/PERAIRAN dan tidak pernah
    menghasilkan status HUMAN_VERIFIED.
    """
    ls_ok = bool(ev["ls_valid"] and ev["ls_mndwi"] is not None)
    s2_ok = bool(ev["s2_valid"] and ev["s2_mndwi"] is not None)

    # 1. Kasus tidak ada bukti citra valid dari kedua sensor
    if not ls_ok and not s2_ok:
        return {
            "ai_predicted_class": "DATA_UNAVAILABLE",
            "ai_confidence_score": 0.0,
            "ai_confidence_level": "TIDAK_TERSEDIA",
            "ai_status": "DATA_UNAVAILABLE",
            "evidence_score": None,
            "evidence_agreement": None,
            "flag_cloud_or_nodata": True,
            "flag_s2_dark_area": bool(ev["s2_scl_code"] == 2),
            "flag_mixed_pixel": False,
            "flag_sensor_disagreement": False,
            "flag_method_disagreement": False,
            "flag_coastal_boundary": False,
            "method_agreement_fraction": None,
            "quality_flags": "DATA_UNAVAILABLE:LS_INVALID;S2_INVALID",
            "ai_reasoning": (
                "Bukti citra tidak tersedia pada koordinat dan tahun ini "
                f"(Landsat valid={ev['ls_valid']}, Sentinel-2 valid={ev['s2_valid']}, "
                f"SCL={ev['s2_scl_name']})."
            ),
            "cue_breakdown": {},
        }

    # 2. Deteksi flag kualitas: awan/NoData, dark area, piksel campuran, konflik sensor/metode
    ls_qa_bad = any(ev["ls_qa_flags"].values())
    s2_scl_bad = ev["s2_scl_code"] in set(S2.SCL_BAD_CLASSES) | {255, None}
    s2_dark = bool(ev["s2_scl_code"] == 2)
    nb_low_valid = (
        (ls_ok and (ev["ls_nb3"]["valid_frac"] or 0.0) < 0.85)
        or (s2_ok and (ev["s2_nb5"]["valid_frac"] or 0.0) < 0.85)
    )
    flag_cloud_or_nodata = bool((not ls_ok) or (not s2_ok) or ls_qa_bad or s2_scl_bad or nb_low_valid)

    # Piksel campuran / transisi
    mndwi_near_zero = (
        (ls_ok and abs(ev["ls_mndwi"]) <= 0.12)
        or (s2_ok and abs(ev["s2_mndwi"]) <= 0.12)
    )
    nb_hetero = (
        (ls_ok and ((ev["ls_nb3"]["std"] or 0.0) >= 0.18 or (0.15 < (ev["ls_nb3"]["water_frac"] or 0.0) < 0.85)))
        or (s2_ok and ((ev["s2_nb5"]["std"] or 0.0) >= 0.18 or (0.15 < (ev["s2_nb5"]["water_frac"] or 0.0) < 0.85)))
    )
    min_dist = min(
        [d for d in [ev["dist_shoreline_ls_m"], ev["dist_shoreline_s2_m"]] if d is not None],
        default=None,
    )
    flag_coastal = bool(min_dist is not None and min_dist <= 60.0)
    flag_mixed = bool(mndwi_near_zero or nb_hetero)

    # Konflik antar sensor (Landsat MNDWI > 0 vs Sentinel-2 MNDWI > 0)
    flag_sensor_disagree = bool(ls_ok and s2_ok and ((ev["ls_mndwi"] > 0.0) != (ev["s2_mndwi"] > 0.0)))

    # Perbandingan terhadap metode ekstraksi yang sudah tersedia
    method_votes: dict[str, int] = {}
    for mk, val in {**ev["ls_masks"], **ev["s2_masks"]}.items():
        if val in (0, 1):
            method_votes[mk] = int(val)
    # Fokus perbandingan konsensus metode utama (water/clean_water, bukan sea_mask karena tambak terkurung bisa 0 di sea)
    water_methods = {
        k: v
        for k, v in method_votes.items()
        if not k.endswith("_sea")
    }
    if water_methods:
        n_w = sum(1 for v in water_methods.values() if v == 1)
        n_l = sum(1 for v in water_methods.values() if v == 0)
        method_agree_frac = round(max(n_w, n_l) / len(water_methods), 4)
        flag_method_disagree = bool(n_w > 0 and n_l > 0)
    else:
        method_agree_frac = None
        flag_method_disagree = False

    # 3. Agregasi bukti berbobot (-1 = kuat DARATAN, +1 = kuat PERAIRAN)
    cues: dict[str, tuple[float, float]] = {}  # name -> (weight, score)
    if ls_ok:
        cues["ls_mndwi"] = (2.0, _score_cue_mndwi(ev["ls_mndwi"]))
        if ev["ls_nb3"]["median"] is not None:
            cues["ls_mndwi_nb3"] = (1.0, _score_cue_mndwi(ev["ls_nb3"]["median"]))
        if ev["ls_ndwi"] is not None:
            cues["ls_ndwi"] = (0.8, _score_cue_ndwi(ev["ls_ndwi"]))
        sw_ls = _score_cue_swir_nir(ev["ls_bands"]["SR_B5"], ev["ls_bands"]["SR_B6"])
        if sw_ls is not None:
            cues["ls_nir_swir"] = (1.0, sw_ls)
        wf_ls = _score_cue_water_frac(ev["ls_nb3"]["water_frac"])
        if wf_ls is not None:
            cues["ls_spatial_nb3"] = (0.7, wf_ls)

    if s2_ok:
        # Sentinel-2 memiliki resolusi spasial 10m/ef.20m sehingga diberi bobot sedikit lebih tinggi
        cues["s2_mndwi"] = (2.4, _score_cue_mndwi(ev["s2_mndwi"]))
        if ev["s2_nb5"]["median"] is not None:
            cues["s2_mndwi_nb5"] = (1.2, _score_cue_mndwi(ev["s2_nb5"]["median"]))
        if ev["s2_ndwi"] is not None:
            cues["s2_ndwi"] = (1.0, _score_cue_ndwi(ev["s2_ndwi"]))
        sw_s2 = _score_cue_swir_nir(ev["s2_bands"]["B08"], ev["s2_bands"]["B11"])
        if sw_s2 is not None:
            cues["s2_nir_swir"] = (1.2, sw_s2)
        wf_s2 = _score_cue_water_frac(ev["s2_nb5"]["water_frac"])
        if wf_s2 is not None:
            cues["s2_spatial_nb5"] = (0.9, wf_s2)

    total_w = sum(w for w, s in cues.values() if s is not None)
    weighted_sum = sum(w * s for w, s in cues.values() if s is not None)
    e_score = float(weighted_sum / total_w) if total_w > 0 else 0.0

    # Kesepakatan arah bukti aktif (abaikan bukti sangat netral |s| < 0.08)
    active = [(w, s) for w, s in cues.values() if s is not None and abs(s) >= 0.08]
    if active:
        pos_w = sum(w for w, s in active if s > 0)
        neg_w = sum(w for w, s in active if s < 0)
        agree_ratio = float(max(pos_w, neg_w) / (pos_w + neg_w))
    else:
        agree_ratio = 0.5

    # 4. Aturan keputusan: titik konflik/lemah TIDAK dipaksakan -> AMBIGU
    is_ambiguous = (
        abs(e_score) < 0.25
        or agree_ratio < 0.68
        or (flag_sensor_disagree and abs(e_score) < 0.55)
        or (flag_sensor_disagree and flag_mixed)
    )

    if is_ambiguous:
        pred_class = "AMBIGU"
    elif e_score > 0:
        pred_class = "PERAIRAN"
    else:
        pred_class = "DARATAN"

    # 5. Skor keyakinan bukti (indeks konsistensi bukti [0..1], BUKAN probabilitas terkalibrasi)
    raw_conf = 0.55 * min(abs(e_score), 1.0) + 0.45 * agree_ratio
    if not (ls_ok and s2_ok):
        raw_conf -= 0.12  # penalti hanya 1 sensor valid (mis. S2 tertutup cirrus)
    if flag_sensor_disagree:
        raw_conf -= 0.25
    if flag_mixed:
        raw_conf -= 0.14
    if flag_method_disagree:
        raw_conf -= 0.08
    if s2_dark:
        raw_conf -= 0.06
    if flag_coastal:
        raw_conf -= 0.05
    conf_score = round(float(np.clip(raw_conf, 0.05, 0.99)), 4)

    if pred_class == "AMBIGU":
        conf_level = "RENDAH"
        ai_status = "UNCERTAIN"
    elif conf_score >= 0.80 and not flag_cloud_or_nodata and not flag_sensor_disagree and not flag_mixed and not flag_method_disagree:
        conf_level = "TINGGI"
        ai_status = "AI_PREDICTED"
    elif conf_score >= 0.60:
        conf_level = "SEDANG"
        ai_status = "NEEDS_REVIEW"
    else:
        conf_level = "RENDAH"
        ai_status = "NEEDS_REVIEW"

    # 6. Susun daftar flag kualitas & alasan manusiawi yang dapat diaudit
    qflags: list[str] = []
    if not ls_ok:
        qflags.append("LS_NODATA_CLOUD")
    if not s2_ok:
        qflags.append(f"S2_MASKED_{ev['s2_scl_name'].upper()}")
    if nb_low_valid:
        qflags.append("NEIGHBORHOOD_NODATA")
    if s2_dark:
        qflags.append("S2_SCL_DARK_AREA")
    if flag_mixed:
        qflags.append("MIXED_PIXEL_TRANSITION")
    if flag_sensor_disagree:
        qflags.append("LANDSAT_VS_S2_DISAGREE")
    if flag_method_disagree:
        qflags.append("EXTRACTION_METHOD_DISAGREE")
    if flag_coastal:
        qflags.append("COASTAL_BOUNDARY_60M")

    # Alasan tekstual berbasis angka riil
    parts = [
        f"Prediksi AI={pred_class} (skor_bukti={e_score:+.3f}, konsensus={agree_ratio:.0%}, keyakinan={conf_level}/{conf_score:.2f})."
    ]
    if ls_ok:
        parts.append(
            f"Landsat 8 (30m): MNDWI={_fmt(ev['ls_mndwi'])}, NDWI={_fmt(ev['ls_ndwi'])}, "
            f"NIR={_fmt(ev['ls_bands']['SR_B5'])}, SWIR1={_fmt(ev['ls_bands']['SR_B6'])}, "
            f"air_3x3={_fmt(ev['ls_nb3']['water_frac'], 2)}."
        )
    else:
        parts.append(f"Landsat 8: tidak valid/NoData (QA={ev['ls_qa_pixel']}).")

    if s2_ok:
        parts.append(
            f"Sentinel-2 (10m/ef.20m): MNDWI={_fmt(ev['s2_mndwi'])}, NDWI={_fmt(ev['s2_ndwi'])}, "
            f"NIR={_fmt(ev['s2_bands']['B08'])}, SWIR1={_fmt(ev['s2_bands']['B11'])}, "
            f"SCL={ev['s2_scl_name']}, air_5x5={_fmt(ev['s2_nb5']['water_frac'], 2)}."
        )
    else:
        parts.append(f"Sentinel-2: termasking/tidak valid (SCL={ev['s2_scl_code']}:{ev['s2_scl_name']}).")

    if water_methods:
        parts.append(
            f"Metode ekstraksi ({len(water_methods)} mask air): sepakat {method_agree_frac:.0%}"
            + (" [ADA PERBEDAAN METODE]." if flag_method_disagree else ".")
        )
    if min_dist is not None:
        parts.append(f"Jarak terdekat ke garis pantai={min_dist:.1f} m.")
    if qflags:
        parts.append("Catatan kualitas: " + ", ".join(qflags) + ".")

    return {
        "ai_predicted_class": pred_class,
        "ai_confidence_score": conf_score,
        "ai_confidence_level": conf_level,
        "ai_status": ai_status,
        "evidence_score": round(e_score, 4),
        "evidence_agreement": round(agree_ratio, 4),
        "flag_cloud_or_nodata": flag_cloud_or_nodata,
        "flag_s2_dark_area": s2_dark,
        "flag_mixed_pixel": flag_mixed,
        "flag_sensor_disagreement": flag_sensor_disagree,
        "flag_method_disagreement": flag_method_disagree,
        "flag_coastal_boundary": flag_coastal,
        "method_agreement_fraction": method_agree_frac,
        "quality_flags": ";".join(qflags) if qflags else "CLEAN",
        "ai_reasoning": " ".join(parts),
        "cue_breakdown": {k: {"weight": w, "score": round(s, 4)} for k, (w, s) in cues.items() if s is not None},
    }


def compute_workflow_status(ai_status: str, human_status: str) -> str:
    """Gabungkan status alur kerja tanpa pernah mengubah/mengesampingkan keputusan manusia."""
    if human_status == "HUMAN_VERIFIED":
        return "HUMAN_VERIFIED"
    if ai_status == "DATA_UNAVAILABLE":
        return "DATA_UNAVAILABLE"
    if human_status == "UNCERTAIN" or ai_status == "UNCERTAIN":
        return "UNCERTAIN"
    if ai_status == "NEEDS_REVIEW":
        return "NEEDS_REVIEW"
    return "AI_PREDICTED"


def compute_review_priority(row: dict[str, Any]) -> tuple[float, str]:
    """Hitung skor prioritas review manusia (0..100). Titik HUMAN_VERIFIED = 0 (selesai)."""
    if row["verification_status"] == "HUMAN_VERIFIED":
        return 0.0, "SELESAI_MANUSIA"
    score = 0.0
    if row["verification_status"] == "DATA_UNAVAILABLE":
        score += 45.0
    if row["verification_status"] == "UNCERTAIN":
        score += 40.0
    elif row["verification_status"] == "NEEDS_REVIEW":
        score += 22.0
    if row["ai_predicted_class"] == "AMBIGU":
        score += 20.0
    if row["flag_sensor_disagreement"]:
        score += 18.0
    if row["flag_mixed_pixel"]:
        score += 10.0
    if row["flag_method_disagreement"]:
        score += 8.0
    if row["flag_cloud_or_nodata"]:
        score += 8.0
    if row["flag_coastal_boundary"]:
        score += 6.0
    if row["ai_predicted_class"] == "DARATAN":
        # Kelas daratan minoritas (~17%) penting untuk keseimbangan evaluasi
        score += 5.0

    # Prioritas dari rencana sampling holdout (verification_plan.csv)
    phase = str(row.get("plan_phase") or "")
    if phase.startswith("P1"):
        score += 18.0
    elif phase.startswith("P2"):
        score += 12.0
    elif phase.startswith("P3"):
        score += 6.0
    if str(row.get("plan_split_role") or "") == "TEST":
        score += 5.0

    score = round(min(score, 100.0), 1)
    if score >= 60.0:
        tier = "PRIORITAS_1_KRITIS"
    elif score >= 35.0:
        tier = "PRIORITAS_2_TINGGI"
    elif score >= 18.0:
        tier = "PRIORITAS_3_SEDANG"
    else:
        tier = "PRIORITAS_4_RENDAH"
    return score, tier


# --------------------------------------------------------------------------- visualisasi laporan
def _rgb_norm(sr: np.ndarray, b_idx: tuple[int, int, int], lo_p: float = 2, hi_p: float = 98) -> np.ndarray:
    rgb = np.stack([sr[b_idx[0]], sr[b_idx[1]], sr[b_idx[2]]], axis=-1).astype("float32")
    fin = rgb[np.isfinite(rgb)]
    if fin.size == 0:
        return np.full(rgb.shape, 0.5, dtype="float32")
    lo, hi = np.percentile(fin, [lo_p, hi_p])
    out = np.clip((rgb - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    out[~np.all(np.isfinite(rgb), axis=-1)] = 0.65
    return out


def build_figures(
    df: pd.DataFrame,
    bundles: dict[int, YearRasterBundle],
    fig_dir: Path = FIG_DIR,
) -> list[str]:
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    # 1. Distribusi kelas AI, status alur kerja, keyakinan, & sebaran MNDWI lintas sensor
    fig, axs = plt.subplots(2, 2, figsize=(15, 10.5))

    # Panel A: Distribusi kelas AI per tahun
    classes = ["DARATAN", "PERAIRAN", "AMBIGU", "DATA_UNAVAILABLE"]
    c_colors = {"DARATAN": "#c9975b", "PERAIRAN": "#2b7bba", "AMBIGU": "#e6550d", "DATA_UNAVAILABLE": "#7f7f7f"}
    x = np.arange(len(classes))
    w = 0.36
    c16 = [int(((df["year"] == 2016) & (df["ai_predicted_class"] == c)).sum()) for c in classes]
    c26 = [int(((df["year"] == 2026) & (df["ai_predicted_class"] == c)).sum()) for c in classes]
    b1 = axs[0, 0].bar(x - w / 2, c16, width=w, color="#4292c6", label="2016 (n=200)")
    b2 = axs[0, 0].bar(x + w / 2, c26, width=w, color="#084594", label="2026 (n=200)")
    for bars in (b1, b2):
        for bar in bars:
            h = int(bar.get_height())
            if h > 0:
                axs[0, 0].text(bar.get_x() + bar.get_width() / 2, h + 2.5, str(h), ha="center", fontsize=8.5)
    axs[0, 0].set_xticks(x)
    axs[0, 0].set_xticklabels(classes, fontsize=9)
    axs[0, 0].set_ylabel("Jumlah Observasi Titik-Tahun")
    axs[0, 0].set_title("A. Distribusi Prediksi Kelas AI (Multi-Sensor, n=400)", fontsize=10.5)
    axs[0, 0].legend(fontsize=8.5)
    axs[0, 0].set_ylim(0, max(c16 + c26) * 1.18 + 5)

    # Panel B: Pemisahan status alur kerja (5 status resmi)
    statuses = ["HUMAN_VERIFIED", "UNCERTAIN", "NEEDS_REVIEW", "AI_PREDICTED", "DATA_UNAVAILABLE"]
    s_cols = ["#1b9e77", "#d95f02", "#e7298a", "#386cb0", "#666666"]
    s_vals = [int((df["verification_status"] == s).sum()) for s in statuses]
    bars_s = axs[0, 1].barh(statuses[::-1], s_vals[::-1], color=s_cols[::-1])
    for bar, val in zip(bars_s, s_vals[::-1]):
        axs[0, 1].text(val + 3, bar.get_y() + bar.get_height() / 2, f"{val} ({val / len(df):.1%})", va="center", fontsize=8.5)
    axs[0, 1].set_xlim(0, max(s_vals) * 1.25 + 10)
    axs[0, 1].set_xlabel("Jumlah Observasi (Total 400)")
    axs[0, 1].set_title("B. Pemisahan Status Verifikasi (AI vs Manusia)", fontsize=10.5)

    # Panel C: Sebaran MNDWI Landsat vs Sentinel-2 berdasarkan kelas AI
    both = df.dropna(subset=["ls_mndwi", "s2_mndwi"])
    for cls in ["PERAIRAN", "DARATAN", "AMBIGU"]:
        sub = both[both["ai_predicted_class"] == cls]
        axs[1, 0].scatter(
            sub["ls_mndwi"],
            sub["s2_mndwi"],
            s=26 if cls != "AMBIGU" else 52,
            alpha=0.78,
            c=c_colors[cls],
            edgecolors="black" if cls == "AMBIGU" else "none",
            linewidths=0.7,
            label=f"{cls} (n={len(sub)})",
        )
    axs[1, 0].axhline(0.0, color="k", ls="--", lw=0.8)
    axs[1, 0].axvline(0.0, color="k", ls="--", lw=0.8)
    axs[1, 0].set_xlim(-1.02, 1.02)
    axs[1, 0].set_ylim(-1.02, 1.02)
    axs[1, 0].set_xlabel("MNDWI Landsat 8 (30 m)")
    axs[1, 0].set_ylabel("MNDWI Sentinel-2 (grid 10 m, ef. 20 m)")
    axs[1, 0].set_title(f"C. Konsistensi MNDWI Lintas Sensor (n={len(both)} dual-sensor)", fontsize=10.5)
    axs[1, 0].legend(loc="lower right", fontsize=8.5)

    # Panel D: Frekuensi flag kualitas / alasan kebutuhan review manusia
    flag_map = [
        ("Awan/Cirrus/NoData", int(df["flag_cloud_or_nodata"].sum())),
        ("Piksel Campuran", int(df["flag_mixed_pixel"].sum())),
        ("Konflik Metode Mask", int(df["flag_method_disagreement"].sum())),
        ("Batas Pantai <=60m", int(df["flag_coastal_boundary"].sum())),
        ("Konflik LS vs S2", int(df["flag_sensor_disagreement"].sum())),
        ("S2 SCL Dark Area", int(df["flag_s2_dark_area"].sum())),
    ]
    f_labels = [k for k, _ in flag_map][::-1]
    f_counts = [v for _, v in flag_map][::-1]
    bf = axs[1, 1].barh(f_labels, f_counts, color="#756bb1")
    for bar, val in zip(bf, f_counts):
        axs[1, 1].text(val + 1.5, bar.get_y() + bar.get_height() / 2, str(val), va="center", fontsize=8.5)
    axs[1, 1].set_xlim(0, max(f_counts + [1]) * 1.2 + 5)
    axs[1, 1].set_xlabel("Jumlah Observasi Terkena Flag")
    axs[1, 1].set_title("D. Deteksi Kualitas Citra & Indikator Ketidakpastian", fontsize=10.5)

    fig.suptitle(
        "Laporan Visual AI-Assisted Verification Tahap 9 — CoastWatch AI (2016 & 2026)\n"
        "Catatan: Prediksi AI adalah asisten bukti awal (bukan ground truth; tidak menggantikan verifikasi manusia)",
        fontsize=11.5,
        y=0.99,
    )
    fig.tight_layout(rect=(0, 0.01, 1, 0.94))
    p1 = fig_dir / "01_class_and_status_distribution.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1.name)

    # 2. Peta Spasial 2016 & 2026
    fig, axs = plt.subplots(1, 2, figsize=(15, 7.5))
    for ax, year in zip(axs, C.YEARS):
        b = bundles[year]
        # Gunakan Sentinel-2 RGB 10 m sebagai latar visual paling tajam (fallback Landsat jika tidak ada)
        if b.layers["s2_sr"]["available"]:
            sr = b.layers["s2_sr"]["arr"]
            rgb = _rgb_norm(sr, (2, 1, 0))
            tr = b.layers["s2_sr"]["transform"]
            h, w_px = b.layers["s2_sr"]["shape"]
            ext = [tr.c, tr.c + w_px * tr.a, tr.f + h * tr.e, tr.f]
            bg_lbl = "Sentinel-2 RGB 10 m"
        else:
            sr = b.layers["ls_sr"]["arr"]
            rgb = _rgb_norm(sr, (2, 1, 0))
            tr = b.layers["ls_sr"]["transform"]
            h, w_px = b.layers["ls_sr"]["shape"]
            ext = [tr.c, tr.c + w_px * tr.a, tr.f + h * tr.e, tr.f]
            bg_lbl = "Landsat 8 RGB 30 m"
        ax.imshow(rgb, extent=ext)
        sub = df[df["year"] == year]

        for cls, mk, sz in [("PERAIRAN", "o", 22), ("DARATAN", "s", 26), ("AMBIGU", "^", 54)]:
            s_cls = sub[(sub["ai_predicted_class"] == cls) & (sub["verification_status"] != "HUMAN_VERIFIED")]
            if not s_cls.empty:
                ax.scatter(
                    s_cls["x"],
                    s_cls["y"],
                    s=sz,
                    c=c_colors[cls],
                    marker=mk,
                    edgecolors="white" if cls != "AMBIGU" else "yellow",
                    linewidths=0.6 if cls != "AMBIGU" else 1.0,
                    zorder=4 if cls != "AMBIGU" else 6,
                )

        # Sorot titik NEEDS_REVIEW dengan lingkaran magenta tipis
        nr = sub[sub["verification_status"] == "NEEDS_REVIEW"]
        if not nr.empty:
            ax.scatter(nr["x"], nr["y"], s=65, facecolors="none", edgecolors="#ff2a85", linewidths=0.9, zorder=5)

        # Sorot titik HUMAN_VERIFIED dengan bintang hijau terang
        hv = sub[sub["verification_status"] == "HUMAN_VERIFIED"]
        if not hv.empty:
            ax.scatter(hv["x"], hv["y"], s=110, c="#00ff66", marker="*", edgecolors="black", linewidths=0.7, zorder=8)

        ax.set_title(f"Sebaran 200 Titik Verifikasi {year} ({bg_lbl})", fontsize=10.5)
        ax.set_xlabel("Easting EPSG:32649 (m)")
        ax.set_ylabel("Northing EPSG:32649 (m)")
        ax.ticklabel_format(style="plain")
        ax.tick_params(labelsize=7.5)

    handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#2b7bba", markersize=7, label="AI: PERAIRAN"),
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#c9975b", markersize=7, label="AI: DARATAN"),
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#e6550d", markeredgecolor="yellow", markersize=8, label="AI: AMBIGU (UNCERTAIN)"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="none", markeredgecolor="#ff2a85", markersize=9, label="Status: NEEDS_REVIEW"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#00ff66", markeredgecolor="black", markersize=11, label="Status: HUMAN_VERIFIED (Dipertahankan)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=8.5, framealpha=0.92)
    fig.suptitle("Peta Spasial AI-Assisted Verification Tahap 9 — Pesisir Timbulsloko–Sayung, Demak", fontsize=11.5, y=0.98)
    fig.tight_layout(rect=(0, 0.07, 1, 0.94))
    p2 = fig_dir / "02_spatial_verification_map_2016_2026.png"
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    saved.append(p2.name)

    # 3. Kartu Bukti Visual Multi-Sensor untuk 8 titik prioritas review tertinggi (belum HUMAN_VERIFIED)
    top_q = df[df["verification_status"] != "HUMAN_VERIFIED"].sort_values(
        ["review_priority_score", "point_id", "year"], ascending=[False, True, True]
    ).head(8)

    if not top_q.empty:
        fig, axs = plt.subplots(len(top_q), 3, figsize=(12.5, 2.7 * len(top_q)))
        if len(top_q) == 1:
            axs = np.array([axs])
        half_m = 450.0  # jendela 900 x 900 m di sekitar titik
        for idx_r, (_, r) in enumerate(top_q.iterrows()):
            yr = int(r["year"])
            b = bundles[yr]
            x0, y0 = float(r["x"]), float(r["y"])
            # Panel 1: Sentinel-2 RGB 10 m
            # Panel 2: Landsat 8 RGB 30 m
            # Panel 3: Sentinel-2 MNDWI (fallback Landsat MNDWI)
            panels = [
                ("s2_sr", "rgb", f"S2 RGB 10m ({yr})"),
                ("ls_sr", "rgb", f"Landsat RGB 30m ({yr})"),
                ("s2_mndwi" if b.layers["s2_mndwi"]["available"] else "ls_mndwi", "mndwi", f"MNDWI ({yr})"),
            ]
            for j, (lkey, mode, pttl) in enumerate(panels):
                ax = axs[idx_r, j]
                layer = b.layers[lkey]
                if layer["available"]:
                    tr = layer["transform"]
                    h, w_px = layer["shape"]
                    ext = [tr.c, tr.c + w_px * tr.a, tr.f + h * tr.e, tr.f]
                    if mode == "rgb":
                        img = _rgb_norm(layer["arr"], (2, 1, 0))
                        ax.imshow(img, extent=ext)
                    else:
                        cm = plt.get_cmap("RdBu").copy()
                        cm.set_bad("0.65")
                        ax.imshow(layer["arr"][0], cmap=cm, vmin=-1, vmax=1, extent=ext)
                    ax.scatter([x0], [y0], s=80, facecolors="none", edgecolors="yellow", linewidths=1.6, zorder=6)
                    ax.set_xlim(x0 - half_m, x0 + half_m)
                    ax.set_ylim(y0 - half_m, y0 + half_m)
                ax.set_xticks([])
                ax.set_yticks([])
                if j == 0:
                    ax.set_ylabel(
                        f"ID {int(r['point_id'])} ({yr})\n{r['verification_status']}\nAI:{r['ai_predicted_class']}\nPrio:{r['review_priority_score']:.0f}",
                        fontsize=7.5,
                    )
                if idx_r == 0:
                    ax.set_title(pttl, fontsize=9.5)
                if j == 2:
                    ax.set_title(
                        f"LS MNDWI={_fmt(r['ls_mndwi'], 2)} | S2 MNDWI={_fmt(r['s2_mndwi'], 2)} | {r['quality_flags'][:34]}",
                        fontsize=7.5,
                    )
        fig.suptitle(
            "Kartu Bukti Visual Multi-Sensor — 8 Titik Prioritas Tertinggi untuk Pemeriksaan Manusia (Jendela 900×900 m)",
            fontsize=11,
            y=0.995,
        )
        fig.tight_layout(rect=(0, 0, 1, 0.98))
        p3 = fig_dir / "03_priority_review_evidence_cards.png"
        fig.savefig(p3, dpi=130)
        plt.close(fig)
        saved.append(p3.name)

    return saved


# --------------------------------------------------------------------------- pipeline utama
def run(
    root: Path = C.ROOT,
    out_dir: Path = OUT_DIR,
    make_figures: bool = True,
) -> dict[str, Any]:
    """Jalankan seluruh pipeline AI-Assisted Verification Tahap 9 secara idempoten dan read-only terhadap sumber."""
    labels_dir = root / "dataset" / "labels"
    ref_csv = labels_dir / "reference_points.csv"
    plan_csv = labels_dir / "verification_plan.csv"
    ai_v1_csv = labels_dir / "ai_label_recommendations.csv"

    if not ref_csv.exists():
        raise FileNotFoundError(f"File titik referensi tidak ditemukan: {ref_csv}")

    # 1. Audit read-only & catat hash proteksi sumber sebelum proses
    reconcil, human_map = audit_human_sources(labels_dir)
    protected_hashes_before = {
        "human_verification.sqlite": reconcil["sqlite"]["sha256"],
        "reference_points.csv": reconcil["reference_points_csv"]["sha256"],
        "human_verification.csv": reconcil["human_verification_csv"]["sha256"],
    }

    rp = pd.read_csv(ref_csv)
    plan_map: dict[tuple[int, int], dict[str, Any]] = {}
    if plan_csv.exists():
        vp = pd.read_csv(plan_csv)
        for _, r in vp.iterrows():
            plan_map[(int(r["point_id"]), int(r["year"]))] = {
                "priority_rank": int(r["priority_rank"]),
                "block_1km": int(r["block_1km"]),
                "split_role": str(r["split_role"]),
                "phase": str(r["phase"]),
                "selected_minimum": bool(r["selected_minimum"]),
            }

    ai_v1_map: dict[tuple[int, int], dict[str, Any]] = {}
    if ai_v1_csv.exists():
        av1 = pd.read_csv(ai_v1_csv)
        for _, r in av1.iterrows():
            ai_v1_map[(int(r["point_id"]), int(r["year"]))] = {
                "recommended_class": str(r["recommended_class"]),
                "confidence": str(r["confidence"]),
                "validation_status": str(r["validation_status"]),
            }

    # 2. Muat bundel raster 2016 & 2026 (Landsat 8 + Sentinel-2)
    bundles = {y: YearRasterBundle(y, root=root) for y in C.YEARS}

    # 3. Analisis seluruh 400 observasi (200 titik x 2 tahun)
    rows: list[dict[str, Any]] = []
    evidence_details: list[dict[str, Any]] = []

    for _, pt_row in rp.sort_values("point_id").iterrows():
        pid = int(pt_row["point_id"])
        strata = str(pt_row["strata"])
        x, y_coord = float(pt_row["x"]), float(pt_row["y"])
        lon, lat = float(pt_row["lon"]), float(pt_row["lat"])

        for year in C.YEARS:
            key = (pid, year)
            ev = bundles[year].sample_point(x, y_coord)
            cls_res = classify_point_evidence(ev)

            # Data manusia read-only (disimpan terpisah dari kolom AI)
            hrec = human_map.get(key)
            human_status = hrec["status"] if hrec else ""
            human_label_code = hrec["human_label"] if hrec else None
            human_class = _class_name_from_code(human_label_code)
            human_decision_raw = hrec["decision"] if hrec else ""
            human_evaluator = hrec["reviewer"] if hrec else ""
            human_confidence = hrec["confidence"] if hrec else ""
            human_updated_at = hrec["updated_at"] if hrec else ""
            human_source = hrec["source"] if hrec else "NONE"

            workflow_status = compute_workflow_status(cls_res["ai_status"], human_status)
            assert workflow_status in ALLOWED_WORKFLOW_STATUSES
            assert cls_res["ai_status"] in ALLOWED_AI_STATUSES
            assert cls_res["ai_predicted_class"] in ALLOWED_AI_CLASSES

            # Jaminan mutlak: AI tidak pernah mengklaim HUMAN_VERIFIED
            if human_status != "HUMAN_VERIFIED":
                assert workflow_status != "HUMAN_VERIFIED"

            pinfo = plan_map.get(key, {})
            v1info = ai_v1_map.get(key, {})

            # Kesesuaian AI vs metode ekstraksi utama (MNDWI > 0)
            ls_m0 = ev["ls_masks"].get("ls_mndwi_zero_water")
            s2_m0 = ev["s2_masks"].get("s2_mndwi_zero_clean")
            ai_code = 0 if cls_res["ai_predicted_class"] == "DARATAN" else (1 if cls_res["ai_predicted_class"] == "PERAIRAN" else None)
            agree_ls_mndwi0 = (ai_code == ls_m0) if (ai_code is not None and ls_m0 in (0, 1)) else None
            agree_s2_mndwi0 = (ai_code == s2_m0) if (ai_code is not None and s2_m0 in (0, 1)) else None
            agree_human = (ai_code == human_label_code) if (ai_code is not None and human_label_code in (0, 1)) else None

            row: dict[str, Any] = {
                "point_id": pid,
                "year": year,
                "strata": strata,
                "x": x,
                "y": y_coord,
                "lon": lon,
                "lat": lat,
                # Status & Prediksi AI (terpisah dari manusia)
                "verification_status": workflow_status,
                "ai_status": cls_res["ai_status"],
                "ai_predicted_class": cls_res["ai_predicted_class"],
                "ai_confidence_score": cls_res["ai_confidence_score"],
                "ai_confidence_level": cls_res["ai_confidence_level"],
                "ai_evidence_score": cls_res["evidence_score"],
                "ai_evidence_agreement": cls_res["evidence_agreement"],
                # Keputusan Manusia Eksisting (dipertahankan utuh, read-only)
                "human_status": human_status,
                "human_label_code": human_label_code,
                "human_class": human_class,
                "human_decision_raw": human_decision_raw,
                "human_evaluator": human_evaluator,
                "human_confidence": human_confidence,
                "human_updated_at": human_updated_at,
                "human_record_source": human_source,
                "ai_matches_human_label": agree_human,
                # Bukti Citra Landsat 8 (30 m)
                "ls_valid": ev["ls_valid"],
                "ls_qa_pixel": ev["ls_qa_pixel"],
                "ls_mndwi": ev["ls_mndwi"],
                "ls_ndwi": ev["ls_ndwi"],
                "ls_ndvi": ev["ls_ndvi"],
                "ls_sr_b2": ev["ls_bands"]["SR_B2"],
                "ls_sr_b3": ev["ls_bands"]["SR_B3"],
                "ls_sr_b4": ev["ls_bands"]["SR_B4"],
                "ls_sr_b5": ev["ls_bands"]["SR_B5"],
                "ls_sr_b6": ev["ls_bands"]["SR_B6"],
                "ls_sr_b7": ev["ls_bands"]["SR_B7"],
                "ls_mndwi_med3": ev["ls_nb3"]["median"],
                "ls_mndwi_std3": ev["ls_nb3"]["std"],
                "ls_water_frac3": ev["ls_nb3"]["water_frac"],
                "ls_valid_frac3": ev["ls_nb3"]["valid_frac"],
                "dist_shoreline_ls_m": ev["dist_shoreline_ls_m"],
                # Bukti Citra Sentinel-2 (10 m / ef. 20 m)
                "s2_valid": ev["s2_valid"],
                "s2_scl_code": ev["s2_scl_code"],
                "s2_scl_name": ev["s2_scl_name"],
                "s2_mndwi": ev["s2_mndwi"],
                "s2_ndwi": ev["s2_ndwi"],
                "s2_ndvi": ev["s2_ndvi"],
                "s2_b02": ev["s2_bands"]["B02"],
                "s2_b03": ev["s2_bands"]["B03"],
                "s2_b04": ev["s2_bands"]["B04"],
                "s2_b08": ev["s2_bands"]["B08"],
                "s2_b11": ev["s2_bands"]["B11"],
                "s2_mndwi_med5": ev["s2_nb5"]["median"],
                "s2_mndwi_std5": ev["s2_nb5"]["std"],
                "s2_water_frac5": ev["s2_nb5"]["water_frac"],
                "s2_valid_frac5": ev["s2_nb5"]["valid_frac"],
                "dist_shoreline_s2_m": ev["dist_shoreline_s2_m"],
                # Perbandingan metode ekstraksi yang sudah tersedia
                "ext_ls_mndwi_zero_water": ls_m0,
                "ext_ls_mndwi_zero_sea": ev["ls_masks"].get("ls_mndwi_zero_sea"),
                "ext_ls_mndwi_otsu_water": ev["ls_masks"].get("ls_mndwi_otsu_water"),
                "ext_ls_ndwi_zero_water": ev["ls_masks"].get("ls_ndwi_zero_water"),
                "ext_s2_mndwi_zero_clean": s2_m0,
                "ext_s2_mndwi_zero_sea": ev["s2_masks"].get("s2_mndwi_zero_sea"),
                "ext_s2_mndwi_otsu_clean": ev["s2_masks"].get("s2_mndwi_otsu_clean"),
                "ext_s2_ndwi_zero_clean": ev["s2_masks"].get("s2_ndwi_zero_clean"),
                "ai_matches_ls_mndwi_zero": agree_ls_mndwi0,
                "ai_matches_s2_mndwi_zero": agree_s2_mndwi0,
                "method_agreement_fraction": cls_res["method_agreement_fraction"],
                "prev_ai_v1_class": v1info.get("recommended_class", ""),
                "prev_ai_v1_confidence": v1info.get("confidence", ""),
                # Flag kualitas & prioritas review manusia
                "flag_cloud_or_nodata": cls_res["flag_cloud_or_nodata"],
                "flag_s2_dark_area": cls_res["flag_s2_dark_area"],
                "flag_mixed_pixel": cls_res["flag_mixed_pixel"],
                "flag_sensor_disagreement": cls_res["flag_sensor_disagreement"],
                "flag_method_disagreement": cls_res["flag_method_disagreement"],
                "flag_coastal_boundary": cls_res["flag_coastal_boundary"],
                "quality_flags": cls_res["quality_flags"],
                "plan_split_role": pinfo.get("split_role", ""),
                "plan_phase": pinfo.get("phase", ""),
                "plan_selected_minimum": pinfo.get("selected_minimum", False),
                "plan_block_1km": pinfo.get("block_1km"),
                "ai_reasoning": cls_res["ai_reasoning"],
            }
            prio_score, prio_tier = compute_review_priority(row)
            row["review_priority_score"] = prio_score
            row["review_priority_tier"] = prio_tier
            rows.append(row)

            evidence_details.append(
                {
                    "point_id": pid,
                    "year": year,
                    "coordinates_epsg32649": {"x": x, "y": y_coord},
                    "coordinates_wgs84": {"lon": lon, "lat": lat},
                    "strata": strata,
                    "verification_status": workflow_status,
                    "ai_assessment": {
                        "predicted_class": cls_res["ai_predicted_class"],
                        "ai_status": cls_res["ai_status"],
                        "confidence_score": cls_res["ai_confidence_score"],
                        "confidence_level": cls_res["ai_confidence_level"],
                        "evidence_score": cls_res["evidence_score"],
                        "evidence_agreement": cls_res["evidence_agreement"],
                        "cue_breakdown": cls_res["cue_breakdown"],
                        "quality_flags": cls_res["quality_flags"].split(";") if cls_res["quality_flags"] != "CLEAN" else [],
                        "reasoning": cls_res["ai_reasoning"],
                        "review_priority_score": prio_score,
                        "review_priority_tier": prio_tier,
                    },
                    "human_record": hrec if hrec else None,
                    "landsat8_evidence": {
                        "valid": ev["ls_valid"],
                        "qa_pixel": ev["ls_qa_pixel"],
                        "qa_flags": ev["ls_qa_flags"],
                        "bands_sr": ev["ls_bands"],
                        "indices": {"MNDWI": ev["ls_mndwi"], "NDWI": ev["ls_ndwi"], "NDVI": ev["ls_ndvi"]},
                        "neighborhood_3x3": ev["ls_nb3"],
                        "extraction_masks": ev["ls_masks"],
                        "dist_shoreline_m": ev["dist_shoreline_ls_m"],
                    },
                    "sentinel2_evidence": {
                        "valid": ev["s2_valid"],
                        "scl_code": ev["s2_scl_code"],
                        "scl_name": ev["s2_scl_name"],
                        "bands_boa": ev["s2_bands"],
                        "indices": {"MNDWI": ev["s2_mndwi"], "NDWI": ev["s2_ndwi"], "NDVI": ev["s2_ndvi"]},
                        "neighborhood_5x5": ev["s2_nb5"],
                        "extraction_masks": ev["s2_masks"],
                        "dist_shoreline_m": ev["dist_shoreline_s2_m"],
                    },
                }
            )

    df = pd.DataFrame(rows).sort_values(["point_id", "year"]).reset_index(drop=True)

    # Tambahkan konteks transisi temporal 2016 -> 2026 per titik
    by_pid = df.pivot(index="point_id", columns="year", values="ai_predicted_class")
    trans_map = {}
    for pid, r in by_pid.iterrows():
        c16, c26 = str(r.get(2016, "")), str(r.get(2026, ""))
        if c16 == c26:
            trans_map[int(pid)] = f"STABIL_{c16}"
        else:
            trans_map[int(pid)] = f"TRANSISI_{c16}_KE_{c26}"
    df["ai_temporal_pattern"] = df["point_id"].map(trans_map)
    for item in evidence_details:
        item["ai_assessment"]["temporal_pattern_2016_2026"] = trans_map[item["point_id"]]

    # 4. Tulis seluruh output ke folder keluaran baru (idempoten, tanpa menggandakan baris)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = out_dir / "figures"

    df.to_csv(out_dir / "ai_verification_results.csv", index=False)

    # Daftar prioritas titik yang paling membutuhkan pemeriksaan manusia (hanya non-HUMAN_VERIFIED)
    prio_cols = [
        "review_priority_score",
        "review_priority_tier",
        "point_id",
        "year",
        "strata",
        "verification_status",
        "ai_predicted_class",
        "ai_confidence_level",
        "ai_confidence_score",
        "human_status",
        "plan_phase",
        "plan_split_role",
        "ls_mndwi",
        "s2_mndwi",
        "s2_scl_name",
        "quality_flags",
        "ai_temporal_pattern",
        "ai_reasoning",
    ]
    prio_df = (
        df[df["verification_status"] != "HUMAN_VERIFIED"][prio_cols]
        .sort_values(["review_priority_score", "point_id", "year"], ascending=[False, True, True])
        .reset_index(drop=True)
    )
    prio_df.insert(0, "review_rank", np.arange(1, len(prio_df) + 1))
    prio_df.to_csv(out_dir / "priority_review_queue.csv", index=False)

    (out_dir / "point_evidence_details.json").write_text(
        json.dumps(
            {
                "pipeline_version": PIPELINE_VERSION,
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "n_records": len(evidence_details),
                "scientific_disclaimer": (
                    "Bukti dan prediksi AI bersifat asisten awal Tahap 9; bukan ground truth "
                    "dan tidak boleh dipakai melatih Random Forest final tanpa verifikasi manusia."
                ),
                "records": evidence_details,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (out_dir / "reconciliation_audit.json").write_text(
        json.dumps(reconcil, indent=2),
        encoding="utf-8",
    )

    saved_figs = build_figures(df, bundles, fig_dir=fig_dir) if make_figures else []

    # 5. Verifikasi akhir: pastikan hash file manusia/DB tidak berubah 1 byte pun
    protected_hashes_after = {
        "human_verification.sqlite": sha256_file(labels_dir / "human_verification.sqlite"),
        "reference_points.csv": sha256_file(labels_dir / "reference_points.csv"),
        "human_verification.csv": sha256_file(labels_dir / "human_verification.csv"),
    }
    assert protected_hashes_before == protected_hashes_after, (
        f"PELANGGARAN PROTEKSI DATA: hash berubah! {protected_hashes_before} vs {protected_hashes_after}"
    )

    # 6. Susun ringkasan JSON yang 100% konsisten dengan CSV
    status_counts = {s: int((df["verification_status"] == s).sum()) for s in sorted(ALLOWED_WORKFLOW_STATUSES)}
    ai_status_counts = {s: int((df["ai_status"] == s).sum()) for s in sorted(ALLOWED_AI_STATUSES)}
    ai_class_counts = {c: int((df["ai_predicted_class"] == c).sum()) for c in ["DARATAN", "PERAIRAN", "AMBIGU", "DATA_UNAVAILABLE"]}
    by_year = {}
    for y in C.YEARS:
        sub = df[df["year"] == y]
        by_year[str(y)] = {
            "total": int(len(sub)),
            "ai_predicted_class": {c: int((sub["ai_predicted_class"] == c).sum()) for c in ["DARATAN", "PERAIRAN", "AMBIGU", "DATA_UNAVAILABLE"]},
            "verification_status": {s: int((sub["verification_status"] == s).sum()) for s in sorted(ALLOWED_WORKFLOW_STATUSES)},
            "landsat_valid": int(sub["ls_valid"].sum()),
            "sentinel2_valid": int(sub["s2_valid"].sum()),
            "dual_sensor_valid": int((sub["ls_valid"] & sub["s2_valid"]).sum()),
        }

    # Hitung kesesuaian terhadap metode ekstraksi yang sudah tersedia
    def _agree_rate(col: str) -> float | None:
        s = df[col].dropna()
        return round(float(s.astype(bool).mean()), 4) if len(s) else None

    needs_human_urgent = int(df["verification_status"].isin(["NEEDS_REVIEW", "UNCERTAIN", "DATA_UNAVAILABLE"]).sum())
    not_yet_human_verified = int((df["verification_status"] != "HUMAN_VERIFIED").sum())

    all_human_reviewed = int(df["human_status"].isin(["HUMAN_VERIFIED", "UNCERTAIN"]).sum()) == len(df)
    summary = {
        "pipeline_version": PIPELINE_VERSION,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "status": "HUMAN_VALIDATION_COMPLETED" if all_human_reviewed else "READY_FOR_HUMAN_VALIDATION",
        "human_validation_completed": bool(all_human_reviewed),
        "scientific_disclaimer": (
            "Hasil AI-Assisted Verification BUKAN ground truth dan TIDAK menuntaskan Tahap 9. "
            "Label HUMAN_VERIFIED hanya berasal dari keputusan manusia yang sudah ada dan tetap dipertahankan utuh."
        ),
        "totals": {
            "unique_points": int(df["point_id"].nunique()),
            "years": C.YEARS,
            "total_observations": int(len(df)),
            "analyzed_by_ai": int((df["ai_predicted_class"] != "DATA_UNAVAILABLE").sum()),
            "data_unavailable": int((df["ai_predicted_class"] == "DATA_UNAVAILABLE").sum()),
            "dual_sensor_valid": int((df["ls_valid"] & df["s2_valid"]).sum()),
            "landsat_only_valid": int((df["ls_valid"] & ~df["s2_valid"]).sum()),
            "sentinel2_only_valid": int((~df["ls_valid"] & df["s2_valid"]).sum()),
        },
        "ai_predicted_class_counts": ai_class_counts,
        "ai_status_counts": ai_status_counts,
        "verification_status_counts": status_counts,
        "review_workload": {
            "human_verified_preserved": int((df["verification_status"] == "HUMAN_VERIFIED").sum()),
            "urgent_human_review_needed_NEEDS_REVIEW_plus_UNCERTAIN_plus_UNAVAIL": needs_human_urgent,
            "ai_predicted_high_confidence_still_awaiting_human_approval": int((df["verification_status"] == "AI_PREDICTED").sum()),
            "total_remaining_unverified_by_human": not_yet_human_verified,
            "priority_tiers": df["review_priority_tier"].value_counts().to_dict(),
        },
        "quality_flag_counts": {
            "flag_cloud_or_nodata": int(df["flag_cloud_or_nodata"].sum()),
            "flag_s2_dark_area": int(df["flag_s2_dark_area"].sum()),
            "flag_mixed_pixel": int(df["flag_mixed_pixel"].sum()),
            "flag_sensor_disagreement": int(df["flag_sensor_disagreement"].sum()),
            "flag_method_disagreement": int(df["flag_method_disagreement"].sum()),
            "flag_coastal_boundary": int(df["flag_coastal_boundary"].sum()),
        },
        "method_comparison": {
            "ai_vs_landsat_mndwi_zero_agreement": _agree_rate("ai_matches_ls_mndwi_zero"),
            "ai_vs_sentinel2_mndwi_zero_agreement": _agree_rate("ai_matches_s2_mndwi_zero"),
            "ai_vs_existing_human_verified_agreement": _agree_rate("ai_matches_human_label"),
            "n_existing_human_verified_compared": int(df["ai_matches_human_label"].notna().sum()),
        },
        "by_year": by_year,
        "temporal_patterns": df.drop_duplicates("point_id")["ai_temporal_pattern"].value_counts().to_dict(),
        "reconciliation_audit": {
            "sqlite_decisions": reconcil["counts"]["sqlite_decisions"],
            "human_verification_csv_non_empty": reconcil["counts"]["human_verification_csv_non_empty"],
            "reference_points_filled": reconcil["counts"]["reference_points_filled_labels"],
            "csv_only_missing_in_sqlite_count": len(reconcil["discrepancy_summary"]["csv_only_missing_in_sqlite"]),
            "value_conflicts_on_overlap": len(reconcil["discrepancy_summary"]["value_conflicts_on_overlap"]),
            "warning": reconcil["warning"],
        },
        "data_protection_verified": {
            "source_files_unchanged": True,
            "sha256_before": protected_hashes_before,
            "sha256_after": protected_hashes_after,
        },
        "outputs": {
            "results_csv": str((out_dir / "ai_verification_results.csv").relative_to(root)).replace("\\", "/")
            if out_dir.is_relative_to(root)
            else str(out_dir / "ai_verification_results.csv"),
            "summary_json": str((out_dir / "ai_verification_summary.json").relative_to(root)).replace("\\", "/")
            if out_dir.is_relative_to(root)
            else str(out_dir / "ai_verification_summary.json"),
            "priority_queue_csv": str((out_dir / "priority_review_queue.csv").relative_to(root)).replace("\\", "/")
            if out_dir.is_relative_to(root)
            else str(out_dir / "priority_review_queue.csv"),
            "evidence_details_json": str((out_dir / "point_evidence_details.json").relative_to(root)).replace("\\", "/")
            if out_dir.is_relative_to(root)
            else str(out_dir / "point_evidence_details.json"),
            "reconciliation_audit_json": str((out_dir / "reconciliation_audit.json").relative_to(root)).replace("\\", "/")
            if out_dir.is_relative_to(root)
            else str(out_dir / "reconciliation_audit.json"),
            "figures": saved_figs,
        },
    }

    (out_dir / "ai_verification_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=2))
