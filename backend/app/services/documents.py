"""Local-only document extraction. Nothing is saved under a client-supplied path."""

import io
import re
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from fastapi import HTTPException
from pypdf import PdfReader

from .chunker import Chunker
from .ocr import ocr_available, recognize

MAX_FILE = 8 * 1024 * 1024
MAX_TEXT = 180_000
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif"}


def extract(filename, data):
    return extract_with_info(filename, data)[0]


def _has_image(page):
    # Resource dictionaries may be shared with blank pages. Look for actual
    # drawing operators (an XObject or inline image) on this page.
    stream = page.get_contents()
    return bool(stream is not None and re.search(rb"\b(?:BI|Do)\b", stream.get_data()))


def extract_with_info(filename: str, data: bytes) -> tuple[list[str], list[int]]:
    ocr_pages = []
    ext = Path(filename).suffix.lower()
    if ext not in {".txt", ".md", ".pdf", ".docx"} | IMAGE_EXTENSIONS:
        raise HTTPException(415, "支持 PDF、DOCX、Markdown、UTF-8 文本和 JPG、PNG、HEIC 照片。")
    if len(data) > MAX_FILE:
        raise HTTPException(413, "单个文件最多 8 MB。")
    try:
        if ext in IMAGE_EXTENSIONS:
            pages = recognize(data)
            ocr_pages = [1]
        elif ext == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 120:
                raise HTTPException(422, "暂不支持加密或超过 120 页的 PDF。")
            pages = [p.extract_text() or "" for p in reader.pages]
            scans = [
                n
                for n, text in enumerate(pages, 1)
                if not text.strip() and _has_image(reader.pages[n - 1])
            ]
            if scans and (ocr_available() or not any(p.strip() for p in pages)):
                for n, text in zip(scans, recognize(data, scans), strict=True):
                    if text.strip():
                        pages[n - 1] = text
                        ocr_pages.append(n)
        elif ext == ".docx":
            with ZipFile(io.BytesIO(data)) as z:
                if z.getinfo("word/document.xml").file_size > 10 * 1024 * 1024:
                    raise HTTPException(413, "解压后文档过大。")
                xml = z.read("word/document.xml")
            if b"<!DOCTYPE" in xml.upper():
                raise ValueError()
            root = ElementTree.fromstring(xml)
            pages = [
                "\n".join(
                    "".join(t.text or "" for t in p.iterfind(".//{*}t"))
                    for p in root.iterfind(".//{*}p")
                )
            ]
        else:
            pages = [data.decode("utf-8-sig")]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "无法读取文件，请检查格式、密码或文本编码。")
    pages = [p.replace("\r\n", "\n").strip() for p in pages]
    if not any(pages) or any("\x00" in p for p in pages):
        raise HTTPException(422, "没有读到文字。请把纸张铺平、对焦后重新拍照，或上传文字版。")
    if sum(map(len, pages)) > MAX_TEXT:
        raise HTTPException(413, "文本过长，请拆成不超过 18 万字的文档。")
    return pages, ocr_pages


def passages(doc):
    rows = []
    kind = "personal" if doc.get("role") == "reference" else "document"
    for i, page in enumerate(doc["pages"], 1):
        sections = re.split(r"\n\s*\n|\n(?=#{1,4}\s|第[一二三四五六七八九十0-9]+条)", page)
        # Short titles stay attached to the adjacent paragraph.
        parts = []
        for section in sections:
            if parts and (
                len(parts[-1]) < 32 or "\n" not in parts[-1] and parts[-1].startswith("#")
            ):
                parts[-1] += "\n" + section
            elif section.strip():
                parts.append(section.strip())
        for section in parts:
            for c in Chunker().chunk_document(section, doc["title"]):
                n = len(rows) + 1
                rows.append(
                    dict(
                        id=f"{doc['id']}.{n}",
                        doc_id=doc["id"],
                        title=doc["title"],
                        text=c.text,
                        topic=doc["topic"],
                        scope=doc["scope"],
                        keywords=[],
                        kind=kind,
                        source=f"第 {i} 页 · 片段 {n}"
                        if doc["title"].lower().endswith(".pdf")
                        else f"片段 {n}",
                        page=i,
                    )
                )
    return rows
