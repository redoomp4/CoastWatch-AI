"""Sinkronisasi idempoten database human_verification.sqlite dari CSV label 3 anggota.

Menyamakan tabel `decisions` dan `applied_labels` di `dataset/labels/human_verification.sqlite`
dengan seluruh 400 baris keputusan pada `dataset/labels/human_verification.csv` dan
`dataset/labels/reference_points.csv`, tanpa mengubah `reference_points.csv`.

Jalankan:
    .venv\\Scripts\\python.exe tools\\sync_sqlite_from_csv.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config as C
from src.verification_app import VerificationStore, utc_now


def _clean_str(val: object, default: str = "") -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return default
    s = str(val).strip()
    return default if s.lower() == "nan" else s


def _clean_int(val: object) -> int | None:
    if val is None or pd.isna(val):
        return None
    return int(float(val))


def main() -> None:
    labels_dir = C.LABELS_DIR
    hv_csv = labels_dir / "human_verification.csv"
    ref_csv = labels_dir / "reference_points.csv"
    ai_csv = labels_dir / "ai_label_recommendations.csv"

    hv = pd.read_csv(hv_csv)
    ref = pd.read_csv(ref_csv).set_index("point_id")
    ai = pd.read_csv(ai_csv)
    ai_by_key = {(int(r["point_id"]), int(r["year"])): r for _, r in ai.iterrows()}

    if len(hv) != 400:
        raise ValueError(f"human_verification.csv harus 400 baris; ditemukan {len(hv)}")

    store = VerificationStore(labels_dir=labels_dir)
    now = utc_now()
    upgraded_from_ref: list[tuple[int, int, int]] = []

    try:
        with store._lock:
            with store.conn:
                store.conn.execute("DELETE FROM applied_labels")

                for _, r in hv.iterrows():
                    pid = int(r["point_id"])
                    yr = int(r["year"])
                    ai_row = ai_by_key[(pid, yr)]

                    human_label = _clean_int(r.get("human_label"))
                    reviewer = _clean_str(r.get("human_labeler"), "Unknown")
                    confidence = _clean_str(r.get("human_confidence"), "")
                    notes = _clean_str(r.get("human_notes"), "")
                    first_at = _clean_str(r.get("first_decision_at")) or _clean_str(r.get("verified_at")) or now
                    updated_at = _clean_str(r.get("updated_at")) or _clean_str(r.get("verified_at")) or first_at
                    rev_count = _clean_int(r.get("revision_count"))
                    if rev_count is None:
                        rev_count = 0

                    # Sinkronkan baris yang UNCERTAIN di human_verification.csv tetapi sudah punya
                    # label valid (0/1) di reference_points.csv (mis. #71 & #88 tahun 2016 oleh Alisha).
                    ref_label = _clean_int(ref.loc[pid, f"label_{yr}"])
                    if human_label is None and ref_label in (0, 1):
                        human_label = ref_label
                        if 68 <= pid <= 134:
                            reviewer = "Alisha"
                        confidence = "tinggi"
                        updated_at = now
                        upgraded_from_ref.append((pid, yr, human_label))

                    if human_label == 0:
                        decision = "LAND"
                        status = "HUMAN_VERIFIED"
                    elif human_label == 1:
                        decision = "WATER"
                        status = "HUMAN_VERIFIED"
                    else:
                        human_label = None
                        decision = "UNCERTAIN"
                        status = "UNCERTAIN"

                    ai_class = _clean_str(ai_row.get("recommended_class"))
                    ai_conf = _clean_str(ai_row.get("confidence"))
                    ai_reason = _clean_str(ai_row.get("reason"))

                    store.conn.execute(
                        """
                        INSERT OR REPLACE INTO decisions (
                            point_id, year, decision, human_label, confidence, reviewer, notes,
                            status, first_decision_at, updated_at,
                            ai_class_at_first_review, ai_confidence_at_first_review,
                            ai_reason_at_first_review, revision_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            pid,
                            yr,
                            decision,
                            human_label,
                            confidence,
                            reviewer,
                            notes,
                            status,
                            first_at,
                            updated_at,
                            ai_class,
                            ai_conf,
                            ai_reason,
                            rev_count,
                        ),
                    )

                    if human_label in (0, 1):
                        store.conn.execute(
                            """
                            INSERT OR REPLACE INTO applied_labels (point_id, year, label, applied_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (pid, yr, human_label, updated_at),
                        )

            store.export_human_csv()
            store.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

        progress = store.progress()
        print("SYNC_OK")
        print("upgraded_from_reference_points:", upgraded_from_ref)
        print("progress:", progress)
    finally:
        store.close()


if __name__ == "__main__":
    main()
