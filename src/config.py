"""Konfigurasi terpusat CoastWatch AI (path, parameter, konstanta Landsat C2 L2).

Semua path relatif terhadap root repository supaya tidak ada hard-coded path lokal.
Root bisa ditimpa lewat environment variable COASTWATCH_ROOT (misalnya di Colab/Drive).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("COASTWATCH_ROOT", Path(__file__).resolve().parents[1]))

AOI_PATH = ROOT / "aoi" / "timbulsloko.geojson"
DATASET_DIR = ROOT / "dataset"
LABELS_DIR = DATASET_DIR / "labels"
OUTPUTS_DIR = ROOT / "outputs"
PREPROCESSED_DIR = OUTPUTS_DIR / "preprocessed"
INDICES_DIR = OUTPUTS_DIR / "indices"
MASKS_DIR = OUTPUTS_DIR / "masks"
SHORELINE_DIR = OUTPUTS_DIR / "shoreline"
CLASSIFICATION_DIR = OUTPUTS_DIR / "classification"
METRICS_DIR = OUTPUTS_DIR / "metrics"
FIGURES_DIR = OUTPUTS_DIR / "figures"
MODEL_DIR = OUTPUTS_DIR / "model"
DOC_DIR = ROOT / "documentation"
METADATA_CSV = DOC_DIR / "metadata.csv"
CANDIDATES_CSV = DOC_DIR / "scene_candidates.csv"

# Tahun analisis (2021 opsional, belum dipakai).
YEARS = [2016, 2026]

# Proyeksi meter: CRS asli produk USGS Landsat C2 untuk path/row 120/065 = WGS 84 / UTM 49N
# (EPSG:32649, northing negatif di belahan selatan). Dipakai apa adanya agar tidak ada resampling.
TARGET_CRS = "EPSG:32649"
PIXEL_SIZE_M = 30

# Koleksi GEE Landsat Collection 2 Tier 1 Level-2.
GEE_COLLECTIONS = {
    "LC08": "LANDSAT/LC08/C02/T1_L2",
    "LC09": "LANDSAT/LC09/C02/T1_L2",
}

# Band SR Landsat 8/9 OLI (penomoran sama untuk kedua sensor).
SR_BANDS = ["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "SR_B7"]
BAND_NAMES = {
    "SR_B2": "Blue", "SR_B3": "Green", "SR_B4": "Red",
    "SR_B5": "NIR", "SR_B6": "SWIR1", "SR_B7": "SWIR2",
}
QA_BAND = "QA_PIXEL"

# Scale factor & offset C2 L2 Surface Reflectance (dokumentasi USGS/GEE).
SR_SCALE = 0.0000275
SR_OFFSET = -0.2

# Bit QA_PIXEL yang dibuang: 0 Fill, 1 Dilated Cloud, 2 Cirrus, 3 Cloud, 4 Cloud Shadow.
QA_MASK_BITS = {"fill": 0, "dilated_cloud": 1, "cirrus": 2, "cloud": 3, "cloud_shadow": 4}

# Kriteria pemilihan scene.
MAX_SCENE_CLOUD = 70          # filter awal CLOUD_COVER scene (%), AOI dihitung ulang dari QA
MIN_AOI_CLEAR_FRACTION = 0.90  # minimal 90% piksel AOI bebas awan/bayangan
PREFERRED_MONTHS = [5, 6, 7, 8, 9, 10]  # musim kemarau, awan lebih sedikit

# Segmentasi.
MORPH_KERNEL = 3          # ukuran kernel opening/closing (piksel)
MIN_OBJECT_PIXELS = 10    # objek < 10 piksel (0.9 ha) dibuang

# Transek.
TRANSECT_SPACING_M = 100
TRANSECT_LENGTH_M = 7000   # panjang transek dari baseline ke arah darat
BASELINE_PATH = ROOT / "aoi" / "baseline_offshore_DRAFT.geojson"
ZONES_PATH = ROOT / "aoi" / "zona_tanggul_tol_DRAFT.geojson"

# Random Forest (teregularisasi untuk mencegah overfitting & mengaktifkan validasi OOB).
RANDOM_STATE = 42
RF_PARAMS = {
    "n_estimators": 300,
    "max_depth": 12,
    "min_samples_leaf": 2,
    "max_features": "sqrt",
    "oob_score": True,
    "n_jobs": -1,
    "random_state": RANDOM_STATE,
    "class_weight": "balanced",
}
SPATIAL_BLOCK_M = 1000    # ukuran blok untuk split train/test spasial
TEST_FRACTION = 0.3
CLASS_NAMES = {0: "Daratan", 1: "Perairan"}

ATTRIBUTION = "Landsat imagery courtesy of the U.S. Geological Survey"


def ensure_dirs() -> None:
    for d in [PREPROCESSED_DIR, INDICES_DIR, MASKS_DIR, SHORELINE_DIR, CLASSIFICATION_DIR,
              METRICS_DIR, FIGURES_DIR, MODEL_DIR, DOC_DIR, LABELS_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    for y in YEARS:
        (DATASET_DIR / f"landsat_{y}").mkdir(parents=True, exist_ok=True)


def raw_path(year: int) -> Path:
    return DATASET_DIR / f"landsat_{year}" / f"landsat_{year}_raw_SR_QA.tif"


def preprocessed_path(year: int) -> Path:
    return PREPROCESSED_DIR / f"landsat_{year}_SR_masked_clipped.tif"
