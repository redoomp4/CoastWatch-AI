# Laporan Progres Tim — Tahap 6 Selesai (Dataset Sentinel-2)

**Tanggal:** 2026-12-04 · **Status:** selesai, belum di-commit

## Ringkasnya

Dataset Sentinel-2 tahun 2016 dan 2026 sudah **diunduh, diolah, dan tervalidasi**. Dataset ini **layak dipakai** untuk tahap berikutnya. Seluruh data dan hasil Landsat tidak berubah (dicek dengan hash file).

## Citra yang dipakai

| Tahun | Tanggal | Selisih dari Landsat | Satelit / versi pemrosesan | Piksel bersih di zona pantai |
|---|---|---|---|---|
| 2016 | 2016-09-01 | 3 hari | Sentinel-2A / 02.12 | 97,9 % |
| 2026 | 2026-09-04 | 4 hari | Sentinel-2B / 05.12 | 98,6 % |

- **2016:** kandidat dari audit Tahap 5 dikonfirmasi.
- **2026:** kandidat Tahap 5 (2026-08-25) diganti dengan 2026-09-04. Kebersihan pantai keduanya sama, tetapi 09-04 lebih dekat ke tanggal Landsat dan musimnya lebih mirip dengan citra 2016.
- **Aturan pemilihan citra direvisi.** Kriteria utamanya sekarang kebersihan zona pantai dan jarak maksimal 7 hari dari tanggal Landsat, bukan persentase awan satu scene penuh.

## Yang sudah dikerjakan

- **Unduh hemat.** Hanya area AOI yang diambil (±12 MB), dengan band B03, B08, B11, dan SCL, plus B02 dan B04 untuk gambar RGB.
- **Koreksi radiometrik.** Offset −1000 (khusus versi pemrosesan ≥ 04.00) dibaca dari XML resmi dan diterapkan tepat sekali. Citra 2016 tidak memakai offset.
- **Masking awan, cirrus, dan bayangan** memakai SCL.
- **Penyamaan sistem koordinat** dari EPSG:32749 ke EPSG:32649 (sama dengan Landsat). Prosesnya hanya pergeseran koordinat, tanpa resampling.
- **Penyamaan resolusi.** B11 dan SCL (20 m) dibesarkan ke grid 10 m dengan nearest neighbour. **MNDWI tetap setajam 20 m**; NDWI setajam 10 m.
- **Indeks dan klasifikasi.** NDWI, MNDWI, dan klasifikasi awal air–darat (MNDWI > 0) sudah dibuat, beserta 6 gambar visualisasi.

## Hasil validasi

- 66 dari 66 pemeriksaan otomatis lulus. Unit test baru dan smoke test lama juga lulus.
- Klasifikasi air–darat cocok dengan Landsat sebesar **97,5 %** (2016) dan **99,0 %** (2026).
- Perubahan yang jelas terlihat: tanggul/tol 2026 muncul sebagai perubahan dari air menjadi darat.

## Catatan penting untuk tahap berikutnya

1. **Threshold MNDWI > 0 belum tentu optimal** untuk Sentinel-2. Metode Otsu memberi 0,24 (2016) dan 0,30 (2026), sehingga threshold perlu dievaluasi.
2. **Pada 2016, 8,7 % AOI hilang karena cirrus** di laut lepas, bukan di pantai. Hitung perubahan hanya pada piksel yang valid di kedua tahun.
3. **Data pasang surut masih belum ada**, sama seperti pada Landsat.
4. **Angka perubahan luas di gambar (279 ha dan 357 ha) masih kasar.** Jangan dikutip sebagai hasil penelitian.

## Status 8 ketentuan PCD

| Ketentuan | Status |
|---|---|
| 1. Citra Landsat & Sentinel-2 | ✅ PASS (sebelumnya PARTIAL) |
| 2. NDWI/MNDWI | ✅ PASS (sebelumnya PARTIAL) |
| 3. Thresholding | 🟡 PARTIAL: threshold final Sentinel-2 belum ditetapkan |
| 4. Deteksi tepi | ❌ belum |
| 5. Garis pantai sebagai kontur | 🟡 PARTIAL: Sentinel-2 belum |
| 6. Chain Code | ❌ belum |
| 7. Fourier Descriptor | ❌ belum |
| 8. Pengukuran jarak antargaris | 🟡 PARTIAL: Sentinel-2 belum |

## Langkah berikutnya

1. Tetapkan threshold Sentinel-2, lalu jalankan morfologi dan pemisahan laut (`sea_mask`).
2. Tahap 7: deteksi tepi, kontur, Chain Code, lalu Fourier Descriptor (Landsat dan Sentinel-2).
3. Ekstraksi garis pantai dan pengukuran transek Sentinel-2, lalu bandingkan dengan Landsat.
4. Isi label verifikasi manusia (masih menunggu tim).

## Lokasi file

- Laporan lengkap: `documentation/stage_6_sentinel2_dataset_validation_report.md`
- Pembaruan status PCD: bagian akhir `documentation/stage_5_sentinel2_and_pcd_completeness_audit.md`
- Data mentah: `dataset/sentinel2/raw/`
- Hasil olahan (preprocessing, indeks, mask, metrik, gambar): `outputs/sentinel2/`
- Kode: `src/sentinel2_*.py`, `tests/sentinel2_test.py`

### Cara menjalankan ulang

```bash
python -m src.sentinel2_acquisition
python -m src.sentinel2_preprocessing
python -m src.sentinel2_figures
python -m src.sentinel2_validation
```
