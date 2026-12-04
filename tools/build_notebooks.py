"""Membuat notebook 01/02/03 dari modul src/ (logika tetap di src/, notebook = urutan eksekusi + penjelasan)."""
from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
SETUP = """import sys, os
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()
sys.path.insert(0, str(ROOT))
os.environ.setdefault('COASTWATCH_ROOT', str(ROOT))
import warnings; warnings.filterwarnings('ignore')
import pandas as pd, json
from IPython.display import Image, display
from src import config as C
C.ensure_dirs(); print('ROOT =', C.ROOT)"""

def nb(cells):
    n = nbf.v4.new_notebook()
    n.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    n.cells = [nbf.v4.new_markdown_cell(c[1]) if c[0] == "md" else nbf.v4.new_code_cell(c[1]) for c in cells]
    return n

nb1 = nb([
 ("md", "# 01 - Akuisisi & Preprocessing (Anggota 1)\nCoastWatch AI - pesisir Timbulsloko, Demak. Landsat 8/9 Collection 2 Level-2.\n\n"
        "**Kontribusi Anggota 1:** AOI GeoJSON, pencarian & verifikasi scene, metadata, cloud/shadow masking QA_PIXEL, "
        "scaling Surface Reflectance, clipping AOI, ekspor GeoTIFF.\n\n"
        "Sumber data: jalur utama Google Earth Engine (`src/gee_acquisition.py`, perlu autentikasi). "
        "Jalur yang dijalankan saat ini: STAC Microsoft Planetary Computer (`src/stac_acquisition.py`), salinan produk USGS C2 L2 dengan Product ID sama."),
 ("code", SETUP),
 ("md", "## 1. AOI (DRAFT)\nKotak ~10 x 10 km (< batas brief 20 x 20 km)."),
 ("code", "import geopandas as gpd\naoi = gpd.read_file(C.AOI_PATH)\nprint(aoi.iloc[0]['status'])\nprint('Luas AOI (km2):', round(aoi.to_crs(C.TARGET_CRS).area.iloc[0]/1e6, 2))\naoi"),
 ("md", "## 2. Pencarian & pemilihan scene\nSet `RUN_ACQUISITION = True` untuk mengulang query + unduh (butuh internet, ~2-5 menit). "
        "Fraksi awan dihitung **pada AOI** dari QA_PIXEL, bukan hanya CLOUD_COVER scene."),
 ("code", "RUN_ACQUISITION = False\nif RUN_ACQUISITION or not all(C.raw_path(y).exists() for y in C.YEARS):\n    from src import stac_acquisition\n    stac_acquisition.main()\ncand = pd.read_csv(C.CANDIDATES_CSV)\ncand[['year','stac_item_id','DATE_ACQUIRED','CLOUD_COVER','AOI_CLEAR_FRACTION']]"),
 ("code", "meta = pd.read_csv(C.METADATA_CSV)\nmeta.T"),
 ("md", "## 3. Masking, scaling, clipping, ekspor GeoTIFF\n- QA_PIXEL bit 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow -> NoData\n"
        "- SR = DN x 0.0000275 - 0.2 (C2 L2)\n- reflektansi > 1 -> NoData (non-fisik); nilai sedikit negatif di air dipertahankan & dicatat\n- clip ke poligon AOI; grid asli Landsat (EPSG:32649, 30 m), tanpa resampling"),
 ("code", "from src import preprocessing\nstats, align = preprocessing.run()\nprint(align)\nstats.T"),
 ("code", "from src import figures as F\ndisplay(Image(str(F.fig_rgb_pair())))"),
 ("md", "## 4. Serah terima ke Anggota 2 & 3\n- `outputs/preprocessed/landsat_<tahun>_SR_masked_clipped.tif`: 6 band float32 (SR_B2..SR_B7), NoData = NaN\n"
        "- `outputs/preprocessed/landsat_<tahun>_valid_mask.tif`: 1 = piksel valid\n- `documentation/metadata.csv`, `aoi/timbulsloko.geojson`\n- Grid kedua tahun identik (lihat `align` di atas)."),
])

nb2 = nb([
 ("md", "# 02 - Indeks Air, Segmentasi, Garis Pantai, Perubahan (Anggota 2)\n"
        "Tahap Image Processing, Segmentation, Feature Extraction, dan Shoreline Change Analysis pada pesisir Timbulsloko–Sayung, Demak (2016–2026).\n\n"
        "- NDWI = `(SR_B3 - SR_B5) / (SR_B3 + SR_B5)` (McFeeters 1996)\n"
        "- MNDWI = `(SR_B3 - SR_B6) / (SR_B3 + SR_B6)` (Xu 2006)\n"
        "- Metode utama: **MNDWI ambang tetap 0** (`MNDWI > 0`); Otsu dan NDWI dijalankan sebagai pembanding."),
 ("code", SETUP),
 ("md", "## 1. Audit Input Tahap 1 & Hitung Indeks / Segmentasi / Garis Pantai / Perubahan"),
 ("code", "from src import preprocessing, stage2, figures as F\nprint(preprocessing.check_alignment())\nseg, agree, summary = stage2.run()\nseg"),
 ("md", "### Mengapa MNDWI > 0 dipilih dibanding Otsu dan NDWI?\n"
        "- Histogram MNDWI bersifat bimodal (puncak darat ~`-0.25`, puncak air ~`+0.75`) tetapi sangat tidak seimbang karena perairan menempati ~80 % AOI. "
        "Akibatnya, metode Otsu bergeser ke dalam mode air (`0.270` pada 2016; `0.316` pada 2026) sehingga *plume* air keruh terklasifikasi sebagai daratan.\n"
        "- Ambang tetap `0` (Xu 2006) berada di lembah antar-puncak (`histogram_valley`).\n"
        "- NDWI mengalami kejenuhan di `+1` (~53–60 % piksel valid) karena reflektansi NIR air bernilai sedikit negatif setelah koreksi atmosfer."),
 ("code", "display(Image(str(F.fig_indices())))\ndisplay(Image(str(F.fig_histograms(seg))))"),
 ("code", "agree"),
 ("md", "## 2. Evaluasi Visual Sebelum & Sesudah Segmentasi (NDWI vs MNDWI)"),
 ("code", "display(Image(str(F.fig_before_after_comparison())))\ndisplay(Image(str(F.fig_masks('MNDWI','zero'))))\ndisplay(Image(str(F.fig_masks('MNDWI','otsu'))))\ndisplay(Image(str(F.fig_masks('NDWI','zero'))))"),
 ("md", "## 3. Ekstraksi Garis Pantai & Pengukuran Transek\n"
        "Kontur iso-0.5 diekstrak dari mask laut (`sea`, komponen perairan terhubung terbesar) tanpa dilasi NoData berlebihan lalu dikonversi ke vektor GeoJSON (`EPSG:32649`). "
        "Baseline lepas pantai DRAFT (`aoi/baseline_offshore_DRAFT.geojson`, panjang ~10,3 km, azimut ~49°) digunakan untuk membentuk 103 transek tegak lurus tiap 100 m ke arah darat. "
        "Posisi garis pantai diukur langsung sebagai perpotongan pertama transek dengan vektor garis pantai terluar (`shoreline_<tahun>.geojson`). **NSM** = jarak 2016 − jarak 2026 (`+` maju ke laut, `−` mundur ke darat)."),
 ("code", "display(Image(str(F.fig_shorelines())))\ndisplay(Image(str(F.fig_transects())))\ndisplay(Image(str(F.fig_zone_baseline_validation())))\npd.DataFrame(summary['transects']).T"),
 ("md", "## 4. Estimasi Luas Perubahan & Grafik Ringkasan\n"
        "Overlay perubahan daratan/perairan dihitung dari mask `water` (seluruh perairan, bukan hanya `sea`, karena pada 2026 tanggul laut/tol menutup laguna di belakangnya sehingga kolam retensi terputus dari laut terbuka)."),
 ("code", "display(Image(str(F.fig_change(kind='water'))))\ndisplay(Image(str(F.fig_change(kind='sea'))))\ndisplay(Image(str(F.fig_change_summary_chart())))\npd.read_csv(C.METRICS_DIR / 'area_change_2016_2026.csv')"),
 ("md", "## 5. Interpretasi & Keterbatasan (Anggota 2)\n"
        "- **Tidak seluruh perubahan daratan→perairan adalah abrasi murni:** di pesisir Sayung–Timbulsloko terdapat pengaruh penurunan muka tanah (*land subsidence*), genangan rob/pasang surut, alih fungsi tambak, serta perbedaan muka air saat akuisisi.\n"
        "- **Pasang surut belum tervalidasi:** kedua citra direkam sekitar pukul 02:48 UTC (~09:48 WIB). Tanpa data tinggi muka air stasiun pasang surut (BIG/Ina-Sealevel), pergeseran garis pantai puluhan meter pada pantai landai dapat dipengaruhi beda elevasi pasut.\n"
        "- **Musim & waktu perekaman:** keduanya berada pada puncak musim kemarau yang berdekatan (4 Sep 2016 vs 31 Agu 2026, selisih 5 hari dalam kalender tahunan) sehingga perbedaan vegetasi musiman minim; namun dua titik waktu hanya memodelkan laju linier (EPR).\n"
        "- **Sedimentasi & intervensi antropogenik:** penambahan daratan di barat daya (`+1.570 m` median pada zona tanggul/tol) didominasi konstruksi tanggul laut / jalan tol Semarang–Demak, sedangkan di timur laut terdapat rehabilitasi mangrove/sedimentasi lokal.\n"
        "- **Resolusi 30 m & tutupan awan:** ketidakpastian posisi garis pantai minimal ±1 piksel (30 m) per citra; pada 2026 terdapat 2,64 % piksel tertutup awan/bayangan di bagian timur-tenggara sehingga 18 transek tidak terukur lengkap."),
])

nb2b = nb([
 ("md", "# 02b - Alat Bantu Pelabelan Visual Anggota 3\n"
        "Notebook ini membantu Anggota 3 dan tim memeriksa **citra asli 2016 dan 2026** (True Color R-G-B dan False Color SWIR1-NIR-Red) "
        "dalam jendela zoom 1,5 × 1,5 km untuk setiap `point_id` pada `dataset/labels/reference_points.csv`.\n\n"
        "**Aturan wajib:** Jangan menampilkan mask NDWI/MNDWI saat melabeli dan jangan mengisi label otomatis. "
        "Setelah mengisi `dataset/labels/reference_points.csv` (kolom `label_2016`, `label_2026`, `labeler`, `confidence`, `notes`), "
        "jalankan sel validasi di bagian bawah."),
 ("code", SETUP),
 ("code", "from src import classification as CL\nimport numpy as np, rasterio, matplotlib.pyplot as plt\n"
          "lab = pd.read_csv(CL.LABELS_CSV)\nprint('Total kandidat:', len(lab))\nlab.head(10)"),
 ("md", "## 1. Inspeksi Zoom Per Titik (2016 vs 2026)\nUbah `START_ID` dan `BATCH_SIZE` untuk menelusuri seluruh 200 titik."),
 ("code", "START_ID = 1\nBATCH_SIZE = 4\nHALF_WIN_M = 750\n\n"
          "def show_point_zoom(point_ids):\n"
          "    sub = lab[lab.point_id.isin(point_ids)]\n"
          "    sr_map = {}\n"
          "    for y in C.YEARS:\n"
          "        with rasterio.open(C.preprocessed_path(y)) as s:\n"
          "            sr_map[y] = (s.read(), s.transform)\n"
          "    for _, r in sub.iterrows():\n"
          "        fig, axs = plt.subplots(1, 4, figsize=(16, 4))\n"
          "        col_i = 0\n"
          "        for y in C.YEARS:\n"
          "            sr, tr = sr_map[y]\n"
          "            for bands, ttl in [((2, 1, 0), f'{y} RGB'), ((4, 3, 2), f'{y} SWIR1-NIR-Red')]:\n"
          "                img = np.dstack([sr[b] for b in bands])\n"
          "                lo, hi = np.nanpercentile(img, (2, 98))\n"
          "                img = np.nan_to_num(np.clip((img - lo) / (hi - lo), 0, 1), nan=1)\n"
          "                ext = [tr.c, tr.c + tr.a * sr.shape[2], tr.f + tr.e * sr.shape[1], tr.f]\n"
          "                axs[col_i].imshow(img, extent=ext)\n"
          "                axs[col_i].scatter([r.x], [r.y], s=70, facecolor='none', edgecolor='yellow', lw=1.6)\n"
          "                axs[col_i].set_xlim(r.x - HALF_WIN_M, r.x + HALF_WIN_M)\n"
          "                axs[col_i].set_ylim(r.y - HALF_WIN_M, r.y + HALF_WIN_M)\n"
          "                axs[col_i].set_title(f'ID {int(r.point_id)} ({r.strata}) - {ttl}', fontsize=9)\n"
          "                axs[col_i].tick_params(labelsize=7)\n"
          "                col_i += 1\n"
          "        fig.suptitle(f'point_id={int(r.point_id)} | UTM=({r.x:.1f}, {r.y:.1f}) | WGS84=({r.lon:.5f}, {r.lat:.5f}) | ' \n"
          "                     f'label_2016={r.label_2016}, label_2026={r.label_2026}', fontsize=10)\n"
          "        plt.tight_layout(); plt.show()\n\n"
          "show_point_zoom(list(range(START_ID, START_ID + BATCH_SIZE)))"),
 ("md", "## 2. Validasi 8 Kriteria Label Referensi\nJalankan sel ini setelah mengisi `dataset/labels/reference_points.csv`."),
 ("code", "val = CL.validate_labels(pd.read_csv(CL.LABELS_CSV))\nprint(json.dumps(val, indent=2, default=float))"),
])

nb3 = nb([
 ("md", "# 03 - Random Forest Daratan/Perairan (Anggota 3)\nRF **hanya** mengklasifikasikan daratan (0) / perairan (1); bukan detektor abrasi.\n\n"
        "Label referensi: `dataset/labels/reference_points.csv`, diisi tim lewat interpretasi visual (panduan: `documentation/labeling_guide.md`, alat bantu zoom: `notebooks/02b_labeling_interaktif.ipynb`)."),
 ("code", SETUP),
 ("code", "from src import classification as CL\nlab = pd.read_csv(CL.LABELS_CSV)\nval = CL.validate_labels(lab)\nprint(json.dumps(val, indent=2, default=float))"),
 ("md", "## Training & evaluasi\nSplit spasial (blok 1 km, GroupShuffleSplit) agar titik berdekatan tidak bocor antara train & test. "
        "Metrik dihitung **hanya** pada data uji, dibandingkan pada titik uji yang sama terhadap `MNDWI > 0`, `NDWI > 0`, dan ambang Otsu. Jika label belum lengkap, status = BLOCKED (tidak ada metrik yang dikarang)."),
 ("code", "res = CL.train_and_evaluate()\nprint(json.dumps({k: v for k, v in res.items() if k != 'classification_report'}, indent=2, default=float))"),
 ("code", "if res['status'] == 'DONE':\n    display(Image(str(C.METRICS_DIR / 'rf_confusion_matrix.png')))\n    comp = {'RF': res['metrics_rf_test'], 'MNDWI>0': res['metrics_mndwi0_test'], 'NDWI>0': res['metrics_ndwi0_test']}\n    if res.get('metrics_mndwi_otsu_test'): comp['MNDWI_Otsu'] = res['metrics_mndwi_otsu_test']\n    if res.get('metrics_ndwi_otsu_test'): comp['NDWI_Otsu'] = res['metrics_ndwi_otsu_test']\n    display(pd.DataFrame(comp))\nelse:\n    print('BLOCKED - isi label lalu jalankan ulang notebook ini.')"),
])

for name, n in [("01_acquisition_preprocessing", nb1), ("02_segmentation_shoreline", nb2), ("02b_labeling_interaktif", nb2b), ("03_random_forest_training", nb3)]:
    nbf.write(n, ROOT / "notebooks" / f"{name}.ipynb")
    print("ditulis", name)
