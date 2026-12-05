# Execution Log — CoastWatch AI

Status: `DONE` dijalankan dan output diperiksa · `PARTIAL` sebagian · `BLOCKED` menunggu input/akses · `NOT RUN` belum dijalankan.

> **Catatan validasi:** AOI (`aoi/timbulsloko.geojson`), baseline (`aoi/baseline_offshore_DRAFT.geojson`), dan zona tanggul/tol (`aoi/zona_tanggul_tol_DRAFT.geojson`) masih **DRAFT** dan belum disetujui tim. Semua angka jarak transek dan luas perubahan di log ini dan di `outputs/metrics/` **belum divalidasi** (tanpa label referensi, data pasang surut, atau cek lapangan). Status DONE berarti proses berhasil dijalankan, bukan berarti hasilnya sudah tervalidasi.

## 2026-12-03 — Sesi agent (prompt Anggota 1, pipeline penuh)

Lingkungan: Windows 11, Python 3.11 (`.venv`), library di `requirements.txt`. Python 3.15 bawaan tidak dipakai karena belum memiliki library geospasial.

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Audit repository | A1 | DONE | `git status`, `git ls-files` | — | Repo awal hanya berisi `AGENTS_v2.md` dan `PRD_CoastWatch_AI_v2.md`; tidak ada kode/data |
| 2 | AOI GeoJSON | A1 | PARTIAL | — | `aoi/timbulsloko.geojson` | Kotak 10 × 10 km (110,44–110,53 BT; 6,95–6,86 LS) berstatus **DRAFT**, perlu persetujuan kelompok/dosen |
| 3 | Autentikasi GEE | A1 | BLOCKED | `ee.Initialize()` | — | Belum ada credential. Script siap: `src/gee_acquisition.py`, panduan: `documentation/gee_auth.md` |
| 4 | Pencarian & verifikasi scene | A1 | DONE | `python -m src.stac_acquisition` | `documentation/scene_candidates.csv` (49 kandidat), `documentation/metadata.csv` | Lewat STAC Microsoft Planetary Computer (salinan USGS C2 L2). Fraksi awan dihitung pada AOI dari QA_PIXEL |
| 5 | Akuisisi (unduh) | A1 | DONE | (sama) | `dataset/landsat_2016/…raw_SR_QA.tif`, `dataset/landsat_2026/…raw_SR_QA.tif` | SR_B2–B7 + QA_PIXEL, DN asli, grid asli EPSG:32649, 333 × 333 piksel |
| 6 | Masking, scaling, clipping, ekspor | A1 | DONE | `python -m src.preprocessing` | `outputs/preprocessed/*`, `outputs/metrics/preprocessing_stats.csv` | Piksel valid: 99,95 % (2016), 97,36 % (2026). Grid antar-tahun identik |
| 7 | Pasang surut | A1 | BLOCKED | — | — | Belum ada data pasang surut pada jam akuisisi (sekitar 02:48 UTC). Perlu data stasiun BIG/ina-sealevel |
| 8 | NDWI/MNDWI | A2 | DONE | `python -m src.stage2` | `outputs/indices/*` | NDWI jenuh di +1 karena reflektansi NIR air sedikit negatif |
| 9 | Thresholding & segmentasi | A2 | DONE | (sama) | `outputs/masks/*`, `outputs/metrics/segmentation_thresholds.csv` | Metode utama MNDWI > 0. Otsu ditolak dengan bukti (lihat methodology §4) |
| 10 | Ekstraksi garis pantai | A2 | DONE | (sama) | `outputs/shoreline/shoreline_{2016,2026}.geojson` | Kontur mask laut; batas AOI dan NoData dibuang |
| 11 | Pengukuran perubahan | A2 | PARTIAL | (sama) | `outputs/metrics/transect_distances_2016_2026.csv`, `area_change_2016_2026.csv`, `stage2_summary.json` | Berjalan, tetapi baseline dan zona tanggul/tol masih **DRAFT** hasil interpretasi visual agent, perlu disetujui tim |
| 12 | Visualisasi | A1/A2 | DONE | `src/figures.py` | `outputs/figures/01…07*.png` | Setiap figur memuat judul, legenda, satuan, dan atribusi USGS |
| 13 | Template label | A3 | DONE | `python -m src.classification template` | `dataset/labels/reference_points.csv`, `…TEMPLATE.geojson`, `labeling_sheet_{2016,2026}.png` | 200 titik kandidat (140 acak + 60 dekat pantai), label **kosong** |
| 14 | Label referensi | A3 + tim | BLOCKED | — | — | Butuh interpretasi visual manusia. Panduan: `documentation/labeling_guide.md` |
| 15 | Training & evaluasi RF | A3 | BLOCKED | `python -m src.classification train` | — | Kode selesai dan lulus smoke test (TEST ONLY). Akan berjalan otomatis setelah ≥ 100 label terisi |
| 16 | Notebook 01/02/03 | semua | DONE | `jupyter nbconvert --execute` | `notebooks/*.ipynb` | Ketiga notebook dieksekusi tanpa error; notebook 03 menampilkan status BLOCKED |
| 17 | Smoke test | — | DONE | `python tests/smoke_test.py` | — | Seluruh tes lulus. Metrik RF dari label sintetis **tidak dilaporkan** |
| 18 | Commit/push | — | NOT RUN | — | — | Menunggu persetujuan pengguna |

### Langkah berikutnya
1. Tim menyetujui atau mengoreksi AOI, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson`, lalu menjalankan ulang `python -m src.stage2`.
2. Tim mengisi `label_2016`/`label_2026` (minimal 100, idealnya 200 titik), lalu menjalankan `python -m src.classification train` atau notebook 03.
3. (Opsional) Autentikasi GEE, lalu `python -m src.gee_acquisition --project <ID> --no-download` untuk verifikasi silang Product ID.
4. Cari data pasang surut untuk 2016-09-04 dan 2026-08-31 sekitar 02:48 UTC.

## 2026-12-03 — Sesi agent (prompt Anggota 2 — Audit, Image Processing, Segmentation, Shoreline, Visualisasi)

Lingkungan: Windows 11, Python 3.12 (`rasterio 1.5.2`, `geopandas 1.2.1`, `shapely 2.2.0`, `scikit-image 0.26.0`, `scikit-learn 1.8.0`).

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Audit dataset & hasil Anggota 1 | A2 | DONE | Pemeriksaan Python `rasterio` + `geopandas` | — | Raw & preprocessed 2016/2026 terverifikasi: `EPSG:32649`, 30 m, 333×333 piksel identik; valid 99,95 % (2016) & 97,36 % (2026); pusat Desa Timbulsloko (`110,5125° BT; -6,8989° LS`) berada di dalam AOI (`98,928 km²`). CRS `EPSG:32649` disetujui A2 |
| 2 | Audit AOI, baseline, zona tol | A2 | PARTIAL | Pemeriksaan koordinat & overlay visual | `aoi/*.geojson` | Secara teknis valid untuk pengukuran (0 transek error di baseline, 43 transek zona tol terpisah dari 60 transek pesisir alami), tetapi tetap berstatus **DRAFT** sampai disetujui seluruh anggota tim/dosen |
| 3 | Indeks air (NDWI & MNDWI) | A2 | DONE | `python -m src.stage2` | `outputs/indices/landsat_{2016,2026}_{NDWI,MNDWI}.tif` | NDWI jenuh di +1 pada 60,0 % (2016) & 53,1 % (2026) piksel valid akibat NIR air sedikit negatif; MNDWI bimodal bersih (jenuh ≤ 0,2 %) |
| 4 | Segmentasi & perbandingan NDWI vs MNDWI | A2 | DONE | `python -m src.stage2` | `outputs/masks/*`, `segmentation_thresholds.csv`, `ndwi_vs_mndwi_agreement.csv` | Kesepakatan NDWI vs MNDWI: **94,91 % (2016)** dan **96,13 % (2026)** pada ambang `0` (lebih konsisten daripada Otsu: 90,46 % & 83,45 %). Otsu MNDWI gagal di *plume* keruh (`0,2695` & `0,3164`) |
| 5 | Ekstraksi garis pantai | A2 | DONE | `python -m src.stage2` | `outputs/shoreline/shoreline_{2016,2026}.geojson` | 33 segmen / total 72.554,7 m (2016) dan 29 segmen / total 35.223,4 m (2026), CRS `EPSG:32649`, bersih artefak < 300 m & batas NoData |
| 6 | Analisis perubahan & pasang surut | A2 | PARTIAL | `python -m src.stage2` | `transect_distances_2016_2026.csv`, `area_change_2016_2026.csv`, `stage2_summary.json` | Luas (`water`): 195,66 ha daratan→perairan, 369,72 ha perairan→daratan. NSM median pesisir alami −15 m (rata-rata −276 m, n=42); zona tanggul/tol +1.570 m (n=43). **Belum divalidasi data pasang surut** (BIG/Ina-Sealevel 02:48 UTC belum tersedia) |
| 7 | Visualisasi & perbaikan figur | A2 | DONE | `python -m src.figures` | `outputs/figures/01…08*.png` (13 figur) | Perbaikan tumpang tindih label di `02_ndwi_mndwi.png` dan `07_transect_distance_2016_2026.png`; penambahan garis `ambang=0` di `03_histogram_otsu.png`; penambahan `04_mask_NDWI_{zero,otsu}.png`, `04b_before_after_ndwi_mndwi.png`, dan `08_summary_charts_2016_2026.png` |
| 8 | Eksekusi ulang Notebook 02 | A2 | DONE | `jupyter nbconvert --execute --inplace notebooks/02_segmentation_shoreline.ipynb` | `notebooks/02_segmentation_shoreline.ipynb` | Dieksekusi penuh tanpa error; seluruh tabel, figur baru, dan interpretasi abrasi/pasang surut/musim/sedimentasi tersimpan |
| 9 | Verifikasi serah terima ke A3 | A2 → A3 | DONE | Pemeriksaan `CL.feature_stack` & `smoke_test.py` | — | Stack 8 fitur `(8, 333, 333)` untuk 2016 & 2026 siap; seluruh smoke test lulus |
| 10 | Training & evaluasi Random Forest | A3 | BLOCKED | `python -m src.classification train` | — | Tetap `BLOCKED` (0/200 label terisi di `dataset/labels/reference_points.csv`; menunggu pelabelan manual manusia) |
| 11 | Commit / push GitHub | — | NOT RUN | — | — | Menunggu persetujuan pengguna |

## 2026-12-03 — Sesi finalisasi A1 & A2, perbaikan audit, validasi pasut/GEE, dan persiapan A3

Lingkungan: Windows 11, Python 3.12.6 (`rasterio`, `geopandas`, `shapely`, `pyproj`, `scikit-image`, `scikit-learn`).

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Perbaikan FAIL 4.3 (konsistensi shoreline vs transek) | A2 | DONE | `python -m src.stage2` | `src/shoreline.py`, `src/measurement.py`, `shoreline_*.geojson`, `transect_distances_2016_2026.csv` | Hilangkan dilasi NoData berlebihan (`_edge_is_valid`), `MIN_LINE_LENGTH_M=60`, ukur perpotongan vektor langsung; galat titik *hit* ke vektor turun dari maks 1.262 m menjadi `< 0,05 m` |
| 2 | Perbaikan FAIL 4.4 (zona T029, evaluasi T038/39/43, luas per zona) | A2 | DONE | `python -m src.stage2` | `src/measurement.py`, `src/stage2.py`, `area_change_2016_2026.csv`, `stage2_summary.json` | `T029` kini `tanggul_laut_tol` (45 tol, 58 alami); penandaan objektif `offshore_island_2016` & `change_context`; luas `water` dipecah per zona (`+210,51 ha` tol vs `-36,45 ha` alami) |
| 3 | Perbaikan FAIL 5.4 & peta validasi zona | A2 | DONE | `python -m src.figures` | `src/figures.py`, `outputs/figures/07_*.png`, `08_*.png`, `09_zone_baseline_validation.png` | Arsiran zona aktual, `NaN` ditandai `×` (tidak digambar 0), grafik luas global vs zona, serta peta rekomendasi koridor tol (`DRAFT` tetap tidak diubah) |
| 4 | Validasi geospasial & CRS (`32649` vs `32749`) | A1/A2 | PARTIAL | Pemeriksaan `pyproj` & `check_alignment()` | `documentation/geospatial_validation_report.md`, `zone_validation_report.md` | CRS `EPSG:32649` terverifikasi (`dy = +10.000.000 m` murni terhadap `32749`); `timbulsloko.geojson`, `baseline_offshore_DRAFT.geojson`, & `zona_tanggul_tol_DRAFT.geojson` menunggu persetujuan final |
| 5 | Cek GEE & perbaikan docstring CRS | A1 | BLOCKED | `python -m src.gee_acquisition --check-only` | `src/gee_acquisition.py`, `src/stac_acquisition.py`, `documentation/gee_integration_report.md` | `earthengine-api` & kredensial belum tersedia di Python lokal; modul cross-check siap, jalur Planetary Computer tetap dipertahankan |
| 6 | Data pasang surut resmi (IOC `sema` / BIG) | A1 | PARTIAL | Kueri API IOC `sema` (`2016-09-04` & `2026-08-31`) | `documentation/tidal_data_report.md` | Data observasi 1-menit `prs` tersedia: 2016 = `1,0677 m` (`+0,211 m` / `84,3%` rentang harian) vs 2026 = `1,6820 m` (`+0,309 m` / `92,4%` rentang harian); koreksi absolut terblokir offset re-instalasi 2022 |
| 7 | Fasilitas & validasi pelabelan Anggota 3 | A3 | DONE | `python -m src.classification validate`, `nbconvert --execute` | `src/classification.py`, `notebooks/02b_labeling_interaktif.ipynb`, `documentation/labeling_guide.md`, `member3_preparation_report.md` | 8 kriteria validasi label aktif, komparasi Otsu + metrik per tahun siap di `train_and_evaluate()`, 200/200 titik valid; pelabelan siap dimulai (`READY`), training RF tetap `BLOCKED` menunggu label manusia |
| 8 | Eksekusi ulang seluruh notebook & smoke test | semua | DONE | `python tests/smoke_test.py`, `jupyter nbconvert --execute --inplace` | `notebooks/01`, `02`, `02b`, `03` | Seluruh 4 notebook & smoke test lulus tanpa error |
| 9 | Commit / push GitHub | — | NOT RUN | — | — | Menunggu persetujuan pengguna |

## 2026-12-03 — Sesi agent (prompt Anggota 3 — audit fitur, pelabelan AI, RF eksploratif, shoreline, test)

Lingkungan: Windows 11, Python 3.12.6 (`numpy 2.2.6`, `pandas 2.3.3`, `rasterio 1.5.2`, `scikit-learn 1.8.0`, `geopandas 1.2.1`, `scipy 1.17.1`, `matplotlib 3.10.8`).

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Audit dataset & feature stack | A3 | DONE | `python -m src.member3_audit` | `outputs/metrics/member3_feature_audit.json`, `documentation/member3_feature_audit.md` | PASS: CRS `EPSG:32649`, 30 m, 333×333, grid identik, 8 fitur urut tetap, 109.901 (2016) & 107.060 (2026) piksel valid-8, valid mask cocok 100% |
| 2 | Pelabelan berbantuan AI | A3 | DONE — provisional | `python -m src.ai_labeling build` | `dataset/labels/ai_label_recommendations.csv` (400 baris), `..._wide.csv`, `ai_label_review_queue.csv`, `ai_labeling_metadata.json` | 2016: 32 Land/165 Water/3 Uncertain; 2026: 38/160/2; status 395 `AI_PROVISIONAL` + 5 `UNCERTAIN`; 0 `HUMAN_VERIFIED` |
| 3 | Validasi rekomendasi AI | A3 | PASS | `python -m src.ai_labeling validate` | `outputs/metrics/member3_ai_labeling_summary.json` | 400 baris, 200 titik, 85 blok 1 km, tanpa masalah pemblokir; PASS skema ≠ validasi kebenaran |
| 4 | Antrean review manusia | A3 | DONE | (bagian `build`) | `dataset/labels/ai_label_review_queue.csv` | 78 baris prioritas P1/P2; confidence = prioritas review, bukan probabilitas terkalibrasi |
| 5 | Verifikasi manusia | A3 + tim | BLOCKED | `template-human` → diisi manusia → `apply-human` | `dataset/labels/human_verification_template.csv` (400 baris, kosong) | 0/200 label di `reference_points.csv`; tidak ada label yang dibuat otomatis |
| 6 | RF eksploratif (semua label provisional) | A3 | DONE — eksploratif | `python -m src.exploratory_rf all` | `outputs/metrics/EXPLORATORY_PROVISIONAL/`, `outputs/model/EXPLORATORY_PROVISIONAL/random_forest.joblib` | 395 sampel; split blok 1 km 254/141 (59/26 blok); 200 trees, `max_depth=None`, `max_features=log2`; CV F1 macro 0,9883 |
| 7 | Evaluasi RF eksploratif | A3 | DONE — eksploratif | (sama) | `rf_evaluation.json`, `rf_metrics_test.csv`, `rf_confusion_matrix.png`, `rf_feature_importance.png` | Uji n=141: accuracy 0,9858; balanced acc 0,9648; F1 macro 0,9648; MCC 0,9295; confusion `[[15,1],[1,124]]`; bootstrap accuracy 95% CI 0,9645–1,0. **Bukan metrik penelitian** |
| 8 | Analisis sensitivitas High+Medium | A3 | DONE — eksploratif | (bagian `all`) | `outputs/metrics/EXPLORATORY_PROVISIONAL/sensitivity_high_medium/` | 324 sampel (220/104); hanya 7 titik daratan uji; accuracy/F1 1,0 → tidak stabil, bukan validasi |
| 9 | Prediksi raster 2016 & 2026 | A3 | DONE — eksploratif | (bagian `all`) | `outputs/classification/EXPLORATORY_PROVISIONAL/rf_landwater_{2016,2026}.tif`, `rf_water_probability_*.tif`, `rf_landwater_clean_*.tif`, `rf_sea_*.tif` | CRS/transform/shape/NoData diverifikasi; NoData sesuai valid mask; kelas 0/1/255 |
| 10 | Perbandingan metode | A3 | DONE — eksploratif | `python -m src.exploratory_rf compare` | `method_comparison_test.csv`, `method_pixel_agreement.csv`, `method_area_comparison.csv`, `method_area_change_comparison.csv` | Titik uji: RF 0,9858 vs MNDWI>0 0,9858 vs NDWI>0 0,9929; kesepakatan piksel RF–MNDWI 94,12%/95,58%; perubahan bersih RF clean +43,20 ha vs MNDWI +174,06 ha. **Sirkular, bukan bukti superioritas** |
| 11 | Integrasi shoreline | A3 | DONE — eksploratif | `python -m src.exploratory_rf shoreline` | `outputs/shoreline/EXPLORATORY_PROVISIONAL/`, `shoreline_integration.json`, `rf_transect_distances.csv`, `rf_vs_mndwi_transect_comparison.csv` | RF 2016 35 segmen/112.280,4 m vs MNDWI 35/73.720,3 m; median jarak RF→MNDWI 46,63 m (2016) & 21,21 m (2026); transek: 83 dibandingkan, median selisih NSM −42,2 m, 38 transek |selisih|>100 m |
| 12 | Visualisasi eksploratif | A3 | DONE | (bagian `all`/`compare`/`shoreline`) | `outputs/figures/EXPLORATORY_PROVISIONAL/` (6 figur), `outputs/metrics/EXPLORATORY_PROVISIONAL/*.png` (3 figur) | Peta prediksi, perbandingan metode, peta beda RF–MNDWI, luas, shoreline, transek, confusion matrix, importance, metrik |
| 13 | QA output | A3 | PASS | `python -m src.exploratory_rf qa` | `outputs/metrics/EXPLORATORY_PROVISIONAL/output_validation.json` | 47/47 pemeriksaan PASS; output final tidak dibuat; output A2 tetap ada; 0 label manusia |
| 14 | Test integrasi A3 | A3 | PASS | `python tests/member3_test.py` | `tests/member3_test.py` | 5 kelompok test lulus: skema AI, feature stack, split+RF, raster/model, reproducibility |
| 15 | Smoke test lama | semua | PASS | `python tests/smoke_test.py` | — | Scaling/QA, indeks, segmentasi, RF pipeline TEST ONLY lulus |
| 16 | Training/evaluasi RF final | A3 | BLOCKED | `python -m src.classification train` | — | 0/200 label manusia; output final `outputs/model/random_forest.joblib` & `outputs/metrics/rf_evaluation.json` sengaja tidak dibuat |
| 17 | Commit/push | — | NOT RUN | — | — | Menunggu persetujuan pengguna; tidak ada commit/push/merge/reset |

### Catatan penting sesi A3
1. **Semua hasil RF di sesi ini eksploratif.** Label sumber `AI_PROVISIONAL`/`UNCERTAIN`; tidak ada ground truth manusia. Angka tinggi akibat sirkularitas label–fitur dan sampel daratan uji yang kecil (16 titik; 5 pada 2016).
2. **Output final tidak ditimpa.** Eksperimen memakai folder `EXPLORATORY_PROVISIONAL`; output A2 (shoreline, mask, metrik) dan AOI/baseline/zona DRAFT tidak diubah.
3. **Shoreline RF belum stabil.** Panjang 2016 112,3 km vs MNDWI 73,7 km; perbedaan ekor panjang. Jangan mengganti shoreline A2 tanpa validasi.
4. **Langkah berikutnya:** verifikasi manusia minimal 100–200 label (prioritas dari `ai_label_review_queue.csv`), lalu `python -m src.classification validate` dan `train`. Detail metode, angka, dan keterbatasan ada di `documentation/member_3_random_forest_report.md`.

## 2026-12-03 — Sesi agent (aplikasi verifikasi manusia, rencana sampel 400 baris)

Lingkungan sama (Windows 11, Python 3.12.6). Tidak ada commit/push/merge/reset.

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Audit kelayakan verifikasi | A3 | PASS | pemeriksaan skema/geospasial | — | 400 baris template, 200 titik unik, 0/200 label, 2016/2026 benar, 200/200 titik valid, raster 333×333 EPSG:32649 |
| 2 | Rencana sampel representatif | A3 | DONE | `python -m src.verification_plan` | `dataset/labels/verification_plan.csv`, `verification_plan_summary.json` | 400 baris; minimum **246** = 140 latih + 106 uji; 25 blok uji 1 km; semua 70 AI-Land & 5 AI-Uncertain masuk; fase P1/P2/P3/P4 = 7/102/137/154 |
| 3 | Aplikasi verifikasi browser | A3 | DONE | `python -m src.verification_app` | `src/verification_app.py`, `src/verification_ui/` | Server stdlib + SQLite; crop Landsat asli, marker, zoom, false color, spektral; blind review; simpan/revisi; backup/export/sync; health check |
| 4 | Integritas data | A3 | PASS | `python tests/verification_test.py` | `tests/verification_test.py` | AI sumber byte-identik; `reference_points.csv` produksi tetap 0/200; tidak ada auto-verifikasi; label manual tidak ditimpa; restart persisten |
| 5 | Holdout final | A3 | SIAP | `python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv` | `src/classification.py` | 294 TRAIN / 106 TEST; 25 blok uji; tanpa tumpang tindih TRAIN/TEST; training tetap BLOCKED tanpa label |
| 6 | Test regresi | semua | PASS | `tests/verification_test.py`, `tests/member3_test.py`, `tests/smoke_test.py` | — | Ketiga suite lulus; QA 47/47; pipeline lama utuh |
| 7 | Validasi & training final | A3 | BLOCKED | `python -m src.classification validate`, `train --holdout-plan ...` | — | 0 label; minimal 100; model final & `rf_evaluation.json` sengaja tidak dibuat |
| 8 | Dokumentasi | A3 | DONE | — | `documentation/verification_guide.md`, `verification_audit.md`, `labeling_guide.md`, `README.md` | Panduan bahasa Indonesia, alasan 246/400, lokasi hasil, batas risiko |
| 9 | Commit/push | — | NOT RUN | — | — | Menunggu persetujuan pengguna |

### Catatan penting sesi verifikasi
1. **Belum ada label manusia.** Agent hanya menyediakan alat; 0/200 label tetap 0 sampai pengguna menyimpan keputusan nyata.
2. **Target minimum 246, bukan 240.** 25 blok uji terpilih berisi 106 baris (53 titik × 2 tahun) + 140 latih. Disarankan tetap 400 baris karena hanya ada 70 baris AI-Land.
3. **Blind review.** AI tidak dikirim ke UI sebelum keputusan pertama; setelah itu AI tampil sebagai pembanding dan koreksi tetap masuk riwayat.
4. **Langkah berikutnya:** jalankan `python -m src.verification_app`, isi minimal 246 baris (disarankan 400), lalu `python -m src.classification validate` dan `train --holdout-plan dataset/labels/verification_plan.csv`.

## 2026-12-04 — Sesi Tahap 6 (Sentinel-2 dataset & preprocessing, commit `94aa3fb`)

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Akuisisi & preprocessing Sentinel-2 | A2 | DONE | `python -m src.sentinel2_acquisition`, `src.sentinel2_preprocessing` | `dataset/sentinel2/raw/`, `outputs/sentinel2/`, `sentinel2_metadata.csv` | S2A 2016-09-01 (baseline 02.12, offset 0) & S2B 2026-09-04 (baseline 05.12, offset -1000); translasi 32749→32649 tanpa resampling |
| 2 | Validasi & unit test Sentinel-2 | A2 | PASS | `python -m src.sentinel2_validation`, `tests/sentinel2_test.py` | `outputs/sentinel2/metrics/s2_validation_checks.csv` | 66/66 cek PASS; 6/6 unit test lulus; `smoke_test.py` lulus |

## 2026-12-04 — Sesi Tahap 7 & Audit Anggota 3 (Windows 11, Python 3.14 `.venv`)

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Audit Tahap 1–6 & Anggota 3 | A3 + pipeline | PASS (dengan catatan) | `tests/smoke_test.py`, `tests/sentinel2_test.py`, `src.sentinel2_validation`, `src.member3_audit`, `src.classification validate` | `outputs/metrics/member3_feature_audit.json` | 66/66 S2 PASS; `smoke_test` PASS; `member3_audit` PASS; `reference_points.csv` baru terisi 1/200 (`point_id=152`, 2016 `LAND`) sehingga `classification train` tetap `BLOCKED` |
| 2 | Finalisasi segmentasi Sentinel-2 | A2 / pipeline | DONE | `python -m src.sentinel2_segmentation` | `outputs/sentinel2/masks/*_{clean_water,sea}.tif`, `s2_segmentation_thresholds.csv`, `s2_07_threshold_morphology_sea.png` | `MNDWI > 0` + morfologi (`3×3`, `90 px` @ 10 m) + `sea_mask` ditetapkan sebagai metode utama S2 (kesesuaian air vs Landsat 97,48% & 98,35%); 6 mask mentah Tahap 6 tidak disentuh |
| 3 | Kontur Sentinel-2 & deteksi tepi | A2 / pipeline | DONE | `python -m src.edge_detection` | `outputs/sentinel2/shoreline/s2_shoreline_*.geojson`, `outputs/edges/*.tif` (16 file), `edge_detection_evaluation.csv`, `shoreline_contour_comparison.csv` | Sobel, Canny, & batas morfologi aman NoData pada Landsat & Sentinel-2; median jarak kontur LS vs S2 ~15,0 m |
| 4 | Chain Code & Fourier Descriptor | A2 / pipeline | DONE | `python -m src.contour_representations` | `outputs/contours/*_{chain_codes,fourier_descriptors}.json`, `chain_code_*.csv`, `fourier_*.csv` | Freeman 8-arah Moore-Neighbor lossless (`max_reconstruction_pixel_error = 0` di semua sensor); Fourier `N=512` (RMSE `0,000 m` pada `K=256`) |
| 5 | Visualisasi & validasi Tahap 7 | A2 / pipeline | PASS | `python -m src.stage7`, `tests/stage7_test.py` | `outputs/figures/stage7/01..07_*.png`, `stage7_validation_checks.csv`, `stage7_summary.json` | **46/46 cek Tahap 7 PASS**; **4/4 unit test `stage7_test.py` lulus**; **73/73 file baseline SHA-256 utuh (0 berubah)** |
| 6 | Dokumentasi Tahap 7 | A3 + pipeline | DONE | — | `stage_7_edge_contour_chain_fourier_report.md`, `progress_report_stage7.md`, pembaruan `stage_5_...md` & `execution_log.md` | Ketentuan 1–7 PCD kini berstatus `PASS`; siap lanjut ke Tahap 8 & pelabelan manusia Anggota 3 |

## 2026-12-04 — Sesi Perbaikan Anggota 3, Kepatuhan PRD/AGENTS, & Integrasi Google Colab

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Perbaikan QA & test Anggota 3 | A3 | PASS | `python -m src.exploratory_rf qa`, `tests/member3_test.py`, `tests/verification_test.py` | `src/exploratory_rf.py`, `tests/verification_test.py` | QA 47/47 PASS (konsisten saat `reference_points.csv` sudah terisi 1 label manusia `point_id=152`); `verification_test` memakai salinan sementara bersih tanpa menyentuh file produksi |
| 2 | Kelengkapan evaluasi Anggota 3 | A3 | DONE | `python tests/smoke_test.py` | `src/classification.py` | Tambah `DEFAULT_HOLDOUT_PLAN`, `rf_method_comparison.csv` (vs MNDWI>0, MNDWI Otsu, NDWI>0, NDWI Otsu), `rf_feature_importance.png`, `rf_raster_comparison.csv`, dan peta `10_rf_prediction_comparison.png`; training final tetap `BLOCKED` menunggu label manusia |
| 3 | Integrasi Google Colab & UI proxy | semua | DONE | `python tools/build_notebooks.py`, `jupyter nbconvert --execute` | `requirements.txt`, `src/colab_setup.py`, `src/verification_app.py`, `src/verification_ui/*`, `notebooks/01..03.ipynb` | Path relatif `api/` & `static/` agar UI verifikasi bekerja di proxy Colab; `start_background_server()` & `record_human_decision()`; bootstrap Colab + opsi Google Drive di ke-4 notebook; ke-4 notebook dieksekusi penuh tanpa error |
| 4 | Atribusi PRD §11 & sinkronisasi dok | semua | DONE | `python -m src.sentinel2_figures`, `python -m src.stage7` | `src/sentinel2_config.py`, `documentation/metadata.csv`, `documentation/methodology.md`, `README.md` | Atribusi Sentinel-2 sesuai PRD (`Contains modified Copernicus Sentinel data`); `tide_condition` di `metadata.csv` disinkronkan dengan `tidal_data_report.md`; angka `methodology.md` & `README.md` mutakhir |

## 2026-12-05 — Sesi Tahap 8–12 & Kompatibilitas Colab (`scikit-image` + 5 Notebook)

| # | Tahap | Pemilik | Status | Perintah | Output | Catatan |
|---|---|---|---|---|---|---|
| 1 | Perbaikan `scikit-image` Colab & auto-sync Drive | semua | DONE | `tests/smoke_test.py` (commit `074f2a2`) | `src/segmentation.py`, `src/sentinel2_segmentation.py`, `src/figures.py`, `src/colab_setup.py`, `tools/build_notebooks.py` | Helper `remove_small_objects_compat` / `remove_small_holes_compat` & `boxplot` compat; auto-fetch `origin/main -- src tools tests requirements.txt` di Drive Colab tanpa menyentuh `dataset/labels/` |
| 2 | Tahap 8: Transek Sentinel-2, perubahan luas & evaluasi lintas sensor | A2 / pipeline | PASS | `python -m src.stage8`, `tests/stage8_test.py` | `src/stage8.py`, `outputs/sentinel2/{shoreline,metrics}/s2_transect*`, `outputs/metrics/multisensor_*_2016_2026.csv`, `stage8_*.csv`, `outputs/figures/stage8/01..04_*.png` | **46/46 PASS** (`82/103` transek S2 terukur; `71` berpasangan LS vs S2: `r=0,9638`, arah cocok `88,73%`; agreement luas `water/clean_water` 4-citra `95,73%`); aturan cirrus lepas pantai `>500 m` aman dari NoData pantai |
| 3 | Tahap 9: Paket bukti visual validasi manusia | A3 | DONE / IN PROGRESS | `python -m src.stage9_evidence` | `src/stage9_evidence.py`, `outputs/metrics/stage9_doubtful_zones_checklist.csv`, `stage9_summary.json`, `outputs/figures/stage9/01_human_validation_evidence_pack.png`, `documentation/stage_9_human_validation_pack.md` | *Read-only* terhadap `dataset/labels/`; 5 zona meragukan diringkas; pelabelan aktif manusia berjalan via `http://127.0.0.1:8765/` |
| 4 | Tahap 10–12: Laporan akhir, outline presentasi & notebook `04` | semua + A3 | DONE (RF `BLOCKED` oleh ambang label) | `python tools/build_notebooks.py`, `nbconvert --execute`, seluruh 6 test suite | `documentation/stage_8_*.md`, `stage_9_*.md`, `stage_11_*.md`, `notebooks/01..04_*.ipynb` | **8/8 ketentuan PCD PASS**; 5 notebook (`01`, `02`, `02b`, `03`, `04_ringkasan_akhir_tahap1_12.ipynb`) berjalan penuh lokal & siap Colab; training RF final otomatis terbuka setelah `>= 100` label manusia |
