"""Tahap 1 (Anggota 1): cloud/shadow masking QA_PIXEL, scaling SR, clipping AOI, ekspor GeoTIFF.

Input : dataset/landsat_<tahun>/landsat_<tahun>_raw_SR_QA.tif  (7 band uint16: SR_B2..SR_B7, QA_PIXEL)
Output: outputs/preprocessed/landsat_<tahun>_SR_masked_clipped.tif (6 band float32 reflektansi,
        NoData = NaN) dan outputs/preprocessed/landsat_<tahun>_valid_mask.tif (uint8, 1 = valid).
"""
from __future__ import annotations

import json

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom

from . import config as C


def qa_bad_mask(qa: np.ndarray) -> dict[str, np.ndarray]:
    """Kembalikan mask boolean per flag QA_PIXEL (True = piksel bermasalah)."""
    return {name: (qa & (1 << bit)) != 0 for name, bit in C.QA_MASK_BITS.items()}


def scale_sr(dn: np.ndarray) -> np.ndarray:
    """DN C2 L2 -> reflektansi permukaan. DN 0 = fill -> NaN."""
    sr = dn.astype("float32") * C.SR_SCALE + C.SR_OFFSET
    sr[dn == 0] = np.nan
    return sr


def aoi_mask(shape, transform, crs) -> np.ndarray:
    """True = piksel di dalam poligon AOI."""
    gj = json.loads(C.AOI_PATH.read_text(encoding="utf-8"))
    geom = transform_geom("EPSG:4326", crs, gj["features"][0]["geometry"])
    return ~geometry_mask([geom], out_shape=shape, transform=transform, invert=False)


def preprocess_year(year: int) -> dict:
    src_path = C.raw_path(year)
    if not src_path.exists():
        raise FileNotFoundError(f"{src_path} belum ada. Jalankan akuisisi dulu (src.stac_acquisition / src.gee_acquisition).")
    with rasterio.open(src_path) as src:
        dn = src.read().astype("uint16")
        profile = src.profile
        transform, crs = src.transform, src.crs
    sr_dn, qa = dn[:6], dn[6]
    flags = qa_bad_mask(qa)
    bad = np.zeros(qa.shape, bool)
    for m in flags.values():
        bad |= m
    inside = aoi_mask(qa.shape, transform, crs)
    sr = scale_sr(sr_dn)
    # Reflektansi non-fisik (> 1) ditandai NaN; nilai sedikit negatif di air dipertahankan
    # karena wajar pada koreksi atmosfer di permukaan air gelap, lalu dicatat di statistik.
    nonphysical = np.any(sr > 1.0, axis=0)
    valid = (~bad) & inside & np.all(np.isfinite(sr), axis=0) & ~nonphysical
    sr[:, ~valid] = np.nan

    C.PREPROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_profile = profile.copy()
    out_profile.update(dtype="float32", count=6, nodata=np.nan, compress="deflate", tiled=True)
    out = C.preprocessed_path(year)
    with rasterio.open(out, "w", **out_profile) as dst:
        dst.write(sr.astype("float32"))
        for i, b in enumerate(C.SR_BANDS, start=1):
            dst.set_band_description(i, f"{b}_{C.BAND_NAMES[b]}")
        dst.update_tags(year=str(year), units="surface reflectance (unitless)",
                        scaling=f"SR = DN*{C.SR_SCALE} + ({C.SR_OFFSET})",
                        qa_masked_bits="0 fill,1 dilated cloud,2 cirrus,3 cloud,4 cloud shadow",
                        attribution=C.ATTRIBUTION)
    vprof = profile.copy()
    vprof.update(dtype="uint8", count=1, nodata=None, compress="deflate")
    with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{year}_valid_mask.tif", "w", **vprof) as dst:
        dst.write(valid.astype("uint8"), 1)

    n_in = int(inside.sum())
    stats = {
        "year": year, "pixels_in_aoi": n_in,
        **{f"masked_{k}": int((m & inside).sum()) for k, m in flags.items()},
        "masked_nonphysical_gt1": int((nonphysical & inside).sum()),
        "valid_pixels": int(valid.sum()), "valid_fraction": round(valid.sum() / n_in, 4),
        "negative_sr_pixels_kept": int(np.nansum(np.any(sr < 0, axis=0))),
    }
    for i, b in enumerate(C.SR_BANDS):
        v = sr[i][valid]
        stats.update({f"{b}_min": float(np.nanmin(v)), f"{b}_mean": float(np.nanmean(v)),
                      f"{b}_max": float(np.nanmax(v))})
    return stats


def check_alignment(years=C.YEARS) -> dict:
    """Pastikan raster antar-tahun memiliki CRS, transform, dan ukuran identik."""
    ref = None
    for y in years:
        with rasterio.open(C.preprocessed_path(y)) as s:
            g = (s.crs.to_string(), tuple(round(v, 6) for v in s.transform[:6]), s.width, s.height)
        if ref is None:
            ref = g
        elif g != ref:
            raise ValueError(f"Grid {y} berbeda dari tahun acuan: {g} vs {ref}. Lakukan reproject ke grid acuan.")
    return {"crs": ref[0], "transform": ref[1], "width": ref[2], "height": ref[3], "aligned": True}


def run(years=C.YEARS):
    import pandas as pd
    C.ensure_dirs()
    stats = pd.DataFrame([preprocess_year(y) for y in years])
    stats.to_csv(C.METRICS_DIR / "preprocessing_stats.csv", index=False)
    align = check_alignment(years)
    return stats, align


if __name__ == "__main__":
    s, a = run()
    print(s.T.to_string())
    print(a)
