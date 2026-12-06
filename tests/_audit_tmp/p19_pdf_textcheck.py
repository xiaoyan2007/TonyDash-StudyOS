# -*- coding: utf-8 -*-
"""Probe 19: 校验 p18 的 PDF 文字是否真的写进去了（避免把探针工具缺陷当成产品缺陷）。"""
import sys, os, pathlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
import fitz
p = TMP / "hdr_星期一.pdf"
doc = fitz.open(str(p))
page = doc[0]
print("   get_text():", repr(page.get_text()))
print("   words:", [w[4] for w in page.get_text("words")])
doc.close()
