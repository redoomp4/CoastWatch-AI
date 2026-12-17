# Laporan Anggota 3 — Pelabelan Berbantuan AI, Random Forest Eksploratif, dan Integrasi Garis Pantai

> [!IMPORTANT]
> **STATUS TERKINI — SUDAH FINAL DI BRANCH `main`:**  
> Dokumen di bawah ini adalah **arsip historis eksperimen tahap eksploratif tanggal 2026-12-03** (*sebelum* verifikasi manusia diselesaikan). Status `BLOCKED` dan angka `0/200` di bawah sudah **tidak berlaku lagi**:
> - **Verifikasi Manusia:** **SELESAI `400 / 400`** baris (Thopan `#1–#67`, Alisha `#68–#134`, Ridho `#135–#200`) → **`386` label valid `Daratan/Perairan` + `14` `UNCERTAIN`**.
> - **Random Forest FINAL:** **SELESAI (`DONE`)** pada holdout spasial independen 25 blok 1 km (`n = 99`) dengan **Accuracy `91,92%`, `F1-macro = 0,8747`, `IoU-macro = 0,7851`, `Recall Daratan = 84,21%`** (status generalisasi **`SEHAT`**).
> - Rujukan hasil final resmi: [`outputs/FINAL_SUMMARY/README.md`](../outputs/FINAL_SUMMARY/README.md) dan [`documentation/stage_11_final_report.md`](stage_11_final_report.md).

**Proyek:** CoastWatch AI — Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak 2016–2026
**Penanggung jawab:** Anggota 3 (Random Forest & Evaluasi)
**Tanggal eksekusi:** 2026-12-03
**Lingkungan:** Windows 11, Python 3.12.6, numpy 2.2.6, pandas 2.3.3, rasterio 1.5.2, scikit-learn 1.8.0, geopandas 1.2.1, scipy 1.17.1, matplotlib 3.10.8

> **Status penting:** Seluruh hasil Random Forest di laporan ini berstatus **`EXPLORATORY_PROVISIONAL`**.
> Label sumbernya adalah rekomendasi AI yang **belum diverifikasi manusia**. Hasil ini **bukan** hasil
> penelitian final, **bukan** metrik akurasi penelitian, dan **tidak boleh** dikutip sebagai bukti bahwa
> Random Forest lebih unggul daripada NDWI/MNDWI. Training/evaluasi final tetap **`BLOCKED`** karena
> `dataset/labels/reference_points.csv` masih berisi **0 dari 200** label manusia.

---

## 1. Ringkasan eksekutif

| Komponen | Status | Bukti / output utama |
|---|---|---|
| Audit dataset & feature stack 8 kanal | **PASS** | `outputs/metrics/member3_feature_audit.json`, `documentation/member3_feature_audit.md` |
| Rekomendasi label AI (200 titik × 2 tahun) | **DONE — provisional** | `dataset/labels/ai_label_recommendations.csv` (400 baris) |
| Validasi skema/integritas rekomendasi AI | **PASS** | 400 baris, 200 titik, 0 pelanggaran; 0 `HUMAN_VERIFIED` |
| Antrean review manusia | **DONE** | `dataset/labels/ai_label_review_queue.csv` (78 baris prioritas P1/P2) |
| Verifikasi manusia | **BLOCKED** | 0/200 titik berlabel; template & merge sudah tersedia |
| Random Forest final | **BLOCKED** | Tidak ada label manusia yang valid sebagai ground truth |
| Random Forest eksploratif | **DONE — eksploratif** | 395 sampel provisional, split spasial 1 km, metrik uji tercatat |
| Perbandingan metode | **DONE — tidak bebas sirkularitas** | RF vs MNDWI/NDWI/Otsu pada titik uji dan piksel |
| Integrasi shoreline | **DONE — eksploratif** | Garis pantai RF, perbandingan jarak, transek |
| QA output | **PASS 47/47** | `outputs/metrics/EXPLORATORY_PROVISIONAL/output_validation.json` |
| Test integrasi A3 | **PASS** | `tests/member3_test.py` (5 kelompok test) |
| Smoke test lama | **PASS** | `tests/smoke_test.py` |

**Kesimpulan satu paragraf.** Pipeline pelabelan berbantuan AI berhasil menghasilkan rekomendasi untuk
seluruh 400 observasi (200 titik × 2 tahun) dengan bukti spektral dan konteks spasial yang dapat ditelusuri.
Namun rekomendasi tersebut tetap berstatus provisional. Random Forest yang dilatih pada label provisional
memberikan metrik uji yang tinggi (accuracy 0,986; F1 macro 0,965), tetapi angka itu **tidak dapat
ditafsirkan sebagai akurasi penelitian** karena (a) label uji berasal dari mesin yang sama yang memakai
indeks spektral, (b) hanya 16 titik daratan di data uji, dan (c) tidak ada validasi manusia. Perbandingan
dengan NDWI/MNDWI/Otsu karena itu bersifat eksploratif dan sebagian sirkular. Langkah berikutnya yang
wajib adalah verifikasi manusia atas minimal 100–200 label, lalu menjalankan training final melalui
`python -m src.classification train`.

---

## 2. Batasan, definisi status, dan aturan integritas

1. **AI bukan ground truth.** `src/ai_labeling.py` hanya menghasilkan `AI_PROVISIONAL` atau `UNCERTAIN`.
   Status `HUMAN_VERIFIED` dan `REJECTED` hanya dapat diisi melalui alur verifikasi manusia
   (`template-human` → diisi manusia → `apply-human`). Tidak ada jalur otomatis dari AI ke label manusia.
2. **Tidak ada label yang direkayasa.** Nilai pada `reference_points.csv` tidak diisi oleh agent. File itu
   tetap 0/200 dan menjadi alasan sah mengapa training final diblokir.
3. **Pemisahan output.** Semua artefak eksploratif berada di folder ber-sufiks `EXPLORATORY_PROVISIONAL`
   dan tidak menimpa output final/A2:
   - `outputs/metrics/EXPLORATORY_PROVISIONAL/`
   - `outputs/model/EXPLORATORY_PROVISIONAL/`
   - `outputs/classification/EXPLORATORY_PROVISIONAL/`
   - `outputs/shoreline/EXPLORATORY_PROVISIONAL/`
   - `outputs/figures/EXPLORATORY_PROVISIONAL/`
4. **Output final tidak dibuat.** `outputs/model/random_forest.joblib` dan
   `outputs/metrics/rf_evaluation.json` tidak ada; ini diperiksa otomatis oleh QA.
5. **AOI, baseline, dan zona DRAFT tidak diubah.** Semua perbandingan transek memakai baseline/zona yang
   sama dengan Anggota 2, hanya untuk membaca, bukan untuk merevisi.

---

## 3. Audit dataset dan feature stack

Audit dijalankan dengan `python -m src.member3_audit`. Seluruh pemeriksaan teknis **PASS**.

| Pemeriksaan | Hasil |
|---|---|
| CRS kedua tahun | `EPSG:32649` |
| Ukuran raster | 333 × 333 piksel, 30 m |
| Transform kedua tahun | identik: `(30, 0, 438105, 0, -30, -758295)` |
| Grid raw vs preprocessed | identik (tanpa resampling) |
| Feature stack | `(8, 333, 333)` float32 untuk 2016 dan 2026 |
| Urutan fitur | `SR_B2, SR_B3, SR_B4, SR_B5, SR_B6, SR_B7, NDWI, MNDWI` |
| Piksel dengan 8 fitur valid | **109.901** (2016); **107.060** (2026) |
| Masker NaN antar-kanal | identik di 8 kanal |
| Valid mask vs feature stack | cocok 100% (selisih 0 piksel) |
| NDWI/MNDWI tersimpan vs dihitung ulang | selisih maksimum < 1e-6 |
| Titik kandidat valid | 200/200 pada kedua tahun |
| Blok spasial 1 km | 85 blok |

Catatan kualitas data: NDWI jenuh di +1 pada sebagian besar piksel air karena NIR air sedikit negatif;
MNDWI lebih stabil. Ini alasan tambahan mengapa label AI tidak boleh dianggap setara dengan interpretasi
visual manusia, terutama pada air keruh, pantai dangkal, dan piksel campuran.

---

## 4. Pelabelan berbantuan AI

### 4.1 Metode

Modul: `src/ai_labeling.py`. Untuk setiap titik dan tahun, sistem mengumpulkan bukti berikut:

| Bukti | Peran |
|---|---|
| MNDWI & NDWI pusat dan median 5×5 | Sinyal air utama; nilai lokal mengurangi noise piksel tunggal |
| Reflektansi NIR (`SR_B5`) dan SWIR1 (`SR_B6`) relatif terhadap kuantil scene | Air menyerap NIR/SWIR; daratan lebih terang |
| NDVI | Membantu memisahkan vegetasi darat/mangrove rapat dari air |
| Brightness | Konteks kecerahan objek |
| Konsensus spasial 5×5 | Fraksi piksel bertetangga yang mendukung air/darat |
| Klaster spektral KMeans | Konteks kelas klaster tanpa label |
| Cek kualitas data | Validitas piksel, fraksi valid 3×3/5×5/7×7 |
| Jarak ke garis pantai A2 | **Hanya prioritas review**, bukan penentu kelas |

Keputusan akhir adalah agregasi suara bukti (bukan satu ambang MNDWI). Hasil disimpan sebagai
`recommended_class` (`Land`/`Water`/`Uncertain`), `confidence` (`High`/`Medium`/`Low`/`Uncertain`), dan
`reason` yang dapat dibaca manusia. **Confidence adalah prioritas review, bukan probabilitas terkalibrasi.**

### 4.2 Hasil

Perintah: `python -m src.ai_labeling build` dan `python -m src.ai_labeling validate`.

| Tahun | Land | Water | Uncertain | High | Medium | Low | Uncertain |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2016 | 32 | 165 | 3 | 99 | 65 | 33 | 3 |
| 2026 | 38 | 160 | 2 | 93 | 67 | 38 | 2 |
| **Total** | **70** | **325** | **5** | **192** | **132** | **71** | **5** |

Status: **395 `AI_PROVISIONAL` + 5 `UNCERTAIN`; 0 `HUMAN_VERIFIED`.** Validasi skema/integritas: **PASS**,
tanpa masalah pemblokir. Distribusi kelas sangat tidak seimbang (≈82% air), sehingga metrik akurasi saja
menyesatkan; laporan ini memakai balanced accuracy, F1 macro, MCC, dan confusion matrix.

### 4.3 Konsistensi temporal dan antrean review

| Kategori temporal | 2016 | 2026 |
|---|---:|---:|
| `stable` | 177 | 177 |
| `change` | 17 | 17 |
| `partial` | 5 | 5 |
| `change_suspicious` | 1 | 1 |

Antrean review berisi **78 baris** prioritas P1/P2 (`dataset/labels/ai_label_review_queue.csv`). Prioritas
tinggi diberikan pada label Low/Uncertain, bukti yang saling bertentangan, piksel campuran, dan perubahan
temporal yang mencurigakan. Antrean ini adalah alat bantu manusia, bukan pengganti verifikasi.

### 4.4 Alur verifikasi manusia (belum dijalankan)

```bash
python -m src.ai_labeling template-human
# Manusia mengisi dataset/labels/human_verification_template.csv:
#   decision = ACCEPT / CORRECT / REJECT
#   human_label = 0 / 1 (untuk ACCEPT/CORRECT)
#   human_labeler = nama verifikator
python -m src.ai_labeling apply-human dataset/labels/human_verification_template.csv
# Hasil: dataset/labels/ai_label_recommendations_verified.csv
# (file rekomendasi AI asli tidak ditimpa)
python -m src.ai_labeling validate dataset/labels/ai_label_recommendations_verified.csv
```

Sampai langkah di atas benar-benar diisi manusia, tidak ada satu pun label yang boleh disebut ground truth.
File `reference_points.csv` tetap kosong dan training final tetap diblokir. Template kosong sudah dibuat
(400 baris) agar alur verifikasi siap dipakai, tetapi **belum diisi** oleh agent.

---

## 5. Random Forest eksploratif

### 5.1 Desain dan label

Modul: `src/exploratory_rf.py`. Model dilatih pada 395 baris `AI_PROVISIONAL` (5 baris `UNCERTAIN`
dikeluarkan), dengan 8 fitur dalam urutan tetap. Tujuannya **bukan** menghasilkan model final, melainkan
menguji pipeline, mengukur sensitivitas, dan menyiapkan perbandingan metode secara transparan.

| Item | Nilai |
|---|---|
| Sampel | 395 (2016: 197; 2026: 198) |
| Distribusi confidence | High 192; Medium 132; Low 71 |
| Fitur | 8, urutan tetap |
| Kelas | 0 = daratan, 1 = perairan |
| `class_weight` | `balanced` |
| Random state | 42 |

### 5.2 Split spasial

Split memakai `GroupShuffleSplit` pada blok 1 km, 30% uji. Titik yang sama pada 2016 dan 2026 selalu
berada di sisi split yang sama karena blok ditentukan dari koordinat, bukan tahun.

| Item | Train | Test |
|---|---:|---:|
| Sampel | 254 | 141 |
| Blok 1 km | 59 | 26 |
| Daratan | 54 | 16 |
| Perairan | 200 | 125 |
| 2016 (land/water) | 27 / 100 | **5 / 65** |
| 2026 (land/water) | 27 / 100 | **11 / 60** |

Tidak ada blok yang tumpang tindih. Namun **jumlah titik daratan di data uji sangat kecil** (16 total;
5 pada 2016). Metrik per tahun karena itu sangat tidak stabil dan tidak boleh ditafsirkan sebagai estimasi
populasi.

### 5.3 Tuning dan model terpilih

`GridSearchCV` dengan `StratifiedGroupKFold` 3 lipatan, scoring F1 macro, 24 kandidat:

| Parameter | Nilai terpilih |
|---|---|
| `n_estimators` | 200 |
| `max_depth` | None |
| `min_samples_leaf` | 1 |
| `max_features` | `log2` |
| CV F1 macro | **0,9883** |

Beberapa kandidat memperoleh skor CV yang sama; pemilihan di antara nilai seri tidak bermakna secara
statistik. Model disimpan di `outputs/model/EXPLORATORY_PROVISIONAL/random_forest.joblib`.

### 5.4 Metrik data uji (n = 141)

| Metrik | Nilai |
|---|---:|
| Accuracy | **0,9858** |
| Balanced accuracy | **0,9648** |
| F1 macro | **0,9648** |
| F1 daratan | 0,9375 |
| F1 perairan | 0,9920 |
| MCC | 0,9295 |
| ROC AUC (water) | 0,9648 |
| Bootstrap 95% CI accuracy | 0,9645 – 1,0000 |
| Bootstrap 95% CI F1 macro | 0,8976 – 1,0000 |

Confusion matrix (baris = label provisional, kolom = prediksi):

|  | Prediksi darat | Prediksi air |
|---|---:|---:|
| **Label darat** | 15 | 1 |
| **Label air** | 1 | 124 |

Angka tinggi ini **diharapkan** karena label AI dan fitur RF sama-sama memakai MNDWI/NDWI serta
reflektansi NIR/SWIR. Ini adalah gejala sirkularitas, bukan bukti model lapangan yang akurat.

### 5.5 Metrik per tahun

| Tahun | n uji | Land/Water | Accuracy | Balanced accuracy | F1 macro |
|---|---:|---:|---:|---:|---:|
| 2016 | 70 | 5 / 65 | 1,0000 | 1,0000 | 1,0000 |
| 2026 | 71 | 11 / 60 | 0,9718 | 0,9462 | 0,9462 |

Nilai sempurna pada 2016 hanya didasarkan pada **5 titik daratan**. Dengan sampel sekecil itu, satu
kesalahan akan mengubah metrik secara drastis. Jangan membandingkan “2016 lebih baik dari 2026”.

### 5.6 Feature importance (Gini)

| Fitur | Importance |
|---|---:|
| NDWI | 0,3920 |
| SR_B5 (NIR) | 0,2568 |
| SR_B6 (SWIR1) | 0,1776 |
| MNDWI | 0,0939 |
| SR_B7 (SWIR2) | 0,0700 |
| SR_B4 (Red) | 0,0064 |
| SR_B3 (Green) | 0,0025 |
| SR_B2 (Blue) | 0,0008 |

Importance menunjukkan fitur yang dipakai model, **bukan** bukti kausal atau validitas fisik. Dominasi
NDWI sebagian merupakan konsekuensi label AI yang juga memakai NDWI.

### 5.7 Analisis sensitivitas (hanya High + Medium)

Untuk menguji ketergantungan pada label berkeyakinan rendah, model dijalankan ulang tanpa 71 label `Low`.

| Item | Nilai |
|---|---:|
| Sampel | 324 |
| Train / test | 220 / 104 |
| Daratan uji | **7** |
| Accuracy / F1 macro | 1,0000 / 1,0000 |
| CV F1 macro | 1,0000 |
| Parameter terpilih | 200 trees, `max_features=sqrt` |

Hasil sempurna ini **tidak memperkuat** kesimpulan, justru menunjukkan ketidakstabilan: data uji hanya
berisi 7 titik daratan dan split-nya berbeda dari model utama. Sensitivitas ini dilaporkan sebagai
peringatan, bukan sebagai validasi.

---

## 6. Perbandingan metode

### 6.1 Metrik pada titik uji yang sama (n = 141)

| Metode | Accuracy | Balanced acc. | F1 macro | MCC |
|---|---:|---:|---:|---:|
| Random Forest | 0,9858 | 0,9648 | 0,9648 | 0,9295 |
| MNDWI > 0 | 0,9858 | 0,9375 | 0,9627 | 0,9280 |
| NDWI > 0 | **0,9929** | **0,9688** | **0,9819** | **0,9644** |
| MNDWI Otsu | 0,9504 | 0,9448 | 0,8911 | 0,7924 |
| NDWI Otsu | 0,9433 | 0,9680 | 0,8835 | 0,7899 |

**Interpretasi yang benar:** pada sampel provisional ini, RF tidak lebih baik dari NDWI > 0, dan perbedaan
kecil di antara metode berada dalam rentang ketidakpastian sampel. Karena label AI memakai indeks yang
sama, perbandingan ini **tidak bebas sirkularitas** dan tidak boleh dipakai untuk mengklaim superioritas
RF. Perbandingan ini hanya menunjukkan bahwa pipeline RF konsisten dengan baseline indeks pada data yang
sama.

### 6.2 Kesepakatan piksel seluruh AOI

| Pasangan metode | 2016 | 2026 |
|---|---:|---:|
| RF vs MNDWI > 0 | 94,12% | 95,58% |
| RF (clean) vs MNDWI > 0 | 94,06% | 95,56% |
| RF (clean) vs NDWI > 0 | 98,54% | 98,82% |
| RF vs MNDWI Otsu | 96,03% | 87,45% |
| RF vs NDWI Otsu | 91,11% | 92,49% |

Kesepakatan tinggi dengan NDWI/MNDWI konsisten dengan sifat sirkular label. Perbedaan terbesar dengan
Otsu terjadi pada 2026, terutama di area tambak/laguna dan piksel campuran.

### 6.3 Luas perairan dan perubahan area

Luas perairan (ha) pada piksel valid:

| Metode | 2016 | 2026 |
|---|---:|---:|
| Random Forest | 8.240,94 | 8.036,10 |
| Random Forest (clean) | 8.193,42 | 7.949,88 |
| MNDWI > 0 | 8.773,11 | 8.373,96 |
| NDWI > 0 | 8.297,91 | 8.036,91 |
| MNDWI Otsu | 8.337,60 | 7.091,91 |
| NDWI Otsu | 7.398,54 | 7.336,89 |

Perubahan 2016 → 2026 (area valid 9.630,45 ha):

| Metode | Darat→air (ha) | Air→darat (ha) | Net land change (ha) |
|---|---:|---:|---:|
| Random Forest (clean) | 371,70 | 414,90 | **+43,20** |
| MNDWI > 0 | 195,66 | 369,72 | **+174,06** |
| NDWI > 0 | 360,90 | 417,24 | **+56,34** |
| MNDWI Otsu | 325,08 | 1.363,14 | **+1.038,06** |
| NDWI Otsu | 575,10 | 478,35 | **−96,75** |

Arah perubahan bersih berbeda antar-metode (RF +43 ha, MNDWI +174 ha, NDWI Otsu −97 ha). Ini bukti bahwa
kesimpulan luas perubahan **belum stabil** dan sangat bergantung pada metode serta label. Angka RF
eksploratif tidak boleh menggantikan angka MNDWI A2 yang sudah dilaporkan; keduanya adalah skenario berbeda.

---

## 7. Integrasi garis pantai

### 7.1 Ekstraksi dan perbandingan geometri

Garis pantai RF diekstrak dari mask laut (komponen air terhubung terbesar) setelah pembersihan morfologi,
lalu dibandingkan dengan garis pantai MNDWI A2.

| Tahun | RF segmen / panjang | MNDWI segmen / panjang | RF→MNDWI median / p90 | MNDWI→RF median / p90 | Hausdorff |
|---|---:|---:|---:|---:|---:|
| 2016 | 35 / 112.280,4 m | 35 / 73.720,3 m | 46,63 m / 447,31 m | 22,31 m / 106,07 m | 1.100,23 m |
| 2026 | 49 / 42.344,0 m | 61 / 41.260,6 m | 21,21 m / 258,57 m | 21,21 m / 222,93 m | 1.345,16 m |

Median jarak relatif kecil (21–47 m, sekitar 1–1,5 piksel), tetapi ekor distribusinya panjang (p90 ratusan
meter; maksimum > 1 km). Garis pantai RF 2016 juga jauh lebih panjang daripada MNDWI (112 km vs 74 km),
terutama karena batas tambak/pulau terfragmentasi yang ikut terklasifikasi sebagai air. Perbedaan ini
**bukan** bukti RF lebih akurat; ia menunjukkan sensitivitas terhadap definisi kelas air dan konektivitas
komponen laut.

### 7.2 Transek (baseline dan zona DRAFT yang sama dengan A2)

| Kelompok | Transek terukur | Median NSM | Rata-rata NSM | Mundur / maju |
|---|---:|---:|---:|---:|
| Semua | 93 dari 103 | 0,0 m | +306,1 m | 46 / 44 |
| Pesisir alami | 51 dari 58 | −138,1 m | −341,0 m | 42 / 6 |
| Tanggul/tol | 42 dari 45 | +1.197,6 m | +1.091,9 m | 4 / 38 |

Perbandingan langsung dengan A2 pada transek yang sama: 83 transek memiliki NSM di kedua metode, median
selisih RF−MNDWI **−42,2 m**, rata-rata **−134,5 m**, p10 **−988,3 m**, p90 **+39,6 m**; 38 transek
memiliki |selisih| > 100 m. Perbedaan besar terkonsentrasi pada transek yang menyentuh tambak/pulau
terfragmentasi dan area dengan perubahan garis pantai ekstrem.

**Kesimpulan:** integrasi shoreline berjalan secara teknis dan menghasilkan geometri yang valid, tetapi
posisi garis pantai RF belum cukup stabil untuk menggantikan MNDWI A2. Baseline/zona DRAFT tidak diubah.

---

## 8. Visualisasi

Semua figur eksploratif ada di `outputs/figures/EXPLORATORY_PROVISIONAL/`:

| File | Isi |
|---|---|
| `rf_prediction_maps.png` | Peta klasifikasi RF 2016 & 2026 |
| `method_comparison_maps.png` | RGB, NDWI, MNDWI, MNDWI Otsu, RF |
| `rf_vs_mndwi_difference_maps.png` | Peta perbedaan piksel RF vs MNDWI |
| `method_area_comparison.png` | Luas perairan per metode |
| `shoreline_rf_vs_mndwi.png` | Garis pantai RF vs MNDWI A2 |
| `transect_rf_vs_mndwi.png` | Scatter & histogram NSM RF vs MNDWI |
| `outputs/metrics/EXPLORATORY_PROVISIONAL/rf_confusion_matrix.png` | Confusion matrix uji |
| `outputs/metrics/EXPLORATORY_PROVISIONAL/rf_feature_importance.png` | Feature importance |
| `outputs/metrics/EXPLORATORY_PROVISIONAL/rf_metrics_comparison.png` | Perbandingan metrik uji |

Figur AI labeling ada di `outputs/figures/ai_labeling/` (peta label, peta confidence, distribusi, dan
lembar review P1/P2). Setiap figur memuat keterangan bahwa label bersifat provisional dan bukan hasil final.

---

## 9. Pengujian dan QA

### 9.1 Test integrasi Anggota 3

```bash
python tests/member3_test.py
```

Hasil: **SEMUA TEST ANGGOTA 3 LULUS**.

| Test | Yang diperiksa |
|---|---|
| `test_ai_recommendation_schema` | 400 baris, 200 titik, status/kelas konsisten, 0 `HUMAN_VERIFIED`, fitur inti finite |
| `test_feature_stack_and_sampling` | Shape `(8,333,333)`, urutan fitur, masker NaN, jumlah piksel valid, sampling titik |
| `test_spatial_split_and_training` | Tidak ada blok tumpang tindih, dua kelas di train/test, RF fit/predict, metrik lengkap |
| `test_saved_model_and_outputs` | QA 47/47, model 8 fitur, CRS/shape/NoData, valid mask raster |
| `test_reproducibility` | Split identik untuk seed yang sama, dua model dengan seed sama memberi prediksi identik |

### 9.2 Smoke test lama

```bash
python tests/smoke_test.py
```

Hasil: **SEMUA SMOKE TEST LULUS**. Bagian RF memakai label sintetis TEST ONLY dan tidak dilaporkan sebagai
hasil penelitian.

### 9.3 QA output eksploratif

`python -m src.exploratory_rf qa` memeriksa 47 kondisi: keberadaan raster, CRS/transform/shape, NoData,
nilai kelas, kesesuaian dengan valid mask, rentang probabilitas, geometri shoreline, ketiadaan output final,
keberadaan output pembanding A2, dan status 0 label manusia. Hasil: **PASS 47/47**, tanpa masalah/peringatan.

---

## 10. Reproduksibilitas

Urutan perintah dari root repository:

```bash
python -m src.member3_audit
python -m src.ai_labeling build
python -m src.ai_labeling validate
python -m src.exploratory_rf all
python -m src.exploratory_rf qa
python tests/member3_test.py
python tests/smoke_test.py
```

- Random state: **42** untuk split, RF, dan bootstrap.
- Split: GroupShuffleSplit blok 1 km; seed yang benar-benar dipakai dicatat di
  `outputs/metrics/EXPLORATORY_PROVISIONAL/spatial_split.json`.
- Model: `outputs/model/EXPLORATORY_PROVISIONAL/random_forest.joblib`.
- Metadata kelengkapan: `outputs/metrics/EXPLORATORY_PROVISIONAL/rf_evaluation.json` dan `summary.json`.
- Lingkungan dan versi library dicatat di bagian atas laporan ini.
- Tidak ada commit/push yang dilakukan.

---

## 11. Keterbatasan (wajib dibaca sebelum mengutip)

1. **Tidak ada ground truth manusia.** Semua label berasal dari AI atau belum diverifikasi. Metrik RF
   mengukur konsistensi terhadap rekomendasi AI, bukan akurasi terhadap kebenaran lapangan.
2. **Sirkularitas.** Label AI memakai MNDWI/NDWI/NIR/SWIR; RF memakai fitur yang sama. Kesepakatan tinggi
   adalah konsekuensi desain, bukan bukti keunggulan.
3. **Sampel daratan sangat kecil.** Data uji hanya 16 titik daratan (5 pada 2016; 7 pada sensitivitas).
   Confidence interval lebar dan metrik per tahun tidak stabil.
4. **Autokorelasi spasial.** Blok 1 km mencegah kebocoran titik yang sama, tetapi blok berdekatan masih
   berkorelasi. Tidak ada validasi silang spasial berulang yang independen.
5. **Tidak ada holdout temporal.** Model dilatih dan diuji pada kedua tahun sekaligus; tidak ada pengujian
   “latih 2016 → uji 2026”.
6. **Ketidakseimbangan kelas.** Air ≈82% sampel. Accuracy saja menyesatkan; gunakan balanced accuracy,
   F1 macro, MCC, dan confusion matrix.
7. **Label AI tidak setara dengan interpretasi visual.** Piksel campuran, air keruh, tambak, mangrove, dan
   bayangan awan tetap rawan salah.
8. **Shoreline RF belum stabil.** Panjang garis pantai 2016 berbeda jauh dari MNDWI; perbedaan posisi
   ekor panjang. Jangan mengganti shoreline A2 tanpa validasi.
9. **Baseline/zona DRAFT.** Semua NSM transek memakai baseline/zona yang belum disetujui tim.
10. **Tidak ada koreksi pasang surut.** Kedua scene direkam sekitar 09:48 WIB; perbedaan muka air dapat
    menggeser garis pantai puluhan meter pada pantai landai.
11. **Hanya dua titik waktu.** EPR mengasumsikan perubahan linier; tidak dapat menangkap percepatan atau
    kejadian ekstrem.
12. **RF tidak mendeteksi abrasi.** RF hanya mengklasifikasikan daratan/perairan; kesimpulan abrasi harus
    berasal dari analisis shoreline/transek dengan validasi tambahan.

---

## 12. Rekomendasi tindak lanjut

1. **Verifikasi manusia minimal 100–200 label** (idealnya seluruh 200 titik × 2 tahun), dengan pemeriksaan
   silang ~20% oleh anggota kedua. Gunakan `ai_label_review_queue.csv` sebagai prioritas, bukan sebagai
   jawaban.
2. Setelah label manusia tersedia, jalankan `python -m src.classification validate` lalu
   `python -m src.classification train` untuk model final. Jangan memakai output eksploratif sebagai final.
3. Laporkan metrik final dengan confidence interval, confusion matrix, dan metrik per kelas; jangan hanya
   accuracy.
4. Pertimbangkan validasi temporal (latih satu tahun, uji tahun lain) dan validasi silang blok spasial
   berulang untuk mengukur stabilitas.
5. Validasi AOI, baseline, dan zona DRAFT bersama tim/dosen sebelum mengutip angka NSM.
6. Cari data pasang surut pada jam perekaman untuk koreksi posisi garis pantai.
7. Jika ingin memakai RF untuk shoreline, periksa ulang definisi kelas air, pembersihan morfologi, dan
   konektivitas komponen laut; bandingkan dengan MNDWI pada transek yang sama sebelum mengganti metode A2.

---

## 13. Status akhir dan manifest output

### 13.1 Tabel status

| Item | Status | Keterangan |
|---|---|---|
| Audit fitur/dataset | **PASS** | Semua pemeriksaan teknis lulus |
| Rekomendasi AI | **DONE — provisional** | 400 baris; 395 `AI_PROVISIONAL`, 5 `UNCERTAIN` |
| Validasi rekomendasi AI | **PASS** | Skema/integritas; bukan validasi kebenaran |
| Verifikasi manusia | **BLOCKED** | 0/200 label; butuh manusia |
| RF final | **BLOCKED** | Tidak ada ground truth manusia |
| RF eksploratif | **DONE — eksploratif** | Metrik uji tercatat; tidak final |
| Perbandingan metode | **DONE — eksploratif** | Tidak bebas sirkularitas |
| Shoreline eksploratif | **DONE — eksploratif** | Geometri valid; belum stabil |
| QA output | **PASS 47/47** | `output_validation.json` |
| Test A3 + smoke test | **PASS** | `member3_test.py`, `smoke_test.py` |
| Commit/push | **NOT RUN** | Menunggu persetujuan pengguna |

### 13.2 File utama

| Kategori | Path |
|---|---|
| Modul AI labeling | `src/ai_labeling.py` |
| Modul audit fitur | `src/member3_audit.py` |
| Modul RF eksploratif | `src/exploratory_rf.py` |
| Test A3 | `tests/member3_test.py` |
| Rekomendasi AI | `dataset/labels/ai_label_recommendations.csv` |
| Ringkasan lebar | `dataset/labels/ai_label_recommendations_wide.csv` |
| Antrean review | `dataset/labels/ai_label_review_queue.csv` |
| Metadata AI | `dataset/labels/ai_labeling_metadata.json` |
| Audit fitur | `outputs/metrics/member3_feature_audit.json`, `documentation/member3_feature_audit.md` |
| Statistik fitur | `outputs/metrics/member3_feature_stats.csv`, `member3_point_feature_validity.csv` |
| Metrik eksploratif | `outputs/metrics/EXPLORATORY_PROVISIONAL/` |
| Model eksploratif | `outputs/model/EXPLORATORY_PROVISIONAL/random_forest.joblib` |
| Raster eksploratif | `outputs/classification/EXPLORATORY_PROVISIONAL/` |
| Shoreline eksploratif | `outputs/shoreline/EXPLORATORY_PROVISIONAL/` |
| Figur eksploratif | `outputs/figures/EXPLORATORY_PROVISIONAL/` |
| Figur AI | `outputs/figures/ai_labeling/` |
| QA output | `outputs/metrics/EXPLORATORY_PROVISIONAL/output_validation.json` |

> **Pernyataan penutup:** Pekerjaan Anggota 3 pada sesi ini menyelesaikan audit, pelabelan berbantuan AI,
> eksperimen RF eksploratif, perbandingan metode, integrasi shoreline, visualisasi, test, dan dokumentasi.
> Pekerjaan tersebut **tidak** menghasilkan model final karena tidak ada label manusia. Tidak ada commit,
> push, merge, reset, atau perubahan destruktif yang dilakukan.
