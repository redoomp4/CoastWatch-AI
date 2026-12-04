"""Tahap 6: preprocessing, harmonisasi grid/CRS, NDWI/MNDWI, dan klasifikasi awal air-daratan Sentinel-2 L2A.

Input : dataset/sentinel2/raw/<tahun>/s2_<tahun>_raw_10m.tif (B02,B03,B04,B08; uint16 DN; EPSG:32749)
        dataset/sentinel2/raw/<tahun>/s2_<tahun>_raw_20m.tif (B11,SCL;          uint16 DN; EPSG:32749)
Output: outputs/sentinel2/{preprocessed,indices,masks,metrics}/...

Keputusan metodologis (rinci di documentation/stage_6_sentinel2_dataset_validation_report.md):
- Reflektansi BOA = (DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE, offset dibaca dari XML produk
  per band (baseline >= 04.00: -1000; baseline 02.12: elemen tidak ada -> 0). DN 0 = NoData.
  Offset diterapkan TEPAT SEKALI pada DN mentah (raw tidak pernah diubah).
- EPSG:32749 -> EPSG:32649: zona UTM sama (49), hanya false northing berbeda 10.000.000 m,
  sehingga konversi = translasi transform murni (tanpa resampling, nilai piksel identik).
- Grid analisis = grid native Sentinel-2 10 m (tidak disnap ke grid Landsat 30 m yang bergeser 5 m,
  agar tidak ada resampling pada data sumber).
- B11 & SCL (20 m) -> 10 m: nearest neighbour (replikasi 2x2 tepat, tidak menciptakan nilai baru;
  wajib untuk SCL kategorikal). Resolusi efektif MNDWI tetap 20 m. Bilinear dihitung hanya sebagai
  uji sensitivitas. MNDWI native 20 m (B03 dirata-rata 2x2) juga disimpan sebagai pembanding.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject, transform_geom
from skimage.filters import threshold_otsu

from . import config as C
from . import sentinel2_config as S2
from .indices import normalized_difference

NODATA_U8 = 255
UTM_S_TO_N_SHIFT = 10_000_000.0  # false northing UTM belahan selatan
BAND_ORDER_10M = ["B02", "B03", "B04", "B08", "B11"]  # isi file preprocessed 10 m
I_B02, I_B03, I_B04, I_B08, I_B11 = range(5)


# ----------------------------------------------------------------------------- utilitas murni
def dn_to_reflectance(dn: np.ndarray, offset: float, quant: float) -> np.ndarray:
    """DN L2A -> reflektansi BOA. DN 0 (NoData produk) -> NaN. Offset diterapkan sekali."""
    r = (dn.astype("float32") + np.float32(offset)) / np.float32(quant)
    r[dn == 0] = np.nan
    return r


def scl_invalid(scl: np.ndarray) -> np.ndarray:
    """True = kelas SCL yang dibuang (0 nodata, 1 saturated, 3 shadow, 8/9 cloud, 10 cirrus)."""
    return np.isin(scl, S2.SCL_BAD_CLASSES)


def south_to_north_transform(tr: Affine) -> Affine:
    """Transform EPSG:327xx -> EPSG:326xx zona yang sama (translasi false northing)."""
    return Affine(tr.a, tr.b, tr.c, tr.d, tr.e, tr.f - UTM_S_TO_N_SHIFT)


def upsample_nearest_2x(a: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    return np.repeat(np.repeat(a, 2, axis=0), 2, axis=1)[: shape[0], : shape[1]]


def aggregate_mean_2x(a: np.ndarray) -> np.ndarray:
    """Rata-rata blok 2x2 (NaN bila ada satu saja piksel NaN dalam blok)."""
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    return a[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))


def aoi_inside(shape, transform, crs) -> np.ndarray:
    gj = json.loads(S2.AOI_PATH.read_text(encoding="utf-8"))
    geom = transform_geom("EPSG:4326", crs, gj["features"][0]["geometry"])
    return ~geometry_mask([geom], out_shape=shape, transform=transform, invert=False)


def expected_offset(baseline: str) -> float:
    """Offset yang seharusnya menurut spesifikasi ESA: -1000 sejak baseline 04.00 (25-01-2022)."""
    return -1000.0 if float(baseline) >= 4.0 else 0.0


def _write(path, arr, profile, descs=None, nodata=np.nan, dtype="float32", tags=None):
    arr = arr if arr.ndim == 3 else arr[None]
    p = profile.copy()
    p.update(driver="GTiff", count=arr.shape[0], dtype=dtype, nodata=nodata, compress="deflate", tiled=True,
             blockxsize=256, blockysize=256)
    with rasterio.open(path, "w", **p) as d:
        d.write(arr.astype(dtype))
        for i, ds in enumerate(descs or [], start=1):
            d.set_band_description(i, ds)
        if tags:
            d.update_tags(**{k: str(v) for k, v in tags.items()})


# ----------------------------------------------------------------------------- preprocessing
def read_raw(year: int) -> dict:
    with rasterio.open(S2.raw_10m_path(year)) as s10, rasterio.open(S2.raw_20m_path(year)) as s20:
        dn10, dn20 = s10.read(), s20.read()
        assert list(s10.descriptions) == S2.BANDS_10M and list(s20.descriptions) == S2.BANDS_20M
        assert s10.crs.to_string() == S2.NATIVE_CRS == s20.crs.to_string()
        tags = s10.tags()
        off10 = {b: float(s10.tags(i)["boa_add_offset"]) for i, b in enumerate(S2.BANDS_10M, start=1)}
        off11 = float(s20.tags(1)["boa_add_offset"])
        return {"dn10": dn10, "dn20": dn20, "tr10": s10.transform, "tr20": s20.transform,
                "quant": float(tags["boa_quantification_value"]), "baseline": tags["processing_baseline"],
                "offsets": {**off10, "B11": off11}, "item": tags["stac_item_id"]}


def preprocess_year(year: int) -> dict:
    raw = read_raw(year)
    # Penjaga koreksi ganda / salah offset: offset dari XML harus cocok dengan aturan baseline.
    exp = expected_offset(raw["baseline"])
    for b, off in raw["offsets"].items():
        if off != exp:
            raise ValueError(f"{year} {b}: offset XML {off} != spesifikasi baseline {raw['baseline']} ({exp})")

    dn10, dn20 = raw["dn10"], raw["dn20"]
    shape10 = dn10.shape[1:]
    assert dn20.shape[1] * 2 == shape10[0] and dn20.shape[2] * 2 == shape10[1], "grid 10/20 m tidak 2:1"
    tr10 = south_to_north_transform(raw["tr10"])
    tr20 = south_to_north_transform(raw["tr20"])
    assert (tr10.c, tr10.f) == (tr20.c, tr20.f), "origin grid 10 m dan 20 m tidak sama"

    refl10 = np.stack([dn_to_reflectance(dn10[i], raw["offsets"][b], raw["quant"])
                       for i, b in enumerate(S2.BANDS_10M)])
    b11_20 = dn_to_reflectance(dn20[0], raw["offsets"]["B11"], raw["quant"])
    scl20 = dn20[1].astype("uint8")

    # Mask 20 m -> 10 m (nearest/replikasi)
    bad20 = scl_invalid(scl20) | (dn20[0] == 0)
    bad10 = upsample_nearest_2x(bad20, shape10) | np.any(dn10 == 0, axis=0)
    b11_10 = upsample_nearest_2x(b11_20, shape10)
    scl10 = upsample_nearest_2x(scl20, shape10)

    stack = np.concatenate([refl10, b11_10[None]], axis=0)  # B02,B03,B04,B08,B11
    inside10 = aoi_inside(shape10, tr10, C.TARGET_CRS)
    inside20 = aoi_inside(dn20.shape[1:], tr20, C.TARGET_CRS)
    nonphys = np.any(stack > 1.0, axis=0)
    valid = inside10 & ~bad10 & np.all(np.isfinite(stack), axis=0) & ~nonphys
    neg_kept = int((np.any(stack < 0, axis=0) & valid).sum())
    stack[:, ~valid] = np.nan

    # Produk 20 m native (B03 rata-rata 2x2 dari 10 m, B11 asli) untuk MNDWI resolusi efektif.
    b03_20 = aggregate_mean_2x(np.where(valid, stack[I_B03], np.nan))
    nonphys20 = (b11_20 > 1.0) | (b03_20 > 1.0)
    valid20 = inside20 & ~bad20 & np.isfinite(b03_20) & np.isfinite(b11_20) & ~nonphys20
    s20 = np.stack([b03_20, b11_20]); s20[:, ~valid20] = np.nan

    for d in [S2.S2_PREPROCESSED_DIR, S2.S2_INDICES_DIR, S2.S2_MASKS_DIR, S2.S2_METRICS_DIR, S2.S2_FIGURES_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    prof10 = {"crs": C.TARGET_CRS, "transform": tr10, "width": shape10[1], "height": shape10[0]}
    prof20 = {"crs": C.TARGET_CRS, "transform": tr20, "width": dn20.shape[2], "height": dn20.shape[1]}
    common = {"year": year, "stac_item_id": raw["item"], "processing_baseline": raw["baseline"],
              "units": "BOA reflectance (unitless)",
              "scaling": f"refl = (DN + BOA_ADD_OFFSET[{exp}]) / {raw['quant']}",
              "scl_masked_classes": ",".join(map(str, S2.SCL_BAD_CLASSES)),
              "crs_harmonization": "EPSG:32749 -> EPSG:32649 by false-northing translation (no resampling)",
              "attribution": S2.S2_ATTRIBUTION}
    _write(S2.preprocessed_10m_path(year), stack, prof10,
           ["B02_Blue_10m", "B03_Green_10m", "B04_Red_10m", "B08_NIR_10m", "B11_SWIR1_20m_nearest_to_10m"],
           tags={**common, "b11_resampling": "nearest (2x2 replication); effective resolution 20 m"})
    _write(S2.valid_mask_10m_path(year), valid.astype("uint8"), prof10, ["valid_1"], nodata=None, dtype="uint8")
    scl_out = np.where(inside10, scl10, NODATA_U8)
    _write(S2.scl_10m_path(year), scl_out, prof10, ["SCL_nearest_to_10m"], nodata=NODATA_U8, dtype="uint8",
           tags={"note": "SCL 20 m direplikasi nearest ke 10 m; 255 = di luar AOI"})
    _write(S2.S2_PREPROCESSED_DIR / f"s2_{year}_SR_20m_native.tif", s20, prof20,
           ["B03_Green_mean2x2_20m", "B11_SWIR1_20m_native"], tags={**common, "b03": "mean of 2x2 10 m pixels"})
    _write(S2.S2_PREPROCESSED_DIR / f"s2_{year}_valid_mask_20m.tif", valid20.astype("uint8"), prof20,
           ["valid_1"], nodata=None, dtype="uint8")

    n_in = int(inside10.sum())
    scl_in = scl10[inside10]
    stats = {"year": year, "stac_item_id": raw["item"], "processing_baseline": raw["baseline"],
             "boa_add_offset_applied": exp, "boa_quantification_value": raw["quant"],
             "grid_10m_shape": f"{shape10[0]}x{shape10[1]}", "pixels_in_aoi_10m": n_in}
    for k, name in S2.SCL_CLASS_NAMES.items():
        stats[f"scl_{k}_{name}_px"] = int((scl_in == k).sum())
    stats.update({
        "masked_scl_bad_px": int((upsample_nearest_2x(scl_invalid(scl20), shape10) & inside10).sum()),
        "masked_dn_zero_px": int((np.any(dn10 == 0, axis=0) & inside10).sum()),
        "masked_nonphysical_gt1_px": int((nonphys & inside10).sum()),
        "valid_pixels_10m": int(valid.sum()), "valid_fraction_10m": round(valid.sum() / n_in, 6),
        "nodata_pixels_in_aoi_10m": int(n_in - valid.sum()),
        "negative_refl_pixels_kept": neg_kept,
        "pixels_in_aoi_20m": int(inside20.sum()), "valid_pixels_20m": int(valid20.sum()),
    })
    for i, b in enumerate(BAND_ORDER_10M):
        v = stack[i][valid]
        stats.update({f"{b}_min": round(float(v.min()), 5), f"{b}_p01": round(float(np.percentile(v, 1)), 5),
                      f"{b}_median": round(float(np.median(v)), 5), f"{b}_p99": round(float(np.percentile(v, 99)), 5),
                      f"{b}_max": round(float(v.max()), 5)})
    return stats


# ----------------------------------------------------------------------------- indeks & klasifikasi
def _read(path, band=None):
    with rasterio.open(path) as s:
        return (s.read(band) if band else s.read()), s.profile


def class_raster(index: np.ndarray, thr: float) -> np.ndarray:
    """0 = daratan, 1 = air, 255 = NoData (NaN tidak pernah menjadi darat atau air)."""
    out = np.full(index.shape, NODATA_U8, "uint8")
    ok = np.isfinite(index)
    out[ok] = (index[ok] > thr).astype("uint8")
    return out


def out_of_range_count(a: np.ndarray, b: np.ndarray) -> int:
    den = a + b
    with np.errstate(divide="ignore", invalid="ignore"):
        nd = (a - b) / den
    return int((np.isfinite(nd) & (np.abs(nd) > 1)).sum())


def compute_indices_year(year: int) -> list[dict]:
    sr, prof = _read(S2.preprocessed_10m_path(year))
    s20, prof20 = _read(S2.S2_PREPROCESSED_DIR / f"s2_{year}_SR_20m_native.tif")
    prof10 = {k: prof[k] for k in ("crs", "transform", "width", "height")}
    p20 = {k: prof20[k] for k in ("crs", "transform", "width", "height")}

    # Uji sensitivitas: B11 bilinear 20->10 m (tidak dipakai sebagai produk utama)
    b11_bil = np.full(sr[I_B11].shape, np.nan, "float32")
    reproject(s20[1], b11_bil, src_transform=prof20["transform"], src_crs=prof20["crs"], src_nodata=np.nan,
              dst_transform=prof["transform"], dst_crs=prof["crs"], dst_nodata=np.nan,
              resampling=Resampling.bilinear)
    b11_bil[~np.isfinite(sr[I_B03])] = np.nan

    products = {
        "NDWI": (normalized_difference(sr[I_B03], sr[I_B08]), prof10, "10m", (sr[I_B03], sr[I_B08])),
        "MNDWI": (normalized_difference(sr[I_B03], sr[I_B11]), prof10, "10m_grid_eff20m", (sr[I_B03], sr[I_B11])),
        "MNDWI_20m": (normalized_difference(s20[0], s20[1]), p20, "20m_native", (s20[0], s20[1])),
    }
    mndwi_bil = normalized_difference(sr[I_B03], b11_bil)

    rows = []
    for name, (idx, p, res, (a, b)) in products.items():
        tag = f"s2_{year}_{name}"
        _write(S2.S2_INDICES_DIR / f"{tag}.tif", idx, p, [name],
               tags={"formula": "NDWI=(B03-B08)/(B03+B08)" if name == "NDWI" else "MNDWI=(B03-B11)/(B03+B11)",
                     "grid": res})
        v = idx[np.isfinite(idx)]
        otsu = float(threshold_otsu(v, nbins=256))
        cls0 = class_raster(idx, 0.0)
        clso = class_raster(idx, otsu)
        _write(S2.S2_MASKS_DIR / f"{tag}_zero_water.tif", cls0, p, ["0_land_1_water_255_nodata"],
               nodata=NODATA_U8, dtype="uint8", tags={"threshold": 0.0, "morphology": "none (raw threshold)"})
        ok = cls0 != NODATA_U8
        px_area_ha = abs(p["transform"].a * p["transform"].e) / 1e4
        rows.append({
            "year": year, "index": name, "grid": res, "valid_px": int(ok.sum()),
            "nodata_px_in_raster": int((~ok).sum()),
            "min": round(float(v.min()), 4), "p01": round(float(np.percentile(v, 1)), 4),
            "median": round(float(np.median(v)), 4), "p99": round(float(np.percentile(v, 99)), 4),
            "max": round(float(v.max()), 4),
            "raw_out_of_range_px_clipped": out_of_range_count(a, b),
            "water_px_thr0": int((cls0 == 1).sum()), "water_ha_thr0": round(float((cls0 == 1).sum() * px_area_ha), 2),
            "water_frac_thr0": round(float((cls0 == 1).sum() / ok.sum()), 4),
            "otsu_threshold": round(otsu, 4),
            "water_ha_otsu": round(float((clso == 1).sum() * px_area_ha), 2),
            "agreement_thr0_vs_otsu": round(float((cls0[ok] == clso[ok]).mean()), 4),
        })
    # sensitivitas resampling B11
    m_nn, m_bil = products["MNDWI"][0], mndwi_bil
    both = np.isfinite(m_nn) & np.isfinite(m_bil)
    rows.append({"year": year, "index": "MNDWI_B11_bilinear_sensitivity", "grid": "10m_grid_eff20m",
                 "valid_px": int(both.sum()),
                 "water_frac_thr0": round(float((m_bil[both] > 0).mean()), 4),
                 "agreement_thr0_vs_otsu": np.nan,
                 "agreement_nearest_vs_bilinear_thr0": round(float(((m_nn[both] > 0) == (m_bil[both] > 0)).mean()), 4),
                 "mean_abs_diff_nearest_vs_bilinear": round(float(np.abs(m_nn[both] - m_bil[both]).mean()), 4)})
    return rows


def compare_with_landsat(year: int) -> dict:
    """Agregasi MNDWI Sentinel-2 (grid 10 m) ke grid Landsat 30 m (resampling 'average', khusus perbandingan),
    lalu bandingkan dengan MNDWI Landsat (keduanya threshold mentah 0, tanpa morfologi)."""
    s2, p = _read(S2.S2_INDICES_DIR / f"s2_{year}_MNDWI.tif", 1)
    ls, pl = _read(C.INDICES_DIR / f"landsat_{year}_MNDWI.tif", 1)
    s2_30 = np.full(ls.shape, np.nan, "float32")
    reproject(s2, s2_30, src_transform=p["transform"], src_crs=p["crs"], src_nodata=np.nan,
              dst_transform=pl["transform"], dst_crs=pl["crs"], dst_nodata=np.nan, resampling=Resampling.average)
    both = np.isfinite(s2_30) & np.isfinite(ls)
    a, b = s2_30[both], ls[both]
    ws, wl = a > 0, b > 0
    return {"year": year, "common_valid_px_30m": int(both.sum()),
            "pearson_r_mndwi": round(float(np.corrcoef(a, b)[0, 1]), 4),
            "mean_diff_s2_minus_landsat": round(float((a - b).mean()), 4),
            "s2_water_frac": round(float(ws.mean()), 4), "landsat_water_frac": round(float(wl.mean()), 4),
            "agreement_thr0": round(float((ws == wl).mean()), 4),
            "s2_water_landsat_land_px": int((ws & ~wl).sum()), "s2_land_landsat_water_px": int((~ws & wl).sum())}


def run(years=S2.YEARS):
    pre = pd.DataFrame([preprocess_year(y) for y in years])
    pre.to_csv(S2.S2_METRICS_DIR / "s2_preprocessing_stats.csv", index=False)
    idx = pd.DataFrame([r for y in years for r in compute_indices_year(y)])
    idx.to_csv(S2.S2_METRICS_DIR / "s2_index_stats.csv", index=False)
    cmp = pd.DataFrame([compare_with_landsat(y) for y in years])
    cmp.to_csv(S2.S2_METRICS_DIR / "s2_vs_landsat_mndwi.csv", index=False)
    return pre, idx, cmp


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    a, b, c = run()
    print(a.T.to_string()); print(b.to_string()); print(c.T.to_string())
