# Panduan Labeling Daratan/Perairan (untuk Anggota 3 dan tim)

File yang diisi: `dataset/labels/reference_points.csv` (200 titik kandidat, belum berlabel).

## Cara mengisi
1. Buka `dataset/labels/labeling_sheet_2016.png` dan `labeling_sheet_2026.png`. Setiap lembar berisi komposit true color (kiri) dan false color SWIR1-NIR-Red (kanan), dengan nomor `point_id`. Pada false color, air tampak gelap/biru tua dan vegetasi hijau.
   Sebagai alternatif, buka `reference_points_TEMPLATE.geojson` di QGIS di atas `outputs/preprocessed/landsat_<tahun>_SR_masked_clipped.tif` (band 3-2-1 dan 5-4-3) untuk zoom yang lebih detail.
2. Untuk setiap titik, isi:
   - `label_2016` dan `label_2026`: `0` = daratan (termasuk pematang, jalan, permukiman, mangrove rapat, tanggul), `1` = perairan (laut, sungai, tambak tergenang). **Kosongkan** jika ragu atau jika piksel tercampur di batas darat-air.
   - `labeler`: nama anggota yang melabeli.
   - `confidence`: `tinggi` / `sedang` / `rendah`.
   - `notes`: misalnya "tambak", "mangrove", "plume keruh".
3. Label tiap tahun diisi **terpisah**. Titik yang sama boleh berbeda kelas antara 2016 dan 2026, dan perbedaan itu justru informatif.
4. **Jangan** melihat mask MNDWI saat melabeli. Kalau melihatnya, label akan bias ke metode yang sedang dibandingkan.
5. Minimal 100 label terisi (gabungan kedua tahun), idealnya semua. Usahakan kedua kelas cukup terwakili.
6. Sebaiknya ada orang kedua yang memeriksa sekitar 20 % titik untuk konsistensi.

## Setelah terisi
```
.venv\Scripts\python -m src.classification train
```
atau jalankan `notebooks/03_random_forest_training.ipynb`. Kode akan menolak (BLOCKED) jika ada nilai selain 0/1, jika label kurang dari 100, atau jika kolom `labeler` kosong.

Jangan mengisi label secara otomatis dari NDWI/MNDWI. Label seperti itu tidak sah sebagai referensi penelitian.
