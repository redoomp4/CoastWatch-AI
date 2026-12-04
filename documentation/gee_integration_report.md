# Laporan Integrasi Google Earth Engine — CoastWatch AI

**Tanggal:** 2026-12-03  
**Acuan:** Keputusan Pemilik Proyek (§A.4) dan Tahap 4 (§E)  

---

## 1. Status Dependensi, Autentikasi, dan Jalur Akuisisi

| Pemeriksaan | File | Metode Pemeriksaan | Hasil Aktual | Status |
|---|---|---|---|---|
| **Ketersediaan library `earthengine-api` di Python aktif** | `requirements.txt`, `src/gee_acquisition.py` | Menjalankan `python -m src.gee_acquisition --check-only` pada Python 3.12.6 | `earthengine-api` belum terpasang di lingkungan Python 3.12 sistem (`No module named 'ee'`), meski tercantum di `requirements.txt` (`earthengine-api==1.7.53`). | `BLOCKED` |
| **Autentikasi Google Earth Engine** | `src/gee_acquisition.py`, `documentation/gee_auth.md` | Pemanggilan `check_gee_status()` | Belum ada kredensial GEE lokal (`%USERPROFILE%\.config\earthengine`). Sesuai aturan, tidak ada permintaan token/password dan tidak ada kredensial di repository. | `BLOCKED` |
| **Kesiapan modul integrasi GEE non-destruktif** | `src/gee_acquisition.py` | Audit kode + penambahan `check_gee_status()`, `cross_check_with_local_metadata()`, `--check-only`, serta perbaikan typo docstring CRS | Modul GEE memakai aturan identik dengan `stac_acquisition.py` (`select_scenes`, `SR_B2..SR_B7 + QA_PIXEL`, `TARGET_CRS = EPSG:32649`, `PIXEL_SIZE_M = 30`). Tidak menimpa dataset Planetary Computer kecuali dipanggil eksplisit tanpa `--no-download`. | `PASS` |
| **Kesetaraan dataset STAC Planetary Computer (aktif) vs GEE C2 L2** | `src/stac_acquisition.py`, `documentation/metadata.csv` | Pemeriksaan sumber & spesifikasi katalog | Dataset aktif berasal dari STAC Microsoft Planetary Computer (`landsat-c2-l2`), yang merupakan salinan produk resmi USGS Landsat Collection 2 Level-2 Tier 1 (`LC08_L2SP_120065_20160904_20200906_02_T1` dan `LC08_L2SP_120065_20260831_20260911_02_T1`). | `PASS` |
| **Verifikasi silang langsung raster GEE vs raster lokal** | `src/gee_acquisition.py` | Eksekusi `cross_check_with_local_metadata()` | Tidak dapat dijalankan karena `earthengine-api` & autentikasi GEE belum tersedia di mesin lokal. | `BLOCKED` |

---

## 2. Perubahan yang Dilakukan pada `src/gee_acquisition.py`
1. Memperbaiki typo docstring pada baris 15: `EPSG:32749` -> `EPSG:32649 (CRS asli USGS Landsat C2)`.
2. Menambahkan fungsi `check_gee_status(project=None)` dan flag CLI `--check-only` untuk memeriksa ketersediaan library dan status autentikasi secara aman.
3. Menambahkan fungsi `cross_check_with_local_metadata(ee)` agar ketika autentikasi GEE tersedia, tim dapat langsung membandingkan daftar `LANDSAT_PRODUCT_ID`, `CLOUD_COVER`, dan `AOI_CLEAR_FRACTION` antara GEE dan `documentation/metadata.csv` **tanpa mengunduh ulang atau menimpa dataset utama**.

---

## 3. Bukti Pengujian
- **Perintah pengujian:** `python -m src.gee_acquisition --check-only`
- **Output pengujian aktual:**
  ```json
  {
    "library_installed": false,
    "authenticated": false,
    "status": "BLOCKED",
    "detail": "Library earthengine-api belum terpasang di Python ini: No module named 'ee'"
  }
  ```

---

## 4. Instruksi Autentikasi & Verifikasi Silang GEE di Windows
Untuk menjalankan verifikasi silang GEE (opsional, tanpa mengganti dataset utama):
1. Pastikan akun Google telah terdaftar di Google Earth Engine (`https://code.earthengine.google.com/`) dan memiliki Google Cloud Project aktif untuk Earth Engine (noncommercial/akademik).
2. Pasang dependensi di environment Python (mis. venv proyek):
   ```powershell
   python -m pip install earthengine-api
   ```
3. Lakukan autentikasi melalui browser (token tersimpan lokal di `%USERPROFILE%\.config\earthengine`, **bukan** di repository):
   ```powershell
   earthengine authenticate
   ```
4. Uji status & kesiapan GEE:
   ```powershell
   python -m src.gee_acquisition --check-only --project <ID_CLOUD_PROJECT>
   ```
5. Jalankan kueri verifikasi silang **tanpa mengunduh ulang** (backup `documentation/metadata.csv` dan `documentation/scene_candidates.csv` terlebih dahulu jika ingin membandingkan langsung):
   ```powershell
   python -m src.gee_acquisition --project <ID_CLOUD_PROJECT> --no-download
   ```

---

## 5. Catatan Perbedaan Potensial GEE vs Planetary Computer
- **Grid & Resampling:** Dataset lokal dari Planetary Computer dibaca pada grid asli USGS (`EPSG:32649`, 30 m) tanpa resampling. Jika kelak mengunduh dari GEE memakai `getDownloadURL` dengan `region=aoi, scale=30, crs="EPSG:32649"`, batas piksel harus di-snap ke origin grid Landsat agar piksel tidak bergeser setengah piksel. Oleh karena itu, **dataset Planetary Computer yang sudah ada tetap dipertahankan sebagai dataset utama**.
