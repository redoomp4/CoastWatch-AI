"""Test aplikasi verifikasi manusia CoastWatch AI.

Jalankan dari root repository:

    python tests/verification_test.py

Semua pengujian memakai salinan sementara `dataset/labels` dan database SQLite
sementara. File referensi/AI asli tidak ditulis. Label sintetis hanya dipakai di
memori untuk menguji mekanika split holdout, bukan sebagai label manusia.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import ai_labeling as AI  # noqa: E402
from src import classification as CL  # noqa: E402
from src import config as C  # noqa: E402
from src.verification_app import VerificationStore, make_server, record_human_decision  # noqa: E402

LABEL_FILES = [
    "ai_label_recommendations.csv",
    "ai_label_review_queue.csv",
    "reference_points.csv",
    "human_verification_template.csv",
    "verification_plan.csv",
    "verification_plan_summary.json",
]
PRODUCTION_LABELS = ROOT / "dataset" / "labels"


def new_workspace():
    tmp = Path(tempfile.mkdtemp(prefix="cw_verification_test_"))
    labels = tmp / "labels"
    labels.mkdir()
    for name in LABEL_FILES:
        shutil.copy2(PRODUCTION_LABELS / name, labels / name)
    # Kosongkan label hanya pada salinan sementara agar pengujian blind review/sync independen dari progres produksi.
    ref_tmp = pd.read_csv(labels / "reference_points.csv")
    for col in ["label_2016", "label_2026"]:
        ref_tmp[col] = pd.NA
    for col in ["labeler", "confidence", "notes"]:
        ref_tmp[col] = ""
    ref_tmp.to_csv(labels / "reference_points.csv", index=False, na_rep="")
    store = VerificationStore(labels_dir=labels, db_path=tmp / "human_verification.sqlite",
                              export_csv=labels / "human_verification.csv",
                              outputs_dir=ROOT / "outputs")
    return store, tmp, labels


def count_reference_labels(path: Path) -> int:
    ref = pd.read_csv(path)
    return int(ref[["label_2016", "label_2026"]].notna().sum().sum())


def db_counts(store: VerificationStore) -> tuple[int, int, int]:
    with store.conn:
        d = store.conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"]
        r = store.conn.execute("SELECT COUNT(*) AS n FROM revisions").fetchone()["n"]
        a = store.conn.execute("SELECT COUNT(*) AS n FROM applied_labels").fetchone()["n"]
    return int(d), int(r), int(a)


def get_json(base: str, path: str):
    with urllib.request.urlopen(base + path) as r:
        return r.status, json.loads(r.read()), dict(r.headers)


def post_json(base: str, path: str, payload: dict):
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return r.status, json.loads(r.read())


def expect_http_error(base: str, path: str, payload: dict, code: int):
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req)
    except urllib.error.HTTPError as exc:
        assert exc.code == code, (path, exc.code, exc.read()[:300])
        return
    raise AssertionError(f"HTTP {code} tidak terjadi untuk {path}")


def test_health_and_blind_review():
    store, tmp, labels = new_workspace()
    try:
        ai_before = (labels / "ai_label_recommendations.csv").read_bytes()
        ref_before = (labels / "reference_points.csv").read_bytes()
        assert count_reference_labels(labels / "reference_points.csv") == 0
        assert not (labels / "human_verification.csv").exists(), "Aplikasi tidak boleh mengekspor sebelum ada keputusan"

        health = store.health()
        assert health["status"] == "PASS" and health["n_pass"] == health["n_checks"], health
        if CL.validate_labels(pd.read_csv(PRODUCTION_LABELS / "reference_points.csv"))["status"] != "READY":
            assert not (ROOT / "outputs" / "model" / "random_forest.joblib").exists()
            assert not (ROOT / "outputs" / "metrics" / "rf_evaluation.json").exists()

        sample = store.get_sample(143, 2016)
        assert sample["blind"] is True
        assert sample["ai"] is None
        assert sample["human"] is None
        assert sample["scene"]["date"] == "2016-09-04"
        assert "Uncertain" not in sample["phase_label"]
        assert sample["spectral"]["available"] is True
        assert sample["spectral"]["center_valid"] is True
        assert set(sample["images"]) == {"main_rgb", "main_falsecolor", "main_ndwi", "main_mndwi", "context_rgb"}

        listing = json.dumps(store.sample_list(), ensure_ascii=False)
        for forbidden in ["recommended_class", "ai_class", "ai_confidence", "selection_reason",
                          "temporal_consistency"]:
            assert forbidden not in listing, f"Kebocoran AI di daftar sampel: {forbidden}"
        assert len(store.sample_list()) == 400
        meta = store.meta()
        assert set(meta["plan"]["phase_counts"]) <= {"A", "B", "C", "D"}
        assert meta["blind_note"]

        assert (labels / "ai_label_recommendations.csv").read_bytes() == ai_before
        assert (labels / "reference_points.csv").read_bytes() == ref_before
        assert count_reference_labels(labels / "reference_points.csv") == 0
        print("OK health & blind review: 400 sampel, AI tersembunyi, referensi tetap 0/200")
    finally:
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)


def test_crop_and_marker_center():
    store, tmp, labels = new_workspace()
    try:
        with rasterio.open(C.preprocessed_path(2016)) as s:
            ref = pd.read_csv(labels / "reference_points.csv")
            rows, cols = rasterio.transform.rowcol(s.transform, ref.x.values, ref.y.values)
        edge_i = int(np.argmax(cols))
        edge = ref.iloc[edge_i]
        assert int(cols[edge_i]) >= 330, "Titik uji tepi tidak ditemukan"

        png16, h16 = store.render_crop(int(edge.point_id), 2016, "rgb", "main")
        png26, h26 = store.render_crop(int(edge.point_id), 2026, "rgb", "main")
        assert png16.startswith(b"\x89PNG") and png26.startswith(b"\x89PNG")
        assert png16 != png26, "Crop 2016 dan 2026 tidak boleh identik"
        assert h16["X-Scene-Date"] == "2016-09-04"
        assert h26["X-Scene-Date"] == "2026-08-31"
        assert h16["X-Point-At-Image-Center"] == "true"

        arr, prof = store._read_window(2016, float(edge.x), float(edge.y), 1800)
        assert arr.shape == (6, 60, 60), arr.shape
        with rasterio.open(C.preprocessed_path(2016)) as s:
            center = s.read(window=Window(prof["col"], prof["row"], 1, 1))[:, 0, 0]
        assert np.allclose(arr[:, 30, 30], center, equal_nan=True), "Piksel pusat crop bukan piksel titik"

        for mode in ["falsecolor", "ndwi", "mndwi"]:
            data, headers = store.render_crop(1, 2016, mode, "main")
            assert data.startswith(b"\x89PNG") and headers["X-Mode"] == mode
        ctx, hctx = store.render_crop(1, 2016, "rgb", "context")
        assert ctx.startswith(b"\x89PNG") and hctx["X-Crop-Pixels"] == "133"
        print(f"OK crop: 2016 vs 2026 berbeda, titik tepi #{int(edge.point_id)} tetap di pusat, 4 mode + konteks")
    finally:
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)


def test_save_reveal_persistence_and_ai_integrity():
    store, tmp, labels = new_workspace()
    ai_before = (labels / "ai_label_recommendations.csv").read_bytes()
    ref_before = (labels / "reference_points.csv").read_bytes()
    try:
        assert not (labels / "human_verification.csv").exists()
        assert count_reference_labels(labels / "reference_points.csv") == 0

        first = store.save_decision(143, 2016, "LAND", reviewer="Pemeriksa Uji", confidence="tinggi",
                                    notes="uji simpan")
        assert first["action"] == "CREATE"
        assert first["sample"]["blind"] is False
        assert first["sample"]["ai"] is not None
        assert first["sync"]["written"] == 1
        assert (labels / "backups").is_dir()
        assert list((labels / "backups").glob("reference_points_before_verification_*.csv"))
        assert count_reference_labels(labels / "reference_points.csv") == 1
        assert (labels / "ai_label_recommendations.csv").read_bytes() == ai_before
        assert (labels / "human_verification.csv").exists()
        assert len(pd.read_csv(labels / "human_verification.csv")) == 400

        # File turunan 'verified' hanya boleh menandai baris yang benar-benar disimpan manusia.
        verified_out = tmp / "ai_label_recommendations_verified.csv"
        verified = AI.apply_human_verification(labels / "ai_label_recommendations.csv",
                                               labels / "human_verification.csv", verified_out)
        assert (labels / "ai_label_recommendations.csv").read_bytes() == ai_before
        assert len(verified) == 400
        saved = verified[(verified.point_id == 143) & (verified.year == 2016)].iloc[0]
        assert saved.validation_status == "HUMAN_VERIFIED"
        assert int(saved.human_label) == 0
        assert saved.human_labeler == "Pemeriksa Uji"
        assert int((verified.validation_status == "HUMAN_VERIFIED").sum()) == 1
        assert int((verified.validation_status != "HUMAN_VERIFIED").sum()) == 399

        second = store.save_decision(143, 2016, "WATER", reviewer="Pemeriksa Uji", confidence="sedang",
                                     notes="koreksi")
        assert second["action"] == "UPDATE"
        assert second["sample"]["human"]["revision_count"] == 1
        assert count_reference_labels(labels / "reference_points.csv") == 1
        assert db_counts(store) == (1, 2, 1)

        third = store.save_decision(143, 2016, "UNCERTAIN", reviewer="Pemeriksa Uji", confidence="rendah",
                                   notes="tetap ragu")
        assert third["sample"]["human"]["status"] == "UNCERTAIN"
        assert third["sample"]["human"]["human_label"] is None
        assert db_counts(store) == (1, 3, 0)
        assert count_reference_labels(labels / "reference_points.csv") == 0
        with rasterio.open(C.preprocessed_path(2016)):
            pass

        store.close()
        reopened = VerificationStore(labels_dir=labels, db_path=tmp / "human_verification.sqlite",
                                     export_csv=labels / "human_verification.csv",
                                     outputs_dir=ROOT / "outputs")
        try:
            persisted = reopened.get_sample(143, 2016)
            assert persisted["human"]["decision"] == "UNCERTAIN"
            assert persisted["human"]["revision_count"] == 2
            with sqlite3.connect(tmp / "human_verification.sqlite") as conn:
                assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 1
                assert conn.execute("SELECT COUNT(*) FROM revisions").fetchone()[0] == 3
            assert reopened.progress()["overall"]["decided"] == 1
            assert reopened.progress()["minimum"]["decided"] == 1
        finally:
            reopened.close()

        ref_after = pd.read_csv(labels / "reference_points.csv")
        row_after = ref_after.loc[ref_after.point_id == 143].iloc[0]
        assert pd.isna(row_after["label_2016"]) and pd.isna(row_after["label_2026"])
        assert pd.isna(row_after["labeler"]) or str(row_after["labeler"]).strip() == ""
        assert count_reference_labels(labels / "reference_points.csv") == 0
        assert (labels / "ai_label_recommendations.csv").read_bytes() == ai_before
        print("OK simpan: blind terbuka setelah simpan, revisi 3, persist setelah restart, AI utuh")
    finally:
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)


def test_conflict_protection():
    store, tmp, labels = new_workspace()
    try:
        ref = pd.read_csv(labels / "reference_points.csv")
        ref.loc[ref.point_id == 2, "label_2016"] = 1
        ref.to_csv(labels / "reference_points.csv", index=False)
        before = pd.read_csv(labels / "reference_points.csv")

        res = store.save_decision(2, 2016, "LAND", reviewer="Pemeriksa Uji", confidence="tinggi",
                                  notes="konflik manual")
        assert res["sync"]["conflicts"], res["sync"]
        after = pd.read_csv(labels / "reference_points.csv")
        assert int(after.loc[after.point_id == 2, "label_2016"].iloc[0]) == 1, "Label manual tidak boleh ditimpa"
        assert int(before.loc[before.point_id == 2, "label_2016"].iloc[0]) == 1
        with sqlite3.connect(tmp / "human_verification.sqlite") as conn:
            assert conn.execute("SELECT COUNT(*) FROM applied_labels").fetchone()[0] == 0
        print("OK konflik: label manual di reference_points.csv tidak ditimpa")
    finally:
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)


def test_holdout_plan_split():
    plan = CL.load_holdout_plan(PRODUCTION_LABELS / "verification_plan.csv")
    assert len(plan) == 400
    assert plan.split_role.value_counts().to_dict() == {"TRAIN": 294, "TEST": 106}
    groups = CL.spatial_groups(plan.x, plan.y)
    assert plan.assign(block=groups).groupby("block").split_role.nunique().max() == 1
    assert plan.loc[plan.split_role == "TEST", "block_1km"].nunique() == 25

    test_rows = plan[plan.split_role == "TEST"].drop_duplicates("block_1km").head(2)
    train_rows = plan[plan.split_role == "TRAIN"].drop_duplicates("block_1km").head(2)
    toy = pd.concat([test_rows, train_rows], ignore_index=True)[["point_id", "year", "x", "y"]].copy()
    toy["label"] = [0, 1, 0, 1]
    merged, tr, te, info = CL.holdout_split(toy, plan)
    assert len(tr) == 2 and len(te) == 2, (len(tr), len(te))
    assert info["n_train"] == 2 and info["n_test"] == 2
    assert info["n_labeled_outside_plan"] == 0
    g = CL.spatial_groups(merged.x, merged.y)
    assert not (set(g[tr]) & set(g[te]))

    store_tmp, tmp_dir, tmp_labels = new_workspace()
    store_tmp.close()
    tmp_out = Path(tempfile.mkdtemp(prefix="cw_holdout_blocked_"))
    blocked = CL.train_and_evaluate(tmp_labels / "reference_points.csv",
                                    out_dir=tmp_out, predict_rasters=False,
                                    holdout_plan=PRODUCTION_LABELS / "verification_plan.csv")
    assert blocked["status"] == "BLOCKED", blocked
    assert not any(tmp_out.iterdir()), "Training BLOCKED tidak boleh menulis output"
    shutil.rmtree(tmp_out, ignore_errors=True)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    print("OK holdout plan: 25 blok uji, tanpa tumpang tindih, training tetap BLOCKED tanpa label")


def test_http_app():
    store, tmp, labels = new_workspace()
    server = make_server(store, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/") as r:
            html = r.read().decode("utf-8")
            assert r.status == 200 and "CoastWatch AI" in html and "aiCard" in html
        with urllib.request.urlopen(base + "/static/app.js") as r:
            js = r.read().decode("utf-8")
            assert r.status == 200 and "saveDecision" in js and "blindHint" in js
        with urllib.request.urlopen(base + "/api/health") as r:
            health = json.loads(r.read())
            assert health["status"] == "PASS"

        status, sample, _ = get_json(base, "/api/sample?point_id=1&year=2016")
        assert status == 200 and sample["blind"] is True and sample["ai"] is None
        assert sample["images"]["main_rgb"].startswith("api/crop?")
        assert sample["pair_url"].startswith("#p=")
        with urllib.request.urlopen(base + "/api/crop?point_id=1&year=2016&mode=rgb&size=main") as r:
            assert r.status == 200 and r.headers["Content-Type"] == "image/png"
            assert r.read().startswith(b"\x89PNG")

        status, saved = post_json(base, "/api/decision", {
            "point_id": 1, "year": 2016, "decision": "LAND", "confidence": "tinggi",
            "reviewer": "HTTP Reviewer", "notes": "via api"})
        assert status == 200 and saved["action"] == "CREATE"
        status, sample, _ = get_json(base, "/api/sample?point_id=1&year=2016")
        assert sample["blind"] is False and sample["ai"] is not None
        assert sample["human"]["decision"] == "LAND"
        expect_http_error(base, "/api/decision", {"point_id": 1, "year": 2016, "decision": "MAYBE",
                                                  "reviewer": "HTTP Reviewer"}, 400)
        expect_http_error(base, "/api/decision", {"point_id": 9999, "year": 2016, "decision": "LAND",
                                                  "reviewer": "HTTP Reviewer"}, 404)
        print("OK server HTTP: UI, API, blind review, simpan, validasi input")
    finally:
        server.shutdown()
        server.server_close()
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ref_prod_before = (PRODUCTION_LABELS / "reference_points.csv").read_bytes()
    ai_prod_before = (PRODUCTION_LABELS / "ai_label_recommendations.csv").read_bytes()
    test_health_and_blind_review()
    test_crop_and_marker_center()
    test_save_reveal_persistence_and_ai_integrity()
    test_conflict_protection()
    test_holdout_plan_split()
    test_http_app()
    assert (PRODUCTION_LABELS / "reference_points.csv").read_bytes() == ref_prod_before
    assert (PRODUCTION_LABELS / "ai_label_recommendations.csv").read_bytes() == ai_prod_before
    print("SEMUA TEST VERIFIKASI MANUSIA LULUS")
