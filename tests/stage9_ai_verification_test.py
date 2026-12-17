"""Pengujian komprehensif sistem AI-Assisted Verification Tahap 9 CoastWatch AI.

Penggunaan:
    python tests/stage9_ai_verification_test.py

Memverifikasi seluruh 8 kriteria pengujian:
1. Seluruh 400 titik (200 titik x 2 tahun) terbaca tanpa duplikat.
2. Tidak ada koordinat hilang yang disamarkan & cocok dengan reference_points.csv.
3. Tidak ada label manusia maupun identitas evaluator yang berubah.
4. Prediksi AI dan label manusia tersimpan terpisah; AI tidak pernah mengklaim HUMAN_VERIFIED.
5. Titik ambigu tidak dipaksakan menjadi DARATAN/PERAIRAN; kasus tanpa citra -> DATA_UNAVAILABLE.
6. Konsistensi 100% antara ai_verification_results.csv, ai_verification_summary.json,
   priority_review_queue.csv, dan point_evidence_details.json.
7. Database asli human_verification.sqlite tetap aman (integrity ok, byte utuh, tanpa WAL/SHM baru).
8. Pipeline idempoten: dapat dijalankan ulang tanpa menggandakan baris data.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import config as C  # noqa: E402
from src import stage9_ai_verification as S9AI  # noqa: E402


def test_1_all_400_points_and_no_missing_coords():
    df = pd.read_csv(S9AI.RESULTS_CSV)
    rp = pd.read_csv(C.LABELS_DIR / "reference_points.csv")

    assert len(df) == 400, f"Harus 400 baris (200 x 2 tahun), dapat {len(df)}"
    assert df["point_id"].nunique() == 200
    assert set(df["year"].unique()) == {2016, 2026}
    assert not df.duplicated(["point_id", "year"]).any(), "Ada duplikat (point_id, year)"

    # Tidak ada koordinat hilang/NaN/Inf
    for col in ["x", "y", "lon", "lat"]:
        assert df[col].notna().all() and np.isfinite(df[col].values).all(), f"Koordinat hilang di {col}"

    # Koordinat identik dengan reference_points.csv
    merged = df.merge(rp[["point_id", "x", "y", "lon", "lat"]], on="point_id", suffixes=("", "_ref"))
    for col in ["x", "y", "lon", "lat"]:
        assert np.allclose(merged[col].values, merged[f"{col}_ref"].values, atol=1e-6), f"Koordinat {col} bergeser"
    print("OK test_1: 400 observasi lengkap, 0 duplikat, 0 koordinat hilang, cocok 100% dengan reference_points.csv")


def test_2_human_labels_preserved_and_separated_from_ai():
    df = pd.read_csv(S9AI.RESULTS_CSV, keep_default_na=True)
    hv = pd.read_csv(C.LABELS_DIR / "human_verification.csv")
    rp = pd.read_csv(C.LABELS_DIR / "reference_points.csv")

    # Pastikan status resmi yang dipakai valid
    assert set(df["verification_status"].unique()) <= S9AI.ALLOWED_WORKFLOW_STATUSES
    assert set(df["ai_status"].unique()) <= S9AI.ALLOWED_AI_STATUSES
    assert "HUMAN_VERIFIED" not in set(df["ai_status"].unique()), "ai_status tidak boleh HUMAN_VERIFIED!"
    assert set(df["ai_predicted_class"].unique()) <= S9AI.ALLOWED_AI_CLASSES

    # Setiap baris HUMAN_VERIFIED pada hasil HARUS berasal dari catatan manusia yang sudah ada
    hv_existing = hv[hv["status"] == "HUMAN_VERIFIED"]
    expected_hv_keys = set(zip(hv_existing["point_id"].astype(int), hv_existing["year"].astype(int)))
    actual_hv = df[df["verification_status"] == "HUMAN_VERIFIED"]
    actual_hv_keys = set(zip(actual_hv["point_id"].astype(int), actual_hv["year"].astype(int)))
    assert actual_hv_keys == expected_hv_keys, f"Set HUMAN_VERIFIED berubah: {actual_hv_keys} vs {expected_hv_keys}"
    assert len(actual_hv) == len(hv_existing) == 386, f"Harus mempertahankan tepat 386 label HUMAN_VERIFIED, dapat {len(actual_hv)}"

    # Identitas evaluator & nilai label manusia tidak berubah
    for _, hr in hv_existing.iterrows():
        sub = df[(df["point_id"] == int(hr["point_id"])) & (df["year"] == int(hr["year"]))]
        assert len(sub) == 1
        r = sub.iloc[0]
        assert int(r["human_label_code"]) == int(hr["human_label"])
        assert str(r["human_evaluator"]) == str(hr["human_labeler"])
        # Prediksi AI tetap tersimpan di kolom terpisah
        assert r["ai_predicted_class"] in S9AI.ALLOWED_AI_CLASSES
        assert r["ai_status"] != "HUMAN_VERIFIED"

    # Cek 2 keputusan UNCERTAIN manusia juga tetap dipertahankan
    unc_existing = hv[hv["status"] == "UNCERTAIN"]
    for _, ur in unc_existing.iterrows():
        sub = df[(df["point_id"] == int(ur["point_id"])) & (df["year"] == int(ur["year"]))]
        assert sub.iloc[0]["human_status"] == "UNCERTAIN"
        assert sub.iloc[0]["verification_status"] == "UNCERTAIN"
        assert str(sub.iloc[0]["human_evaluator"]) == str(ur["human_labeler"])

    # reference_points.csv berisi 386 label manusia terisi (191 di 2016 + 195 di 2026)
    n_rp_16 = int(rp["label_2016"].notna().sum())
    n_rp_26 = int(rp["label_2026"].notna().sum())
    assert n_rp_16 == 191 and n_rp_26 == 195, f"Harus 191 & 195, dapat {n_rp_16} & {n_rp_26}"
    print(f"OK test_2: {len(actual_hv)} HUMAN_VERIFIED & {len(unc_existing)} UNCERTAIN + evaluator dipertahankan utuh; kolom AI & manusia terpisah ketat")


def test_3_ambiguous_and_data_unavailable_not_forced():
    # Kasus sintetis 1: konflik langsung Landsat (air) vs Sentinel-2 (darat) di sekitar 0 -> WAJIB AMBIGU / UNCERTAIN
    ev_conflict = {
        "year": 2026, "x": 445000.0, "y": -761000.0,
        "ls_valid": True, "ls_mndwi": 0.08, "ls_ndwi": 0.05, "ls_ndvi": -0.02,
        "ls_bands": {"SR_B2": 0.05, "SR_B3": 0.08, "SR_B4": 0.06, "SR_B5": 0.07, "SR_B6": 0.07, "SR_B7": 0.05},
        "ls_qa_pixel": 21824, "ls_qa_flags": {k: False for k in C.QA_MASK_BITS},
        "ls_nb3": {"valid_frac": 1.0, "median": 0.04, "mean": 0.04, "std": 0.22, "water_frac": 0.55},
        "ls_masks": {"ls_mndwi_zero_water": 1, "ls_mndwi_zero_sea": 1, "ls_mndwi_otsu_water": 0, "ls_ndwi_zero_water": 1},
        "dist_shoreline_ls_m": 20.0,
        "s2_valid": True, "s2_mndwi": -0.09, "s2_ndwi": -0.06, "s2_ndvi": 0.09,
        "s2_bands": {"B02": 0.07, "B03": 0.09, "B04": 0.08, "B08": 0.10, "B11": 0.11},
        "s2_scl_code": 5, "s2_scl_name": "not_vegetated",
        "s2_nb5": {"valid_frac": 1.0, "median": -0.05, "mean": -0.05, "std": 0.25, "water_frac": 0.44},
        "s2_masks": {"s2_mndwi_zero_clean": 0, "s2_mndwi_zero_sea": 0, "s2_mndwi_otsu_clean": 0, "s2_ndwi_zero_clean": 0},
        "dist_shoreline_s2_m": 15.0,
    }
    res_c = S9AI.classify_point_evidence(ev_conflict)
    assert res_c["ai_predicted_class"] == "AMBIGU", res_c
    assert res_c["ai_status"] == "UNCERTAIN", res_c
    assert res_c["flag_sensor_disagreement"] is True
    assert res_c["flag_mixed_pixel"] is True

    # Kasus sintetis 2: kedua sensor tidak valid / NoData -> WAJIB DATA_UNAVAILABLE
    ev_nodata = dict(ev_conflict)
    ev_nodata["ls_valid"] = False
    ev_nodata["ls_mndwi"] = None
    ev_nodata["s2_valid"] = False
    ev_nodata["s2_mndwi"] = None
    ev_nodata["s2_scl_code"] = 9
    ev_nodata["s2_scl_name"] = "cloud_high_prob"
    res_u = S9AI.classify_point_evidence(ev_nodata)
    assert res_u["ai_predicted_class"] == "DATA_UNAVAILABLE", res_u
    assert res_u["ai_status"] == "DATA_UNAVAILABLE", res_u

    # Verifikasi pada output riil: semua titik AMBIGU punya ai_status == UNCERTAIN (tidak dipaksa AI_PREDICTED)
    df = pd.read_csv(S9AI.RESULTS_CSV)
    amb = df[df["ai_predicted_class"] == "AMBIGU"]
    assert len(amb) > 0, "Pada wilayah pesisir/tambak mestinya terdapat titik AMBIGU yang terdeteksi"
    assert (amb["ai_status"] == "UNCERTAIN").all()
    print(f"OK test_3: titik ambigu ({len(amb)} riil + uji sintetis) -> AMBIGU/UNCERTAIN; tanpa citra -> DATA_UNAVAILABLE")


def test_4_csv_json_and_figures_consistency():
    df = pd.read_csv(S9AI.RESULTS_CSV)
    prio = pd.read_csv(S9AI.PRIORITY_CSV)
    summ = json.loads(S9AI.SUMMARY_JSON.read_text(encoding="utf-8"))
    ev_all = json.loads(S9AI.EVIDENCE_JSON.read_text(encoding="utf-8"))
    recon = json.loads(S9AI.RECONCILIATION_JSON.read_text(encoding="utf-8"))

    assert summ["totals"]["total_observations"] == len(df) == ev_all["n_records"] == 400
    assert len(ev_all["records"]) == 400
    assert summ["human_validation_completed"] is True

    # Cocokkan distribusi kelas & status antara CSV dan JSON
    for cls, cnt in summ["ai_predicted_class_counts"].items():
        assert int((df["ai_predicted_class"] == cls).sum()) == cnt, (cls, cnt)
    for st, cnt in summ["verification_status_counts"].items():
        assert int((df["verification_status"] == st).sum()) == cnt, (st, cnt)
    for st, cnt in summ["ai_status_counts"].items():
        assert int((df["ai_status"] == st).sum()) == cnt, (st, cnt)

    # Priority queue hanya memuat titik non-HUMAN_VERIFIED, tanpa duplikat, urut menurun
    assert len(prio) == int((df["verification_status"] != "HUMAN_VERIFIED").sum())
    assert not prio.duplicated(["point_id", "year"]).any()
    assert (prio["verification_status"] != "HUMAN_VERIFIED").all()
    assert prio["review_priority_score"].is_monotonic_decreasing

    # Audit rekonsiliasi konsisten setelah sinkronisasi penuh (400 SQLite vs 400 CSV, 0 hilang di SQLite, 0 konflik)
    assert recon["counts"]["sqlite_decisions"] == 400
    assert recon["counts"]["human_verification_csv_non_empty"] == 400
    assert len(recon["discrepancy_summary"]["csv_only_missing_in_sqlite"]) == 0
    assert len(recon["discrepancy_summary"]["value_conflicts_on_overlap"]) == 0

    # Semua figur visualisasi ada dan tidak kosong
    for fn in summ["outputs"]["figures"]:
        fp = S9AI.FIG_DIR / fn
        assert fp.exists() and fp.stat().st_size > 20000, f"Figur hilang/kosong: {fp}"
    print(f"OK test_4: CSV, JSON, priority queue ({len(prio)} baris), evidence ({len(ev_all['records'])}), & {len(summ['outputs']['figures'])} figur 100% konsisten")


def test_5_database_safe_and_pipeline_idempotent():
    db = C.LABELS_DIR / "human_verification.sqlite"
    hv_csv = C.LABELS_DIR / "human_verification.csv"
    rp_csv = C.LABELS_DIR / "reference_points.csv"
    wal_file = C.LABELS_DIR / "human_verification.sqlite-wal"
    shm_file = C.LABELS_DIR / "human_verification.sqlite-shm"
    wal_before = wal_file.stat().st_size if wal_file.exists() else None
    shm_before = shm_file.stat().st_size if shm_file.exists() else None

    h_before = {
        "db": S9AI.sha256_file(db),
        "hv": S9AI.sha256_file(hv_csv),
        "rp": S9AI.sha256_file(rp_csv),
    }

    # Jalankan ulang pipeline 2x di direktori sementara untuk uji idempotensi tanpa menyentuh output produksi
    with tempfile.TemporaryDirectory(prefix="cw_stage9_idemp_") as td:
        out_tmp = Path(td)
        s1 = S9AI.run(root=ROOT, out_dir=out_tmp, make_figures=False)
        df1 = pd.read_csv(out_tmp / "ai_verification_results.csv")
        s2 = S9AI.run(root=ROOT, out_dir=out_tmp, make_figures=False)
        df2 = pd.read_csv(out_tmp / "ai_verification_results.csv")

        assert len(df1) == len(df2) == 400
        assert not df2.duplicated(["point_id", "year"]).any()
        pd.testing.assert_frame_equal(df1, df2)
        assert s1["ai_predicted_class_counts"] == s2["ai_predicted_class_counts"]
        assert s1["verification_status_counts"] == s2["verification_status_counts"]

    # Database & CSV sumber tetap 100% utuh secara byte, tanpa file WAL/SHM baru
    h_after = {
        "db": S9AI.sha256_file(db),
        "hv": S9AI.sha256_file(hv_csv),
        "rp": S9AI.sha256_file(rp_csv),
    }
    assert h_before == h_after, f"Hash sumber berubah! {h_before} vs {h_after}"
    wal_after = wal_file.stat().st_size if wal_file.exists() else None
    shm_after = shm_file.stat().st_size if shm_file.exists() else None
    assert wal_after == wal_before, f"File -wal baru tercipta/berubah: {wal_before} vs {wal_after}"
    assert shm_after == shm_before, f"File -shm baru tercipta/berubah: {shm_before} vs {shm_after}"

    conn = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro&immutable=1", uri=True)
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 400
    conn.close()
    print("OK test_5: database asli utuh (integrity ok, 0 byte berubah, tanpa WAL/SHM) & pipeline 100% idempoten (400 baris)")


if __name__ == "__main__":
    test_1_all_400_points_and_no_missing_coords()
    test_2_human_labels_preserved_and_separated_from_ai()
    test_3_ambiguous_and_data_unavailable_not_forced()
    test_4_csv_json_and_figures_consistency()
    test_5_database_safe_and_pipeline_idempotent()
    print("SEMUA TEST AI-ASSISTED VERIFICATION TAHAP 9 LULUS")
