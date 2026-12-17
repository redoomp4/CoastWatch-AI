# CoastWatch AI

**Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest**

Tugas Besar Pengolahan Citra Digital, Kelompok 4, Informatika ITK, Gasal 2026/2027. Acuan: `PRD_CoastWatch_AI_v2.md`, `AGENTS_v2.md`.

> **Peringatan — hasil belum final**
> - `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` masih **DRAFT**. Ketiganya dibuat dari perkiraan atau interpretasi visual agent dan belum disetujui kelompok/dosen.
> - Semua angka jarak transek dan luas perubahan (mis. 195,66 ha daratan→perairan, 369,72 ha perairan→daratan) **belum divalidasi**: belum ada label referensi manusia, data pasang surut, maupun pemeriksaan lapangan. Angka ini juga akan berubah jika AOI, baseline, atau zona dikoreksi. Jangan dikutip sebagai hasil final.
> - Random Forest **final** belum dilatih karena label manusia belum ada. Eksperimen RF eksploratif dengan label AI provisional sudah dijalankan, tetapi hasilnya **bukan** metrik penelitian dan tidak boleh dikutip sebagai hasil final. Lihat `documentation/member_3_random_forest_report.md`.

## Status singkat (2026-12-05)
| Tahap | Status |
|---|---|
| Tahap 1–4: AOI, Landsat 8, preprocessing, NDWI/MNDWI, garis pantai, transek | DONE (AOI/baseline/zona masih DRAFT) |
| Tahap 5–6: Dataset & preprocessing Sentinel-2 L2A (2016 & 2026) | DONE (`66/66 PASS`, selisih 3–4 hari dari Landsat) |
| Tahap 7: Segmentasi final S2, Deteksi Tepi, Kontur S2, Chain Code, Fourier | DONE (`46/46 PASS`, `tests/stage7_test.py` LULUS) |
| Tahap 8: Pengukuran transek Sentinel-2, perubahan luas & evaluasi lintas sensor | **DONE** (`46/46 PASS`, `r=0,9638` LS vs S2, `tests/stage8_test.py` LULUS) |
| Tahap 9: Paket bukti validasi manusia (`src.stage9_evidence`) & UI verifikasi (`src.verification_app`) | **READY / SEDANG BERJALAN** (pelabelan aktif via browser/Colab) |
| Tahap 10: Random Forest final (Anggota 3) | **READY (`BLOCKED`)**: menunggu minimal 100–246 label manusia; QA eksploratif `47/47 PASS` |
| Tahap 11: Laporan akhir & dek presentasi (`stage_11_final_report.md`, `stage_11_presentation_outline.md`) | **DONE (draf lengkap)** (diperbarui angka RF final pasca Tahap 10) |
| Tahap 12: Integrasi Google Colab (`01`, `02`, `02b`, `03`, `04_ringkasan_akhir_tahap1_12.ipynb`) | **DONE** — dieksekusi penuh (`colab_setup.py` + kompatibilitas `scikit-image`) |

Rincian lengkap ada di `documentation/execution_log.md`. Metode dan hasil ada di `documentation/methodology.md`.

## Menjalankan
```bash
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python -m src.stac_acquisition      # 1. cari, pilih, unduh scene (sekitar 3 menit)
.venv\Scripts\python -m src.preprocessing         # 2. masking, scaling, clipping, GeoTIFF
.venv\Scripts\python -m src.stage2                # 3. NDWI/MNDWI, segmentasi, garis pantai, perubahan
.venv\Scripts\python -m src.sentinel2_acquisition     # 4a. dataset Sentinel-2 (opsional bila sudah ada)
.venv\Scripts\python -m src.sentinel2_preprocessing   # 4b. preprocessing & indeks Sentinel-2
.venv\Scripts\python -m src.stage7                    # 4c. segmentasi S2, deteksi tepi, chain code, fourier
.venv\Scripts\python -m src.stage8                    # 4d. pengukuran transek S2 & evaluasi lintas sensor
.venv\Scripts\python -m src.stage9_evidence           # 4e. paket bukti 5 zona meragukan Tahap 9
.venv\Scripts\python -m src.classification template   # 5. template label (sekali saja; tidak menimpa label terisi)
.venv\Scripts\python -m src.member3_audit             # 6. audit fitur/dataset A3
.venv\Scripts\python -m src.ai_labeling build         # 7. rekomendasi label AI (provisional)
.venv\Scripts\python -m src.ai_labeling validate      # 8. validasi skema rekomendasi AI
.venv\Scripts\python -m src.exploratory_rf all        # 9. RF eksploratif (BUKAN final)
.venv\Scripts\python -m src.exploratory_rf qa         # 10. QA output eksploratif
.venv\Scripts\python -m src.verification_app          # 11. aplikasi verifikasi manusia (browser lokal)
.venv\Scripts\python -m src.classification validate   # 12. validasi label manusia
.venv\Scripts\python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv  # 13. RF final (setelah label cukup)
.venv\Scripts\python tests\verification_test.py       # test aplikasi verifikasi
.venv\Scripts\python tests\smoke_test.py              # uji cepat
.venv\Scripts\python tests\member3_test.py            # test integrasi A3
.venv\Scripts\python tests\sentinel2_test.py          # test Sentinel-2
.venv\Scripts\python tests\stage7_test.py             # test Tahap 7 (edge, chain code, fourier)
.venv\Scripts\python tests\stage8_test.py             # test Tahap 8 (transek S2, luas, lintas sensor)
```
### Menjalankan di Google Colab
- **Notebook Master Berbasis Urutan 8 Tahap Pipeline (Disarankan untuk Presentasi & Baca Utuh):**  
  [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/redoomp4/CoastWatch-AI/blob/main/notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb)  
  `notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb` — menyusun seluruh proyek secara runtut mengikuti **8 Tahap Pipeline Proposal B4** (1. Akuisisi → 2. Eksplorasi → 3. Prapemrosesan → 4. Segmentasi → 5. Ekstraksi Fitur → 6. Representasi → 7. Analisis & Diskusi → 8. Validasi Manusia & Random Forest Final).
- **Notebook Modular Per Tahap:** `notebooks/01_acquisition_preprocessing.ipynb`, `02_segmentation_shoreline.ipynb`, `02b_labeling_interaktif.ipynb`, `03_random_forest_training.ipynb`, dan `04_ringkasan_akhir_tahap1_12.ipynb` tetap tersedia dengan bootstrap otomatis (`src/colab_setup.py`).
- Untuk **pelabelan Anggota 3 di Google Colab**, buka `notebooks/02b_labeling_interaktif.ipynb`, set `LAUNCH_WEB_UI = True` (otomatis memakai `proxyPort` / iframe Colab), lalu lanjutkan ke `notebooks/03_random_forest_training.ipynb` setelah label manusia mencukupi.
- Untuk jalur GEE, lihat `documentation/gee_auth.md`.

## Verifikasi manusia (wajib sebelum RF final)
```bash
python -m src.verification_app        # buka http://127.0.0.1:8765
python -m src.verification_app --check  # cek kesehatan data/aplikasi
```
Aplikasi menampilkan crop Landsat asli, marker titik, zoom, false color, dan nilai spektral.
Rekomendasi AI baru muncul setelah keputusan pertama disimpan (blind review); keputusan
manusia tersimpan di `dataset/labels/human_verification.sqlite` dan diekspor ke
`dataset/labels/human_verification.csv`. Target minimum **246 baris** (106 uji independen +
140 latih minimum); disarankan seluruh **400 baris**. Panduan lengkap:
`documentation/verification_guide.md`; audit dan alasan sampel: `documentation/verification_audit.md`.

## Struktur
```
aoi/                 timbulsloko.geojson (DRAFT), baseline_offshore_DRAFT.geojson, zona_tanggul_tol_DRAFT.geojson
dataset/landsat_*/   raster mentah (DN asli SR_B2–B7 + QA_PIXEL)
dataset/labels/      rencana verifikasi, template label, lembar bantu labeling, rekomendasi AI
src/                 config, stac_acquisition, gee_acquisition, preprocessing, indices, segmentation,
                     shoreline, measurement, stage2, classification, figures,
                     ai_labeling, member3_audit, exploratory_rf, verification_plan, verification_app
src/verification_ui/ UI browser verifikasi manusia (HTML/CSS/JS)
notebooks/           01_acquisition_preprocessing, 02_segmentation_shoreline, 02b_labeling_interaktif,
                     03_random_forest_training, 04_ringkasan_akhir_tahap1_12
outputs/             preprocessed/, indices/, masks/, shoreline/, classification/, metrics/, figures/, model/
                     (hasil RF eksploratif di subfolder EXPLORATORY_PROVISIONAL/)
documentation/       metadata.csv, scene_candidates.csv, methodology.md, execution_log.md, labeling_guide.md,
                     verification_guide.md, verification_audit.md,
                     member_3_random_forest_report.md, member3_feature_audit.md, gee_auth.md
tools/build_notebooks.py   pembuat notebook dari src/
```

## Konvensi output
- Raster: EPSG:32649, 30 m, grid identik antar-tahun. Kelas: 0 = daratan, 1 = perairan, 255 = NoData.
- Nama file memuat tahun dan jenis proses, misalnya `landsat_2026_MNDWI_zero_water.tif`.
- Jarak dalam meter, luas dalam hektare. NSM positif = maju ke laut, negatif = mundur ke darat.

## Pembagian kontribusi & jatah verifikasi label (400 baris berurut)
- **Anggota 1 — Thopan**: Data Acquisition & Preprocessing (`src/stac_acquisition.py`, `src/gee_acquisition.py`, `src/preprocessing.py`, `src/asis2_diagnostics.py`, notebook 01) · Jatah pelabelan: **`#1–#67`** (134 baris, 2016 & 2026)
- **Anggota 2 — Alisha**: Image Processing, Segmentation, Shoreline, Edge, Chain Code, Fourier (`src/indices.py`, `segmentation.py`, `shoreline.py`, `measurement.py`, `stage7.py`, `stage8.py`, notebook 02) · Jatah pelabelan: **`#68–#134`** (134 baris, 2016 & 2026)
- **Anggota 3 — Ridho (Muhammad Ridho)**: Pelabelan berbantuan AI, Random Forest & Evaluasi (`src/classification.py`, `src/ai_labeling.py`, `src/member3_audit.py`, `src/exploratory_rf.py`, `src/verification_app.py`, notebook 02b & 03, `documentation/member_3_random_forest_report.md`) · Jatah pelabelan: **`#135–#200`** (132 baris, 2016 & 2026)

Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016/2026 (via Microsoft Planetary Computer).
