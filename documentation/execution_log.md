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
