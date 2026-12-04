# Laporan Validasi Geospasial dan CRS — CoastWatch AI

**Tanggal:** 2026-12-03  
**Acuan:** Keputusan Pemilik Proyek (§A.1) dan Tahap 2 (§C)  

---

## 1. Verifikasi AOI Penelitian (`aoi/timbulsloko.geojson`)
- **File yang diperiksa:** `aoi/timbulsloko.geojson`, `outputs/preprocessed/landsat_{2016,2026}_SR_masked_clipped.tif`, `outputs/preprocessed/landsat_{2016,2026}_valid_mask.tif`
- **Metode pemeriksaan:** Pemeriksaan CRS, bounding box, luas proyeksi (`EPSG:32649` dan `EPSG:32749`), transformasi titik referensi Desa Timbulsloko (`110,5125° BT; -6,8989° LS`), serta jumlah piksel di dalam poligon AOI.
- **Hasil aktual:**
  - **Koordinat WGS 84 (`EPSG:4326`):** `110,44° – 110,53° BT`, `-6,95° – -6,86° LS`.
  - **Luas AOI:** `98,928232 km²` (`9.892,82 ha`, sekitar `10 × 10 km`, memenuhi syarat brief `<= 20 × 20 km`).
  - **Cakupan raster:** Grid `333 × 333` piksel (`110.889` piksel total, `109.958` piksel berada di dalam poligon AOI; `931` piksel tepi bernilai NoData di luar batas AOI).
  - **Kesesuaian lokasi:** Pusat Desa Timbulsloko (`110,5125° BT, -6,8989° LS` -> `446.142,98 m E; -762.600,16 m N` di `EPSG:32649`) berada di dalam poligon AOI (`contains == True`), mencakup pesisir Timbulsloko, Bedono, Surodadi, dan bagian utara Sayung.
  - **Konsistensi AOI:** Seluruh file preprocessing (`SR_masked_clipped.tif`, `valid_mask.tif`), indeks, mask, dan *feature stack* tetap memakai `aoi/timbulsloko.geojson` tanpa perubahan batas.
- **Bukti pengujian:** Output `audit_stage1_2.py` (`area_32649_km2=98.928232`, `Timbulsloko in AOI? True`) dan `check_alignment()`.
- **Status:** `NEEDS HUMAN VALIDATION` (valid secara geospasial dan dipertahankan sesuai keputusan proyek, menunggu pengesahan status `DRAFT` oleh tim/dosen).

---

## 2. Validasi CRS: `EPSG:32649` vs `EPSG:32749`
- **File yang diperiksa:** `src/config.py`, `documentation/scene_candidates.csv`, `src/gee_acquisition.py`, `src/stac_acquisition.py`, seluruh GeoTIFF dan GeoJSON output.
- **Metode pemeriksaan:** Uji transformasi `pyproj.Transformer` antara `EPSG:32649` (WGS 84 / UTM Zone 49N) dan `EPSG:32749` (WGS 84 / UTM Zone 49S), verifikasi parameter proyeksi Transverse Mercator, serta perbandingan posisi koordinat geografis, transformasi affine, dan bounding box seluruh dataset.
- **Hasil aktual:**
  - Seluruh `49` kandidat scene USGS Landsat Collection 2 Level-2 pada `scene_candidates.csv` memiliki `native_epsg = 32649`. USGS memproduksi scene Landsat zona khatulistiwa/belahan selatan dalam UTM Northern Hemisphere (`326xx`) dengan northing negatif.
  - Uji `pyproj` pada sudut kiri atas raster `(438105.0, -758295.0)` di `EPSG:32649` -> `(438105.000000, 9241705.000000)` di `EPSG:32749`:
    - Pergeseran Easting (`dx`) = `0,000000 m`.
    - Pergeseran Northing (`dy`) = `+10.000.000,000000 m` (tepat sama dengan perbedaan *false northing* antara UTM 49N = 0 m dan UTM 49S = 10.000.000 m).
    - Kedua CRS memiliki elipsoid, meridian tengah (`111° BT`), dan faktor skala (`0,9996`) yang identik, serta kedua koordinat memetakan titik yang **tepat sama** ke WGS 84 (`110,439704° BT; -6,859782° LS`).
  - **Perbaikan dokumentasi kode yang dilakukan:** Memperbaiki typo docstring pada `src/gee_acquisition.py` baris 15 (`EPSG:32749` -> `EPSG:32649`) dan `src/stac_acquisition.py` baris 12 (`UTM 49S` -> `EPSG:32649 / UTM 49N`).
- **Keputusan & Bukti Pengujian:** Tidak ada kesalahan CRS pada data raster/vektor; data sumber tetap dipertahankan dalam `EPSG:32649` tanpa reproyeksi/resampling destruktif.
- **Status:** `PASS`

---

## 3. Konsistensi Transformasi Affine, Bounding Box, dan Overlay Seluruh Layer

| Layer / Dataset | CRS | Dimensi / Fitur | Transformasi Affine / Bounds (`EPSG:32649`) | Status |
|---|---|---|---|---|
| `landsat_{2016,2026}_raw_SR_QA.tif` | `EPSG:32649` | `7 × 333 × 333` | `(30, 0, 438105, 0, -30, -758295)` / `[438105, -768285, 448095, -758295]` | `PASS` |
| `landsat_{2016,2026}_SR_masked_clipped.tif` | `EPSG:32649` | `6 × 333 × 333` | Identik dengan raster mentah (`max_abs_diff = 0.0` terhadap rekomputasi) | `PASS` |
| `landsat_{2016,2026}_{NDWI,MNDWI}.tif` | `EPSG:32649` | `1 × 333 × 333` | Identik dengan raster preprocessing | `PASS` |
| `landsat_{2016,2026}_*_{water,sea}.tif` | `EPSG:32649` | `1 × 333 × 333` | Identik dengan raster preprocessing | `PASS` |
| `aoi/timbulsloko.geojson` | `EPSG:4326` | 1 Polygon | `110,44..110,53 BT; -6,95..-6,86 LS` (sesuai grid raster) | `NEEDS HUMAN VALIDATION` |
| `aoi/baseline_offshore_DRAFT.geojson` | `EPSG:32649` | 1 LineString (`10.282,5 m`) | `(438200, -765000) -> (446000, -758300)` (seluruh titik di laut `sea=1`) | `NEEDS HUMAN VALIDATION` |
| `aoi/zona_tanggul_tol_DRAFT.geojson` | `EPSG:32649` | 1 Polygon (`22,083 km²`) | `[438105, -768300, 444600, -764900]` (lihat `zone_validation_report.md`) | `NEEDS HUMAN VALIDATION` |
| `outputs/shoreline/shoreline_{2016,2026}.geojson` | `EPSG:32649` | 35 (2016) / 61 (2026) | Seluruh segmen valid di dalam bounds raster | `PASS` |
| `outputs/shoreline/transects_2016_2026.geojson` | `EPSG:32649` | 103 LineString | Titik *hit* berjarak `< 0,05 m` dari garis pantai vektor | `PASS` |

- **Catatan artefak lama:** File `outputs/shoreline/baseline.geojson` (`baseline_2016_smoothed`, `12.149,5 m`) masih ada di folder dari iterasi awal dan tidak digunakan oleh `src/stage2.py`; disarankan dihapus setelah pembersihan disetujui pemilik proyek.
- **Perintah pengujian:**
  ```bash
  python -c "from src import preprocessing; print(preprocessing.check_alignment())"
  ```
- **Output pengujian aktual:** `{'crs': 'EPSG:32649', 'transform': (30.0, 0.0, 438105.0, 0.0, -30.0, -758295.0), 'width': 333, 'height': 333, 'aligned': True}`
