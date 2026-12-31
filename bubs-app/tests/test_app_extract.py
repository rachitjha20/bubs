"""Attaching PDF, Word, Excel and PowerPoint files: their text is read with the standard library.

The fixtures in fixtures/docs were made by real writers: brief.pdf, brief.docx and data.xlsx by LibreOffice
from an HTML page and a CSV, chrome.pdf by Chromium's print to PDF, deck.pptx by python-pptx, scan.pdf (one
picture, no text) by Pillow, locked.pdf (password "secret") by pypdf. The built-in PDF reader is tested
directly, so the result doesn't depend on whether pypdf happens to be installed."""
import io
import os
import shutil
import tempfile
import unittest
import zipfile
import zlib

import app_helpers  # noqa: F401
from bubs_core import BubsError, documents, extract

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "docs")


def raw(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


class RealFilesTest(unittest.TestCase):
    def test_pdfs_from_two_writers(self):
        for name in ("brief.pdf", "chrome.pdf"):
            t = extract._Pdf(raw(name)).text()
            self.assertIn("Pune dog-walking brief", t, name)
            self.assertIn("busy professionals in Kharadi and Baner", t, name)
            self.assertIn("Naïve café résumé — “quotes” and ünïcode.", t, name)   # through ToUnicode maps
            self.assertIn("1,200", t, name)
            self.assertIn("## Page 1", t, name)

    def test_word(self):
        t = extract.text_of("brief.docx", raw("brief.docx"))
        self.assertIn("Price: ₹300 per walk.", t)
        self.assertIn("Kharadi | 1,200", t)               # a table row
        self.assertIn("Naïve café résumé", t)

    def test_excel_as_csv(self):
        t = extract.text_of("data.xlsx", raw("data.xlsx"))
        self.assertIn("Area,Dogs,Price\nKharadi,1200,300\nBaner,\"900, est\",350", t)

    def test_powerpoint_with_notes(self):
        t = extract.text_of("deck.pptx", raw("deck.pptx"))
        self.assertIn("## Slide 1\nLaunch plan\nWeek 1: Kharadi\nWeek 2: Baner\nNotes: Say the price twice", t)
        self.assertIn("## Slide 2\nBudget\n₹2 lakh", t)

    def test_scanned_and_locked_pdfs_say_why(self):
        with self.assertRaises(BubsError) as e:
            extract.text_of("scan.pdf", raw("scan.pdf"))
        self.assertIn("scanned", str(e.exception))
        with self.assertRaises(BubsError) as e:
            extract._Pdf(raw("locked.pdf"))
        self.assertIn("password", str(e.exception))


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    return buf.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


class SafetyTest(unittest.TestCase):
    def test_zip_bomb_refused(self):
        bomb = zipped({"word/document.xml": f"<w:document {W}><w:body><w:p><w:r><w:t>".encode()
                       + b"a" * (extract.MAX_UNPACKED + 10) + b"</w:t></w:r></w:p></w:body></w:document>"})
        self.assertLess(len(bomb), 1_000_000)
        with self.assertRaises(BubsError) as e:
            extract.text_of("bomb.docx", bomb)
        self.assertIn("100 MB", str(e.exception))

    def test_xml_entities_refused(self):
        doc = zipped({"word/document.xml": '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x "boom">]>'
                                          f'<w:document {W}><w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>'})
        with self.assertRaises(BubsError) as e:
            extract.text_of("x.docx", doc)
        self.assertIn("entity", str(e.exception))

    def test_damaged_and_wrong_files(self):
        for name, data in (("a.docx", b"not a zip"), ("a.pdf", b"hello"), ("a.xlsx", zipped({"x.txt": "hi"})),
                           ("a.pptx", zipped({"x.txt": "hi"}))):
            with self.assertRaises(BubsError, msg=name) as e:
                extract.text_of(name, data)
            self.assertTrue(str(e.exception).startswith(name), str(e.exception))

    def test_too_big(self):
        with self.assertRaises(BubsError):
            extract.text_of("big.pdf", b"%PDF" + b"0" * extract.MAX_FILE)


def tiny_pdf(content, font_extra=b"", cmap=None):
    """A one-page PDF with the given content stream (compressed) and font F1."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"]
    z = zlib.compress(content)
    objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(z) + z + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type0 /BaseFont /X /Encoding /Identity-H" + font_extra
                + (b" /ToUnicode 6 0 R" if cmap else b"") + b" >>")
    if cmap:
        objs.append(b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream")
    out = b"%PDF-1.7\n"
    for i, o in enumerate(objs, 1):
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    return out + b"trailer << /Root 1 0 R >>\n%%EOF\n"


CMAP = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap 1 begincodespacerange <0000> <FFFF> "
        b"endcodespacerange 2 beginbfchar <0001> <0048> <0002> <0069> endbfchar 1 beginbfrange <0010> <0012> "
        b"<0041> endbfrange endcmap end end")


class PdfReaderTest(unittest.TestCase):
    def test_cmap_chars_and_ranges_and_word_gaps(self):
        pdf = tiny_pdf(b"BT /F1 12 Tf 72 700 Td [<00010002> -300 <001000110012>] TJ 0 -20 Td <0001> Tj ET", cmap=CMAP)
        self.assertEqual(extract._Pdf(pdf).text(), "## Page 1\nHi ABC\nH")

    def test_glyph_numbers_without_a_map_are_refused(self):
        pdf = tiny_pdf(b"BT /F1 12 Tf 72 700 Td <00010002000300040005> Tj ET")
        with self.assertRaises(BubsError) as e:
            extract._Pdf(pdf).text()
        self.assertIn("pypdf", str(e.exception))

    def test_literal_string_escapes(self):
        self.assertEqual(extract._literal(rb"(a\(b\)c\\d\101\nx)"), b"a(b)c\\dA\nx")


class AttachTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-ext-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_load_files_reads_office_files_and_still_refuses_others(self):
        docs = documents.load_files([os.path.join(FIX, "brief.docx"), os.path.join(FIX, "data.xlsx")])
        self.assertEqual([d["name"] for d in docs], ["brief.docx", "data.xlsx"])
        self.assertIn("Kharadi", documents.passages(docs, "Kharadi dogs"))
        old = os.path.join(self.tmp, "old.doc")
        with open(old, "wb") as f:
            f.write(b"\xd0\xcf\x11\xe0")
        with self.assertRaises(BubsError) as e:
            documents.load_files([old])
        self.assertIn(".docx", str(e.exception))


if __name__ == "__main__":
    unittest.main()


try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebUploadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-extweb-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_app.server import create_app
        self.app = create_app(token="t", person="p-t")
        self.c = TestClient(self.app)

    def tearDown(self):
        self.app.state.bubs.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def post(self, body):
        return self.c.post("/api/documents/text", headers={"x-bubs-token": "t", "x-bubs-person": "p-t"}, json=body)

    def test_text_of_an_upload(self):
        import base64
        r = self.post({"name": "../../deck.pptx", "data": base64.b64encode(raw("deck.pptx")).decode()})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["name"], "deck.pptx")
        self.assertIn("Launch plan", r.json()["text"])

    def test_refusals(self):
        import base64
        self.assertEqual(self.post({"name": "a.txt", "data": "aGk="}).status_code, 400)
        self.assertEqual(self.post({"name": "a.pdf", "data": "%%%"}).status_code, 400)
        r = self.post({"name": "scan.pdf", "data": base64.b64encode(raw("scan.pdf")).decode()})
        self.assertEqual(r.status_code, 400)
        self.assertIn("scanned", r.json()["detail"])
        self.assertEqual(self.c.post("/api/documents/text", json={"name": "a.pdf", "data": ""}).status_code, 401)
