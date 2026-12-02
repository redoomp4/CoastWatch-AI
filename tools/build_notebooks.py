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
        "NDWI = (G-NIR)/(G+NIR); MNDWI = (G-SWIR1)/(G+SWIR1). Metode utama: **MNDWI ambang 0**; Otsu dan NDWI sebagai pembanding."),
 ("code", SETUP),
 ("code", "from src import stage2, figures as F\nseg, agree, summary = stage2.run()\nseg"),
 ("md", "### Mengapa bukan Otsu?\nHistogram MNDWI bimodal (darat ~-0.25, air ~0.75) tetapi tidak seimbang (air ~80% AOI). Otsu jatuh **di dalam** mode air "
        "(0.27-0.32) sehingga plume air keruh terklasifikasi daratan. Ambang 0 berada di lembah histogram (`histogram_valley`). "
        "NDWI jenuh di +1 karena reflektansi NIR air bernilai sedikit negatif."),
 ("code", "display(Image(str(F.fig_indices())))\ndisplay(Image(str(F.fig_histograms(seg))))"),
 ("code", "agree"),
 ("code", "display(Image(str(F.fig_masks('MNDWI','zero'))))\ndisplay(Image(str(F.fig_masks('MNDWI','otsu'))))"),
 ("md", "## Garis pantai & transek\nBaseline lepas pantai DRAFT (`aoi/baseline_offshore_DRAFT.geojson`), transek tiap 100 m ke arah darat. "
        "Posisi garis pantai = piksel daratan pertama dari laut pada mask laut. NSM = jarak 2016 - jarak 2026 (+ maju ke laut, - mundur ke darat)."),
 ("code", "display(Image(str(F.fig_shorelines())))\ndisplay(Image(str(F.fig_transects())))\npd.DataFrame(summary['transects']).T"),
 ("md", "## Luas perubahan (overlay mask perairan MNDWI > 0)"),
 ("code", "display(Image(str(F.fig_change())))\npd.read_csv(C.METRICS_DIR / 'area_change_2016_2026.csv')"),
 ("md", "**Interpretasi hati-hati:** perubahan daratan->perairan tidak otomatis abrasi (pasang surut, penurunan muka tanah/land subsidence, genangan tambak). "
        "Perairan->daratan di zona barat daya didominasi konstruksi tanggul laut/jalan tol (antropogenik)."),
])

nb3 = nb([
 ("md", "# 03 - Random Forest Daratan/Perairan (Anggota 3)\nRF **hanya** mengklasifikasikan daratan (0) / perairan (1); bukan detektor abrasi.\n\n"
        "Label referensi: `dataset/labels/reference_points.csv`, diisi tim lewat interpretasi visual (panduan: `documentation/labeling_guide.md`)."),
 ("code", SETUP),
 ("code", "from src import classification as CL\nlab = pd.read_csv(CL.LABELS_CSV)\nprint('titik kandidat:', len(lab))\nprint('label terisi:', int(lab[['label_2016','label_2026']].notna().sum().sum()))\nprint(CL.check_labels(lab) or 'Label siap')"),
 ("md", "## Training & evaluasi\nSplit spasial (blok 1 km, GroupShuffleSplit) agar titik berdekatan tidak bocor antara train & test. "
        "Metrik dihitung **hanya** pada data uji. Jika label belum lengkap, status = BLOCKED (tidak ada metrik yang dikarang)."),
 ("code", "res = CL.train_and_evaluate()\nprint(json.dumps({k: v for k, v in res.items() if k != 'classification_report'}, indent=2, default=float))"),
 ("code", "if res['status'] == 'DONE':\n    display(Image(str(C.METRICS_DIR / 'rf_confusion_matrix.png')))\n    display(pd.DataFrame({'RF': res['metrics_rf_test'], 'MNDWI>0': res['metrics_mndwi0_test'], 'NDWI>0': res['metrics_ndwi0_test']}))\nelse:\n    print('BLOCKED - isi label lalu jalankan ulang notebook ini.')"),
])

for name, n in [("01_acquisition_preprocessing", nb1), ("02_segmentation_shoreline", nb2), ("03_random_forest_training", nb3)]:
    nbf.write(n, ROOT / "notebooks" / f"{name}.ipynb")
    print("ditulis", name)
