# -*- coding: utf-8 -*-
"""Probe 11: PDF 路径 —— 无文字层扫描件 → OCR 临时文件残留；PDF 文字层解析。"""
import sys, os, pathlib, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner.labkit.ttimport import api, pdf_parser

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
print("pdf_status:", api.pdf_status())
try:
    import fitz
except Exception as exc:
    print("no fitz:", exc); fitz = None

if fitz:
    # 1) 有文字层的 PDF
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "周一 1-2节 高等数学 王老师 1-16周")
    p1 = TMP / "text_layer.pdf"
    doc.save(str(p1)); doc.close()
    r = api.parse_file(p1)
    print("=== A. 有文字层 PDF ===")
    print("   warnings:", r.warnings, "courses:", [(c.name, c.day, c.start, c.end, c.weeks_text) for c in r.courses])

    # 2) 无文字层 PDF（纯图片页）
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (600, 400), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 20), "Monday 1-2 Math")
    tmp_png = TMP / "page.png"
    img.save(tmp_png)
    doc = fitz.open()
    page = doc.new_page(width=600, height=400)
    page.insert_image(fitz.Rect(0, 0, 600, 400), filename=str(tmp_png))
    p2 = TMP / "scan.pdf"
    doc.save(str(p2)); doc.close()
    r2 = api.parse_file(p2)
    print("=== B. 无文字层 PDF（扫描件）===")
    print("   warnings:", r2.warnings[:3])
    print("   courses:", [(c.name, c.day, c.start, c.end) for c in r2.courses][:5])

    # 临时 PNG 是否残留
    from campus_planner.labkit.common import paths
    tmpdir = paths.DATA_DIR / "tmp" / "pdf-ocr"
    print("   temp dir:", tmpdir, "exists:", tmpdir.exists())
    if tmpdir.exists():
        files = sorted(p.name for p in tmpdir.iterdir())
        print("   残留文件:", files)
        print("   残留数量:", len(files))
