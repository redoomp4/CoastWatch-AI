# CoastWatch AI

**Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest**

Tugas Besar Pengolahan Citra Digital, Kelompok 4, Informatika ITK, Gasal 2026/2027. Acuan: `PRD_CoastWatch_AI_v2.md`, `AGENTS_v2.md`.

> **Peringatan — hasil belum final**
> - `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` masih **DRAFT**. Ketiganya dibuat dari perkiraan atau interpretasi visual agent dan belum disetujui kelompok/dosen.
> - Semua angka jarak transek dan luas perubahan (mis. 195,66 ha daratan→perairan, 369,72 ha perairan→daratan) **belum divalidasi**: belum ada label referensi, data pasang surut, maupun pemeriksaan lapangan. Angka ini juga akan berubah jika AOI, baseline, atau zona dikoreksi. Jangan dikutip sebagai hasil final.
> - Random Forest belum dilatih (label belum ada), sehingga belum ada metrik evaluasi.

## Status singkat (2026-12-03)
| Tahap | Status |
|---|---|
| AOI, akuisisi Landsat 8 2016 & 2026, preprocessing | DONE (AOI masih DRAFT) |
| NDWI/MNDWI, segmentasi, garis pantai | DONE |
| Pengukuran perubahan (transek, luas) | PARTIAL (baseline dan zona masih DRAFT) |
| Random Forest | BLOCKED: menunggu label manual (`documentation/labeling_guide.md`) |

Rincian lengkap ada di `documentation/execution_log.md`. Metode dan hasil ada di `documentation/methodology.md`.

## Menjalankan
```bash
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python -m src.stac_acquisition      # 1. cari, pilih, unduh scene (sekitar 3 menit)
.venv\Scripts\python -m src.preprocessing         # 2. masking, scaling, clipping, GeoTIFF
.venv\Scripts\python -m src.stage2                # 3. NDWI/MNDWI, segmentasi, garis pantai, perubahan
.venv\Scripts\python -m src.classification template  # 4. template label (sekali saja; tidak menimpa label terisi)
.venv\Scripts\python -m src.classification train  # 5. RF (setelah label diisi)
.venv\Scripts\python tests\smoke_test.py          # uji cepat
```
Bisa juga lewat notebook `notebooks/01…03` (jalankan dari folder `notebooks/` atau root). Jalur GEE: `documentation/gee_auth.md`. Untuk Colab/Drive, set environment variable `COASTWATCH_ROOT` ke folder proyek.

## Struktur
```
aoi/                 timbulsloko.geojson (DRAFT), baseline_offshore_DRAFT.geojson, zona_tanggul_tol_DRAFT.geojson
dataset/landsat_*/   raster mentah (DN asli SR_B2–B7 + QA_PIXEL)
dataset/labels/      template label + lembar bantu labeling
src/                 config, stac_acquisition, gee_acquisition, preprocessing, indices, segmentation,
                     shoreline, measurement, stage2, classification, figures
notebooks/           01_acquisition_preprocessing, 02_segmentation_shoreline, 03_random_forest_training
outputs/             preprocessed/, indices/, masks/, shoreline/, classification/, metrics/, figures/, model/
documentation/       metadata.csv, scene_candidates.csv, methodology.md, execution_log.md, labeling_guide.md, gee_auth.md
tools/build_notebooks.py   pembuat notebook dari src/
```

## Konvensi output
- Raster: EPSG:32649, 30 m, grid identik antar-tahun. Kelas: 0 = daratan, 1 = perairan, 255 = NoData.
- Nama file memuat tahun dan jenis proses, misalnya `landsat_2026_MNDWI_zero_water.tif`.
- Jarak dalam meter, luas dalam hektare. NSM positif = maju ke laut, negatif = mundur ke darat.

## Pembagian kontribusi
- **Anggota 1**: Data Acquisition & Preprocessing (`src/stac_acquisition.py`, `src/gee_acquisition.py`, `src/preprocessing.py`, notebook 01)
- **Anggota 2**: Image Processing, Segmentation, Shoreline (`src/indices.py`, `segmentation.py`, `shoreline.py`, `measurement.py`, notebook 02)
- **Anggota 3**: Random Forest & Evaluasi (`src/classification.py`, notebook 03)

Landsat imagery courtesy of the U.S. Geological Survey.
