"""Thresholding (Otsu vs ambang tetap 0), morfologi, dan mask daratan/perairan/laut.

Kelas: 0 = daratan, 1 = perairan, 255 = NoData.
"Laut" = komponen terhubung perairan terbesar (8-connectivity). Kolam/tambak yang
terpisah dari laut tidak dihitung sebagai laut; tambak yang tersambung ke laut pada
resolusi 30 m akan ikut terhitung (keterbatasan yang dicatat di metodologi).
"""
from __future__ import annotations

import inspect

import numpy as np
import rasterio
from scipy import ndimage
from skimage import measure, morphology
from skimage.filters import threshold_otsu

from . import config as C

NODATA = 255


def otsu_threshold(index: np.ndarray) -> float:
    v = index[np.isfinite(index)]
    return float(threshold_otsu(v, nbins=256))


def remove_small_objects_compat(ar: np.ndarray, min_pixels: int) -> np.ndarray:
    """Hapus komponen True berukuran < min_pixels (kompatibel scikit-image <0.26 dan >=0.26)."""
    if min_pixels <= 1:
        return ar
    if "max_size" in inspect.signature(morphology.remove_small_objects).parameters:
        return morphology.remove_small_objects(ar, max_size=min_pixels - 1)
    return morphology.remove_small_objects(ar, min_size=min_pixels)


def remove_small_holes_compat(ar: np.ndarray, min_pixels: int) -> np.ndarray:
    """Tutup lubang False berukuran < min_pixels (kompatibel scikit-image <0.26 dan >=0.26)."""
    if min_pixels <= 1:
        return ar
    if "max_size" in inspect.signature(morphology.remove_small_holes).parameters:
        return morphology.remove_small_holes(ar, max_size=min_pixels - 1)
    return morphology.remove_small_holes(ar, area_threshold=min_pixels)


def water_mask(index: np.ndarray, threshold: float, clean: bool = True) -> np.ndarray:
    valid = np.isfinite(index)
    w = np.zeros(index.shape, bool)
    w[valid] = index[valid] > threshold
    if clean:
        fp = np.ones((C.MORPH_KERNEL, C.MORPH_KERNEL), dtype=bool)
        k = C.MORPH_KERNEL
        # pad 'edge' agar tepi raster tidak tererosi artifisial oleh closing
        wp = np.pad(w, k, mode="edge")
        wp = ndimage.binary_closing(ndimage.binary_opening(wp, structure=fp), structure=fp)
        w = wp[k:-k, k:-k]
        w = remove_small_objects_compat(w, C.MIN_OBJECT_PIXELS)
        w = remove_small_holes_compat(w, C.MIN_OBJECT_PIXELS)
    return w & valid


def sea_mask(water: np.ndarray) -> np.ndarray:
    lab = measure.label(water, connectivity=2)
    if lab.max() == 0:
        return np.zeros_like(water)
    sizes = np.bincount(lab.ravel()); sizes[0] = 0
    return lab == sizes.argmax()


def to_class_raster(water: np.ndarray, valid: np.ndarray) -> np.ndarray:
    out = np.full(water.shape, NODATA, "uint8")
    out[valid] = water[valid].astype("uint8")
    return out


def save_mask(arr: np.ndarray, profile: dict, path, desc: str) -> None:
    p = profile.copy()
    p.update(count=1, dtype="uint8", nodata=NODATA, compress="deflate")
    with rasterio.open(path, "w", **p) as d:
        d.write(arr, 1)
        d.set_band_description(1, desc)
        d.update_tags(classes="0=daratan,1=perairan,255=NoData")


def segment_year(year: int, index_arrays: dict, profile: dict) -> list[dict]:
    """Uji NDWI & MNDWI dengan Otsu dan ambang 0; simpan semua mask, kembalikan ringkasan."""
    rows = []
    C.MASKS_DIR.mkdir(parents=True, exist_ok=True)
    for name, idx in index_arrays.items():
        valid = np.isfinite(idx)
        for method, thr in [("otsu", otsu_threshold(idx)), ("zero", 0.0)]:
            w = water_mask(idx, thr)
            save_mask(to_class_raster(w, valid), profile, C.MASKS_DIR / f"landsat_{year}_{name}_{method}_water.tif",
                      f"{name} > {thr:.4f} ({method})")
            sea = sea_mask(w)
            save_mask(to_class_raster(sea, valid), profile, C.MASKS_DIR / f"landsat_{year}_{name}_{method}_sea.tif",
                      f"laut (komponen air terbesar) {name} {method}")
            rows.append({"year": year, "index": name, "method": method, "threshold": round(thr, 4),
                         "water_pixels": int(w.sum()), "water_ha": w.sum() * C.PIXEL_SIZE_M ** 2 / 1e4,
                         "sea_ha": sea.sum() * C.PIXEL_SIZE_M ** 2 / 1e4,
                         "valid_pixels": int(valid.sum())})
    return rows


def load_mask(year: int, index: str = "MNDWI", method: str = "otsu", kind: str = "water"):
    with rasterio.open(C.MASKS_DIR / f"landsat_{year}_{index}_{method}_{kind}.tif") as s:
        return s.read(1), s.profile
