"""Generator Dek Presentasi 12 Slide CoastWatch AI (Editorial Cartographic 16:9).

Desain bersih bergaya publikasi kartografi/jurnal ilmiah (tanpa gradien neon/klise AI):
- Kanvas konten: Warm Alabaster (#F7F5F0) dengan garis pemisah Sandstone (#DFD9CC)
- Cover & Penutup: Deep Maritime Navy (#0F2937)
- Aksen: Ocean Teal (#0E6B6E) & Coastal Terracotta (#C84B31)
- Gambar ditempatkan proporsional (fit-inside box memakai PIL) agar 0% distorsi.

Jalankan:
    .venv\\Scripts\\python.exe tools\\build_presentation.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT_PPTX = ROOT / "CoastWatch_AI_Presentasi_Kelompok_B4.pptx"

# Palet warna Editorial Cartographic
NAVY = RGBColor(0x0F, 0x29, 0x37)
NAVY_SOFT = RGBColor(0x18, 0x3A, 0x4C)
ALABASTER = RGBColor(0xF7, 0xF5, 0xF0)
SURFACE = RGBColor(0xFF, 0xFE, 0xFA)
SAND = RGBColor(0xDF, 0xD9, 0xCC)
TEAL = RGBColor(0x0E, 0x6B, 0x6E)
TEAL_LIGHT = RGBColor(0xE3, 0xF1, 0xF1)
CORAL = RGBColor(0xC8, 0x4B, 0x31)
CORAL_LIGHT = RGBColor(0xFB, 0xEB, 0xE7)
AMBER = RGBColor(0xA6, 0x63, 0x1B)
AMBER_LIGHT = RGBColor(0xFA, 0xF1, 0xDF)
INK = RGBColor(0x1C, 0x25, 0x2C)
SLATE = RGBColor(0x52, 0x60, 0x6D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ICE = RGBColor(0xC8, 0xDC, 0xE3)

FONT_HEAD = "Segoe UI"
FONT_BODY = "Calibri"
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def set_slide_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, x, y, w, h, fill=None, line=None, line_w=Pt(0.75), rounded=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        sh.adjustments[0] = 0.06
    if fill is not None:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill
    else:
        sh.fill.background()
    if line is not None:
        sh.line.color.rgb = line
        sh.line.width = line_w
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def add_textbox(
    slide,
    x,
    y,
    w,
    h,
    text="",
    font=FONT_BODY,
    size=13,
    bold=False,
    italic=False,
    color=INK,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing=1.18,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    x,
    y,
    w,
    h,
    items: list[tuple[str, str]],
    size=12.5,
    color=INK,
    accent=TEAL,
    space_after=8,
):
    """Menambahkan daftar poin dengan pembuka tebal (bold lead-in) tanpa dinding teks."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18

        r_dot = p.add_run()
        r_dot.text = "▪  "
        r_dot.font.name = FONT_BODY
        r_dot.font.size = Pt(size)
        r_dot.font.bold = True
        r_dot.font.color.rgb = accent

        if lead:
            r_lead = p.add_run()
            r_lead.text = lead + " "
            r_lead.font.name = FONT_BODY
            r_lead.font.size = Pt(size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = color

        r_body = p.add_run()
        r_body.text = body
        r_body.font.name = FONT_BODY
        r_body.font.size = Pt(size)
        r_body.font.color.rgb = SLATE if color == INK else ICE
    return tb


def add_image_fit(slide, img_path: Path, x, y, max_w, max_h, border=True):
    """Menyisipkan gambar dengan rasio aspek asli 100% terjaga di dalam kotak batas."""
    if not img_path.exists():
        raise FileNotFoundError(f"Gambar tidak ditemukan: {img_path}")
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    box_ratio = max_w / max_h
    if ratio >= box_ratio:
        draw_w = max_w
        draw_h = max_w / ratio
    else:
        draw_h = max_h
        draw_w = max_h * ratio
    px = x + (max_w - draw_w) / 2.0
    py = y + (max_h - draw_h) / 2.0
    if border:
        add_rect(slide, px - 0.04, py - 0.04, draw_w + 0.08, draw_h + 0.08, fill=WHITE, line=SAND, line_w=Pt(0.9))
    pic = slide.shapes.add_picture(str(img_path), Inches(px), Inches(py), width=Inches(draw_w), height=Inches(draw_h))
    return pic, (px, py, draw_w, draw_h)


def add_chrome(slide, slide_num: int, kicker: str, title: str, speaker: str, total: int = 13):
    """Header editorial & footer konsisten untuk slide konten (Slide 2-12)."""
    set_slide_bg(slide, ALABASTER)
    # Garis tipis aksen paling atas
    add_rect(slide, 0, 0, 13.333, 0.07, fill=TEAL)
    # Kicker
    add_textbox(slide, 0.6, 0.24, 9.0, 0.28, kicker.upper(), font=FONT_HEAD, size=9.5, bold=True, color=TEAL)
    # Badge pembicara halus di kanan atas
    badge = add_rect(slide, 10.25, 0.22, 2.48, 0.30, fill=TEAL_LIGHT, line=SAND, line_w=Pt(0.75), rounded=True)
    badge.adjustments[0] = 0.45
    add_textbox(
        slide, 10.25, 0.23, 2.48, 0.28, f"Pembicara: {speaker}",
        font=FONT_HEAD, size=9.5, bold=True, color=TEAL, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE
    )
    # Judul utama
    add_textbox(slide, 0.6, 0.50, 12.1, 0.52, title, font=FONT_HEAD, size=22.5, bold=True, color=INK)
    # Garis tipis pemisah judul
    add_rect(slide, 0.6, 1.07, 12.13, 0.015, fill=SAND)

    # Footer
    add_rect(slide, 0.6, 7.03, 12.13, 0.012, fill=SAND)
    add_textbox(
        slide, 0.6, 7.08, 9.5, 0.28,
        "CoastWatch AI  ·  Kelompok 4 Kelas PCD B (Informatika ITK 2026)  ·  Pesisir Timbulsloko–Sayung, Demak",
        font=FONT_BODY, size=8.5, color=SLATE
    )
    add_textbox(
        slide, 11.4, 7.08, 1.33, 0.28, f"{slide_num:02d} / {total:02d}",
        font=FONT_HEAD, size=9.0, bold=True, color=TEAL, align=PP_ALIGN.RIGHT
    )


def style_table_cell(cell, text, size=10.5, bold=False, color=INK, fill=None, align=PP_ALIGN.LEFT):
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.08)
    cell.margin_right = Inches(0.08)
    cell.margin_top = Inches(0.05)
    cell.margin_bottom = Inches(0.05)
    if fill is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = str(text)
    r.font.name = FONT_BODY
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color


def read_live_label_counts() -> tuple[int, int, int]:
    """Baca jumlah label manusia aktual dari reference_points.csv (jujur, tidak mengarang)."""
    p = ROOT / "dataset" / "labels" / "reference_points.csv"
    if not p.exists():
        return 0, 0, 0
    df = pd.read_csv(p)
    n16 = int(df["label_2016"].notna().sum()) if "label_2016" in df else 0
    n26 = int(df["label_2026"].notna().sum()) if "label_2026" in df else 0
    return n16, n26, n16 + n26


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]

    n16, n26, n_tot = read_live_label_counts()
    rf_final_path = ROOT / "outputs" / "metrics" / "rf_evaluation.json"
    rf_final = json.loads(rf_final_path.read_text(encoding="utf-8")) if rf_final_path.exists() else None

    # =========================================================================
    # SLIDE 1 — COVER (Deep Maritime Navy + Hero Sentinel-2 10 m)
    # =========================================================================
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, NAVY)
    add_rect(s1, 0, 0, 0.14, 7.5, fill=TEAL)

    add_textbox(
        s1, 0.65, 0.55, 6.4, 0.32,
        "TUGAS BESAR PENGOLAHAN CITRA DIGITAL  ·  TOPIK 8: PESISIR DEMAK",
        font=FONT_HEAD, size=9.5, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7)
    )
    add_textbox(
        s1, 0.65, 1.00, 6.2, 0.55,
        "CoastWatch AI",
        font=FONT_HEAD, size=36, bold=True, color=WHITE
    )
    add_textbox(
        s1, 0.65, 1.72, 6.1, 1.35,
        "Membaca Pergeseran Satu Dekade Garis Pantai Demak (2016 vs 2026) dengan Citra Satelit Multi-Sensor & Random Forest",
        font=FONT_HEAD, size=18.5, bold=False, color=ICE, line_spacing=1.22
    )
    add_rect(s1, 0.65, 3.22, 1.4, 0.05, fill=CORAL)

    add_textbox(
        s1, 0.65, 3.45, 6.0, 0.60,
        "Studi Kasus: Pesisir Desa Timbulsloko–Sayung, Kab. Demak\nLandsat 8 C2 L2 (30 m)  ·  Sentinel-2 L2A (10 m)  ·  IOC/BIG Pasang Surut",
        font=FONT_BODY, size=11.5, color=RGBColor(0xA6, 0xBF, 0xC9), line_spacing=1.3
    )

    # Panel Tim Kelompok 4
    add_rect(s1, 0.65, 4.35, 5.95, 2.20, fill=NAVY_SOFT, line=RGBColor(0x28, 0x52, 0x67), line_w=Pt(0.9), rounded=True)
    add_textbox(s1, 0.88, 4.48, 5.5, 0.28, "KELOMPOK 4 — KELAS PCD B  ·  INFORMATIKA ITK", font=FONT_HEAD, size=9.5, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7))
    add_textbox(
        s1, 0.88, 4.82, 5.5, 1.15,
        "01  Thopan Rahman Hakim (11241084)  —  Akuisisi & Preprocessing\n"
        "02  Alisha Zalfa Safitri (11241010)        —  Segmentasi, Kontur & Pengukuran\n"
        "03  Muhammad Ridho Alfarod (11241060) —  Validasi Manusia & Random Forest",
        font=FONT_BODY, size=11.2, color=WHITE, line_spacing=1.38
    )
    add_textbox(
        s1, 0.88, 6.10, 5.5, 0.30,
        "Dosen Pengampu: Rizky Amelia, S.Si., M.Han.",
        font=FONT_BODY, size=10.5, italic=True, color=ICE
    )

    # Visual hero kanan: Sentinel-2 10 m asli (tanpa AI slop)
    add_rect(s1, 6.95, 0.72, 5.82, 5.85, fill=NAVY_SOFT, line=RGBColor(0x2D, 0x5C, 0x72), line_w=Pt(1.0), rounded=True)
    add_image_fit(s1, ROOT / "outputs" / "sentinel2" / "figures" / "s2_01_rgb_2016_2026.png", 7.12, 1.15, 5.48, 4.75, border=False)
    add_textbox(
        s1, 7.15, 0.82, 5.4, 0.30,
        "CITRA SENTINEL-2 L2A (10 M) — AOI TIMBULSLOKO 2016 VS 2026",
        font=FONT_HEAD, size=8.8, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7)
    )
    add_textbox(
        s1, 7.15, 6.02, 5.45, 0.45,
        "Kiri: 1 Sep 2016  |  Kanan: 4 Sep 2026 — tampak jelas kontras mundurnya pantai alami di utara vs lengkungan tanggul tol baru di selatan.",
        font=FONT_BODY, size=9.5, color=ICE, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 2 — KONTEKS & 3 RUMUSAN MASALAH FOKUS
    # =========================================================================
    s2 = prs.slides.add_slide(blank)
    add_chrome(s2, 2, "01 · Latar Belakang & Ruang Lingkup", "Dua Wajah Pesisir Demak & Tiga Pertanyaan Inti Penelitian", "Semua / Ketua")

    # Kolom kiri: Narasi + Foto Sentinel-2
    add_textbox(
        s2, 0.6, 1.25, 5.9, 0.85,
        "Pesisir Timbulsloko–Sayung berubah drastis dalam 10 tahun: pemukiman dan tambak terus tergerus gabungan abrasi, rob, dan penurunan tanah (~6 cm/thn), sementara di barat daya berdiri tanggul laut Tol Semarang–Demak.",
        font=FONT_BODY, size=12.5, color=INK, line_spacing=1.28
    )
    add_image_fit(s2, ROOT / "outputs" / "sentinel2" / "figures" / "s2_01_rgb_2016_2026.png", 0.6, 2.22, 5.9, 3.85)
    add_textbox(
        s2, 0.6, 6.18, 5.9, 0.65,
        "Batasan jujur: AOI 10 × 10 km (98,93 km², EPSG:32649). Karena hanya membandingkan 2 waktu (2016 & 2026), kami mengukur perubahan bersih kumulatif (m & ha), bukan laju abrasi tahunan.",
        font=FONT_BODY, size=10.2, italic=True, color=SLATE, line_spacing=1.22
    )

    # Kolom kanan: 3 Blok Rumusan Masalah bernomor editorial
    rm_items = [
        ("01", TEAL, "Pemisahan Daratan & Perairan",
         "Bagaimana memisahkan daratan dan perairan pada Landsat 8 (2016 & 2026) memakai NDWI/MNDWI, ambang 0 vs Otsu, serta morfologi — dan seberapa tepat hasilnya terhadap titik referensi manusia?"),
        ("02", CORAL, "Besar Perubahan Garis Pantai & Luas",
         "Berapa meter pergeseran bersih garis pantai (NSM) dan berapa hektare perubahan luas pada segmen pesisir alami Timbulsloko (terpisah dari zona tol) lewat deteksi tepi, kontur, Chain Code, & Fourier?"),
        ("03", NAVY, "Keandalan Lintas Sensor & Pembanding ML",
         "Sejauh mana hasilnya konsisten terhadap Sentinel-2 (10 m) dengan memperhitungkan pasang surut & awan, serta bagaimana kinerja Random Forest (8 fitur) dibanding MNDWI > 0 dan Otsu?"),
    ]
    y0 = 1.28
    for num, col, heading, desc in rm_items:
        add_rect(s2, 6.85, y0, 5.88, 0.04, fill=col)
        add_rect(s2, 6.85, y0 + 0.04, 5.88, 1.66, fill=SURFACE, line=SAND, line_w=Pt(0.7))
        add_textbox(s2, 7.02, y0 + 0.16, 0.72, 0.55, num, font=FONT_HEAD, size=24, bold=True, color=col)
        add_textbox(s2, 7.78, y0 + 0.18, 4.78, 0.34, heading, font=FONT_HEAD, size=13.5, bold=True, color=INK)
        add_textbox(s2, 7.78, y0 + 0.54, 4.78, 1.08, desc, font=FONT_BODY, size=11.0, color=SLATE, line_spacing=1.2)
        y0 += 1.88

    # =========================================================================
    # SLIDE 3 — DATA MULTI-SENSOR, JAM PASTI & PASANG SURUT (Thopan)
    # =========================================================================
    s3 = prs.slides.add_slide(blank)
    add_chrome(s3, 3, "02 · Akuisisi Data & Kontrol Pasang Surut", "Empat Scene Terverifikasi: Jam Nyaris Identik, Pasang Surut Sebanding", "Thopan (A1)")

    # 3 KPI Cards di atas
    kpis = [
        ("23 detik", "Selisih Jam Akuisisi Landsat", "09:48:19 WIB (2016) vs 09:47:56 WIB (2026) — musim kemarau sama", TEAL),
        ("99,95% & 97,36%", "Piksel AOI Valid Bebas Awan", "Scene 2016 berawan 39,71%, tetapi di dalam AOI hanya 15 px (0,01%)", NAVY),
        ("84,3% vs 92,4%", "Fase Pasang Surut IOC/BIG", "Stasiun Semarang (2,21 km): keduanya pasang tinggi, beda relatif +0,098 m", CORAL),
    ]
    for idx, (val, lbl, sub, col) in enumerate(kpis):
        kx = 0.6 + idx * 4.12
        add_rect(s3, kx, 1.25, 3.88, 1.38, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
        add_rect(s3, kx, 1.25, 0.10, 1.38, fill=col)
        add_textbox(s3, kx + 0.22, 1.33, 3.55, 0.45, val, font=FONT_HEAD, size=22, bold=True, color=col)
        add_textbox(s3, kx + 0.22, 1.80, 3.55, 0.28, lbl, font=FONT_HEAD, size=10.5, bold=True, color=INK)
        add_textbox(s3, kx + 0.22, 2.08, 3.55, 0.48, sub, font=FONT_BODY, size=9.5, color=SLATE, line_spacing=1.15)

    # Tabel 4 Scene (Lampiran A ringkas)
    tbl_shape = s3.shapes.add_table(5, 7, Inches(0.6), Inches(2.86), Inches(12.13), Inches(2.65))
    tbl = tbl_shape.table
    col_widths = [0.70, 1.75, 2.10, 1.50, 1.35, 1.85, 2.88]
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)

    headers = ["Kode", "Misi & Level", "Tanggal & Jam (WIB)", "Awan AOI", "Valid AOI", "Pasang Surut / Peran", "Product ID (STAC)"]
    for j, h in enumerate(headers):
        style_table_cell(tbl.cell(0, j), h, size=10, bold=True, color=WHITE, fill=NAVY, align=PP_ALIGN.CENTER if j in (0, 3, 4) else PP_ALIGN.LEFT)

    rows = [
        ["L16", "Landsat 8 OLI C2 L2\n30 m (120/065)", "2016-09-04\n09:48:19 WIB", "0,02%\n(15 px)", "99,95%", "Pasang tinggi (84,3%)\nKondisi awal utama", "LC08_L2SP_120065_20160904\n_20200906_02_T1"],
        ["L26", "Landsat 8 OLI C2 L2\n30 m (120/065)", "2026-08-31\n09:47:56 WIB", "2,61%\n(awan+bayangan)", "97,36%", "Pasang tinggi (92,4%)\nKondisi akhir utama", "LC08_L2SP_120065_20260831\n_20260911_02_T1"],
        ["S16", "Sentinel-2A L2A\n10/20 m (T49MDN)", "2016-09-01\n09:59:42 WIB", "8,72%\n(pantai 2,04%)", "91,28%\n(pantai 97,96%)", "Pembanding 2016\n(selisih 3 hari dr L16)", "S2A_MSIL2A_20160901T025942\n_N0212_R089_T49MDN"],
        ["S26", "Sentinel-2B L2A\n10/20 m (T49MDN)", "2026-09-04\n09:35:49 WIB", "0,41%\n(pantai 1,40%)", "99,59%\n(pantai 98,60%)", "Pembanding 2026\n(selisih 4 hari dr L26)", "S2B_MSIL2A_20260904T023549\n_N0512_R089_T49MDN"],
    ]
    for r_i, row_data in enumerate(rows, start=1):
        bg_c = SURFACE if r_i % 2 == 1 else ALABASTER
        for c_i, val in enumerate(row_data):
            style_table_cell(
                tbl.cell(r_i, c_i), val,
                size=9.2 if c_i == 6 else 9.8,
                bold=(c_i == 0),
                color=TEAL if c_i == 0 else INK,
                fill=bg_c,
                align=PP_ALIGN.CENTER if c_i in (0, 3, 4) else PP_ALIGN.LEFT,
            )

    # Catatan pasang surut & anti-bias
    add_rect(s3, 0.6, 5.72, 12.13, 1.12, fill=AMBER_LIGHT, line=RGBColor(0xE0, 0xC3, 0x92), line_w=Pt(0.8), rounded=True)
    add_textbox(s3, 0.82, 5.82, 11.7, 0.28, "Mengapa Pengaruh Pasang Surut & Awan Terkendali?", font=FONT_HEAD, size=11, bold=True, color=AMBER)
    add_textbox(
        s3, 0.82, 6.12, 11.7, 0.65,
        "1) Kedua citra diambil pada musim kemarau & fase pasang tinggi serupa (~2 jam pasca-puncak pasang), menghindari bias ekstrem pasang vs surut.  "
        "2) Datum sensor BIG Semarang berubah pasca re-instalasi 2022, sehingga garis pantai tidak dikoreksi secara artifisial.  "
        "3) Seluruh awan/bayangan di-mask menjadi NoData sehingga luas perubahan hanya dihitung di area valid-bersama.",
        font=FONT_BODY, size=10.3, color=INK, line_spacing=1.22
    )

    # =========================================================================
    # SLIDE 4 — EKSPLORASI VISUAL & PREPROCESSING (Thopan)
    # =========================================================================
    s4 = prs.slides.add_slide(blank)
    add_chrome(s4, 4, "03 · Eksplorasi & Prapemrosesan Citra", "Dari Nilai Mentah DN ke Reflektansi Bersih & Grid Sejajar", "Thopan (A1)")

    add_image_fit(s4, ROOT / "outputs" / "figures" / "asis2_02_true_vs_false_color.png", 0.6, 1.25, 7.65, 5.55)

    add_rect(s4, 8.50, 1.25, 4.23, 5.55, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
    add_textbox(s4, 8.72, 1.42, 3.8, 0.35, "4 Tahap Prapemrosesan Wajib", font=FONT_HEAD, size=14, bold=True, color=TEAL)
    add_bullets(s4, 8.72, 1.88, 3.8, 3.85, [
        ("Kalibrasi Radiometri:", "Konversi DN mentah ke Surface Reflectance (SR = 0,0000275 × DN − 0,2); Sentinel-2 menerapkan BOA_ADD_OFFSET −1000 tepat satu kali pada baseline 05.12."),
        ("Masking Awan & Bayangan:", "QA_PIXEL bit 0–4 (Landsat) dan SCL (Sentinel-2) diubah ke NoData/NaN — mencegah awan terbaca daratan & bayangan terbaca air."),
        ("Clipping & Penyamaan Grid:", "Seluruh raster dipotong tepat ke AOI (333 × 333 px, EPSG:32649) sehingga 2016 & 2026 identik piksel demi piksel."),
        ("Tidak Mencampur Resolusi:", "Landsat (30 m) & Sentinel-2 (10 m) diproses terpisah; perbandingan lintas sensor menyamakan grid 10 m terlebih dahulu."),
    ], size=11.0, space_after=11)

    add_rect(s4, 8.72, 5.88, 3.80, 0.72, fill=TEAL_LIGHT, rounded=True)
    add_textbox(
        s4, 8.85, 5.95, 3.55, 0.58,
        "False Color (SWIR1-NIR-Red) membuat badan air tampil gelap kontras terhadap daratan & tanggul tol.",
        font=FONT_BODY, size=9.8, italic=True, color=TEAL, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 5 — TEMUAN KRITIS ASIS-2: HISTOGRAM NDWI=1.0 & MNDWI > 0 VS OTSU (Alisha)
    # =========================================================================
    s5 = prs.slides.add_slide(blank)
    add_chrome(s5, 5, "04 · Diagnosis Histogram & Pemilihan Ambang", "Mengapa NDWI Menumpuk di 1,0 — dan Mengapa MNDWI > 0 Mengalahkan Otsu", "Alisha (A2)")

    add_image_fit(s5, ROOT / "outputs" / "figures" / "asis2_03_histogram_diagnosis_ndwi_mndwi.png", 0.6, 1.22, 8.20, 5.60)

    # Kartu kanan atas: Misteri tumpukan 1.0
    add_rect(s5, 9.02, 1.22, 3.71, 2.65, fill=CORAL_LIGHT, line=RGBColor(0xE8, 0xB4, 0xA8), line_w=Pt(0.9), rounded=True)
    add_textbox(s5, 9.22, 1.35, 3.35, 0.32, "1. Penyebab NDWI Menumpuk di 1,0", font=FONT_HEAD, size=12, bold=True, color=CORAL)
    add_textbox(
        s5, 9.22, 1.72, 3.35, 2.02,
        "Koreksi atmosfer LaSRC Landsat C2 di atas laut gelap menghasilkan SR_B5 (NIR) sedikit negatif pada 60,04% piksel (2016) & 53,05% (2026).\n\n"
        "Akibatnya (Green−NIR)/(Green+NIR) > 1 lalu terjepit oleh clip(−1,1) tepat ke angka 1,0.\n\n"
        "Sebaliknya, SWIR1 pada MNDWI hanya negatif <0,25% → histogram MNDWI bersih!",
        font=FONT_BODY, size=10.4, color=INK, line_spacing=1.18
    )

    # Kartu kanan bawah: Ambang 0 vs Otsu
    add_rect(s5, 9.02, 4.05, 3.71, 2.77, fill=TEAL_LIGHT, line=RGBColor(0xA7, 0xD2, 0xD3), line_w=Pt(0.9), rounded=True)
    add_textbox(s5, 9.22, 4.18, 3.35, 0.32, "2. Mengapa MNDWI > 0, Bukan Otsu?", font=FONT_HEAD, size=12, bold=True, color=TEAL)
    add_textbox(
        s5, 9.22, 4.55, 3.35, 2.15,
        "• Otsu bergeser ke 0,270 (2016) & 0,316 (2026) karena ~80% AOI adalah perairan → air pantai keruh ikut terpotong jadi daratan.\n\n"
        "• Ambang tetap 0,0 lebih dekat ke lembah histogram dan bermakna fisika langsung (Green > SWIR1).\n\n"
        "• Kesesuaian MNDWI > 0 terhadap Sentinel-2 mencapai 97,48% (2016) & 98,35% (2026).",
        font=FONT_BODY, size=10.4, color=INK, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 6 — SEGMENTASI, MORFOLOGI & UJI FILTER MEDIAN (Alisha)
    # =========================================================================
    s6 = prs.slides.add_slide(blank)
    add_chrome(s6, 6, "05 · Segmentasi & Pembersihan Noise", "Segmentasi MNDWI > 0, Pemisahan Tambak & Uji Sensitivitas Median 3×3", "Alisha (A2)")

    add_image_fit(s6, ROOT / "outputs" / "figures" / "04_mask_MNDWI_zero.png", 0.6, 1.25, 5.85, 4.15)
    add_image_fit(s6, ROOT / "outputs" / "figures" / "asis2_04_median_filter_comparison.png", 6.68, 1.25, 6.05, 4.15)

    # Strip ringkasan bawah 3 kolom
    notes_s6 = [
        ("Morfologi 3×3 & Filter Objek", "Opening–closing 3×3 dan penghapusan objek kecil (< 10 px ≈ 0,90 ha) membersihkan bintik noise tanpa merusak garis pantai utama.", TEAL),
        ("Pelabelan sea_mask (Laut Terbuka)", "Mengambil komponen perairan terhubung terbesar agar kolam tambak tertutup di dalam daratan tidak terbaca sebagai garis pantai laut.", NAVY),
        ("Hasil Uji Filter Median 3×3", "Kesesuaian 99,20% (2016) & 99,21% (2026). Median 3×3 sedikit menghapus pematang tambak 1 px (+61 ha air), sehingga morfologi pasca-threshold dipertahankan.", CORAL),
    ]
    for i, (h, txt, col) in enumerate(notes_s6):
        bx = 0.6 + i * 4.12
        add_rect(s6, bx, 5.56, 3.88, 1.32, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
        add_rect(s6, bx, 5.56, 3.88, 0.05, fill=col)
        add_textbox(s6, bx + 0.16, 5.68, 3.56, 0.28, h, font=FONT_HEAD, size=10.5, bold=True, color=col)
        add_textbox(s6, bx + 0.16, 5.96, 3.56, 0.85, txt, font=FONT_BODY, size=9.6, color=SLATE, line_spacing=1.18)

    # =========================================================================
    # SLIDE 7 — DETEKSI TEPI, KONTUR, CHAIN CODE & FOURIER (Alisha)
    # =========================================================================
    s7 = prs.slides.add_slide(blank)
    add_chrome(s7, 7, "06 · Ekstraksi & Representasi Bentuk Garis Pantai", "Kontur Bebas Tepi Awan, Chain Code Lossless, & Spektrum Fourier", "Alisha (A2)")

    add_image_fit(s7, ROOT / "outputs" / "figures" / "stage7" / "04_shoreline_contours_landsat_vs_s2.png", 0.6, 1.25, 5.95, 4.25)
    add_image_fit(s7, ROOT / "outputs" / "figures" / "stage7" / "05_chain_code_representation.png", 6.78, 1.25, 5.95, 4.25)

    # 3 metric strip di bawah
    m7 = [
        ("0 Tepi Palsu", "pada lubang awan/NoData — batas morfologi 4-tetangga lebih bersih dari Sobel/Canny (yang ikut menangkap tepi tambak).", TEAL),
        ("Galat = 0 piksel", "Freeman Chain Code 8-arah (lossless): 2.086 & 1.105 langkah (Landsat); 9.340 & 10.242 langkah (Sentinel-2).", NAVY),
        (">98,9% Energi di K ≤ 10", "Complex Fourier Descriptor (N=512, RMSE=0,0 m di K=256). Median jarak kontur Landsat vs Sentinel-2 hanya ~15,0 m.", CORAL),
    ]
    for i, (val, desc, col) in enumerate(m7):
        bx = 0.6 + i * 4.12
        add_rect(s7, bx, 5.64, 3.88, 1.24, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
        add_textbox(s7, bx + 0.16, 5.72, 3.56, 0.34, val, font=FONT_HEAD, size=14.5, bold=True, color=col)
        add_textbox(s7, bx + 0.16, 6.08, 3.56, 0.74, desc, font=FONT_BODY, size=9.6, color=SLATE, line_spacing=1.18)

    # =========================================================================
    # SLIDE 8 — HASIL UTAMA: PESISIR ALAMI VS ZONA TANGGUL TOL (Alisha)
    # =========================================================================
    s8 = prs.slides.add_slide(blank)
    add_chrome(s8, 8, "07 · Hasil Pengukuran Transek (103 Transek, Spasi 100 m)", "Kontras Tajam 2016 → 2026: Pesisir Alami Mundur, Zona Tol Maju", "Alisha (A2)")

    # Kiri: Peta overlay garis pantai 2016 vs 2026
    add_image_fit(s8, ROOT / "outputs" / "figures" / "05_shoreline_2016_2026.png", 0.6, 1.25, 5.35, 5.55)

    # Kanan atas: 2 Kartu kontras dramatis
    add_rect(s8, 6.20, 1.25, 3.16, 2.00, fill=CORAL, rounded=True)
    add_textbox(s8, 6.40, 1.38, 2.8, 0.28, "PESISIR ALAMI (UTARA–TENGAH)", font=FONT_HEAD, size=9.0, bold=True, color=CORAL_LIGHT)
    add_textbox(s8, 6.40, 1.68, 2.8, 0.48, "−315,6 m", font=FONT_HEAD, size=27, bold=True, color=WHITE)
    add_textbox(s8, 6.40, 2.22, 2.8, 0.90, "Rerata mundur Landsat (n=41)\nSentinel-2: −689,8 m (n=43)\nDominasi erosi / genangan alami", font=FONT_BODY, size=10.2, color=WHITE, line_spacing=1.22)

    add_rect(s8, 9.57, 1.25, 3.16, 2.00, fill=TEAL, rounded=True)
    add_textbox(s8, 9.77, 1.38, 2.8, 0.28, "ZONA TANGGUL LAUT / TOL", font=FONT_HEAD, size=9.0, bold=True, color=TEAL_LIGHT)
    add_textbox(s8, 9.77, 1.68, 2.8, 0.48, "+1.315,0 m", font=FONT_HEAD, size=27, bold=True, color=WHITE)
    add_textbox(s8, 9.77, 2.22, 2.8, 0.90, "Rerata maju Landsat (n=42)\nSentinel-2: +1.134,9 m (n=39)\nKonstruksi buatan Tol Semarang–Demak", font=FONT_BODY, size=10.2, color=WHITE, line_spacing=1.22)

    # Kanan bawah: Grafik profil transek
    add_image_fit(s8, ROOT / "outputs" / "figures" / "07_transect_distance_2016_2026.png", 6.20, 3.42, 6.53, 2.82)
    add_textbox(
        s8, 6.20, 6.32, 6.53, 0.55,
        "Pemisahan zona wajib dilakukan agar kemajuan buatan di zona tol tidak menutupi mundurnya pesisir alami. Angka adalah perubahan bersih kumulatif 2016 → 2026 (tanpa klaim laju tahunan).",
        font=FONT_BODY, size=9.8, italic=True, color=SLATE, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 9 — VALIDASI LINTAS SENSOR & PERUBAHAN LUAS (Alisha)
    # =========================================================================
    s9 = prs.slides.add_slide(blank)
    add_chrome(s9, 9, "08 · Validasi Multi-Sensor & Estimasi Luas", "Hasil Landsat 8 Terkonfirmasi Kuat oleh Sentinel-2 (r = 0,9638)", "Alisha (A2)")

    add_image_fit(s9, ROOT / "outputs" / "figures" / "stage8" / "03_landsat_vs_sentinel2_transects.png", 0.6, 1.25, 6.05, 4.15)
    add_image_fit(s9, ROOT / "outputs" / "figures" / "stage8" / "04_landsat_vs_sentinel2_area_change.png", 6.85, 1.25, 5.88, 4.15)

    # Highlight angka validasi di bawah
    add_rect(s9, 0.6, 5.56, 12.13, 1.32, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
    stats9 = [
        ("r = 0,9638", "Korelasi Pearson NSM\n71 transek berpasangan", TEAL),
        ("88,73%", "Kesesuaian arah maju/mundur\nmedian selisih hanya +0,5 m", NAVY),
        ("−36,45 s/d −83,87 ha", "Rugi bersih daratan pesisir alami\npada area valid-bersama", CORAL),
        ("95,73%", "Kesepakatan klasifikasi piksel\n4-citra pada grid seragam 10 m", TEAL),
    ]
    for i, (big, desc, col) in enumerate(stats9):
        sx = 0.80 + i * 3.00
        if i > 0:
            add_rect(s9, sx - 0.16, 5.74, 0.015, 0.96, fill=SAND)
        add_textbox(s9, sx, 5.68, 2.75, 0.42, big, font=FONT_HEAD, size=18.5, bold=True, color=col)
        add_textbox(s9, sx, 6.14, 2.75, 0.64, desc, font=FONT_BODY, size=9.8, color=SLATE, line_spacing=1.18)

    # =========================================================================
    # SLIDE 10 — VALIDASI MANUSIA BLIND REVIEW & PEMBAGIAN TIM (Ridho)
    # =========================================================================
    s10 = prs.slides.add_slide(blank)
    add_chrome(s10, 10, "09 · Validasi Manusia (Anti Circular Validation)", "Mengapa Kami Membangun Aplikasi Blind Review Sendiri?", "Ridho (A3)")

    add_image_fit(s10, ROOT / "outputs" / "figures" / "stage9" / "01_human_validation_evidence_pack.png", 0.6, 1.25, 6.75, 5.55)

    # Panel kanan: prinsip blind review + pembagian 3 anggota + progres aktual
    add_rect(s10, 7.60, 1.25, 5.13, 2.15, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
    add_textbox(s10, 7.82, 1.38, 4.7, 0.32, "Kunci Jawaban Wajib dari Mata Manusia", font=FONT_HEAD, size=13, bold=True, color=TEAL)
    add_bullets(s10, 7.82, 1.76, 4.7, 1.55, [
        ("Cegah bias diri sendiri:", "Melatih & menguji RF memakai hasil MNDWI/AI hanya mengukur kemiripan rumus, bukan kebenaran lapangan."),
        ("Aplikasi Blind Review:", "src/verification_app.py menyembunyikan saran AI sampai keputusan manusia disimpan; mendukung RGB, False Color, & zoom."),
    ], size=10.8, space_after=8)

    # Tabel pembagian 400 baris berurut
    t10_shape = s10.shapes.add_table(4, 3, Inches(7.60), Inches(3.58), Inches(5.13), Inches(1.80))
    t10 = t10_shape.table
    for idx, cw in enumerate([2.15, 1.50, 1.48]):
        t10.columns[idx].width = Inches(cw)
    for j, h in enumerate(["Anggota Tim", "Nomor Titik Berurut", "Jumlah Baris"]):
        style_table_cell(t10.cell(0, j), h, size=10, bold=True, color=WHITE, fill=NAVY, align=PP_ALIGN.CENTER if j > 0 else PP_ALIGN.LEFT)
    team_rows = [
        ["1 · Thopan Rahman Hakim", "#1 – #67", "134 baris"],
        ["2 · Alisha Zalfa Safitri", "#68 – #134", "134 baris"],
        ["3 · Muhammad Ridho A.", "#135 – #200", "132 baris"],
    ]
    for r_i, rd in enumerate(team_rows, start=1):
        for c_i, val in enumerate(rd):
            style_table_cell(t10.cell(r_i, c_i), val, size=10, bold=(c_i == 1), color=TEAL if c_i == 1 else INK, fill=SURFACE if r_i % 2 else ALABASTER, align=PP_ALIGN.CENTER if c_i > 0 else PP_ALIGN.LEFT)

    # Status progres aktual (selesai 100%)
    add_rect(s10, 7.60, 5.56, 5.13, 1.24, fill=TEAL_LIGHT, line=TEAL, line_w=Pt(0.9), rounded=True)
    add_textbox(s10, 7.82, 5.66, 4.7, 0.30, "Verifikasi Manusia Selesai 100%: 400 / 400 baris", font=FONT_HEAD, size=11.5, bold=True, color=TEAL)
    add_textbox(
        s10, 7.82, 5.98, 4.7, 0.76,
        f"Tercatat {n_tot} label valid LAND/WATER ({n16} tahun 2016 + {n26} tahun 2026: 85 Daratan, 301 Perairan) pada 85/85 blok 1 km + 14 UNCERTAIN.\n"
        "Seluruh label 3 anggota sudah tersinkron di SQLite, CSV, & dipakai melatih Random Forest final.",
        font=FONT_BODY, size=9.8, color=INK, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 11 — ARSITEKTUR RANDOM FOREST & 4 PENGAMAN KUALITAS (Ridho)
    # =========================================================================
    s11 = prs.slides.add_slide(blank)
    add_chrome(s11, 11, "10 · Machine Learning Tambahan (Klasifikasi Biner)", "Random Forest 8 Fitur: Terukur, Transparan, & Bebas Overfitting", "Ridho (A3)")

    # Baris atas: kenapa RF + arsitektur ringkas
    add_rect(s11, 0.6, 1.25, 12.13, 1.10, fill=NAVY, rounded=True)
    add_textbox(
        s11, 0.85, 1.36, 11.6, 0.32,
        "Klasifikasi Biner Per Piksel (0 = Daratan, 1 = Perairan)  —  Bukan Regresi & Bukan Bukti Tunggal Abrasi",
        font=FONT_HEAD, size=13, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7)
    )
    add_textbox(
        s11, 0.85, 1.72, 11.6, 0.52,
        "Mengapa Random Forest (bukan CNN/Deep Learning)?  Dengan 8 fitur spektral (SR_B2–SR_B7, NDWI, MNDWI) dan 400 titik berlabel, Random Forest jauh lebih ringan, tahan multikolinearitas, tidak mudah overfitting di sampel terbatas, serta menghasilkan Feature Importance yang transparan.",
        font=FONT_BODY, size=10.8, color=WHITE, line_spacing=1.2
    )

    # Grid 2x2: 4 Lapis Pengaman Kualitas Model
    guards = [
        ("01 · Anti Data Leakage (Split Per Wilayah)", TEAL,
         "Data dibagi berdasarkan blok spasial 1 km × 1 km (25 blok uji independen = 106 baris, 0 tumpang tindih), bukan acak per piksel. Piksel bertetangga tidak pernah bocor antara latih dan uji."),
        ("02 · Latih Gabungan → Uji Per Tahun", NAVY,
         "Satu model dilatih pada gabungan sampel 2016 + 2026 agar kuat lintas kondisi atmosfer, lalu diuji terpisah untuk 2016 dan 2026 (rf_per_year_test_comparison.csv) melawan MNDWI > 0 dan Otsu."),
        ("03 · Anti Class Imbalance (~80% Perairan)", CORAL,
         "Mengaktifkan class_weight='balanced' agar kesalahan pada kelas minoritas Daratan dihukum lebih berat. Evaluasi memakai IoU, F1-Daratan, F1-Perairan, F1-macro, Precision, & Recall — bukan cuma Accuracy."),
        ("04 · Anti Overfitting & Underfitting", AMBER,
         "Pohon diregularisasi (max_depth=12, min_samples_leaf=2, max_features='sqrt'), divalidasi dengan Out-of-Bag score, 3-Fold Spatial CV, dan deteksi otomatis selisih train–test F1 gap."),
    ]
    for i, (heading, col, body) in enumerate(guards):
        gx = 0.6 + (i % 2) * 6.20
        gy = 2.55 + (i // 2) * 1.62
        add_rect(s11, gx, gy, 5.93, 1.44, fill=SURFACE, line=SAND, line_w=Pt(0.8), rounded=True)
        add_rect(s11, gx, gy, 0.10, 1.44, fill=col)
        add_textbox(s11, gx + 0.24, gy + 0.14, 5.52, 0.30, heading, font=FONT_HEAD, size=12, bold=True, color=col)
        add_textbox(s11, gx + 0.24, gy + 0.48, 5.52, 0.88, body, font=FONT_BODY, size=10.4, color=SLATE, line_spacing=1.2)

    # Banner penegasan peran (anti-ambigu)
    add_rect(s11, 0.6, 5.86, 12.13, 1.00, fill=TEAL_LIGHT, line=TEAL, line_w=Pt(0.9), rounded=True)
    add_textbox(
        s11, 0.82, 5.95, 11.7, 0.28,
        "Batas Peran Jelas (Anti-Ambigu): PCD Mengukur Abrasi  ·  Random Forest Mengklasifikasi Piksel",
        font=FONT_HEAD, size=11.2, bold=True, color=TEAL
    )
    add_textbox(
        s11, 0.82, 6.26, 11.7, 0.54,
        "Pipeline PCD (MNDWI > 0 + morfologi + transek) menghitung pergeseran garis pantai (m & ha). "
        "Random Forest HANYA mengklasifikasikan piksel Daratan vs Perairan sebagai pembanding metode segmentasi.",
        font=FONT_BODY, size=10.2, color=INK, line_spacing=1.18
    )

    # =========================================================================
    # SLIDE 12 — HASIL RANDOM FOREST FINAL & PERBANDINGAN METODE (Ridho)
    # =========================================================================
    s12_rf = prs.slides.add_slide(blank)
    add_chrome(
        s12_rf, 12,
        "11 · Hasil Random Forest Final",
        "RF Unggul di Kelas Daratan & Sehat Tanpa Overfitting",
        "Ridho (A3)"
    )

    # Kiri: Dashboard visual 2x2 Random Forest final
    add_image_fit(
        s12_rf,
        ROOT / "outputs" / "figures" / "11_rf_dashboard_ringkasan.png",
        0.60, 1.25, 7.65, 5.55,
        border=True
    )

    # Kanan: 3 kartu ringkasan eksekutif bebas ambigu
    rf_cards = [
        (
            "01 · Metrik Uji Independen (25 Blok 1 km, n = 99)",
            TEAL,
            SURFACE,
            "Accuracy 91,92% · F1-macro 0,8747 · IoU-macro 0,7851 · F1-Daratan 0,8000.\n"
            "Status SEHAT (bebas overfitting): Train Acc 96,5% vs Test Acc 91,9% (gap 4,6%), OOB 82,9%, 3-Fold Spatial CV 0,766.",
        ),
        (
            "02 · Menang atas Baseline Resmi MNDWI",
            NAVY,
            SURFACE,
            "Recall Daratan melonjak dari 57,9% (MNDWI > 0) menjadi 84,2% (+26,3%), sekaligus mengungguli MNDWI Otsu (F1-macro 0,8616).\n"
            "Konsisten lintas tahun: Uji 2016 (Acc 93,8%, F1 0,902) & Uji 2026 (Acc 90,2%, F1 0,850).",
        ),
        (
            "03 · Catatan Anti-Ambigu Soal NDWI",
            AMBER,
            AMBER_LIGHT,
            "Di tabel titik uji, NDWI terlihat tinggi karena 80% sampel uji berupa air laut. Namun pada peta penuh, NDWI rusak/menumpuk di 1,0 (NIR < 0 LaSRC), sehingga pembanding adil adalah baseline resmi MNDWI.",
        ),
    ]
    cy = 1.25
    for heading, accent_col, bg_col, body in rf_cards:
        add_rect(s12_rf, 8.45, cy, 4.28, 1.72, fill=bg_col, line=SAND, line_w=Pt(0.8), rounded=True)
        add_rect(s12_rf, 8.45, cy, 0.10, 1.72, fill=accent_col)
        add_textbox(s12_rf, 8.65, cy + 0.12, 3.98, 0.34, heading, font=FONT_HEAD, size=10.6, bold=True, color=accent_col)
        add_textbox(s12_rf, 8.65, cy + 0.48, 3.98, 1.16, body, font=FONT_BODY, size=9.6, color=INK, line_spacing=1.18)
        cy += 1.91

    # =========================================================================
    # SLIDE 13 — KETERBATASAN, KESIMPULAN & DEMO COLAB (Dark Navy Closing)
    # =========================================================================
    s12 = prs.slides.add_slide(blank)
    set_slide_bg(s12, NAVY)
    add_rect(s12, 0, 0, 0.14, 7.5, fill=TEAL)

    add_textbox(s12, 0.65, 0.45, 9.0, 0.28, "12 · KESIMPULAN, KETERBATASAN & REPRODUSIBILITAS", font=FONT_HEAD, size=9.5, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7))
    add_textbox(s12, 0.65, 0.78, 12.0, 0.52, "Kesimpulan Utama & Kejujuran Ilmiah Penelitian", font=FONT_HEAD, size=25, bold=True, color=WHITE)
    add_rect(s12, 0.65, 1.38, 12.0, 0.02, fill=RGBColor(0x2D, 0x5C, 0x72))

    # Kolom kiri: 3 Kesimpulan
    add_textbox(s12, 0.65, 1.62, 5.8, 0.34, "3 Temuan Kunci", font=FONT_HEAD, size=14, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7))
    add_bullets(s12, 0.65, 2.04, 5.85, 2.55, [
        ("MNDWI > 0 Terbukti Paling Andal:", "Menghindari tumpukan artifisial NDWI=1,0 (60% piksel NIR < 0) dan bias Otsu di perairan dominan (~80%), dengan agreement 97,5%–98,4% terhadap Sentinel-2."),
        ("Kontras Dua Rezim Pesisir Demak:", "Pesisir alami mundur rata-rata −315,6 m (LS) / −689,8 m (S2) dengan rugi daratan −36,45 s/d −83,87 ha; zona tanggul tol maju +1.315 m (LS) / +1.135 m (S2)."),
        ("Validasi Lintas Sensor & Random Forest Final:", "Korelasi Landsat vs Sentinel-2 r = 0,9638 (88,73% searah); Random Forest (386 label manusia) mencapai Acc 91,92%, F1-macro 0,8747, IoU 0,7851, Recall Daratan 84,2% (status SEHAT)."),
    ], size=11.0, color=WHITE, accent=RGBColor(0x5E, 0xC4, 0xC7), space_after=9)

    # Kiri bawah: Keterbatasan Ilmiah
    add_rect(s12, 0.65, 4.78, 5.85, 1.98, fill=NAVY_SOFT, line=RGBColor(0x3B, 0x62, 0x75), line_w=Pt(0.9), rounded=True)
    add_textbox(s12, 0.88, 4.90, 5.4, 0.30, "Keterbatasan & Saran Lanjutan", font=FONT_HEAD, size=12, bold=True, color=RGBColor(0xF2, 0x9E, 0x74))
    add_bullets(s12, 0.88, 5.24, 5.4, 1.42, [
        ("Multifaktorial:", "Hilangnya daratan adalah gabungan abrasi, rob, subsiden (~6 cm/thn), & konversi tambak — bukan abrasi semata."),
        ("2 Titik Waktu & Datum:", "Belum menghitung laju tahunan; penambahan citra tahun antara (2021) & kalibrasi datum MSL/LWS disarankan untuk studi lanjutan."),
    ], size=10.3, color=WHITE, accent=CORAL, space_after=7)

    # Kolom kanan: Reprodusibilitas Colab + Demo + Terima kasih
    add_rect(s12, 6.85, 1.65, 5.83, 3.25, fill=NAVY_SOFT, line=RGBColor(0x2D, 0x5C, 0x72), line_w=Pt(1.0), rounded=True)
    add_textbox(s12, 7.10, 1.82, 5.3, 0.34, "Reprodusibel 1-Klik di Google Colab & GitHub", font=FONT_HEAD, size=13.5, bold=True, color=RGBColor(0x5E, 0xC4, 0xC7))
    add_textbox(
        s12, 7.10, 2.24, 5.35, 0.35,
        "https://github.com/redoomp4/CoastWatch-AI",
        font=FONT_HEAD, size=12.5, bold=True, color=WHITE
    )
    add_bullets(s12, 7.10, 2.70, 5.35, 2.05, [
        ("1 Notebook Master Colab:", "CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb — seluruh 8 tahap urutan Proposal dalam 1 klik."),
        ("1 Folder Hasil Final:", "outputs/FINAL_SUMMARY/ — semua grafik & tabel kunci PCD + dashboard RF final."),
        ("Aplikasi Blind Review:", "src.verification_app — 400/400 label 3 anggota tersinkron penuh (SQLite & CSV)."),
    ], size=10.6, color=WHITE, accent=RGBColor(0x5E, 0xC4, 0xC7), space_after=8)

    # Kartu Terima Kasih & Atribusi
    add_rect(s12, 6.85, 5.12, 5.83, 1.64, fill=TEAL, rounded=True)
    add_textbox(s12, 7.10, 5.26, 5.35, 0.45, "Terima Kasih — Siap Diskusi & Demo", font=FONT_HEAD, size=18, bold=True, color=WHITE)
    add_textbox(
        s12, 7.10, 5.76, 5.35, 0.88,
        "Kelompok 4 PCD B: Thopan · Alisha · Ridho (Informatika ITK 2026)\n"
        "Atribusi: Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016, 2026. Data pasut: UNESCO/IOC & BIG.",
        font=FONT_BODY, size=9.2, color=TEAL_LIGHT, line_spacing=1.22
    )

    prs.save(str(OUT_PPTX))
    return OUT_PPTX


if __name__ == "__main__":
    out = build_deck()
    check = Presentation(str(out))
    n_pics = sum(1 for sl in check.slides for sh in sl.shapes if sh.shape_type == 13)
    print(f"PPTX_OK: {out} | slides={len(check.slides)} | embedded_images={n_pics} | size_kb={out.stat().st_size // 1024}")
