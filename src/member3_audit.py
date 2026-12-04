"""Audit fitur & dataset Anggota 3 (feature stack 8 kanal, grid, NoData, QA, indeks).

Modul ini hanya membaca dan memeriksa; tidak mengubah raster sumber.

    python -m src.member3_audit
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

from . import classification as CL
from . import config as C
from . import indices, preprocessing


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _raster_meta(path: Path) -> dict:
    with rasterio.open(path) as s:
        return {
            "path": str(path.relative_to(C.ROOT)),
            "width": s.width, "height": s.height, "count": s.count,
            "dtypes": list(s.dtypes), "crs": str(s.crs), "nodata": str(s.nodata),
            "transform": [float(v) for v in s.transform[:6]],
            "bounds": [float(v) for v in s.bounds],
            "pixel_size": [abs(float(s.transform.a)), abs(float(s.transform.e))],
            "tags": s.tags(),
            "descriptions": list(s.descriptions),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }


def _band_stats(arr: np.ndarray, name: str) -> dict:
    v = arr[np.isfinite(arr)]
    return {
        "name": name, "n_valid": int(v.size), "n_nan": int(np.isnan(arr).sum()),
        "n_inf": int(np.isinf(arr).sum()),
        "min": float(np.min(v)) if v.size else np.nan,
        "p01": float(np.percentile(v, 1)) if v.size else np.nan,
        "p50": float(np.percentile(v, 50)) if v.size else np.nan,
        "p99": float(np.percentile(v, 99)) if v.size else np.nan,
        "max": float(np.max(v)) if v.size else np.nan,
        "mean": float(np.mean(v)) if v.size else np.nan,
        "std": float(np.std(v)) if v.size else np.nan,
    }


def audit(years=C.YEARS) -> dict:
    C.ensure_dirs()
    out: dict = {"years": years, "checks": {}, "problems": [], "warnings": [], "files": {}}
    problems, warnings = out["problems"], out["warnings"]

    def check(name: str, ok: bool, detail: str):
        out["checks"][name] = {"pass": bool(ok), "detail": detail}
        if not ok:
            problems.append(f"{name}: {detail}")

    # ---------------------------------------------------------------- files & metadata
    required = []
    for y in years:
        required += [C.raw_path(y), C.preprocessed_path(y),
                     C.PREPROCESSED_DIR / f"landsat_{y}_valid_mask.tif",
                     C.INDICES_DIR / f"landsat_{y}_NDWI.tif",
                     C.INDICES_DIR / f"landsat_{y}_MNDWI.tif"]
    missing = [str(p.relative_to(C.ROOT)) for p in required if not p.exists()]
    check("input_files_exist", not missing, "Semua input wajib ada." if not missing else f"File hilang: {missing}")
    if missing:
        return out

    out["files"] = {p.name: _raster_meta(p) for p in required}
    raw_meta = {y: _raster_meta(C.raw_path(y)) for y in years}
    pre_meta = {y: _raster_meta(C.preprocessed_path(y)) for y in years}

    # ---------------------------------------------------------------- grid
    grids = []
    for y in years:
        grids.append((pre_meta[y]["crs"], tuple(pre_meta[y]["transform"]), pre_meta[y]["width"], pre_meta[y]["height"]))
    check("grid_2016_2026_identical", len(set(grids)) == 1,
          f"Grid preprocessed: {grids[0] if grids else None}.")
    check("crs_epsg32649", all(g[0] == C.TARGET_CRS for g in grids),
          f"CRS: {[g[0] for g in grids]} (target {C.TARGET_CRS}).")
    check("pixel_size_30m", all(abs(g[1][0] - 30.0) < 1e-6 and abs(g[1][4] + 30.0) < 1e-6 for g in grids),
          f"Pixel size: {[(abs(g[1][0]), abs(g[1][4])) for g in grids]}.")
    check("raw_preprocessed_grid_same",
          all(raw_meta[y]["transform"] == pre_meta[y]["transform"] and raw_meta[y]["width"] == pre_meta[y]["width"]
              and raw_meta[y]["height"] == pre_meta[y]["height"] and raw_meta[y]["crs"] == pre_meta[y]["crs"]
              for y in years),
          "Transform/ukuran/CRS raw dan preprocessed identik (tidak ada resampling).")

    # ---------------------------------------------------------------- feature stack
    stacks = {}
    stats_rows = []
    for y in years:
        st, prof = CL.feature_stack(y)
        stacks[y] = st
        check(f"feature_stack_shape_{y}", st.shape == (8, 333, 333),
              f"Shape {st.shape}, dtype {st.dtype}.")
        check(f"feature_stack_order_{y}", CL.FEATURES == ["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "SR_B7", "NDWI", "MNDWI"],
              f"Urutan fitur: {CL.FEATURES}.")
        check(f"feature_stack_finite_{y}", np.isfinite(st).any(axis=0).sum() > 0,
              f"Piksel valid (minimal satu kanal finite): {int(np.isfinite(st).any(axis=0).sum())}.")
        all8 = np.all(np.isfinite(st), axis=0)
        check(f"feature_stack_all8_valid_{y}", int(all8.sum()) > 100000,
              f"Piksel dengan 8 fitur valid: {int(all8.sum())}.")
        # NaN mask harus identik di seluruh kanal (fitur diturunkan dari band yang sama)
        nan_masks = [np.isnan(st[i]) for i in range(st.shape[0])]
        same = all(np.array_equal(nan_masks[0], m) for m in nan_masks[1:])
        check(f"feature_stack_nan_consistent_{y}", same,
              "Masker NaN identik di 8 kanal." if same else "Masker NaN berbeda antar kanal.")
        check(f"feature_stack_no_inf_{y}", not np.isinf(st).any(),
              f"Jumlah Inf: {int(np.isinf(st).sum())}.")
        for i, name in enumerate(CL.FEATURES):
            stats_rows.append({"year": y, **(_band_stats(st[i], name))})

    # ---------------------------------------------------------------- NoData / valid mask
    for y in years:
        with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{y}_valid_mask.tif") as s:
            valid = s.read(1).astype(bool)
        st = stacks[y]
        all8 = np.all(np.isfinite(st), axis=0)
        check(f"valid_mask_matches_features_{y}", np.array_equal(valid, all8),
              f"Valid mask {int(valid.sum())} vs 8-fit valid {int(all8.sum())}; selisih {int((valid ^ all8).sum())} piksel.")
        # Indeks harus NaN di luar valid mask
        for idx_name in ["NDWI", "MNDWI"]:
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{idx_name}.tif") as s:
                a = s.read(1)
            check(f"index_nan_outside_valid_{y}_{idx_name}", np.array_equal(np.isnan(a), ~valid),
                  f"NaN indeks di luar valid mask: {int((np.isnan(a) != ~valid).sum())} piksel.")

    # ---------------------------------------------------------------- QA / cloud masking
    for y in years:
        with rasterio.open(C.raw_path(y)) as s:
            raw = s.read()
        qa = raw[6]
        flags = preprocessing.qa_bad_mask(qa)
        bad = np.zeros(qa.shape, bool)
        for m in flags.values():
            bad |= m
        with rasterio.open(C.PREPROCESSED_DIR / f"landsat_{y}_valid_mask.tif") as s:
            valid = s.read(1).astype(bool)
        check(f"qa_masked_pixels_not_valid_{y}", not (valid & bad).any(),
              f"Piksel valid yang masih terkena bit QA: {int((valid & bad).sum())}.")
        out.setdefault("qa_masking", {})[str(y)] = {
            "pixels_in_aoi": int(preprocessing.aoi_mask(qa.shape, *[rasterio.open(C.raw_path(y)).transform,
                                                                     rasterio.open(C.raw_path(y)).crs]).sum()),
            "masked_fill": int(flags["fill"].sum()),
            "masked_dilated_cloud": int(flags["dilated_cloud"].sum()),
            "masked_cirrus": int(flags["cirrus"].sum()),
            "masked_cloud": int(flags["cloud"].sum()),
            "masked_cloud_shadow": int(flags["cloud_shadow"].sum()),
            "valid_pixels": int(valid.sum()),
            "valid_fraction_of_raster": round(float(valid.mean()), 4),
        }

    # ---------------------------------------------------------------- index recomputation
    for y in years:
        with rasterio.open(C.preprocessed_path(y)) as s:
            sr = s.read()
        rec = {"NDWI": indices.normalized_difference(sr[1], sr[3]),
               "MNDWI": indices.normalized_difference(sr[1], sr[4])}
        for name, arr in rec.items():
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{name}.tif") as s:
                saved = s.read(1)
            both = np.isfinite(arr) & np.isfinite(saved)
            diff = np.abs(arr[both] - saved[both])
            check(f"index_recompute_{y}_{name}", float(diff.max()) < 1e-6 if diff.size else True,
                  f"Max |recomputed-saved| = {float(diff.max()) if diff.size else 'NA'}; "
                  f"piksel dibandingkan = {int(both.sum())}.")
            out.setdefault("index_saturation", {}).setdefault(str(y), {})[name] = {
                "n_valid": int(np.isfinite(saved).sum()),
                "fraction_at_minus1": round(float(np.mean(saved[np.isfinite(saved)] <= -0.999)), 4),
                "fraction_at_plus1": round(float(np.mean(saved[np.isfinite(saved)] >= 0.999)), 4),
                "min": float(np.nanmin(saved)), "max": float(np.nanmax(saved)),
            }

    # ---------------------------------------------------------------- point validity & blocks
    labels = pd.read_csv(CL.LABELS_CSV)
    check("candidate_points_200", len(labels) == 200, f"Jumlah titik kandidat: {len(labels)}.")
    check("candidate_ids_unique", not labels.point_id.duplicated().any(),
          f"Duplikasi point_id: {int(labels.point_id.duplicated().sum())}.")
    check("candidate_xy_unique", not labels.duplicated(["x", "y"]).any(),
          f"Duplikasi (x,y): {int(labels.duplicated(['x', 'y']).sum())}.")
    point_rows = []
    for y in years:
        st, prof = CL.feature_stack(y)
        X = CL.sample_features(st, prof["transform"], labels.x.values, labels.y.values)
        fin = np.all(np.isfinite(X), axis=1)
        check(f"all_candidate_points_valid_{y}", bool(fin.all()),
              f"Titik valid {int(fin.sum())}/{len(labels)}.")
        for i, r in labels.iterrows():
            point_rows.append({"point_id": int(r.point_id), "year": y, "valid_8_features": bool(fin[i]),
                               **{f"{name}": float(X[i, j]) for j, name in enumerate(CL.FEATURES)}})
    pts = pd.DataFrame(point_rows)
    blocks = CL.spatial_groups(labels.x, labels.y)
    check("spatial_blocks_1km", len(np.unique(blocks)) >= 4,
          f"Jumlah blok spasial 1 km: {int(len(np.unique(blocks)))}.")
    pts.to_csv(C.METRICS_DIR / "member3_point_feature_validity.csv", index=False)

    # ---------------------------------------------------------------- scene metadata
    meta_csv = C.METADATA_CSV
    if meta_csv.exists():
        md = pd.read_csv(meta_csv)
        out["scene_metadata"] = md.to_dict(orient="records")
        for y in years:
            rows = md[md.astype(str).apply(lambda col: col.str.contains(str(y), na=False)).any(axis=1)]
            if rows.empty:
                warnings.append(f"Tidak menemukan baris metadata untuk tahun {y}.")
    else:
        warnings.append(f"{meta_csv} tidak ditemukan.")

    # ---------------------------------------------------------------- stats
    pd.DataFrame(stats_rows).to_csv(C.METRICS_DIR / "member3_feature_stats.csv", index=False)
    out["feature_order"] = CL.FEATURES
    out["feature_stack_valid_pixels"] = {str(y): int(np.all(np.isfinite(stacks[y]), axis=0).sum()) for y in years}
    out["status"] = "PASS" if not problems else "BLOCKED"
    out["note"] = "Audit teknis; bukan validasi ilmiah label atau hasil klasifikasi."
    (C.METRICS_DIR / "member3_feature_audit.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
    return out


def write_markdown(audit_result: dict, path: Path = C.DOC_DIR / "member3_feature_audit.md") -> Path:
    checks = audit_result["checks"]
    lines = [
        "# Audit Feature Stack & Dataset — Anggota 3",
        "",
        "Dihasilkan otomatis oleh `python -m src.member3_audit`. Audit ini memeriksa integritas teknis; "
        "bukan validasi ground truth label.",
        "",
        f"**Status:** `{audit_result.get('status')}`",
        "",
        "## Ringkasan pemeriksaan",
        "| Pemeriksaan | Hasil | Detail |",
        "|---|---|---|",
    ]
    for k, v in checks.items():
        lines.append(f"| `{k}` | {'PASS' if v['pass'] else 'FAIL'} | {v['detail']} |")
    lines += ["", "## Masalah", ""]
    lines += [f"- {p}" for p in audit_result.get("problems", [])] or ["- Tidak ada masalah pemblokir."]
    lines += ["", "## Peringatan", ""]
    lines += [f"- {w}" for w in audit_result.get("warnings", [])] or ["- Tidak ada peringatan."]
    lines += ["", "## Bukti angka", "", "```json",
              json.dumps({k: audit_result.get(k) for k in
                          ["feature_stack_valid_pixels", "feature_order", "index_saturation", "qa_masking"]},
                         indent=2, default=float), "```", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


if __name__ == "__main__":
    res = audit()
    write_markdown(res)
    print(json.dumps({"status": res["status"], "checks": {k: v["pass"] for k, v in res["checks"].items()},
                      "problems": res["problems"], "warnings": res["warnings"]}, indent=2, default=float))
    sys.exit(0 if res["status"] == "PASS" else 1)
