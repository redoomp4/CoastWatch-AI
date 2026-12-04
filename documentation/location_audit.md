# Audit Lokasi dan Visualisasi Geografis — CoastWatch AI

**Nomor 2 — Audit dan Visualisasi Lokasi Penelitian**  
**Tanggal:** 2026-12-04 04:38  
**Status:** **READY WITH CONDITIONS** — lokasi konsisten secara geometris, tetapi batas administrasi desa resmi dan finalisasi AOI/zona masih membutuhkan keputusan manusia.  
**Prinsip:** read-only terhadap seluruh data sumber. Tidak ada AOI, shoreline, transek, baseline, zona, atau raster yang diubah.

---

## 1. Ringkasan Lokasi Penelitian

- AOI penelitian adalah kotak **10 × 10 km** di pesisir **Desa Timbulsloko, Kecamatan Sayung, Kabupaten Demak, Jawa Tengah**.
- Batas AOI: **110,44–110,53 BT** dan **-6,95–-6,86 LS**; luas **98,928 km²**.
- AOI berada di dalam footprint Landsat 2016 dan 2026; grid raster identik **333 × 333 piksel, 30 m, EPSG:32649**.
- Dua titik referensi Timbulsloko yang diperiksa berada di dalam AOI:
  - **Wikipedia:** 110.512500, -6.898900 — air (MNDWI 0,962) pada 2016; NoData (MNDWI —) pada 2026.
  - **OSM/Nominatim:** 110.518169, -6.913518 — darat (MNDWI -0,352) pada 2016; darat (MNDWI -0,329) pada 2026.
- Seluruh **35 segmen shoreline 2016** dan **61 segmen shoreline 2026** berada di dalam AOI.
- Seluruh **103 transek** valid secara geometri; **83 transek terukur** dan **20 tidak terukur** karena NoData/awan atau tidak menemukan daratan dalam 7 km.
- Tidak ditemukan pergeseran CRS: titik hit transek ke vektor shoreline memiliki galat maksimum **0,050 m**.

**Kesimpulan singkat:** AOI, raster, shoreline, transek, dan titik referensi konsisten berada di pesisir Timbulsloko/Sayung/Demak. Namun AOI adalah **kotak penelitian**, bukan batas administrasi desa; polygon batas desa resmi tidak tersedia di repository. Karena itu lokasi dapat dipastikan pada tingkat AOI/koordinat, tetapi belum dapat dipastikan bahwa **seluruh** AOI berada di dalam Desa Timbulsloko secara administrasi.

---

## 2. Sumber Data Geografis

| Data | Path | Jenis | CRS asli | Peran dalam audit |
|---|---|---|---|---|
| AOI | `aoi/timbulsloko.geojson` | Polygon | EPSG:4326 | Batas penelitian DRAFT |
| Baseline | `aoi/baseline_offshore_DRAFT.geojson` | LineString | EPSG:32649 | Baseline transek DRAFT |
| Zona tanggul/tol | `aoi/zona_tanggul_tol_DRAFT.geojson` | Polygon | EPSG:32649 | Zona tol DRAFT |
| Shoreline 2016 | `outputs/shoreline/shoreline_2016.geojson` | 35 LineString | EPSG:32649 | Garis pantai 2016 |
| Shoreline 2026 | `outputs/shoreline/shoreline_2026.geojson` | 61 LineString | EPSG:32649 | Garis pantai 2026 |
| Transek | `outputs/shoreline/transects_2016_2026.geojson` | 103 LineString | EPSG:32649 | Transek T000–T102 |
| Raster 2016 | `outputs/preprocessed/landsat_2016_SR_masked_clipped.tif` | 6 band, 333×333 | EPSG:32649 | RGB dan validitas 2016 |
| Raster 2026 | `outputs/preprocessed/landsat_2026_SR_masked_clipped.tif` | 6 band, 333×333 | EPSG:32649 | RGB dan validitas 2026 |
| Valid mask 2016 | `outputs/preprocessed/landsat_2016_valid_mask.tif` | 1 band | EPSG:32649 | NoData 2016 |
| Valid mask 2026 | `outputs/preprocessed/landsat_2026_valid_mask.tif` | 1 band | EPSG:32649 | NoData 2026 |
| MNDWI 2016/2026 | `outputs/indices/landsat_{2016,2026}_MNDWI.tif` | 1 band | EPSG:32649 | Cek titik referensi |
| Tabel transek | `outputs/metrics/transect_distances_2016_2026.csv` | CSV | — | NSM, zona, flag |
| Metadata scene | `documentation/metadata.csv` | CSV | — | Tanggal, sensor, cloud, WRS |
| Validasi zona | `documentation/zone_validation_report.md` | Markdown | — | Rekomendasi koridor |
| Metodologi | `documentation/methodology.md` | Markdown | — | Definisi zona/metode |

**Titik referensi:**
- Wikipedia: `https://id.wikipedia.org/wiki/Timbulsloko,_Sayung,_Demak` — koordinat 6°53′56″S 110°30′45″E.
- OpenStreetMap/Nominatim: query “Timbulsloko, Demak, Jawa Tengah” — -6,9135182; 110,5181694. Titik ini tidak tersimpan sebagai layer di repository; dipakai hanya sebagai pembanding visual dan diberi label sumber.

**Tidak tersedia:** polygon batas Desa Timbulsloko, batas kecamatan, atau batas kabupaten resmi. Tidak ada data tambahan yang diunduh.

---

## 3. CRS Setiap Layer

| Layer | CRS asli | CRS audit | Catatan |
|---|---|---|---|
| AOI | EPSG:4326 | EPSG:32649 | Reproject saat perhitungan/peta |
| Baseline | EPSG:32649 | EPSG:32649 | Sudah meter |
| Zona tol | EPSG:32649 | EPSG:32649 | Sudah meter |
| Shoreline 2016 | EPSG:32649 | EPSG:32649 | Sudah meter |
| Shoreline 2026 | EPSG:32649 | EPSG:32649 | Sudah meter |
| Transek | EPSG:32649 | EPSG:32649 | Sudah meter |
| Raster 2016/2026 | EPSG:32649 | EPSG:32649 | Grid identik |
| Valid mask | EPSG:32649 | EPSG:32649 | Grid identik |
| MNDWI | EPSG:32649 | EPSG:32649 | Grid identik |

Tidak ada layer yang masih memakai CRS berbeda setelah reproject. Tidak ditemukan indikasi pergeseran akibat perbedaan `EPSG:32649` vs `EPSG:32749`; seluruh geometri dan raster konsisten pada `EPSG:32649`.

---

## 4. Hasil Pemeriksaan AOI

- Geometry: **Polygon**, valid, tidak empty.
- Luas: **98,928 km²** (memenuhi batas PRD ≤ 20 × 20 km).
- Bounds WGS84: **110,44–110,53 BT; -6,95–-6,86 LS**.
- Bounds UTM: **438.128,21–448.081,94 E; -768.258,13–-758.297,84 N**.
- Centroid: **443.105,53, -763.277,79** UTM; **110,485000, -6,905001**.
- Kedua titik referensi Timbulsloko berada di dalam AOI.
- Status properti: **DRAFT — menunggu persetujuan kelompok/dosen**.
- AOI bukan batas administrasi; tidak ada polygon desa resmi.

---

## 5. Hasil Pemeriksaan Raster

| Item | 2016 | 2026 |
|---|---|---|
| CRS | EPSG:32649 | EPSG:32649 |
| Ukuran | 333 × 333 | 333 × 333 |
| Resolusi | 30 m | 30 m |
| Bounds | 438.105–448.095 E; -768.285–-758.295 N | identik |
| Transform | identik | identik |
| Piksel AOI | 109.958 | 109.958 |
| Piksel valid di AOI | 109.901 | 107.060 |
| Fraksi valid AOI | **99,95%** | **97,36%** |
| Piksel NoData total | 988 | 3.829 |
| Piksel NoData di AOI | 57 | 2.898 |

- AOI sepenuhnya berada di dalam bounds raster.
- Tidak ada perbedaan grid, transform, resolusi, atau CRS antara 2016 dan 2026.
- NoData 2026 tersebar pada awan/bayangan, terutama di timur dan selatan; NoData 2016 sangat sedikit.
- Piksel di luar AOI (tepi raster) tidak dihitung sebagai bagian AOI.

---

## 6. Hasil Pemeriksaan Shoreline

| Item | 2016 | 2026 |
|---|---|---|
| Jumlah segmen | 35 | 61 |
| Total panjang | 73.720,3 m | 41.260,8 m |
| Geometry valid | 35/35 | 61/61 |
| Berada di dalam AOI | 35/35 | 61/61 |
| Panjang di dalam AOI | 73.720,3 m | 41.260,8 m |
| Jarak minimum ke batas AOI | 10,63 m | 10,52 m |
| Panjang dalam 30 m dari batas AOI | 228,4 m | 61,4 m |

- Seluruh segmen shoreline berada di dalam AOI; tidak ada segmen yang keluar AOI.
- Tidak ada segmen yang menempel tepat di batas AOI (< 0,01 m).
- Panjang total bukan indikator abrasi; fragmentasi akibat awan/NoData dan geometri tanggul membuat panjang total berubah.

---

## 7. Hasil Pemeriksaan Transek

- Jumlah: **103** transek, `T000–T102`, spasi **100 m**, panjang **7.000 m** per transek.
- Seluruh geometri valid; **103/103** titik dasar transek berada di dalam atau tepat di batas AOI.
- Transek yang memotong shoreline 2016: **98/103**.
- Transek yang memotong shoreline 2026: **88/103**.
- Transek terukur: **83**; tidak terukur: **20**.
- Titik hit 2016: **98/98** di dalam AOI.
- Titik hit 2026: **85/85** di dalam AOI.
- Galat titik hit terhadap vektor shoreline: maksimum **0,048 m** (2016) dan **0,050 m** (2026).
- **64/103** transek memiliki bagian di luar AOI karena panjang 7 km; median bagian luar **1.607,5 m**, maksimum **3.720,0 m**. Ini bukan error: transek adalah sinar pengukuran, dan seluruh titik ukur valid berada di dalam AOI.
- Pada Peta 3, label ID ditempatkan pada perpanjangan masing-masing transek di luar AOI agar tidak bertumpuk. Posisi label bukan titik ukur dan tidak mengubah geometri transek.

**Transek tidak terukur (20):**

| ID | Zona | Flag 2016 | Flag 2026 | Alasan |
|---|---|---|---|---|
| T009 | tanggul_laut_tol | ok | nodata/di luar AOI | 2026 NoData |
| T029 | tanggul_laut_tol | ok | nodata/di luar AOI | 2026 NoData |
| T044 | tanggul_laut_tol | ok | nodata/di luar AOI | 2026 NoData |
| T045 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T046 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T047 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T054 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T056 | pesisir_alami | tidak ada daratan | tidak ada daratan | 2016 tanpa daratan; 2026 tanpa daratan |
| T057 | pesisir_alami | tidak ada daratan | tidak ada daratan | 2016 tanpa daratan; 2026 tanpa daratan |
| T058 | pesisir_alami | tidak ada daratan | tidak ada daratan | 2016 tanpa daratan; 2026 tanpa daratan |
| T059 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T060 | pesisir_alami | ok | tidak ada daratan | 2026 tanpa daratan |
| T066 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T067 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T070 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T071 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T072 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T073 | pesisir_alami | ok | nodata/di luar AOI | 2026 NoData |
| T083 | pesisir_alami | nodata/di luar AOI | ok | 2016 NoData |
| T100 | pesisir_alami | nodata/di luar AOI | ok | 2016 NoData |

---

## 8. Hasil Pemeriksaan Zona Alami dan Tanggul/Tol

- Zona tol DRAFT: polygon kotak **22,083 km²**; **21,678 km²** di dalam AOI dan **0,405 km²** di luar AOI (tepi barat dan selatan).
- Zona alami operasional: **AOI dikurangi zona tol DRAFT = 77,250 km²**. Ini bukan polygon zona alami resmi; hanya pembagian operasional.
- Jumlah transek: **45 `tanggul_laut_tol`** dan **58 `pesisir_alami`**.
- Konsistensi hit 2026: **85/85** transek terukur memiliki hit di dalam zona yang sesuai (42 tol di dalam tol; 43 alami di luar tol).
- Ketidaksesuaian hit 2016: **9** transek zona tol memiliki hit 2016 di luar kotak tol: T034, T035, T038, T039, T040, T041, T042, T043, T044. Ini terjadi karena posisi 2016 berada di pulau lepas pantai/tepi luar kotak, sedangkan zona ditetapkan berdasarkan posisi 2026. Bukan bukti pergeseran CRS.
- Kotak zona tol masih terlalu lebar dan mencakup laguna/tambak; `zone_validation_report.md` merekomendasikan koridor miring. Rekomendasi itu **belum diterapkan** dan hanya digambar sebagai garis putus-putus pada Peta 3.
- Zona alami dan zona tol **belum final**; semua statistik per zona bersifat sementara.

---

## 9. Hasil Pemeriksaan Titik Referensi Lokasi

| Titik | Lon, Lat | UTM E, N (m) | Di AOI | 2016 | 2026 | Jarak ke shoreline 2016 / 2026 (m) |
|---|---|---|---:|---|---|---:|
| Timbulsloko (Wikipedia) | 110.512500, -6.898900 | 446142.98, -762600.16 | ya | air (MNDWI 0,962) | NoData (MNDWI —) | 128,82 / 301,86 |
| Timbulsloko (OSM/Nominatim) | 110.518169, -6.913518 | 446770.96, -764215.56 | ya | darat (MNDWI -0,352) | darat (MNDWI -0,329) | 42,14 / 539,97 |

- **Wikipedia:** pada 2016 piksel valid dan MNDWI **0,962** (air); pada 2026 piksel **NoData** (awan), sehingga kelas 2026 tidak dapat ditentukan dari piksel ini.
- **OSM/Nominatim:** pada 2016 dan 2026 piksel valid dengan MNDWI **-0,352** dan **-0,329** (darat).
- Kedua titik berada di dalam AOI, tetapi berjarak sekitar **1,7 km** satu sama lain. Titik Wikipedia lebih dekat ke laut dan jatuh di air pada 2016; titik OSM berada di darat dan hanya **42,1 m** dari shoreline 2016.
- Tidak ada bukti yang cukup untuk memilih salah satu sebagai “titik resmi” Desa Timbulsloko. Keduanya ditampilkan sebagai pembanding.
- Dokumentasi lama (`geospatial_validation_report.md`, `execution_log.md`) memakai titik Wikipedia sebagai “pusat Desa Timbulsloko”; audit ini tidak menemukan batas desa resmi yang mengonfirmasi klaim tersebut, sehingga titik itu belum boleh dianggap resmi.

---

## 10. Masalah Geografis yang Ditemukan

1. **Batas administrasi desa tidak tersedia.** AOI adalah kotak 10 × 10 km, bukan polygon Desa Timbulsloko. Tidak dapat dibuktikan secara administrasi bahwa seluruh AOI berada di Desa Timbulsloko.
2. **Titik referensi ambigu.** Wikipedia jatuh di air 2016 dan NoData 2026; OSM jatuh di darat. Perbedaan ~1,7 km. Jangan memilih titik resmi tanpa sumber batas desa.
3. **Zona tol terlalu lebar.** Kotak 22,083 km² mencakup laguna/tambak dan meluas 0,405 km² ke luar AOI. Rekomendasi koridor ada di `zone_validation_report.md`, tetapi belum disetujui/diterapkan.
4. **Baseline ujung timur laut berada sangat dekat batas AOI.** Titik akhir `(446000, -758300)` berada **0,06 m** di luar AOI; bagian baseline di luar AOI hanya **0,09 m**. Dampaknya dapat diabaikan, tetapi tetap dicatat.
5. **64 transek memanjang keluar AOI.** Ini desain 7 km, bukan error; seluruh titik ukur valid berada di dalam AOI. Peta 3 hanya menggambar bagian transek di dalam AOI agar terbaca.
6. **20 transek tidak terukur.** Rincian: NoData/awan 2026 (14), NoData/awan 2016 (2), tidak ada daratan pada 2016 dan 2026 (3), serta tidak ada daratan 2026 (1). Bukan bukti lokasi salah.
7. **9 transek zona tol memiliki hit 2016 di luar kotak tol** (T034, T035, T038, T039, T040, T041, T042, T043, T044). Ini konsekuensi zona berbasis 2026 dan posisi pulau 2016; bukan pergeseran CRS.
8. **Dokumentasi belum sinkron.** `methodology.md` masih menulis 33/29 segmen dan `< 300 m`; output aktual 35/61 segmen dan `MIN_LINE_LENGTH_M=60`. `metadata.csv` masih menulis `tide_condition = BELUM DIKETAHUI` meskipun `tidal_data_report.md` sudah berisi observasi. Ini bukan masalah lokasi, tetapi perlu diperbaiki sebelum laporan final.
9. **Artefak lama.** `outputs/shoreline/baseline.geojson` adalah baseline lama yang tidak dipakai pipeline saat ini. Jangan dipakai untuk audit; jangan dihapus tanpa persetujuan.

**Tidak ditemukan:** geometri invalid, layer dengan CRS campuran setelah reproject, shoreline di luar AOI, raster yang tidak mencakup AOI, atau pergeseran sistematis akibat `EPSG:32649` vs `EPSG:32749`.

---

## 11. Keputusan yang Masih Membutuhkan Persetujuan Manusia

1. **AOI:** setujui kotak 10 × 10 km atau ganti dengan polygon batas desa/daerah penelitian resmi.
2. **Titik referensi resmi:** pilih Wikipedia, OSM, atau titik/batas desa resmi dari pemerintah/OSM polygon. Jangan dipilih otomatis oleh agent.
3. **Zona tol:** setujui kotak DRAFT atau koridor rekomendasi di `zone_validation_report.md`; putuskan apakah T045–T047 masuk zona tol.
4. **Baseline:** setujui baseline DRAFT; pertimbangkan memotong titik akhir timur laut agar berada sepenuhnya di dalam AOI.
5. **Transek tidak terukur:** terima sebagai keterbatasan data atau tambahkan interpretasi manual untuk 20 transek.
6. **Batas administrasi:** sediakan polygon Desa Timbulsloko/Sayung/Demak jika klaim administrasi ingin dipastikan sepenuhnya.
7. **Sinkronisasi dokumentasi:** setujui perbaikan angka `methodology.md`, `execution_log.md`, `README.md`, dan `metadata.csv` pada tahap berikutnya (bukan di Nomor 2).

---

## 12. Kesimpulan Apakah Lokasi Penelitian Sudah Dapat Dipastikan

**Ya, pada tingkat AOI dan konsistensi geospasial; belum sepenuhnya pada tingkat administrasi.**

- AOI, raster Landsat 2016/2026, shoreline 2016/2026, baseline, transek, dan zona berada pada CRS dan grid yang konsisten.
- Raster mencakup seluruh AOI; shoreline seluruhnya berada di dalam AOI; titik hit transek berada di dalam AOI; tidak ada pergeseran CRS yang terdeteksi.
- Kedua titik referensi Timbulsloko berada di dalam AOI, tetapi berbeda karakter (Wikipedia di air/NoData; OSM di darat). Ini konsisten dengan kondisi pesisir Timbulsloko yang mengalami perubahan garis pantai, tetapi belum cukup untuk menetapkan titik resmi.
- Karena tidak ada polygon batas desa resmi, pernyataan “seluruh AOI berada di Desa Timbulsloko” **belum dapat diverifikasi secara administrasi**.

**Status Nomor 2:** **READY WITH CONDITIONS** — peta dan audit geometris selesai; keputusan manusia diperlukan untuk AOI, titik referensi, dan zona tol. Tidak ada data sumber yang diubah.

---

## Lampiran A — File Visualisasi

| File | Path | Isi |
|---|---|---|
| Peta 1 | [`outputs/visualization/location_audit/01_regional_context.png`](../outputs/visualization/location_audit/01_regional_context.png) | Konteks lokasi, AOI, titik referensi, inset RGB 2026 |
| Peta 2 | [`outputs/visualization/location_audit/02_aoi_rgb_2016_2026.png`](../outputs/visualization/location_audit/02_aoi_rgb_2016_2026.png) | RGB 2016 vs 2026, AOI, shoreline |
| Peta 3 | [`outputs/visualization/location_audit/03_transects_and_zones.png`](../outputs/visualization/location_audit/03_transects_and_zones.png) | 103 transek, zona, ID, transek tidak terukur |
| Peta 4 | [`outputs/visualization/location_audit/04_spatial_coverage_audit.png`](../outputs/visualization/location_audit/04_spatial_coverage_audit.png) | Footprint, NoData, titik referensi |

---

## Lampiran B — Verifikasi Read-Only

Hash SHA-256 dihitung sebelum dan sesudah pembuatan peta. Semua file sumber tetap sama:

| File | SHA-256 (16 karakter pertama) | Status |
|---|---|---|
| `aoi/timbulsloko.geojson` | `6e4d76a5475a6b9d…` | sama |
| `aoi/baseline_offshore_DRAFT.geojson` | `506192390f024ee7…` | sama |
| `aoi/zona_tanggul_tol_DRAFT.geojson` | `11aa7fc7aa09d87f…` | sama |
| `outputs/shoreline/shoreline_2016.geojson` | `a3ee35d7975a7b18…` | sama |
| `outputs/shoreline/shoreline_2026.geojson` | `84c6b8f8a7b86e54…` | sama |
| `outputs/shoreline/transects_2016_2026.geojson` | `9ffc712a10f90794…` | sama |
| `outputs/preprocessed/landsat_2016_SR_masked_clipped.tif` | `1e580efb4a5a7ab9…` | sama |
| `outputs/preprocessed/landsat_2026_SR_masked_clipped.tif` | `a16a185c1a358749…` | sama |
| `outputs/preprocessed/landsat_2016_valid_mask.tif` | `68540fde60ad58cd…` | sama |
| `outputs/preprocessed/landsat_2026_valid_mask.tif` | `1deae9b67ee0195e…` | sama |
| `outputs/indices/landsat_2016_MNDWI.tif` | `11176b0f3c0d206f…` | sama |
| `outputs/indices/landsat_2026_MNDWI.tif` | `5eeb66102547d014…` | sama |
| `outputs/metrics/transect_distances_2016_2026.csv` | `8d70536423a4de89…` | sama |
| `outputs/metrics/stage2_summary.json` | `46ab04f95c2e0b36…` | sama |
| `documentation/metadata.csv` | `2129cd1b5b30b06e…` | sama |
| `documentation/zone_validation_report.md` | `cd7d81a894f35087…` | sama |
| `documentation/methodology.md` | `4a4ff98608ff6f7b…` | sama |

**Hasil:** SEMUA file sumber tidak berubah.

---

## Lampiran C — Verifikasi Teknis

- Keempat PNG dibuat dengan matplotlib `Agg`, resolusi 300 dpi.
- Setiap peta memuat judul, legenda, skala, arah utara, koordinat UTM, batas WGS84, dan sumber.
- Tidak ada screenshot atau peta ilustrasi; semua layer berasal dari GeoJSON/raster aktual.
- Peta dan laporan ini hanya menambah file di `outputs/visualization/location_audit/` dan `documentation/location_audit.md`.
