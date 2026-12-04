"""Rencana pengambilan sampel verifikasi manusia untuk label daratan/perairan.

Modul ini hanya membuat *rencana* dan metadata. Tidak ada label manusia yang diisi.
Target minimum yang dihasilkan saat ini 246 baris point-year:
- 106 baris uji independen di 25 blok spasial 1 km (semua baris di blok uji);
- 140 baris latih, dengan semua kelas daratan/Uncertain dan pengisian air terstratifikasi.

Target yang disarankan tetap 400 baris (seluruh titik x dua tahun), karena kelas
daratan langka. Rencana ini deterministic (seed 42) dan dapat diperiksa ulang.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .classification import spatial_groups

PLAN_CSV = C.LABELS_DIR / "verification_plan.csv"
PLAN_SUMMARY_JSON = C.LABELS_DIR / "verification_plan_summary.json"
AI_CSV = C.LABELS_DIR / "ai_label_recommendations.csv"
QUEUE_CSV = C.LABELS_DIR / "ai_label_review_queue.csv"
REFERENCE_CSV = C.LABELS_DIR / "reference_points.csv"

SEED = 42
TEST_FRACTION = 0.30
TARGET_TRAIN_MIN = 140
TARGET_TEST_MIN = 100
TARGET_MIN = TARGET_TRAIN_MIN + TARGET_TEST_MIN
TARGET_RECOMMENDED = 400
PHASE_ORDER = {
    "P1 - Wajib: Uncertain/perubahan mencurigakan": 1,
    "P2 - Tes independen": 2,
    "P3 - Latih minimum": 3,
    "P4 - Opsional tambahan": 4,
}
CLASS_ORDER = {"Uncertain": 0, "Land": 1, "Water": 2}
CONF_ORDER = {"Uncertain": 0, "Low": 0, "Medium": 1, "High": 2}


def load_inputs(labels_dir: Path = C.LABELS_DIR) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ai = pd.read_csv(labels_dir / "ai_label_recommendations.csv")
    queue = pd.read_csv(labels_dir / "ai_label_review_queue.csv")
    ref = pd.read_csv(labels_dir / "reference_points.csv")
    return ai, queue, ref


def _block_table(ai: pd.DataFrame) -> pd.DataFrame:
    df = ai.copy()
    df["block_1km"] = spatial_groups(df.x, df.y)
    b = df.groupby("block_1km").agg(
        n_rows=("point_id", "size"),
        n_points=("point_id", "nunique"),
        n_land=("recommended_class", lambda s: int((s == "Land").sum())),
        n_water=("recommended_class", lambda s: int((s == "Water").sum())),
        n_uncertain=("recommended_class", lambda s: int((s == "Uncertain").sum())),
        mean_x=("x", "mean"),
        mean_y=("y", "mean"),
    ).reset_index()
    # Kuadran 5 km dari batas AOI; dipakai hanya untuk memastikan sebaran uji.
    xmin, ymin = df.x.min(), df.y.min()
    b["quadrant"] = (
        ((b.mean_x - xmin) // 5000).astype(int).astype(str)
        + "_"
        + ((b.mean_y - ymin) // 5000).astype(int).astype(str)
    )
    return b


def select_test_blocks(ai: pd.DataFrame, seed: int = SEED, test_fraction: float = TEST_FRACTION,
                       max_draws: int = 20000) -> tuple[list[int], dict]:
    """Pilih blok uji 1 km secara deterministic.

    Syarat: sekitar 30% blok, minimal 4 blok per kuadran yang terisi, cukup daratan
    (>= 18 baris) dan air (>= 65 baris), serta minimal satu Uncertain bila tersedia.
    Bila tidak ada kombinasi yang memenuhi, syarat dilonggarkan bertahap dan
    alasannya dicatat.
    """
    b = _block_table(ai)
    n_blocks = len(b)
    n_test = int(n_blocks * test_fraction)
    n_test = max(4, min(n_test, n_blocks - 4))
    all_blocks = b.block_1km.to_numpy()
    total_land = int(b.n_land.sum())
    total_water = int(b.n_water.sum())
    total_unc = int(b.n_uncertain.sum())

    def evaluate(sel: np.ndarray) -> tuple[bool, float, dict]:
        s = b[b.block_1km.isin(sel)]
        q = s.quadrant.value_counts()
        min_per_quad = max(3, n_test // max(1, len(q)))
        ok = (
            s.n_land.sum() >= min(18, max(1, total_land // 4))
            and s.n_water.sum() >= min(65, max(1, total_water // 5))
            and (total_unc == 0 or s.n_uncertain.sum() >= 1)
            and len(q) >= 2
            and int(q.min()) >= min_per_quad
        )
        # Target komposisi: ~30% daratan dan ~24% air dari total baris.
        score = abs(s.n_land.sum() - 0.30 * total_land) + 0.2 * abs(s.n_water.sum() - 0.24 * total_water)
        return ok, score, {
            "n_test_blocks": int(len(sel)),
            "n_test_rows": int(s.n_rows.sum()),
            "n_test_points": int(s.n_points.sum()),
            "n_test_land": int(s.n_land.sum()),
            "n_test_water": int(s.n_water.sum()),
            "n_test_uncertain": int(s.n_uncertain.sum()),
            "quadrants": {str(k): int(v) for k, v in q.items()},
            "min_blocks_per_quadrant": int(min_per_quad),
        }

    rng = np.random.default_rng(seed)
    best = None
    relaxations = []
    for attempt in range(max_draws):
        sel = rng.choice(all_blocks, n_test, replace=False)
        ok, score, info = evaluate(sel)
        if ok and (best is None or score < best[0]):
            best = (score, sel.copy(), info)
    if best is None:
        # Longgarkan syarat sebaran kuadran, lalu syarat jumlah kelas.
        for relax in range(3):
            relaxations.append(relax)
            rng = np.random.default_rng(seed + 1000 + relax)
            for attempt in range(max_draws // 2):
                sel = rng.choice(all_blocks, n_test, replace=False)
                ok, score, info = evaluate(sel)
                if relax >= 1:
                    ok = bool(info["n_test_land"] >= 12 and info["n_test_water"] >= 50)
                if relax >= 2:
                    ok = bool(info["n_test_land"] >= 5 and info["n_test_water"] >= 20)
                if ok and (best is None or score < best[0]):
                    best = (score, sel.copy(), info)
            if best is not None:
                break
    if best is None:
        raise RuntimeError("Tidak dapat memilih blok uji yang memenuhi syarat. Periksa data AI.")

    _, sel, info = best
    info.update({
        "seed": seed,
        "test_fraction_requested": test_fraction,
        "relaxations": relaxations,
        "note": "Blok uji dipilih sebelum label manusia; semua baris di blok uji menjadi holdout independen.",
    })
    return sorted(int(v) for v in sel), info


def _stratified_water_fill(candidates: pd.DataFrame, n_fill: int, already_selected: pd.DataFrame,
                           seed: int = SEED) -> pd.DataFrame:
    """Pilih baris air tambahan secara terstratifikasi (tahun x confidence) dan sebaran blok."""
    if n_fill <= 0 or candidates.empty:
        return candidates.iloc[0:0].copy()
    cand = candidates.copy()
    if "block_1km" not in cand:
        cand["block_1km"] = spatial_groups(cand.x, cand.y)
    # Alokasi proporsional dengan metode largest remainder.
    groups = cand.groupby(["year", "confidence"]).size()
    total = int(groups.sum())
    raw = groups / total * n_fill
    alloc = np.floor(raw).astype(int)
    remainder = n_fill - int(alloc.sum())
    if remainder > 0:
        order = (raw - alloc).sort_values(ascending=False).index[:remainder]
        for key in order:
            alloc.loc[key] += 1
    selected_counts = already_selected.block_1km.value_counts().to_dict() if len(already_selected) else {}
    picks = []
    for (year, conf), need in alloc.items():
        if need <= 0:
            continue
        g = cand[(cand.year == year) & (cand.confidence == conf)].copy()
        g["_existing"] = g.block_1km.map(selected_counts).fillna(0).astype(int)
        g["_tie"] = np.random.default_rng(seed + int(year) + len(conf)).permutation(len(g))
        g = g.sort_values(["_existing", "_tie", "point_id", "year"])
        take = g.head(int(need)).copy()
        picks.append(take)
        for b in take.block_1km:
            selected_counts[b] = selected_counts.get(b, 0) + 1
    if not picks:
        return cand.iloc[0:0].copy()
    out = pd.concat(picks, ignore_index=True)
    # Bila ada kekurangan karena strata habis, ambil sisa dari semua kandidat.
    missing = n_fill - len(out)
    if missing > 0:
        remaining = cand[~cand.set_index(["point_id", "year"]).index.isin(
            out.set_index(["point_id", "year"]).index)]
        remaining = remaining.sort_values(["point_id", "year"]).head(missing)
        out = pd.concat([out, remaining], ignore_index=True)
    return out.drop(columns=[c for c in ["_existing", "_tie"] if c in out.columns])


def build_plan(ai: pd.DataFrame | None = None, queue: pd.DataFrame | None = None,
               seed: int = SEED) -> tuple[pd.DataFrame, dict]:
    if ai is None or queue is None:
        ai, queue, _ = load_inputs()
    ai = ai.copy()
    ai["block_1km"] = spatial_groups(ai.x, ai.y)
    test_blocks, test_info = select_test_blocks(ai, seed=seed)
    ai["split_role"] = np.where(ai.block_1km.isin(test_blocks), "TEST", "TRAIN")
    queue_keys = set(zip(queue.point_id.astype(int), queue.year.astype(int)))
    ai["in_review_queue"] = [(int(p), int(y)) in queue_keys for p, y in zip(ai.point_id, ai.year)]

    train = ai[ai.split_role == "TRAIN"].copy()
    mandatory_mask = (
        train.recommended_class.isin(["Land", "Uncertain"])
        | train.temporal_consistency.isin(["change", "change_suspicious"])
        | train.in_review_queue
        | train.review_priority.eq("P1")
    )
    mandatory = train[mandatory_mask].copy()
    water_pool = train[(~mandatory_mask) & (train.recommended_class == "Water")].copy()
    fill_n = max(0, TARGET_TRAIN_MIN - len(mandatory))
    fill = _stratified_water_fill(water_pool, fill_n, pd.concat([ai[ai.split_role == "TEST"], mandatory]), seed=seed)
    selected_train = pd.concat([mandatory, fill], ignore_index=True).drop_duplicates(["point_id", "year"])
    # Bila mandatory melebihi target, target train mengikuti jumlah mandatory.
    target_train = max(TARGET_TRAIN_MIN, len(selected_train))
    selected_keys = set(zip(selected_train.point_id.astype(int), selected_train.year.astype(int)))
    test_keys = set(zip(ai.loc[ai.split_role == "TEST", "point_id"].astype(int),
                        ai.loc[ai.split_role == "TEST", "year"].astype(int)))
    ai["selected_minimum"] = [
        (int(p), int(y)) in selected_keys or (int(p), int(y)) in test_keys
        for p, y in zip(ai.point_id, ai.year)
    ]

    # Fase kerja: dahulukan hal yang paling berisiko, lalu holdout uji, lalu latih.
    def phase(row) -> str:
        if (row.recommended_class == "Uncertain"
                or row.review_priority == "P1"
                or row.temporal_consistency == "change_suspicious"):
            return "P1 - Wajib: Uncertain/perubahan mencurigakan"
        if row.split_role == "TEST":
            return "P2 - Tes independen"
        if row.selected_minimum:
            return "P3 - Latih minimum"
        return "P4 - Opsional tambahan"

    ai["phase"] = ai.apply(phase, axis=1)
    ai["phase_order"] = ai.phase.map(PHASE_ORDER).astype(int)
    ai["class_order"] = ai.recommended_class.map(CLASS_ORDER).fillna(9).astype(int)
    ai["confidence_order"] = ai.confidence.map(CONF_ORDER).fillna(9).astype(int)
    ai = ai.sort_values(["phase_order", "class_order", "confidence_order", "point_id", "year"])
    ai["priority_rank"] = np.arange(1, len(ai) + 1)

    reasons = []
    for _, r in ai.iterrows():
        parts = []
        if r.recommended_class == "Uncertain":
            parts.append("AI Uncertain")
        if r.recommended_class == "Land":
            parts.append("kelas daratan langka")
        if r.review_priority == "P1":
            parts.append("antrean P1")
        if r.in_review_queue:
            parts.append("antrean review")
        if r.temporal_consistency in ("change", "change_suspicious"):
            parts.append("perubahan antar-tahun")
        if r.split_role == "TEST":
            parts.append("holdout uji independen")
        elif r.selected_minimum:
            parts.append("target latih minimum")
        else:
            parts.append("opsional")
        reasons.append("; ".join(parts))
    ai["selection_reason"] = reasons

    cols = ["priority_rank", "point_id", "year", "strata", "x", "y", "lon", "lat",
            "block_1km", "split_role", "phase", "selected_minimum", "recommended_class",
            "confidence", "review_priority", "temporal_consistency", "in_review_queue",
            "selection_reason"]
    plan = ai[cols].copy()
    plan["selected_minimum"] = plan.selected_minimum.astype(bool)
    plan["in_review_queue"] = plan.in_review_queue.astype(bool)

    test_rows = plan[plan.split_role == "TEST"]
    train_rows = plan[plan.split_role == "TRAIN"]
    summary = {
        "status": "DONE",
        "seed": seed,
        "targets": {
            "minimum_total": int(len(plan[plan.selected_minimum])),
            "minimum_train": int(len(train_rows[train_rows.selected_minimum])),
            "minimum_test": int(len(test_rows)),
            "recommended_total": int(len(plan)),
            "target_train_planned": int(target_train),
            "target_test_planned": int(TARGET_TEST_MIN),
        },
        "test_design": test_info,
        "composition_minimum": {
            "train": train_rows[train_rows.selected_minimum].recommended_class.value_counts().to_dict(),
            "test": test_rows.recommended_class.value_counts().to_dict(),
            "all_selected": plan[plan.selected_minimum].recommended_class.value_counts().to_dict(),
        },
        "composition_recommended": {
            "train": train_rows.recommended_class.value_counts().to_dict(),
            "test": test_rows.recommended_class.value_counts().to_dict(),
            "all": plan.recommended_class.value_counts().to_dict(),
        },
        "phase_counts": plan.phase.value_counts().to_dict(),
        "queue_rows": int(plan.in_review_queue.sum()),
        "queue_note": "Antrean 78 baris tidak representatif: hanya Low/Uncertain dan 2 High; rencana ini menambah Medium/High dan sebaran blok.",
        "note": ("Rencana hanya menentukan urutan/sampel. Label tetap harus dibuat manusia. "
                 "Holdout uji adalah 25 blok 1 km; jangan memakai blok yang sama untuk latih."),
    }
    return plan, summary


def write_plan(plan: pd.DataFrame, summary: dict, out_csv: Path = PLAN_CSV,
               out_json: Path = PLAN_SUMMARY_JSON, force: bool = False) -> None:
    if out_csv.exists() and not force:
        raise FileExistsError(f"{out_csv} sudah ada. Gunakan force=True hanya bila ingin mengganti rencana.")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    plan.to_csv(out_csv, index=False)
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


def load_plan(path: Path = PLAN_CSV) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Rencana verifikasi belum ada: {path}. Jalankan python -m src.verification_plan")
    plan = pd.read_csv(path)
    required = {"point_id", "year", "split_role", "selected_minimum", "priority_rank"}
    missing = required - set(plan.columns)
    if missing:
        raise ValueError(f"Kolom rencana tidak lengkap: {sorted(missing)}")
    return plan.sort_values("priority_rank").reset_index(drop=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Buat rencana sampel verifikasi manusia.")
    p.add_argument("--force", action="store_true", help="Ganti rencana yang sudah ada (hati-hati).")
    args = p.parse_args(argv)
    ai, queue, _ = load_inputs()
    plan, summary = build_plan(ai, queue)
    write_plan(plan, summary, force=args.force)
    print(f"Rencana ditulis: {PLAN_CSV}")
    print(json.dumps(summary["targets"], indent=2))
    print("Komposisi minimum:", json.dumps(summary["composition_minimum"], indent=2, default=str))
    print("Blok uji:", summary["test_design"]["n_test_blocks"], "| baris uji:", summary["test_design"]["n_test_rows"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
