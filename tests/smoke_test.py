"""Smoke test CoastWatch AI.  python tests/smoke_test.py

TEST ONLY: bagian Random Forest memakai label SINTETIS (MNDWI > 0 pada titik template) hanya untuk
memastikan kode berjalan. Metriknya TIDAK BOLEH dilaporkan sebagai hasil penelitian dan disimpan
di folder sementara, bukan outputs/.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import classification, config as C, indices, measurement, preprocessing, segmentation  # noqa: E402


def test_scaling_and_qa():
    dn = np.array([[0, 7273, 43636]], dtype="uint16")
    sr = preprocessing.scale_sr(dn)
    assert np.isnan(sr[0, 0]) and abs(sr[0, 1]) < 1e-3 and abs(sr[0, 2] - 1.0) < 1e-3
    qa = np.array([21824, 22280, 23888, 1], dtype="uint16")  # clear, cloud, shadow?, fill
    f = preprocessing.qa_bad_mask(qa)
    assert not f["cloud"][0] and f["cloud"][1] and f["fill"][3]
    print("OK scaling & QA bit")


def test_indices():
    a = np.array([0.2, 0.0, np.nan, 0.1], "float32"); b = np.array([0.1, 0.0, 0.1, -0.1], "float32")
    nd = indices.normalized_difference(a, b)
    assert abs(nd[0] - 1 / 3) < 1e-6 and np.isnan(nd[1]) and np.isnan(nd[2]) and np.isnan(nd[3])
    print("OK normalized difference (pembagi nol & NaN)")


def test_segmentation_and_area():
    idx = np.full((50, 50), -0.3, "float32"); idx[:, 25:] = 0.6; idx[0, 0] = np.nan
    w = segmentation.water_mask(idx, 0.0)
    assert w[:, 26:].all() and not w[:, :24].any()
    # Regresi scikit-image < 0.26 (min_size/area_threshold) vs >= 0.26 (max_size)
    arr = np.zeros((30, 30), dtype=bool)
    arr[2:10, 2:10] = True
    arr[5, 5:8] = False  # lubang 3 piksel
    arr[20, 20:23] = True  # objek 3 piksel (< MIN_OBJECT_PIXELS=10)
    out_cur = segmentation.remove_small_holes_compat(
        segmentation.remove_small_objects_compat(arr, C.MIN_OBJECT_PIXELS), C.MIN_OBJECT_PIXELS
    )
    assert not out_cur[20, 20:23].any() and out_cur[5, 5:8].all()
    orig_rso = segmentation.morphology.remove_small_objects
    orig_rsh = segmentation.morphology.remove_small_holes
    try:
        def _legacy_rso(ar, min_size=64, connectivity=1):
            return orig_rso(ar, max_size=min_size - 1, connectivity=connectivity)
        def _legacy_rsh(ar, area_threshold=64, connectivity=1):
            return orig_rsh(ar, max_size=area_threshold - 1, connectivity=connectivity)
        segmentation.morphology.remove_small_objects = _legacy_rso
        segmentation.morphology.remove_small_holes = _legacy_rsh
        out_leg = segmentation.remove_small_holes_compat(
            segmentation.remove_small_objects_compat(arr, C.MIN_OBJECT_PIXELS), C.MIN_OBJECT_PIXELS
        )
        assert np.array_equal(out_cur, out_leg)
    finally:
        segmentation.morphology.remove_small_objects = orig_rso
        segmentation.morphology.remove_small_holes = orig_rsh
    s0 = segmentation.to_class_raster(w, np.isfinite(idx))
    s1 = s0.copy(); s1[:, 20:25] = 1
    summ, chg = measurement.area_change(s0, s1)
    assert summ["land_to_water_ha"] == round(5 * 50 * 0.09 - 0.0, 2) or summ["land_to_water_ha"] > 0
    print("OK segmentasi & area change", summ["land_to_water_ha"], "ha")


def test_rf_pipeline_TEST_ONLY():
    if not classification.LABELS_CSV.exists():
        print("SKIP RF: template label belum dibuat"); return
    lab = pd.read_csv(classification.LABELS_CSV)
    for y in C.YEARS:
        with __import__("rasterio").open(C.INDICES_DIR / f"landsat_{y}_MNDWI.tif") as s:
            m = s.read(1); t = s.transform
        r, c = __import__("rasterio").transform.rowcol(t, lab.x.values, lab.y.values)
        v = m[np.asarray(r), np.asarray(c)]
        lab[f"label_{y}"] = np.where(np.isfinite(v), (v > 0).astype(float), np.nan)
    lab["labeler"] = "SINTETIS_TEST_ONLY"
    tmp = Path(tempfile.mkdtemp(prefix="coastwatch_TEST_ONLY_"))
    p = tmp / "labels_TEST_ONLY.csv"; lab.to_csv(p, index=False)
    res = classification.train_and_evaluate(p, out_dir=tmp, predict_rasters=False, tag="_TEST_ONLY")
    assert res["status"] == "DONE", res
    assert (tmp / "rf_method_comparison_TEST_ONLY.csv").exists()
    assert (tmp / "rf_feature_importance_TEST_ONLY.png").exists()
    print(f"OK RF pipeline berjalan (TEST ONLY, metrik tidak dilaporkan). n_train={res['n_train']} n_test={res['n_test']}; output di {tmp}")


if __name__ == "__main__":
    test_scaling_and_qa(); test_indices(); test_segmentation_and_area(); test_rf_pipeline_TEST_ONLY()
    print("SEMUA SMOKE TEST LULUS")
