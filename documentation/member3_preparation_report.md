# Laporan Persiapan Anggota 3 (Random Forest) - CoastWatch AI

> **Catatan status terbaru (2026-12-03, sesi A3 lanjutan):** dokumen ini adalah laporan *persiapan*
> sebelum pelabelan AI dan eksperimen RF dijalankan. Rekomendasi AI provisional (400 baris) dan RF
> eksploratif sekarang tersedia di folder `EXPLORATORY_PROVISIONAL`, tetapi **training final tetap
> `BLOCKED`** karena 0/200 label manusia. Status dan angka terbaru ada di
> `documentation/member_3_random_forest_report.md`. Penyebutan “output kosong” di bawah merujuk pada
> output final, bukan folder eksploratif.

**Tanggal:** 2026-12-03  
**Acuan:** Keputusan Pemilik Proyek (§A.6) serta Tahap 7 & 8 (§H, §I)  

---

## 1. Status Kesiapan Input & Infrastruktur Anggota 3

| Pemeriksaan | File | Metode Pemeriksaan | Hasil Aktual | Status |
|---|---|---|---|---|
| **Feature stack 2016 & 2026 (8 fitur, grid, CRS, NoData)** | `src/classification.py` (`feature_stack`), `outputs/preprocessed/*`, `outputs/indices/*` | Memanggil `feature_stack(2016)` dan `feature_stack(2026)`, memeriksa `shape`, `dtype`, urutan fitur, dan konsistensi NaN | Kedua tahun menghasilkan `(8, 333, 333)` `float32` dalam `EPSG:32649` (30 m) dengan urutan tepat `['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'NDWI', 'MNDWI']`. Piksel valid = `109.901` (2016) & `107.060` (2026), masker NaN identik di seluruh 8 kanal (`same_NaN_across_8_bands = True`). | `PASS` |
| **Integritas titik kandidat `reference_points.csv` & GeoJSON** | `dataset/labels/reference_points.csv`, `dataset/labels/reference_points_TEMPLATE.geojson` | Menjalankan `python -m src.classification validate` | `200` titik dipertahankan utuh (`140 acak + 60 pesisir`), `0` duplikat `point_id`, `0` duplikat `(x, y)`, **`200/200` titik jatuh pada piksel fitur valid di tahun 2016 maupun 2026**, tersebar pada **`85` blok spasial 1 km** berbeda. | `PASS` |
| **Fasilitas pelabelan visual & panduan Anggota 3** | `notebooks/02b_labeling_interaktif.ipynb`, `dataset/labels/labeling_sheet_{2016,2026}.png`, `documentation/labeling_guide.md` | Pembuatan & eksekusi `02b_labeling_interaktif.ipynb` dengan `nbconvert` | Tersedia notebook interaktif khusus pelabelan (zoom 1,5 × 1,5 km berdampingan 2016 & 2026 untuk True Color R-G-B dan False Color SWIR1-NIR-Red tanpa menampilkan mask MNDWI/NDWI) serta panduan langkah demi langkah yang diperbarui. | `PASS` |
| **Sistem validasi 8 kriteria pasca-pelabelan** | `src/classification.py` (`validate_labels`, CLI `validate`) | Audit kode + eksekusi `python -m src.classification validate` | Memvalidasi: (1) jumlah label lengkap (`>= 100`), (2) kelas diizinkan (`0/1`), (3) koordinat & piksel valid, (4) duplikasi ID/koordinat, (5) nilai kosong (`labeler` wajib di tiap baris berlabel + peringatan `confidence`), (6) konsistensi transisi antar-tahun, (7) keterwakilan kedua kelas, (8) sebaran blok spasial 1 km anti-leakage. | `PASS` |
| **Pipeline training & evaluasi komparatif** | `src/classification.py` (`train_and_evaluate`), `notebooks/03_random_forest_training.ipynb`, `tests/smoke_test.py` | Eksekusi `tests/smoke_test.py` dan `nbconvert` pada `03_random_forest_training.ipynb` | `smoke_test.py` lulus penuh (`TEST ONLY` di folder temp OS). Saat label asli tersedia, `train_and_evaluate` otomatis menguji *zero spatial block leakage*, menghasilkan metrik gabungan dan per tahun (`2016`, `2026`), confusion matrix, classification report, serta membandingkan RF vs `MNDWI > 0`, `NDWI > 0`, `MNDWI Otsu`, dan `NDWI Otsu` pada titik uji yang sama. | `PASS` |
| **Ketersediaan label referensi manusia & training final RF** | `dataset/labels/reference_points.csv`, `outputs/classification/`, `outputs/model/` | Eksekusi `python -m src.classification validate` & inspeksi folder output | `0/200` titik terlabeli (`labeler` kosong). Tidak ada label otomatis/sintetis yang disimpan sebagai hasil penelitian; `outputs/classification/` dan `outputs/model/` tetap kosong. | `BLOCKED` |

---

## 2. Bukti Pengujian
- **Perintah pengujian 1:** `python -m src.classification validate`
  - **Output ringkas:** `"status": "BLOCKED"`, `"total_candidate_points": 200`, `"total_labels_filled": 0`, `"duplicates": {"point_id": 0, "xy": 0}`, `"spatial_blocks_1km": {"total_candidate_blocks": 85, "labeled_blocks": 0}`, `"valid_feature_points": {"2016": 200, "2026": 200}`.
- **Perintah pengujian 2:** `python tests/smoke_test.py`
  - **Output:** `OK scaling & QA bit`, `OK normalized difference (pembagi nol & NaN)`, `OK segmentasi & area change 22.5 ha`, `OK RF pipeline berjalan (TEST ONLY, metrik tidak dilaporkan). n_train=258 n_test=142`, `SEMUA SMOKE TEST LULUS`.
- **Perintah pengujian 3:** `python -m jupyter nbconvert --to notebook --execute --inplace notebooks/02b_labeling_interaktif.ipynb notebooks/03_random_forest_training.ipynb`
  - **Output:** Keduanya tereksekusi tanpa error (`exit code 0`), dengan `03_random_forest_training.ipynb` melaporkan status `BLOCKED` secara jujur.

---

## 3. Keputusan Kriteria GO Anggota 3
1. **Pelabelan oleh Anggota 3:** **SIAP DIMULAI (`READY` / `GO`)** — AOI telah ditetapkan tetap oleh pemilik proyek (`aoi/timbulsloko.geojson`), seluruh `feature_stack` selaras, ke-200 titik kandidat valid, panduan & notebook pelabelan interaktif (`notebooks/02b_labeling_interaktif.ipynb`) telah tersedia.
2. **Training Final Random Forest:** **BELUM BOLEH DILAKUKAN (`BLOCKED`)** — menunggu Anggota 3 dan tim mengisi dan memvalidasi minimal 100 (ideal 200) label manusia pada `dataset/labels/reference_points.csv` dan lulus pemeriksaan `python -m src.classification validate`.
