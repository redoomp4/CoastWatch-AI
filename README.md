# CoastWatch AI

**Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest**

Tugas Besar Pengolahan Citra Digital, Kelompok 4, Informatika ITK, Gasal 2026/2027. Acuan: `PRD_CoastWatch_AI_v2.md`, `AGENTS_v2.md`.

> **Peringatan — hasil belum final**
> - `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` masih **DRAFT**. Ketiganya dibuat dari perkiraan atau interpretasi visual agent dan belum disetujui kelompok/dosen.
> - Semua angka jarak transek dan luas perubahan (mis. 195,66 ha daratan→perairan, 369,72 ha perairan→daratan) **belum divalidasi**: belum ada label referensi manusia, data pasang surut, maupun pemeriksaan lapangan. Angka ini juga akan berubah jika AOI, baseline, atau zona dikoreksi. Jangan dikutip sebagai hasil final.
> - Random Forest **final** belum dilatih karena label manusia belum ada. Eksperimen RF eksploratif dengan label AI provisional sudah dijalankan, tetapi hasilnya **bukan** metrik penelitian dan tidak boleh dikutip sebagai hasil final. Lihat `documentation/member_3_random_forest_report.md`.

## Status singkat (2026-12-03)
| Tahap | Status |
|---|---|
| AOI, akuisisi Landsat 8 2016 & 2026, preprocessing | DONE (AOI masih DRAFT) |
| NDWI/MNDWI, segmentasi, garis pantai | DONE |
| Pengukuran perubahan (transek, luas) | PARTIAL (baseline dan zona masih DRAFT) |
| Rekomendasi label AI (200 titik × 2 tahun) | DONE — provisional; 395 `AI_PROVISIONAL` + 5 `UNCERTAIN`, 0 `HUMAN_VERIFIED` |
| Rencana sampel verifikasi (400 baris, minimum 246) | DONE — `dataset/labels/verification_plan.csv` |
| Aplikasi verifikasi manusia (browser lokal) | SIAP — `python -m src.verification_app`; menunggu keputusan manusia |
| Random Forest final | **BLOCKED**: 0/200 label manusia (`documentation/verification_guide.md`) |
| Random Forest eksploratif | DONE — `EXPLORATORY_PROVISIONAL`, bukan hasil penelitian |
| Audit fitur, QA output, test A3 | PASS (QA 47/47; `tests/member3_test.py`) |

Rincian lengkap ada di `documentation/execution_log.md`. Metode dan hasil ada di `documentation/methodology.md`.

## Menjalankan
```bash
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python -m src.stac_acquisition      # 1. cari, pilih, unduh scene (sekitar 3 menit)
.venv\Scripts\python -m src.preprocessing         # 2. masking, scaling, clipping, GeoTIFF
.venv\Scripts\python -m src.stage2                # 3. NDWI/MNDWI, segmentasi, garis pantai, perubahan
.venv\Scripts\python -m src.classification template  # 4. template label (sekali saja; tidak menimpa label terisi)
.venv\Scripts\python -m src.member3_audit          # 5. audit fitur/dataset A3
.venv\Scripts\python -m src.ai_labeling build      # 6. rekomendasi label AI (provisional)
.venv\Scripts\python -m src.ai_labeling validate   # 7. validasi skema rekomendasi AI
.venv\Scripts\python -m src.exploratory_rf all     # 8. RF eksploratif (BUKAN final)
.venv\Scripts\python -m src.exploratory_rf qa      # 9. QA output eksploratif
.venv\Scripts\python -m src.verification_app       # 10. aplikasi verifikasi manusia (browser lokal)
.venv\Scripts\python -m src.classification validate  # 11. validasi label manusia
.venv\Scripts\python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv  # 12. RF final (setelah label cukup)
.venv\Scripts\python tests\verification_test.py    # test aplikasi verifikasi
.venv\Scripts\python tests\smoke_test.py           # uji cepat
.venv\Scripts\python tests\member3_test.py         # test integrasi A3
```
Bisa juga lewat notebook `notebooks/01…03` (jalankan dari folder `notebooks/` atau root). Jalur GEE: `documentation/gee_auth.md`. Untuk Colab/Drive, set environment variable `COASTWATCH_ROOT` ke folder proyek.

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
notebooks/           01_acquisition_preprocessing, 02_segmentation_shoreline, 03_random_forest_training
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

## Pembagian kontribusi
- **Anggota 1**: Data Acquisition & Preprocessing (`src/stac_acquisition.py`, `src/gee_acquisition.py`, `src/preprocessing.py`, notebook 01)
- **Anggota 2**: Image Processing, Segmentation, Shoreline (`src/indices.py`, `segmentation.py`, `shoreline.py`, `measurement.py`, notebook 02)
- **Anggota 3**: Pelabelan berbantuan AI, Random Forest & Evaluasi (`src/classification.py`, `src/ai_labeling.py`, `src/member3_audit.py`, `src/exploratory_rf.py`, notebook 03, `documentation/member_3_random_forest_report.md`)

Landsat imagery courtesy of the U.S. Geological Survey.
