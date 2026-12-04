"""Test integrasi Anggota 3: AI labeling, feature stack, split spasial, RF eksploratif, output raster.

Jalankan dari root repository:

    python tests/member3_test.py

CATATAN: test ini memakai label AI_PROVISIONAL yang sudah ada dan output eksploratif yang sudah
dihasilkan. Test tidak melatih model final dan tidak mengubah file output.
"""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import rasterio
from sklearn.ensemble import RandomForestClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ai_labeling as AI  # noqa: E402
from src import classification as CL  # noqa: E402
from src import config as C  # noqa: E402
from src import exploratory_rf as ER  # noqa: E402


def test_ai_recommendation_schema():
    assert AI.AI_RECOMMENDATIONS_CSV.exists(), "Jalankan `python -m src.ai_labeling build` dulu."
    df = pd.read_csv(AI.AI_RECOMMENDATIONS_CSV)
    assert len(df) == 400, f"Harus 400 baris (200 titik x 2 tahun), dapat {len(df)}"
    assert df.point_id.nunique() == 200
    assert not df.duplicated(["point_id", "year"]).any()
    assert set(df.year.unique()) == set(C.YEARS)
    assert set(df.recommended_class.unique()) <= {"Land", "Water", "Uncertain"}
    assert set(df.validation_status.unique()) <= {AI.AI_STATUS, AI.UNCERTAIN_STATUS}
    assert not (df.validation_status == "HUMAN_VERIFIED").any(), "AI tidak boleh mengklaim label manusia"
    assert not df.is_ground_truth.astype(bool).any()

    uncertain = df.recommended_class == "Uncertain"
    assert (df.loc[uncertain, "validation_status"] == AI.UNCERTAIN_STATUS).all()
    assert (df.loc[~uncertain, "validation_status"] == AI.AI_STATUS).all()
    assert df.loc[df.recommended_class == "Water", "recommended_label"].eq(1).all()
    assert df.loc[df.recommended_class == "Land", "recommended_label"].eq(0).all()
    assert df.loc[uncertain, "recommended_label"].isna().all()

    core = ["mndwi_med_5x5", "ndwi_med_5x5", "SR_B5_med5", "SR_B6_med5", "SR_B4_med5"]
    assert np.isfinite(df.loc[~uncertain, core].values).all(), "Fitur inti baris provisional harus finite"
    assert np.isfinite(df[["x", "y", "lon", "lat"]].values).all()

    val = AI.validate_ai_recommendations(df)
    assert val["status"] == "PASS", val["blocking_problems"]
    print(f"OK AI schema: {len(df)} baris, {df.point_id.nunique()} titik, 0 HUMAN_VERIFIED")


def test_feature_stack_and_sampling():
    expected = {2016: 109901, 2026: 107060}
    for year in C.YEARS:
        st, prof = CL.feature_stack(year)
        assert st.shape == (8, 333, 333), st.shape
        assert st.dtype == np.float32
        assert CL.FEATURES == ["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "SR_B7", "NDWI", "MNDWI"]
        all8 = np.all(np.isfinite(st), axis=0)
        assert int(all8.sum()) == expected[year], (year, int(all8.sum()))
        nan_masks = [np.isnan(st[i]) for i in range(8)]
        assert all(np.array_equal(nan_masks[0], m) for m in nan_masks[1:])
        assert not np.isinf(st).any()

        lab = pd.read_csv(CL.LABELS_CSV).head(5)
        X = CL.sample_features(st, prof["transform"], lab.x.values, lab.y.values)
        assert X.shape == (5, 8) and np.isfinite(X).all()
    print("OK feature stack: urutan 8 fitur, shape, masker NaN, dan sampling titik")


def test_spatial_split_and_training():
    df = ER.load_provisional_samples(variant="all_provisional")
    assert len(df) == 395
    assert list(df[CL.FEATURES].columns) == CL.FEATURES
    assert df.label.isin([0, 1]).all()

    tr, te, seed = CL.spatial_split(df)
    groups = CL.spatial_groups(df.x, df.y)
    assert not (set(np.unique(groups[tr])) & set(np.unique(groups[te]))), "Kebocoran blok spasial"
    assert df.label.iloc[tr].nunique() == 2 and df.label.iloc[te].nunique() == 2
    assert len(tr) + len(te) == len(df)

    rf = RandomForestClassifier(n_estimators=60, random_state=C.RANDOM_STATE,
                                class_weight="balanced", n_jobs=1)
    rf.fit(df[CL.FEATURES].iloc[tr], df.label.iloc[tr])
    prob = rf.predict_proba(df[CL.FEATURES].iloc[te])[:, list(rf.classes_).index(1)]
    pred = rf.predict(df[CL.FEATURES].iloc[te])
    m = ER.full_metrics(df.label.iloc[te], pred, prob)
    assert m["n"] == len(te)
    assert 0.0 <= m["accuracy"] <= 1.0 and 0.0 <= m["f1_macro"] <= 1.0
    assert np.asarray(m["confusion_matrix"]).shape == (2, 2)
    assert m["roc_auc_water"] is not None
    print(f"OK split spasial & RF: {len(tr)} train / {len(te)} test, seed={seed}, "
          f"{len(np.unique(groups[tr]))} vs {len(np.unique(groups[te]))} blok")


def test_saved_model_and_outputs():
    qa = ER.validate_outputs()
    assert qa["status"] == "PASS", qa["problems"]
    assert qa["n_pass"] == qa["n_checks"]

    model_path = ER.EXPLORATORY_MODEL / "random_forest.joblib"
    assert model_path.exists(), "Jalankan `python -m src.exploratory_rf all` dulu."
    model = joblib.load(model_path)
    assert model.n_features_in_ == 8
    assert list(model.feature_names_in_) == CL.FEATURES

    with rasterio.open(ER.EXPLORATORY_CLASSIFICATION / "rf_landwater_2016.tif") as s:
        arr = s.read(1)
        assert str(s.crs) == C.TARGET_CRS and s.nodata == 255
        assert s.width == 333 and s.height == 333
        assert set(np.unique(arr)).issubset({0, 1, 255})
    with rasterio.open(C.PREPROCESSED_DIR / "landsat_2016_valid_mask.tif") as s:
        valid = s.read(1).astype(bool)
    assert np.array_equal(arr != 255, valid)
    print(f"OK output raster & model: QA {qa['n_pass']}/{qa['n_checks']} pass, "
          f"model 8 fitur, NoData sesuai valid mask")


def test_reproducibility():
    df = ER.load_provisional_samples(variant="all_provisional")
    tr1, te1, seed1 = CL.spatial_split(df)
    tr2, te2, seed2 = CL.spatial_split(df)
    assert seed1 == seed2
    assert np.array_equal(tr1, tr2) and np.array_equal(te1, te2)

    X, y = df[CL.FEATURES].iloc[tr1], df.label.iloc[tr1]
    Xte = df[CL.FEATURES].iloc[te1]
    a = RandomForestClassifier(n_estimators=60, random_state=C.RANDOM_STATE,
                               class_weight="balanced", n_jobs=1).fit(X, y)
    b = RandomForestClassifier(n_estimators=60, random_state=C.RANDOM_STATE,
                               class_weight="balanced", n_jobs=1).fit(X, y)
    assert np.array_equal(a.predict(Xte), b.predict(Xte))
    assert np.allclose(a.predict_proba(Xte), b.predict_proba(Xte))
    print(f"OK reproducibility: split seed={seed1} identik, dua model prediksi identik")


if __name__ == "__main__":
    test_ai_recommendation_schema()
    test_feature_stack_and_sampling()
    test_spatial_split_and_training()
    test_saved_model_and_outputs()
    test_reproducibility()
    print("SEMUA TEST ANGGOTA 3 LULUS")
