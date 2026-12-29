"""Exercise scan selection and bounds on every platform without invoking macOS Vision."""

import io
import subprocess
from types import SimpleNamespace

import pytest
from app.services import documents, ocr
from fastapi import HTTPException
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def paper(encrypt=False):
    writer = PdfWriter()
    writer.add_blank_page(400, 400)
    text = writer.add_blank_page(400, 400)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    text[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 14 Tf 30 95 Td (Original) Tj ET")
    text[NameObject("/Contents")] = writer._add_object(content)
    for _ in range(2):
        scan = writer.add_blank_page(400, 400)
        image = DecodedStreamObject()
        image.set_data(b"q BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\xff\xff EI Q")
        scan[NameObject("/Contents")] = writer._add_object(image)
    if encrypt:
        writer.encrypt("test")
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


@pytest.mark.parametrize("ext", ["jpeg", "JPG", "png", "heic", "HEIF"])
def test_photo_as_one_page(monkeypatch, ext):
    monkeypatch.setattr(documents, "recognize", lambda data: ["  收据\r\n合计 850 元  "])
    assert documents.extract_with_info("photo." + ext, b"demo") == (["收据\n合计 850 元"], [1])
    assert documents.extract("photo." + ext, b"demo") == ["收据\n合计 850 元"]


def test_mixed_scan_preserves_text_blank_and_page_numbers(monkeypatch):
    data = paper()

    def read(content, numbers):
        assert content == data and numbers == [3, 4]
        return ["  合同  ", " "]

    monkeypatch.setattr(documents, "ocr_available", lambda: True)
    monkeypatch.setattr(documents, "recognize", read)
    assert documents.extract_with_info("scan.pdf", data) == (["", "Original", "合同", ""], [3])


def test_mixed_pdf_keeps_readable_pages_without_vision(monkeypatch):
    monkeypatch.setattr(documents, "ocr_available", lambda: False)
    monkeypatch.setattr(documents, "recognize", lambda *a: pytest.fail("OCR unavailable"))
    assert documents.extract_with_info("mixed.pdf", paper()) == (["", "Original", "", ""], [])


def test_skip_locked_and_oversize(monkeypatch):
    monkeypatch.setattr(documents, "recognize", lambda *a: pytest.fail("unexpected OCR"))
    for filename, data, expected in [
        ("large.png", b"x" * (documents.MAX_FILE + 1), 413),
        ("locked.pdf", paper(encrypt=True), 422),
    ]:
        with pytest.raises(HTTPException) as error:
            documents.extract_with_info(filename, data)
        assert error.value.status_code == expected
    assert documents.extract_with_info("normal.txt", b"hello") == (["hello"], [])


def test_unsupported_and_bounded(monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    with pytest.raises(HTTPException) as error:
        documents.extract_with_info("photo.png", b"photo")
    assert error.value.status_code == 422
    with pytest.raises(HTTPException) as error:
        ocr.recognize(b"pdf", list(range(1, ocr.MAX_SCAN_PAGES + 2)))
    assert error.value.status_code == 413


def test_input_uses_pipe_and_failure_is_private(monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "_helper", lambda: SimpleNamespace(name="/example"))

    def fail(args, **kwargs):
        assert args[1:] == ["image"]
        assert kwargs["input"] == b"sensitive"
        assert 0 < kwargs["timeout"] <= 60
        raise subprocess.TimeoutExpired(args, 1, output=b"sensitive")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(HTTPException) as error:
        documents.extract("personal.jpg", b"sensitive")
    assert error.value.status_code == 422 and "sensitive" not in error.value.detail
    assert not ocr._busy.locked()


@pytest.mark.parametrize("raw", [b"{}", b"[]", b'[""]', b"[null]", b'["a","b"]'])
def test_reject_missing_or_invalid_output(monkeypatch, raw):
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "_helper", lambda: SimpleNamespace(name="/example"))
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=raw))
    with pytest.raises(HTTPException) as error:
        documents.extract("photo.jpg", b"contents")
    assert error.value.status_code == 422
