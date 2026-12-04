"""Konfigurasi terpusat pipeline Sentinel-2 Level-2A CoastWatch AI (Tahap 6).

Seluruh path Sentinel-2 dipisahkan dari direktori Landsat agar dataset dan keluaran
Tahap 1-5 tetap utuh dan tidak tertimpa.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("COASTWATCH_ROOT", Path(__file__).resolve().parents[1]))

AOI_PATH = ROOT / "aoi" / "timbulsloko.geojson"
SHORELINE_DIR = ROOT / "outputs" / "shoreline"

# Direktori sumber Sentinel-2 (resolusi asli 10 m dan 20 m dipertahankan)
S2_RAW_DIR = ROOT / "dataset" / "sentinel2" / "raw"

# Direktori keluaran terpisah untuk Sentinel-2
S2_OUT_DIR = ROOT / "outputs" / "sentinel2"
S2_PREPROCESSED_DIR = S2_OUT_DIR / "preprocessed"
S2_INDICES_DIR = S2_OUT_DIR / "indices"
S2_MASKS_DIR = S2_OUT_DIR / "masks"
S2_SHORELINE_DIR = S2_OUT_DIR / "shoreline"
S2_METRICS_DIR = S2_OUT_DIR / "metrics"
S2_FIGURES_DIR = S2_OUT_DIR / "figures"

DOC_DIR = ROOT / "documentation"
S2_CANDIDATES_CSV = DOC_DIR / "sentinel2_scene_candidates.csv"
S2_METADATA_CSV = DOC_DIR / "sentinel2_metadata.csv"

YEARS = [2016, 2026]
LANDSAT_REF_DATES = {2016: "2016-09-04", 2026: "2026-08-31"}

# CRS sumber Sentinel-2 tile 49MDN adalah EPSG:32749 (UTM 49S);
# CRS analisis disamakan ke EPSG:32649 (UTM 49N) agar konsisten dengan Landsat.
NATIVE_CRS = "EPSG:32749"
TARGET_CRS = "EPSG:32649"
ANALYSIS_PIXEL_SIZE_M = 10

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
COLLECTION = "sentinel-2-l2a"

# Band minimal yang dibutuhkan:
# - 10 m: B02 (Blue), B03 (Green), B04 (Red) untuk komposit RGB; B08 (NIR) untuk NDWI
# - 20 m: B11 (SWIR1) untuk MNDWI; SCL untuk masking awan/bayangan/piksel invalid
BANDS_10M = ["B02", "B03", "B04", "B08"]
BANDS_20M = ["B11", "SCL"]
BAND_COMMON_NAMES = {
    "B02": "Blue",
    "B03": "Green",
    "B04": "Red",
    "B08": "NIR",
    "B11": "SWIR1",
    "SCL": "Scene_Classification_Layer",
}

# Kelas SCL yang dibuang sebagai invalid/NoData:
# 0 = No Data, 1 = Saturated/Defective, 3 = Cloud Shadows,
# 8 = Cloud Medium Probability, 9 = Cloud High Probability, 10 = Thin Cirrus.
# Kelas 2 (Dark Area Pixels) dipertahankan karena pada baseline 02.12 sering menandai
# perairan pantai gelap/mangrove, namun dicatat jumlahnya di statistik.
SCL_BAD_CLASSES = [0, 1, 3, 8, 9, 10]
SCL_CLASS_NAMES = {
    0: "no_data",
    1: "saturated_defective",
    2: "dark_area_pixels",
    3: "cloud_shadows",
    4: "vegetation",
    5: "not_vegetated",
    6: "water",
    7: "unclassified",
    8: "cloud_medium_prob",
    9: "cloud_high_prob",
    10: "thin_cirrus",
    11: "snow_ice",
}

PREFERRED_MONTHS = [5, 6, 7, 8, 9, 10]
MAX_SCENE_CLOUD = 55.0
MIN_AOI_CLEAR_FRACTION = 0.90
# Aturan seleksi Tahap 6: kualitas zona pantai (buffer 300 m garis pantai Landsat) + kedekatan tanggal
MIN_COAST_CLEAR_FRACTION = 0.95
DATE_WINDOW_DAYS = 7
COAST_CLEAR_TOL = 0.005

# Parameter segmentasi awal pembanding Landsat (MNDWI > 0 dan Otsu)
MORPH_KERNEL = 3
# Catatan: pada piksel 10 m (100 m2), 90 piksel = 0.90 ha (setara 10 piksel Landsat 30 m = 0.90 ha);
# pada piksel 20 m native (400 m2), 23 piksel = 0.92 ha.
MIN_OBJECT_PIXELS_10M = 90
MIN_OBJECT_PIXELS_20M = 23

S2_ATTRIBUTION = "Contains modified Copernicus Sentinel data 2016/2026 (via Microsoft Planetary Computer)"


def ensure_s2_dirs() -> None:
    for d in [
        S2_RAW_DIR,
        S2_PREPROCESSED_DIR,
        S2_INDICES_DIR,
        S2_MASKS_DIR,
        S2_SHORELINE_DIR,
        S2_METRICS_DIR,
        S2_FIGURES_DIR,
        DOC_DIR,
    ]:
        d.mkdir(parents=True, exist_ok=True)
    for y in YEARS:
        (S2_RAW_DIR / str(y)).mkdir(parents=True, exist_ok=True)


def raw_10m_path(year: int) -> Path:
    return S2_RAW_DIR / str(year) / f"s2_{year}_raw_10m.tif"


def raw_20m_path(year: int) -> Path:
    return S2_RAW_DIR / str(year) / f"s2_{year}_raw_20m.tif"


def raw_stac_json_path(year: int) -> Path:
    return S2_RAW_DIR / str(year) / f"s2_{year}_stac_item.json"


def raw_xml_path(year: int) -> Path:
    return S2_RAW_DIR / str(year) / f"s2_{year}_product_metadata.xml"


def preprocessed_10m_path(year: int) -> Path:
    return S2_PREPROCESSED_DIR / f"s2_{year}_SR_10m_masked_clipped.tif"


def valid_mask_10m_path(year: int) -> Path:
    return S2_PREPROCESSED_DIR / f"s2_{year}_valid_mask_10m.tif"


def scl_10m_path(year: int) -> Path:
    return S2_PREPROCESSED_DIR / f"s2_{year}_scl_10m.tif"
