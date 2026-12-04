"""Aplikasi verifikasi manusia label daratan/perairan CoastWatch AI.

Aplikasi lokal berbasis browser (tanpa framework tambahan) untuk memeriksa 400 baris
point-year, menampilkan crop citra Landsat asli, mencatat keputusan manusia, dan
menyimpan progres secara persisten.

Prinsip integritas:
- Rekomendasi AI tidak ditampilkan sampai keputusan pertama manusia disimpan.
- AI_PROVISIONAL tidak pernah otomatis menjadi HUMAN_VERIFIED.
- File rekomendasi AI tidak diubah.
- `reference_points.csv` hanya diisi dari keputusan manusia, dengan backup.
- Tidak ada model final yang dilatih oleh aplikasi ini.

Jalankan:
    python -m src.verification_app
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sqlite3
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio
from PIL import Image
from rasterio.windows import Window

from . import config as C
from .verification_plan import load_plan

APP_VERSION = "1.0.0"
STATIC_DIR = Path(__file__).resolve().parent / "verification_ui"

DECISIONS = {"LAND": 0, "WATER": 1, "UNCERTAIN": None}
CONFIDENCE_VALUES = {"", "tinggi", "sedang", "rendah"}
PHASE_GROUPS = {
    "P1 - Wajib: Uncertain/perubahan mencurigakan": ("A", "Periksa lebih dulu"),
    "P2 - Tes independen": ("B", "Uji independen"),
    "P3 - Latih minimum": ("C", "Latih minimum"),
    "P4 - Opsional tambahan": ("D", "Tambahan"),
}
MODE_LABELS = {"rgb": "true color", "falsecolor": "false color", "ndwi": "NDWI", "mndwi": "MNDWI"}


# --------------------------------------------------------------------------- helpers
def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    return value


def _safe_float(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None


def _safe_int(value: Any) -> int | None:
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _phase_group(phase: str) -> tuple[str, str]:
    return PHASE_GROUPS.get(str(phase), ("?", "Lainnya"))


def _atomic_write_csv(df: pd.DataFrame, path: Path, na_rep: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}")
    df.to_csv(tmp, index=False, na_rep=na_rep)
    os.replace(tmp, path)


class VerificationStore:
    """Sumber kebenaran untuk keputusan manusia, terpisah dari rekomendasi AI."""

    def __init__(self, labels_dir: Path = C.LABELS_DIR, db_path: Path | None = None,
                 export_csv: Path | None = None, outputs_dir: Path = C.OUTPUTS_DIR,
                 preprocessed_dir: Path | None = None, indices_dir: Path | None = None,
                 metadata_csv: Path | None = None, plan_csv: Path | None = None,
                 static_dir: Path = STATIC_DIR):
        self.labels_dir = Path(labels_dir)
        self.db_path = Path(db_path) if db_path else self.labels_dir / "human_verification.sqlite"
        self.export_csv = Path(export_csv) if export_csv else self.labels_dir / "human_verification.csv"
        self.outputs_dir = Path(outputs_dir)
        self.preprocessed_dir = Path(preprocessed_dir) if preprocessed_dir else self.outputs_dir / "preprocessed"
        self.indices_dir = Path(indices_dir) if indices_dir else self.outputs_dir / "indices"
        self.metadata_csv = Path(metadata_csv) if metadata_csv else C.METADATA_CSV
        self.plan_csv = Path(plan_csv) if plan_csv else self.labels_dir / "verification_plan.csv"
        self.static_dir = Path(static_dir)
        self.backup_dir = self.labels_dir / "backups"
        self.ai_csv = self.labels_dir / "ai_label_recommendations.csv"
        self.queue_csv = self.labels_dir / "ai_label_review_queue.csv"
        self.reference_csv = self.labels_dir / "reference_points.csv"
        self.template_csv = self.labels_dir / "human_verification_template.csv"
        self.plan_summary_csv = self.labels_dir / "verification_plan_summary.json"
        self._lock = threading.RLock()
        self._ref_backup_done = False
        self._scene_stats: dict[tuple[int, str], dict[str, Any]] = {}
        self._raster_lock = threading.RLock()
        self._init_files()
        self._load_data()
        self._init_db()

    # ------------------------------------------------------------------ setup
    def _init_files(self) -> None:
        self.labels_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        if not self.plan_csv.exists():
            raise FileNotFoundError(
                f"Rencana verifikasi belum ada: {self.plan_csv}. Jalankan: python -m src.verification_plan"
            )

    def _load_data(self) -> None:
        self.ai = pd.read_csv(self.ai_csv)
        self.queue = pd.read_csv(self.queue_csv) if self.queue_csv.exists() else pd.DataFrame()
        self.ref = pd.read_csv(self.reference_csv)
        self.plan = load_plan(self.plan_csv)
        self.metadata = pd.read_csv(self.metadata_csv) if self.metadata_csv.exists() else pd.DataFrame()

        for name, df, cols in [
            ("AI", self.ai, {"point_id", "year", "x", "y", "recommended_class", "confidence"}),
            ("reference", self.ref, {"point_id", "x", "y", "label_2016", "label_2026"}),
            ("plan", self.plan, {"point_id", "year", "split_role", "selected_minimum", "priority_rank"}),
        ]:
            missing = cols - set(df.columns)
            if missing:
                raise ValueError(f"Kolom {name} tidak lengkap: {sorted(missing)}")
        if len(self.ai) != 400:
            raise ValueError(f"Rekomendasi AI harus 400 baris; ditemukan {len(self.ai)}.")
        if len(self.plan) != 400:
            raise ValueError(f"Rencana verifikasi harus 400 baris; ditemukan {len(self.plan)}.")
        if len(self.ref) != 200 or self.ref.point_id.duplicated().any():
            raise ValueError(f"reference_points.csv harus 200 baris dengan point_id unik; ditemukan {len(self.ref)}.")
        if self.ai.duplicated(["point_id", "year"]).any():
            raise ValueError("Rekomendasi AI memiliki duplikat (point_id, year).")
        if self.plan.duplicated(["point_id", "year"]).any():
            raise ValueError("Rencana verifikasi memiliki duplikat (point_id, year).")
        if not set(self.plan.split_role.astype(str)) <= {"TRAIN", "TEST"}:
            raise ValueError("split_role rencana harus TRAIN atau TEST.")
        if set(zip(self.ai.point_id.astype(int), self.ai.year.astype(int))) != set(
                zip(self.plan.point_id.astype(int), self.plan.year.astype(int))):
            raise ValueError("Kunci rencana dan rekomendasi AI tidak identik.")

        self.ai_by_key = {(int(r.point_id), int(r.year)): r for _, r in self.ai.iterrows()}
        self.plan_by_key = {(int(r.point_id), int(r.year)): r for _, r in self.plan.iterrows()}
        self.ref_by_id = {int(r.point_id): r for _, r in self.ref.iterrows()}
        self.plan_summary = {}
        if self.plan_summary_csv.exists():
            try:
                self.plan_summary = json.loads(self.plan_summary_csv.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.plan_summary = {}
        self.scenes = {}
        if not self.metadata.empty:
            for _, r in self.metadata.iterrows():
                self.scenes[int(r.year)] = {
                    "date": str(r.get("date_acquired", "")),
                    "time_utc": str(r.get("scene_center_time_utc", "")),
                    "sensor": str(r.get("sensor", "LANDSAT_8")),
                    "product_id": str(r.get("product_id", "")),
                    "cloud_cover_pct": _safe_float(r.get("cloud_cover_scene_pct")),
                    "tide_condition": str(r.get("tide_condition", "")),
                }

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS decisions (
                    point_id INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    decision TEXT NOT NULL,
                    human_label INTEGER,
                    confidence TEXT NOT NULL DEFAULT '',
                    reviewer TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    first_decision_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    ai_class_at_first_review TEXT,
                    ai_confidence_at_first_review TEXT,
                    ai_reason_at_first_review TEXT,
                    revision_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (point_id, year)
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS revisions (
                    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    point_id INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    saved_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    decision TEXT,
                    human_label INTEGER,
                    confidence TEXT,
                    reviewer TEXT,
                    notes TEXT,
                    previous_decision TEXT,
                    previous_human_label INTEGER,
                    previous_confidence TEXT,
                    previous_reviewer TEXT,
                    previous_notes TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS applied_labels (
                    point_id INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    label INTEGER NOT NULL,
                    applied_at TEXT NOT NULL,
                    PRIMARY KEY (point_id, year)
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)

    def close(self) -> None:
        with self._lock:
            try:
                self.conn.close()
            except sqlite3.Error:
                pass

    # ------------------------------------------------------------------ records
    def _decision_row(self, point_id: int, year: int) -> sqlite3.Row | None:
        cur = self.conn.execute("SELECT * FROM decisions WHERE point_id=? AND year=?", (point_id, year))
        return cur.fetchone()

    def _all_decisions(self) -> dict[tuple[int, int], sqlite3.Row]:
        cur = self.conn.execute("SELECT * FROM decisions")
        return {(int(r["point_id"]), int(r["year"])): r for r in cur.fetchall()}

    def _validate_key(self, point_id: int, year: int) -> tuple[int, int]:
        key = (int(point_id), int(year))
        if key not in self.ai_by_key:
            raise KeyError(f"Titik {point_id} tahun {year} tidak ada dalam data 400 baris.")
        return key

    def save_decision(self, point_id: int, year: int, decision: str, reviewer: str,
                      confidence: str = "", notes: str = "") -> dict:
        point_id, year = self._validate_key(point_id, year)
        decision = str(decision).strip().upper()
        if decision not in DECISIONS:
            raise ValueError("Keputusan harus LAND, WATER, atau UNCERTAIN.")
        reviewer = str(reviewer or "").strip()
        if not reviewer:
            raise ValueError("Nama pemeriksa wajib diisi agar label dapat ditelusuri.")
        if len(reviewer) > 80:
            raise ValueError("Nama pemeriksa terlalu panjang (maksimal 80 karakter).")
        confidence = str(confidence or "").strip().lower()
        if confidence not in CONFIDENCE_VALUES:
            raise ValueError("Confidence harus tinggi, sedang, rendah, atau kosong.")
        notes = str(notes or "").strip()
        if len(notes) > 2000:
            raise ValueError("Catatan terlalu panjang (maksimal 2000 karakter).")
        human_label = DECISIONS[decision]
        status = "HUMAN_VERIFIED" if human_label is not None else "UNCERTAIN"
        now = utc_now()
        ai = self.ai_by_key[(point_id, year)]
        with self._lock, self.conn:
            existing = self._decision_row(point_id, year)
            if existing is None:
                self.conn.execute("""
                    INSERT INTO decisions (point_id, year, decision, human_label, confidence, reviewer, notes,
                        status, first_decision_at, updated_at, ai_class_at_first_review,
                        ai_confidence_at_first_review, ai_reason_at_first_review, revision_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """, (point_id, year, decision, human_label, confidence, reviewer, notes, status,
                      now, now, str(ai.recommended_class), str(ai.confidence), str(ai.reason)))
                self.conn.execute("""
                    INSERT INTO revisions (point_id, year, saved_at, action, decision, human_label,
                        confidence, reviewer, notes)
                    VALUES (?, ?, ?, 'CREATE', ?, ?, ?, ?, ?)
                """, (point_id, year, now, decision, human_label, confidence, reviewer, notes))
                action = "CREATE"
            else:
                self.conn.execute("""
                    UPDATE decisions SET decision=?, human_label=?, confidence=?, reviewer=?, notes=?,
                        status=?, updated_at=?, revision_count=revision_count+1
                    WHERE point_id=? AND year=?
                """, (decision, human_label, confidence, reviewer, notes, status, now, point_id, year))
                self.conn.execute("""
                    INSERT INTO revisions (point_id, year, saved_at, action, decision, human_label,
                        confidence, reviewer, notes, previous_decision, previous_human_label,
                        previous_confidence, previous_reviewer, previous_notes)
                    VALUES (?, ?, ?, 'UPDATE', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (point_id, year, now, decision, human_label, confidence, reviewer, notes,
                      existing["decision"], existing["human_label"], existing["confidence"],
                      existing["reviewer"], existing["notes"]))
                action = "UPDATE"
        try:
            sync = self.export_and_sync()
        except Exception as exc:  # noqa: BLE001 - keputusan sudah tersimpan; laporkan masalah ekspor
            sync = {"written": 0, "cleared": 0, "conflicts": [], "error": str(exc),
                    "note": "Keputusan tersimpan di database, tetapi ekspor/sinkronisasi CSV gagal."}
        return {"status": "OK", "action": action, "saved_at": now, "sample": self.get_sample(point_id, year),
                "progress": self.progress(), "sync": sync}

    # ------------------------------------------------------------------ export & sync
    def export_human_csv(self) -> Path:
        decisions = self._all_decisions()
        rows = []
        for _, ai in self.ai.iterrows():
            key = (int(ai.point_id), int(ai.year))
            d = decisions.get(key)
            ai_label = _safe_int(ai.recommended_label)
            human_label = _safe_int(d["human_label"]) if d is not None else None
            if d is None:
                review_decision, apply_decision, human_status = "", "", ""
            elif human_label is None:
                review_decision, apply_decision, human_status = "UNCERTAIN", "UNCERTAIN", "UNCERTAIN"
            else:
                review_decision = "LAND" if human_label == 0 else "WATER"
                if ai_label is None:
                    apply_decision = "CORRECT"
                elif human_label == ai_label:
                    apply_decision = "ACCEPT"
                else:
                    apply_decision = "CORRECT"
                human_status = "HUMAN_VERIFIED"
            rows.append({
                "point_id": int(ai.point_id), "year": int(ai.year), "strata": ai.strata,
                "x": ai.x, "y": ai.y, "lon": ai.lon, "lat": ai.lat,
                "ai_class": ai.recommended_class, "ai_confidence": ai.confidence,
                "ai_label": ai_label, "ai_reason": ai.reason,
                "ai_uncertainty_notes": ai.uncertainty_notes,
                "review_priority": ai.review_priority,
                "review_decision": review_decision,
                "human_label": human_label,
                "human_confidence": d["confidence"] if d is not None else "",
                "human_labeler": d["reviewer"] if d is not None else "",
                "human_notes": d["notes"] if d is not None else "",
                "decision": apply_decision,
                "verified_at": d["updated_at"] if d is not None else "",
                "status": human_status,
                "revision_count": int(d["revision_count"]) if d is not None else 0,
                "first_decision_at": d["first_decision_at"] if d is not None else "",
                "updated_at": d["updated_at"] if d is not None else "",
            })
        df = pd.DataFrame(rows)
        _atomic_write_csv(df, self.export_csv)
        return self.export_csv

    def _backup_reference(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = self.backup_dir / f"reference_points_before_verification_{stamp}.csv"
        path.write_bytes(self.reference_csv.read_bytes())
        latest = self.backup_dir / "reference_points_latest_backup.csv"
        latest.write_bytes(self.reference_csv.read_bytes())
        self._ref_backup_done = True
        return path

    def sync_reference_points(self) -> dict:
        with self._lock:
            if not self.reference_csv.exists():
                raise FileNotFoundError(f"File label referensi tidak ada: {self.reference_csv}")
            if not self._ref_backup_done:
                self._backup_reference()
            ref = pd.read_csv(self.reference_csv)
            if len(ref) != 200 or ref.point_id.duplicated().any():
                raise ValueError("reference_points.csv harus 200 baris dengan point_id unik; sinkronisasi dibatalkan.")
            for col in ["labeler", "confidence", "notes"]:
                if col not in ref.columns:
                    ref[col] = ""
                ref[col] = ref[col].astype("object").where(ref[col].notna(), "")
            decisions = self._all_decisions()
            applied = {(int(r["point_id"]), int(r["year"])): int(r["label"])
                       for r in self.conn.execute("SELECT * FROM applied_labels").fetchall()}
            app_owned = set(applied)
            written, cleared, conflicts = 0, 0, []
            now = utc_now()
            for i, r in ref.iterrows():
                pid = int(r.point_id)
                point_decisions = {y: decisions.get((pid, y)) for y in C.YEARS}
                had_applied = any((pid, y) in app_owned for y in C.YEARS)
                for y in C.YEARS:
                    col = f"label_{y}"
                    d = point_decisions[y]
                    desired = _safe_int(d["human_label"]) if d is not None else None
                    current = _safe_int(r[col])
                    if desired is None:
                        if current is not None:
                            if (pid, y) in app_owned:
                                ref.at[i, col] = pd.NA
                                self.conn.execute("DELETE FROM applied_labels WHERE point_id=? AND year=?", (pid, y))
                                app_owned.discard((pid, y))
                                cleared += 1
                            else:
                                conflicts.append(f"{pid}/{y}: label manual {current} tidak dihapus")
                        continue
                    if current is not None and current != desired:
                        if applied.get((pid, y)) == current:
                            ref.at[i, col] = desired
                            written += 1
                        else:
                            conflicts.append(f"{pid}/{y}: label manual {current} berbeda dari keputusan {desired}; tidak ditimpa")
                            continue
                    elif current is None:
                        ref.at[i, col] = desired
                        written += 1
                    elif applied.get((pid, y)) != current:
                        # Nilai sudah sama tetapi bukan milik aplikasi: jangan ambil alih label manual.
                        continue
                    self.conn.execute("""
                        INSERT INTO applied_labels (point_id, year, label, applied_at) VALUES (?, ?, ?, ?)
                        ON CONFLICT(point_id, year) DO UPDATE SET label=excluded.label, applied_at=excluded.applied_at
                    """, (pid, y, desired, now))
                    app_owned.add((pid, y))

                app_years = [y for y in C.YEARS
                             if _safe_int(ref.at[i, f"label_{y}"]) is not None and (pid, y) in app_owned]
                manual_years = [y for y in C.YEARS
                                if _safe_int(ref.at[i, f"label_{y}"]) is not None and (pid, y) not in app_owned]
                if app_years and not manual_years:
                    reviewers = sorted({str(point_decisions[y]["reviewer"]) for y in app_years
                                        if point_decisions[y] is not None
                                        and str(point_decisions[y]["reviewer"]).strip()})
                    ref.at[i, "labeler"] = "; ".join(reviewers)
                    confs = sorted({str(point_decisions[y]["confidence"]) for y in app_years
                                    if point_decisions[y] is not None
                                    and str(point_decisions[y]["confidence"]).strip()})
                    if len(confs) == 1:
                        ref.at[i, "confidence"] = confs[0]
                    elif len(confs) > 1:
                        ref.at[i, "confidence"] = "campuran"
                    else:
                        ref.at[i, "confidence"] = ""
                    notes = []
                    for y in app_years:
                        d = point_decisions[y]
                        if d is not None and str(d["notes"]).strip():
                            notes.append(f"[{y}] {str(d['notes']).strip()}")
                    ref.at[i, "notes"] = "; ".join(notes)
                elif not app_years and not manual_years and had_applied:
                    # Jangan tinggalkan nama pemeriksa pada titik yang labelnya sudah dikosongkan.
                    ref.at[i, "labeler"] = ""
                    ref.at[i, "confidence"] = ""
                    ref.at[i, "notes"] = ""
            for col in ["label_2016", "label_2026"]:
                ref[col] = pd.to_numeric(ref[col], errors="coerce").astype("Int64")
            _atomic_write_csv(ref, self.reference_csv)
            self.conn.commit()
            latest = self.backup_dir / "reference_points_latest_backup.csv"
            latest.write_bytes(self.reference_csv.read_bytes())
            return {"written": written, "cleared": cleared, "conflicts": conflicts,
                    "reference_csv": str(self.reference_csv),
                    "backup_dir": str(self.backup_dir),
                    "rows": int(len(ref))}

    def export_and_sync(self) -> dict:
        with self._lock:
            human_csv = self.export_human_csv()
            sync = self.sync_reference_points()
            sync["human_csv"] = str(human_csv)
            return sync

    # ------------------------------------------------------------------ reads
    def decision_dict(self, point_id: int, year: int) -> dict | None:
        d = self._decision_row(point_id, year)
        if d is None:
            return None
        return {
            "decision": d["decision"], "human_label": _safe_int(d["human_label"]),
            "confidence": d["confidence"], "reviewer": d["reviewer"], "notes": d["notes"],
            "status": d["status"], "first_decision_at": d["first_decision_at"],
            "updated_at": d["updated_at"], "revision_count": int(d["revision_count"]),
        }

    def sample_list(self) -> list[dict]:
        decisions = self._all_decisions()
        out = []
        for _, r in self.plan.iterrows():
            key = (int(r.point_id), int(r.year))
            d = decisions.get(key)
            group, group_label = _phase_group(r.phase)
            out.append({
                "point_id": int(r.point_id), "year": int(r.year), "strata": str(r.strata),
                "split_role": str(r.split_role), "phase_group": group, "phase_label": group_label,
                "priority_rank": int(r.priority_rank), "selected_minimum": bool(r.selected_minimum),
                "decided": d is not None,
                "human_decision": d["decision"] if d is not None else None,
                "status": d["status"] if d is not None else "",
            })
        return out

    def get_sample(self, point_id: int, year: int) -> dict:
        point_id, year = self._validate_key(point_id, year)
        ai = self.ai_by_key[(point_id, year)]
        plan = self.plan_by_key[(point_id, year)]
        ref = self.ref_by_id.get(point_id)
        if ref is None:
            raise KeyError(f"Titik {point_id} tidak ada di reference_points.csv.")
        group, group_label = _phase_group(plan.phase)
        decision = self.decision_dict(point_id, year)
        other_year = [y for y in C.YEARS if y != year][0]
        images = {
            "main_rgb": f"api/crop?point_id={point_id}&year={year}&mode=rgb&size=main",
            "main_falsecolor": f"api/crop?point_id={point_id}&year={year}&mode=falsecolor&size=main",
            "main_ndwi": f"api/crop?point_id={point_id}&year={year}&mode=ndwi&size=main",
            "main_mndwi": f"api/crop?point_id={point_id}&year={year}&mode=mndwi&size=main",
            "context_rgb": f"api/crop?point_id={point_id}&year={year}&mode=rgb&size=context",
        }
        scene = self.scenes.get(year, {})
        out = {
            "point_id": point_id, "year": year, "strata": str(plan.strata),
            "x": float(ref.x), "y": float(ref.y), "lon": float(ref.lon), "lat": float(ref.lat),
            "block_1km": str(plan.block_1km), "split_role": str(plan.split_role),
            "phase_group": group, "phase_label": group_label,
            "priority_rank": int(plan.priority_rank), "selected_minimum": bool(plan.selected_minimum),
            "scene": scene,
            "images": images,
            "pair_year": other_year,
            "pair_url": f"#p={point_id}&y={other_year}",
            "spectral": self.spectral_values(point_id, year),
            "blind": decision is None,
            "human": decision,
            "ai": None,
        }
        if decision is not None:
            out["ai"] = {
                "class": str(ai.recommended_class), "confidence": str(ai.confidence),
                "label": _safe_int(ai.recommended_label), "reason": str(ai.reason),
                "uncertainty_notes": str(ai.uncertainty_notes),
                "review_priority": str(ai.review_priority),
                "temporal_consistency": str(ai.temporal_consistency),
                "status_at_source": str(ai.validation_status),
                "is_ground_truth": bool(ai.is_ground_truth),
                "note": "AI_PROVISIONAL: pembanding saja; keputusan manusia disimpan terpisah.",
            }
        return out

    def spectral_values(self, point_id: int, year: int) -> dict:
        point_id, year = self._validate_key(point_id, year)
        ref = self.ref_by_id[point_id]
        sr_path = self.preprocessed_dir / f"landsat_{year}_SR_masked_clipped.tif"
        ndwi_path = self.indices_dir / f"landsat_{year}_NDWI.tif"
        mndwi_path = self.indices_dir / f"landsat_{year}_MNDWI.tif"
        result = {"available": False, "error": "", "bands": {}, "indices": {},
                  "valid_fraction_5x5": None, "center_valid": False,
                  "note": "Reflectance permukaan (0-1), bukan DN. Median 5x5 mengurangi noise piksel."}
        if not all(p.exists() for p in [sr_path, ndwi_path, mndwi_path]):
            result["error"] = "Raster sumber atau indeks tidak ditemukan."
            return result
        try:
            with rasterio.open(sr_path) as s:
                row, col = rasterio.transform.rowcol(s.transform, float(ref.x), float(ref.y))
                win = Window(col - 2, row - 2, 5, 5)
                arr = s.read(window=win, boundless=True, fill_value=np.nan)
                names = ["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "SR_B7"]
                for i, name in enumerate(names):
                    b = arr[i]
                    result["bands"][name] = {
                        "center": _safe_float(b[2, 2]),
                        "median_5x5": _safe_float(np.nanmedian(b)) if np.isfinite(b).any() else None,
                    }
                valid = np.isfinite(arr).all(axis=0)
                result["valid_fraction_5x5"] = float(valid.mean())
                result["center_valid"] = bool(np.isfinite(arr[:, 2, 2]).all())
            for name, path in [("NDWI", ndwi_path), ("MNDWI", mndwi_path)]:
                with rasterio.open(path) as s:
                    row, col = rasterio.transform.rowcol(s.transform, float(ref.x), float(ref.y))
                    win = Window(col - 2, row - 2, 5, 5)
                    b = s.read(1, window=win, boundless=True, fill_value=np.nan)
                    result["indices"][name] = {
                        "center": _safe_float(b[2, 2]),
                        "median_5x5": _safe_float(np.nanmedian(b)) if np.isfinite(b).any() else None,
                    }
            result["available"] = True
        except Exception as exc:  # noqa: BLE001 - error ditampilkan ke pengguna
            result["error"] = f"Gagal membaca raster: {exc}"
        return result

    def progress(self) -> dict:
        decisions = self._all_decisions()
        plan = self.plan
        total = len(plan)
        decided = len(decisions)
        class_counts = {"LAND": 0, "WATER": 0, "UNCERTAIN": 0}
        for d in decisions.values():
            class_counts[d["decision"]] = class_counts.get(d["decision"], 0) + 1
        per_year = {}
        for y in C.YEARS:
            sub = plan[plan.year == y]
            dsub = [d for (p, yy), d in decisions.items() if yy == y]
            per_year[str(y)] = {
                "total": int(len(sub)), "decided": int(len(dsub)),
                "land": int(sum(1 for d in dsub if d["decision"] == "LAND")),
                "water": int(sum(1 for d in dsub if d["decision"] == "WATER")),
                "uncertain": int(sum(1 for d in dsub if d["decision"] == "UNCERTAIN")),
            }
        min_plan = plan[plan.selected_minimum.astype(bool)]
        test_plan = plan[plan.split_role == "TEST"]
        train_min = min_plan[min_plan.split_role == "TRAIN"]
        def decided_count(sub):
            return int(sum(1 for _, r in sub.iterrows() if (int(r.point_id), int(r.year)) in decisions))
        def split_stats(sub):
            keys = [(int(r.point_id), int(r.year)) for _, r in sub.iterrows()]
            ds = [decisions[k] for k in keys if k in decisions]
            return {
                "total": int(len(sub)), "decided": int(len(ds)),
                "land": int(sum(1 for d in ds if d["decision"] == "LAND")),
                "water": int(sum(1 for d in ds if d["decision"] == "WATER")),
                "uncertain": int(sum(1 for d in ds if d["decision"] == "UNCERTAIN")),
            }
        train_stats = split_stats(train_min)
        test_stats = split_stats(test_plan)
        phase = {}
        for phase_name, (group, label) in PHASE_GROUPS.items():
            sub = plan[plan.phase == phase_name]
            if len(sub):
                phase[group] = {"label": label, "total": int(len(sub)), "decided": decided_count(sub)}
        human_labels = [d for d in decisions.values() if d["human_label"] is not None]
        blocks = {str(plan_by_key_block(self.plan_by_key, int(d["point_id"]), int(d["year"])))
                  for d in human_labels}
        hard_min = len(human_labels) >= 100 and class_counts["LAND"] > 0 and class_counts["WATER"] > 0 and len(blocks) >= 4
        minimum_complete = decided_count(min_plan) == len(min_plan)
        train_ready = train_stats["land"] > 0 and train_stats["water"] > 0
        test_ready = test_stats["land"] > 0 and test_stats["water"] > 0
        ready_validate = bool(hard_min and minimum_complete)
        ready_train = bool(ready_validate and train_ready and test_ready)
        holdout_command = "python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv"
        return {
            "overall": {"total": total, "decided": decided, "remaining": total - decided,
                        "land": class_counts["LAND"], "water": class_counts["WATER"],
                        "uncertain": class_counts["UNCERTAIN"]},
            "per_year": per_year,
            "minimum": {"total": int(len(min_plan)), "decided": decided_count(min_plan),
                        "remaining": int(len(min_plan) - decided_count(min_plan)),
                        "complete": bool(minimum_complete)},
            "test": {**test_stats, "remaining": test_stats["total"] - test_stats["decided"]},
            "train_min": {**train_stats, "remaining": train_stats["total"] - train_stats["decided"]},
            "phase": phase,
            "hard_minimum": {
                "required_labels": 100, "human_labels": len(human_labels),
                "land": class_counts["LAND"], "water": class_counts["WATER"],
                "spatial_blocks": len(blocks), "met": bool(hard_min),
                "note": (f"Ambang teknis proyek adalah 100 label LAND/WATER. "
                         f"Target rencana minimum {len(min_plan)} baris."),
            },
            "readiness": {
                "technical_minimum_met": bool(hard_min),
                "minimum_plan_complete": bool(minimum_complete),
                "train_has_both_classes": bool(train_ready),
                "test_has_both_classes": bool(test_ready),
                "holds": bool(ready_train),
                "note": ("Validasi dan training holdout baru diaktifkan setelah target rencana minimum "
                         f"{len(min_plan)} baris selesai dan train/test masing-masing memuat LAND dan WATER."),
            },
            "recommended_complete": decided == total,
            "ready_for_validate": ready_validate,
            "ready_for_holdout_train": ready_train,
            "next_command": "python -m src.classification validate" if ready_validate else "",
            "train_command": holdout_command if ready_train else "",
            "holdout_command": holdout_command,
        }

    def health(self) -> dict:
        checks = []
        def add(name, ok, detail, critical=True):
            checks.append({"name": name, "status": "PASS" if ok else ("FAIL" if critical else "WARN"),
                           "detail": detail, "critical": bool(critical)})
        add("rekomendasi AI", len(self.ai) == 400 and not self.ai.duplicated(["point_id", "year"]).any(),
            f"{len(self.ai)} baris, 200 titik x 2 tahun")
        ai_not_human = (not (self.ai["validation_status"] == "HUMAN_VERIFIED").any()
                        and not self.ai["is_ground_truth"].astype(bool).any())
        add("integritas AI", ai_not_human,
            f"status: {self.ai['validation_status'].value_counts().to_dict()}; is_ground_truth: 0")
        try:
            ref_now = pd.read_csv(self.reference_csv)
            ref_ok = (len(ref_now) == 200 and not ref_now.point_id.duplicated().any()
                      and {"label_2016", "label_2026"}.issubset(ref_now.columns))
            ref_filled = int(ref_now[["label_2016", "label_2026"]].notna().sum().sum()) if ref_ok else 0
            add("reference_points", ref_ok, f"{len(ref_now)} titik; label terisi {ref_filled}")
        except Exception as exc:  # noqa: BLE001
            add("reference_points", False, f"Gagal membaca reference_points.csv: {exc}")
        add("rencana verifikasi", len(self.plan) == 400,
            f"{len(self.plan)} baris; uji {int((self.plan.split_role == 'TEST').sum())} baris")
        try:
            with self.conn:
                self.conn.execute("SELECT 1").fetchone()
            add("database keputusan", True, str(self.db_path))
        except sqlite3.Error as exc:
            add("database keputusan", False, str(exc))
        valid_points = {}
        for y in C.YEARS:
            sr = self.preprocessed_dir / f"landsat_{y}_SR_masked_clipped.tif"
            ndwi = self.indices_dir / f"landsat_{y}_NDWI.tif"
            mndwi = self.indices_dir / f"landsat_{y}_MNDWI.tif"
            ok = sr.exists() and ndwi.exists() and mndwi.exists()
            detail = f"{sr.name}"
            if ok:
                try:
                    with rasterio.open(sr) as s:
                        ok = s.count == 6 and s.width == 333 and s.height == 333 and str(s.crs) == C.TARGET_CRS
                        detail = f"{s.count} band, {s.width}x{s.height}, {s.crs}, {s.dtypes[0]}"
                    with rasterio.open(ndwi) as s:
                        ok = ok and s.shape == (333, 333)
                    with rasterio.open(mndwi) as s:
                        ok = ok and s.shape == (333, 333)
                    if ok:
                        with rasterio.open(sr) as s:
                            rows, cols = rasterio.transform.rowcol(s.transform, self.ref.x.values, self.ref.y.values)
                            arr = s.read()
                            vals = arr[:, rows, cols].T
                            valid_points[y] = int(np.isfinite(vals).all(axis=1).sum())
                except Exception as exc:  # noqa: BLE001
                    ok = False
                    detail = f"Gagal membuka raster: {exc}"
            add(f"raster {y}", ok, detail)
        if valid_points:
            add("titik valid", all(v == 200 for v in valid_points.values()),
                " · ".join(f"{y}: {n}/200" for y, n in valid_points.items()))
        try:
            with self.conn:
                pass
            add("tulis database", True, "SQLite dapat ditulis", critical=False)
        except sqlite3.Error as exc:
            add("tulis database", False, str(exc), critical=False)
        failed = [c for c in checks if c["status"] == "FAIL"]
        return {"status": "PASS" if not failed else "FAIL", "checks": checks,
                "n_pass": sum(1 for c in checks if c["status"] == "PASS"),
                "n_checks": len(checks), "problems": [c["detail"] for c in failed],
                "app_version": APP_VERSION, "database": str(self.db_path),
                "export_csv": str(self.export_csv), "reference_csv": str(self.reference_csv)}

    def plan_summary_public(self) -> dict:
        targets = self.plan_summary.get("targets", {})
        min_plan = self.plan[self.plan.selected_minimum.astype(bool)]
        test_plan = self.plan[self.plan.split_role == "TEST"]
        train_plan = min_plan[min_plan.split_role == "TRAIN"]
        return {
            "minimum_total": int(len(min_plan)),
            "minimum_train": int(len(train_plan)),
            "minimum_test": int(len(test_plan)),
            "recommended_total": int(len(self.plan)),
            "test_blocks": int(test_plan.block_1km.nunique()),
            "test_land": int((test_plan.recommended_class == "Land").sum()),
            "test_water": int((test_plan.recommended_class == "Water").sum()),
            "test_uncertain": int((test_plan.recommended_class == "Uncertain").sum()),
            "note": (f"Target minimum {len(min_plan)} baris: seluruh {len(test_plan)} baris di "
                     f"{test_plan.block_1km.nunique()} blok uji + {len(train_plan)} baris latih yang "
                     "memprioritaskan kelas daratan/Uncertain. Disarankan menyelesaikan 400 baris."),
            "targets_raw": targets,
            "phase_counts": {_phase_group(phase)[0]: int(n)
                             for phase, n in self.plan.phase.value_counts().items()},
        }

    def meta(self) -> dict:
        return {
            "app": "CoastWatch AI - Verifikasi Manusia", "version": APP_VERSION,
            "years": C.YEARS, "crs": C.TARGET_CRS, "pixel_size_m": C.PIXEL_SIZE_M,
            "scenes": self.scenes, "attribution": C.ATTRIBUTION,
            "plan": self.plan_summary_public(),
            "health": self.health(),
            "targets": self.plan_summary_public(),
            "reviewer_required": True,
            "data_note": ("Crop citra berasal dari raster Landsat 8 OLI C2 L2 yang sama dengan pipeline. "
                          "Tidak ada gambar internet atau ilustrasi pengganti."),
            "blind_note": ("Rekomendasi AI (kelas, confidence, alasan) tidak ditampilkan sampai keputusan "
                           "pertama disimpan. Setelah itu AI hanya menjadi pembanding."),
        }

    # ------------------------------------------------------------------ images
    def _scene_percentiles(self, year: int, mode: str) -> dict[str, Any]:
        key = (int(year), mode)
        if key in self._scene_stats:
            return self._scene_stats[key]
        with self._raster_lock:
            if key in self._scene_stats:
                return self._scene_stats[key]
            path = self.preprocessed_dir / f"landsat_{year}_SR_masked_clipped.tif"
            with rasterio.open(path) as s:
                if mode == "falsecolor":
                    bands = [6, 5, 4]  # SWIR1, NIR, Red (rasterio 1-based)
                else:
                    bands = [3, 2, 1]  # Red, Green, Blue
                arr = s.read(bands).astype("float32")
            stats = {}
            for i, b in enumerate(arr):
                valid = b[np.isfinite(b)]
                if valid.size == 0:
                    stats[i] = (0.0, 1.0)
                else:
                    lo, hi = np.nanpercentile(valid, [2, 98])
                    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
                        lo, hi = float(np.nanmin(valid)), float(np.nanmax(valid))
                    stats[i] = (float(lo), float(max(hi, lo + 1e-6)))
            self._scene_stats[key] = stats
            return stats

    def _read_window(self, year: int, x: float, y: float, window_m: float) -> tuple[np.ndarray, dict]:
        sr_path = self.preprocessed_dir / f"landsat_{year}_SR_masked_clipped.tif"
        if not sr_path.exists():
            raise FileNotFoundError(f"Raster {year} tidak ditemukan: {sr_path}")
        with rasterio.open(sr_path) as s:
            row, col = rasterio.transform.rowcol(s.transform, float(x), float(y))
            n = max(3, int(round(window_m / abs(s.transform.a))))
            win = Window(col - n // 2, row - n // 2, n, n)
            arr = s.read(window=win, boundless=True, fill_value=np.nan)
            prof = {"row": int(row), "col": int(col), "window": n,
                    "transform": tuple(s.transform)[:6], "crs": str(s.crs)}
        return arr.astype("float32"), prof

    def render_crop(self, point_id: int, year: int, mode: str, size: str = "main") -> tuple[bytes, dict]:
        point_id, year = self._validate_key(point_id, year)
        if mode not in MODE_LABELS:
            raise ValueError("Mode citra tidak dikenal.")
        if size not in {"main", "context"}:
            raise ValueError("Ukuran citra tidak dikenal.")
        ref = self.ref_by_id[point_id]
        window_m = 1800 if size == "main" else 4000
        out_px = 760 if size == "main" else 520
        if mode in {"rgb", "falsecolor"}:
            arr, prof = self._read_window(year, float(ref.x), float(ref.y), window_m)
            if mode == "falsecolor":
                bands = [5, 4, 3]
            else:
                bands = [2, 1, 0]
            stats = self._scene_percentiles(year, mode)
            out = np.zeros((arr.shape[1], arr.shape[2], 3), dtype="uint8")
            for i, b in enumerate(bands):
                lo, hi = stats[i]
                img = np.clip((arr[b] - lo) / (hi - lo), 0, 1)
                img = np.where(np.isfinite(img), img, 0)
                # gamma ringan agar bayangan air tetap terbaca
                img = np.power(img, 0.92)
                out[:, :, i] = (img * 255).astype("uint8")
            # NaN/NoData -> abu-abu gelap, bukan hitam pekat yang menyamar sebagai air
            invalid = ~np.isfinite(arr).all(axis=0)
            if invalid.any():
                out[invalid] = np.array([70, 70, 70], dtype="uint8")
            img = Image.fromarray(out, "RGB").resize((out_px, out_px), Image.Resampling.LANCZOS)
        else:
            index_path = self.indices_dir / f"landsat_{year}_{mode.upper()}.tif"
            if not index_path.exists():
                raise FileNotFoundError(f"Raster indeks tidak ditemukan: {index_path}")
            with rasterio.open(index_path) as s:
                row, col = rasterio.transform.rowcol(s.transform, float(ref.x), float(ref.y))
                n = max(3, int(round(window_m / abs(s.transform.a))))
                win = Window(col - n // 2, row - n // 2, n, n)
                arr = s.read(1, window=win, boundless=True, fill_value=np.nan).astype("float32")
                prof = {"row": int(row), "col": int(col), "window": n,
                        "transform": tuple(s.transform)[:6], "crs": str(s.crs)}
            rgba = self._colorize_index(arr)
            img = Image.fromarray(rgba, "RGBA").resize((out_px, out_px), Image.Resampling.NEAREST)
        from io import BytesIO
        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        headers = {"X-Point-At-Image-Center": "true", "X-Crop-Pixels": str(prof["window"]),
                   "X-Image-Pixels": str(out_px), "X-Scene-Date": self.scenes.get(year, {}).get("date", ""),
                   "X-Mode": mode, "X-Year": str(year)}
        return buf.getvalue(), headers

    @staticmethod
    def _colorize_index(arr: np.ndarray) -> np.ndarray:
        """Biru = nilai positif (air), coklat = negatif (darat), abu = NaN."""
        v = np.clip(np.nan_to_num(arr, nan=0.0), -0.6, 0.6)
        t = (v + 0.6) / 1.2
        # negatif -> coklat, nol -> abu terang, positif -> biru
        neg = np.array([120, 75, 35], dtype="float32")
        mid = np.array([225, 225, 215], dtype="float32")
        pos = np.array([20, 90, 170], dtype="float32")
        out = np.empty(arr.shape + (4,), dtype="uint8")
        left = t <= 0.5
        f = np.clip(t / 0.5, 0, 1)
        out[left, :3] = (neg[None, :] * (1 - f[left, None]) + mid[None, :] * f[left, None]).astype("uint8")
        f2 = np.clip((t - 0.5) / 0.5, 0, 1)
        out[~left, :3] = (mid[None, :] * (1 - f2[~left, None]) + pos[None, :] * f2[~left, None]).astype("uint8")
        out[:, :, 3] = 255
        invalid = ~np.isfinite(arr)
        out[invalid] = np.array([70, 70, 70, 255], dtype="uint8")
        return out


def plan_by_key_block(plan_by_key: dict, point_id: int, year: int):
    row = plan_by_key[(point_id, year)]
    return row.block_1km


# --------------------------------------------------------------------------- HTTP
class VerificationHandler(BaseHTTPRequestHandler):
    server_version = "CoastWatchVerification/1.0"
    store: VerificationStore
    static_dir: Path

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[{self.log_date_time_string()}] {self.address_string()} {fmt % args}\n")

    def _send(self, status: int, body: bytes, content_type: str = "application/octet-stream",
              headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if headers:
            for k, v in headers.items():
                self.send_header(k, str(v))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=_jsonable).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _error(self, status: int, message: str, detail: str = "") -> None:
        self._json({"error": message, "detail": detail}, status=status)

    def do_GET(self) -> None:  # noqa: N802
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            q = urllib.parse.parse_qs(parsed.query)
            if path == "/":
                return self._serve_static("index.html")
            if path.startswith("/static/"):
                return self._serve_static(path[len("/static/"):])
            if path == "/favicon.ico":
                return self._send(204, b"")
            if path == "/api/health":
                return self._json(self.store.health())
            if path == "/api/meta":
                return self._json(self.store.meta())
            if path == "/api/progress":
                return self._json(self.store.progress())
            if path == "/api/plan":
                return self._json(self.store.plan_summary_public())
            if path == "/api/samples":
                return self._json({"samples": self.store.sample_list(), "progress": self.store.progress()})
            if path == "/api/sample":
                pid = int(q.get("point_id", ["0"])[0]); year = int(q.get("year", ["0"])[0])
                return self._json(self.store.get_sample(pid, year))
            if path == "/api/crop":
                pid = int(q.get("point_id", ["0"])[0]); year = int(q.get("year", ["0"])[0])
                mode = q.get("mode", ["rgb"])[0]; size = q.get("size", ["main"])[0]
                data, headers = self.store.render_crop(pid, year, mode, size)
                return self._send(200, data, "image/png", {**headers, "Cache-Control": "public, max-age=3600"})
            return self._error(404, "Endpoint tidak ditemukan.")
        except KeyError as exc:
            return self._error(404, "Titik/tahun tidak ditemukan.", str(exc))
        except FileNotFoundError as exc:
            return self._error(503, "Citra sumber tidak tersedia. Tidak ada gambar pengganti.", str(exc))
        except ValueError as exc:
            return self._error(400, "Permintaan tidak valid.", str(exc))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._error(500, "Terjadi kesalahan server.", str(exc))

    def do_POST(self) -> None:  # noqa: N802
        try:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/decision":
                ctype = self.headers.get("Content-Type", "")
                if "application/json" not in ctype:
                    return self._error(415, "Gunakan Content-Type: application/json.")
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1_000_000:
                    return self._error(400, "Body JSON kosong atau terlalu besar.")
                body = self.rfile.read(length)
                try:
                    payload = json.loads(body.decode("utf-8"))
                except json.JSONDecodeError as exc:
                    return self._error(400, "JSON tidak valid.", str(exc))
                result = self.store.save_decision(
                    point_id=int(payload.get("point_id", 0)), year=int(payload.get("year", 0)),
                    decision=payload.get("decision", ""), reviewer=payload.get("reviewer", ""),
                    confidence=payload.get("confidence", ""), notes=payload.get("notes", ""))
                return self._json(result)
            if parsed.path == "/api/export":
                return self._json({"status": "OK", "export": self.store.export_and_sync()})
            return self._error(404, "Endpoint tidak ditemukan.")
        except KeyError as exc:
            return self._error(404, "Titik/tahun tidak ditemukan.", str(exc))
        except ValueError as exc:
            return self._error(400, "Data tidak valid.", str(exc))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._error(500, "Gagal menyimpan keputusan.", str(exc))

    def _serve_static(self, rel: str) -> None:
        rel = rel.lstrip("/").replace("\\", "/")
        if not rel or ".." in Path(rel).parts:
            return self._error(403, "Akses file ditolak.")
        path = (self.static_dir / rel).resolve()
        try:
            path.relative_to(self.static_dir.resolve())
        except ValueError:
            return self._error(403, "Akses file ditolak.")
        if not path.is_file():
            return self._error(404, "File tidak ditemukan.")
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif path.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        self._send(200, path.read_bytes(), ctype, {"Cache-Control": "no-cache"})


def make_server(store: VerificationStore, host: str = "127.0.0.1", port: int = 8765,
                static_dir: Path = STATIC_DIR) -> ThreadingHTTPServer:
    class Handler(VerificationHandler):
        pass
    Handler.store = store
    Handler.static_dir = Path(static_dir)
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


_BG_HANDLE: dict[str, Any] = {}


def start_background_server(
    port: int = 8765,
    host: str = "127.0.0.1",
    colab_iframe: bool = True,
    height: int = 820,
    labels_dir: Path = C.LABELS_DIR,
    db_path: Path | None = None,
    outputs_dir: Path = C.OUTPUTS_DIR,
) -> dict[str, Any]:
    """Jalankan server verifikasi di thread latar belakang (aman dipanggil berulang di Colab/Jupyter)."""
    srv = _BG_HANDLE.get("server")
    if srv is None:
        store = VerificationStore(labels_dir=labels_dir, db_path=db_path, outputs_dir=outputs_dir)
        try:
            srv = make_server(store, host=host, port=port)
        except OSError:
            srv = make_server(store, host=host, port=0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        _BG_HANDLE["server"] = srv
        _BG_HANDLE["store"] = store
        _BG_HANDLE["thread"] = th

    actual_port = int(srv.server_address[1])
    info: dict[str, Any] = {"host": host, "port": actual_port, "local_url": f"http://{host}:{actual_port}"}
    if "google.colab" in sys.modules:
        try:
            from google.colab import output as colab_output  # type: ignore

            proxy_url = colab_output.eval_js(f"google.colab.kernel.proxyPort({actual_port})")
            info["colab_proxy_url"] = proxy_url
            print(f"Buka UI Verifikasi di tab baru Colab: {proxy_url}")
            if colab_iframe:
                colab_output.serve_kernel_port_as_iframe(actual_port, height=height)
        except Exception as exc:  # noqa: BLE001
            print(f"Server aktif di port {actual_port} ({exc}).")
    else:
        print(f"Server verifikasi aktif di {info['local_url']}")
    return info


def stop_background_server() -> None:
    """Hentikan server latar belakang jika sedang berjalan."""
    srv = _BG_HANDLE.pop("server", None)
    store = _BG_HANDLE.pop("store", None)
    _BG_HANDLE.pop("thread", None)
    if srv is not None:
        srv.shutdown()
        srv.server_close()
    if store is not None:
        store.close()


def record_human_decision(
    point_id: int,
    year: int,
    decision: str,
    reviewer: str,
    confidence: str = "",
    notes: str = "",
    labels_dir: Path = C.LABELS_DIR,
    db_path: Path | None = None,
    outputs_dir: Path = C.OUTPUTS_DIR,
) -> dict[str, Any]:
    """Simpan 1 keputusan manusia langsung dari Python/Colab melalui VerificationStore yang sama."""
    store = VerificationStore(labels_dir=labels_dir, db_path=db_path, outputs_dir=outputs_dir)
    try:
        return store.save_decision(
            point_id=int(point_id),
            year=int(year),
            decision=decision,
            reviewer=reviewer,
            confidence=confidence,
            notes=notes,
        )
    finally:
        store.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Aplikasi verifikasi manusia label daratan/perairan CoastWatch AI.")
    p.add_argument("--host", default="127.0.0.1", help="Host (default 127.0.0.1; jangan buka ke jaringan publik).")
    p.add_argument("--port", type=int, default=8765, help="Port (default 8765).")
    p.add_argument("--no-browser", action="store_true", help="Jangan buka browser otomatis.")
    p.add_argument("--check", action="store_true", help="Periksa kesehatan data lalu keluar.")
    p.add_argument("--labels-dir", type=Path, default=C.LABELS_DIR)
    p.add_argument("--db", type=Path, default=None)
    p.add_argument("--outputs-dir", type=Path, default=C.OUTPUTS_DIR)
    args = p.parse_args(argv)
    store = VerificationStore(labels_dir=args.labels_dir, db_path=args.db, outputs_dir=args.outputs_dir)
    if args.check:
        print(json.dumps(store.health(), indent=2, ensure_ascii=False, default=_jsonable))
        store.close()
        return 0
    try:
        server = make_server(store, host=args.host, port=args.port)
    except OSError as exc:
        print(f"Gagal membuka port {args.port}: {exc}")
        print(f"Coba port lain, misalnya: python -m src.verification_app --port {args.port + 1}")
        store.close()
        return 2
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}"
    print("=" * 72)
    print(" CoastWatch AI - Verifikasi Manusia Label Daratan/Perairan")
    print("=" * 72)
    print(f" Buka di browser : {url}")
    print(f" Database        : {store.db_path}")
    print(f" Ekspor CSV      : {store.export_csv}")
    print(f" Label referensi : {store.reference_csv} (hanya diisi dari keputusan manusia)")
    print(" Hentikan        : Ctrl+C")
    print("=" * 72)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan. Progres tersimpan di database.")
    finally:
        server.server_close()
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
