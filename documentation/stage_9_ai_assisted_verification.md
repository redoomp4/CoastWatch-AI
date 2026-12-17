# Dokumentasi AI-Assisted Verification Tahap 9 — CoastWatch AI

> **Modul:** `src/stage9_ai_verification.py`  
> **Pengujian:** `tests/stage9_ai_verification_test.py`  
> **Folder Keluaran (Terisolasi):** `outputs/stage9_ai_verification/`  
> **Prinsip Ilmiah:** AI berfungsi sebagai **asisten analisis bukti awal**, bukan pengganti penilai manusia. Prediksi AI **bukan ground truth**, tidak pernah mengubah status menjadi `HUMAN_VERIFIED`, dan tidak pernah menimpa keputusan manusia maupun database asli.

---

## 1. Ringkasan Arsitektur & Sumber Data

Pipeline membaca secara **strict read-only** seluruh sumber berikut tanpa mengubah satu byte pun:
1. **Titik verifikasi:** `dataset/labels/reference_points.csv` (200 titik unik × 2 tahun = **400 observasi**), `dataset/labels/verification_plan.csv` (rencana holdout spasial `294 TRAIN` / `106 TEST`, fase `P1–P4`), dan `dataset/labels/ai_label_recommendations.csv` (pembanding v1).
2. **Catatan manusia (read-only):** `dataset/labels/human_verification.sqlite` (dibuka dengan URI `mode=ro&immutable=1` agar tidak membuat/menyentuh file `-wal`/`-shm`), `dataset/labels/human_verification.csv`, dan `dataset/labels/reference_points.csv`.
3. **Citra & produk Landsat 8 (30 m, EPSG:32649):** `SR_B2..SR_B7`, `QA_PIXEL` (raw), `NDWI`, `MNDWI`, `valid_mask`, mask ekstraksi (`MNDWI > 0` water & sea, `MNDWI Otsu`, `NDWI > 0`), dan vektor `shoreline_{2016,2026}.geojson`.
4. **Citra & produk Sentinel-2 L2A (10 m / efektif MNDWI 20 m, EPSG:32649):** `B02, B03, B04, B08, B11`, `SCL`, `NDWI`, `MNDWI`, `valid_mask_10m`, mask ekstraksi (`MNDWI > 0` clean_water & sea, `MNDWI Otsu`, `NDWI > 0`), dan vektor `s2_shoreline_{2016,2026}.geojson`.

---

## 2. Cara Menjalankan Pipeline & Pengujian

Jalankan dari root repository:

```bash
# 1. Jalankan pipeline AI-Assisted Verification (idempoten, aman dijalankan ulang)
python -m src.stage9_ai_verification

# 2. Jalankan seluruh pengujian integritas, pemisahan status, dan idempotensi
python tests/stage9_ai_verification_test.py
```

Pipeline menulis seluruh artefak hanya ke folder baru `outputs/stage9_ai_verification/`:

| File Keluaran | Deskripsi |
|---|---|
| `outputs/stage9_ai_verification/ai_verification_results.csv` | Tabel lengkap 400 baris `(point_id, year)` dengan kolom AI & kolom manusia terpisah, bukti spektral/indeks Landsat + Sentinel-2, perbandingan metode ekstraksi, flag kualitas, dan alasan tekstual. |
| `outputs/stage9_ai_verification/ai_verification_summary.json` | Ringkasan kuantitatif konsisten 100% dengan CSV, audit rekonsiliasi SQLite vs CSV, dan verifikasi SHA-256 file sumber. |
| `outputs/stage9_ai_verification/priority_review_queue.csv` | Antrean observasi non-`HUMAN_VERIFIED` diurutkan dari prioritas tertinggi (setelah 400/400 titik diperiksa manusia, menyisakan 14 titik `UNCERTAIN` untuk dokumentasi batas meragukan). |
| `outputs/stage9_ai_verification/point_evidence_details.json` | Paket bukti JSON per titik (400 entri) berisi rincian band, indeks, tetangga 3×3/5×5, QA/SCL, skor tiap indikator, dan catatan manusia. |
| `outputs/stage9_ai_verification/reconciliation_audit.json` | Laporan audit read-only atas ketidaksinkronan `human_verification.sqlite` vs `human_verification.csv`/`reference_points.csv`. |
| `outputs/stage9_ai_verification/figures/01_class_and_status_distribution.png` | Grafik 4-panel distribusi kelas AI, pemisahan 5 status, sebaran MNDWI Landsat vs Sentinel-2, dan frekuensi flag kualitas. |
| `outputs/stage9_ai_verification/figures/02_spatial_verification_map_2016_2026.png` | Peta spasial 2016 & 2026 di atas Sentinel-2 RGB 10 m yang menyorot `DARATAN`, `PERAIRAN`, `AMBIGU`, `NEEDS_REVIEW`, dan `HUMAN_VERIFIED`. |
| `outputs/stage9_ai_verification/figures/03_priority_review_evidence_cards.png` | Kartu bukti visual multi-sensor (S2 RGB 10 m, Landsat RGB 30 m, MNDWI) untuk 8 titik prioritas review tertinggi. |

---

## 3. Skema Status & Aturan Klasifikasi AI

### Pemisahan Status Resmi (`verification_status`)
- **`HUMAN_VERIFIED`**: **hanya** berasal dari keputusan manusia yang sudah tersimpan; AI dilarang keras menetapkan status ini.
- **`DATA_UNAVAILABLE`**: baik Landsat 8 maupun Sentinel-2 tidak memiliki data valid pada koordinat & tahun tersebut.
- **`UNCERTAIN`**: manusia menandai `UNCERTAIN`, atau bukti AI bertentangan/lemah sehingga kelas ditetapkan `AMBIGU` (tidak dipaksakan ke Daratan/Perairan).
- **`NEEDS_REVIEW`**: prediksi AI mengarah ke `DARATAN`/`PERAIRAN`, tetapi terdapat indikator ketidakpastian (awan/cirrus/NoData di salah satu sensor/tetangga, piksel campuran `|MNDWI| <= 0,12` atau heterogen, konflik metode ekstraksi, batas pantai `<= 60 m`, atau keyakinan sedang/rendah).
- **`AI_PREDICTED`**: prediksi AI berkeyakinan tinggi (`>= 0,80`), bersih di kedua sensor, dan sepakat pada metode ekstraksi; tetap **belum** terverifikasi manusia dan tetap menunggu persetujuan manusia.

### Pemisahan Kolom AI vs Manusia
- Kolom AI: `ai_predicted_class` (`DARATAN`/`PERAIRAN`/`AMBIGU`/`DATA_UNAVAILABLE`), `ai_status` (`AI_PREDICTED`/`NEEDS_REVIEW`/`UNCERTAIN`/`DATA_UNAVAILABLE`), `ai_confidence_score`, `ai_confidence_level`, `ai_reasoning`.
- Kolom Manusia (read-only): `human_status`, `human_label_code`, `human_class`, `human_decision_raw`, `human_evaluator`, `human_confidence`, `human_updated_at`, `human_record_source`.

---

## 4. Peringatan Penting Sebelum Membuka `src.verification_app`

Audit `reconciliation_audit.json` mencatat **4 keputusan `HUMAN_VERIFIED` milik `Ridho`** (`43-2016`, `88-2016`, `151-2016`, `151-2026`) ada di `human_verification.csv` dan `reference_points.csv`, namun **belum masuk ke `human_verification.sqlite`** (yang baru berisi 3 keputusan `Thopan`; 0 konflik pada baris beririsan).

**Aturan keselamatan:** Jangan mengekspor ulang dari `src.verification_app` sebelum 4 baris `Ridho` tersebut direkonsiliasi dengan aman ke `human_verification.sqlite` (atau simpan salinan cadangan `human_verification.csv` terlebih dahulu).
