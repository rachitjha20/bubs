"""Text from the office files people actually have: PDF, Word (.docx), Excel (.xlsx) and PowerPoint (.pptx).

Standard library only. The Office formats are zip files of XML, so their text is read exactly. PDF text is
harder: this reads the text a PDF's pages draw (Tj/TJ operators), decoding fonts through their ToUnicode
maps, including objects packed in object streams. That covers PDFs made by Word, LibreOffice, Google Docs
and browsers. It can't read scanned pages (pictures of text) or fonts without a ToUnicode map; then it says
so instead of returning garbage. If the optional ``pypdf`` package is installed it is used for PDFs.

Every reader has size limits, so a small file can't expand into gigabytes (a "zip bomb").
"""
import io
import re
import zipfile
import zlib
from xml.etree import ElementTree as ET

from . import BubsError

MAX_FILE = 25 * 1024 * 1024         # bytes of the file itself
MAX_UNPACKED = 100 * 1024 * 1024    # bytes after unzipping or inflating, all parts together
MAX_TEXT = 1_000_000                # characters returned (documents.MAX_CHARS)
EXTS = {".pdf", ".docx", ".xlsx", ".pptx"}


def supported(name):
    return _ext(name) in EXTS


def _ext(name):
    m = re.search(r"\.[^.]+$", name or "")
    return m.group(0).lower() if m else ""


def text_of(name, raw):
    """The text of an office file, as one string. Raises BubsError with a plain reason when it can't."""
    if len(raw) > MAX_FILE:
        raise BubsError(f"{name} is over {MAX_FILE // (1024 * 1024)} MB; attach a smaller file or an extract")
    ext = _ext(name)
    try:
        if ext == ".pdf":
            text = pdf_text(raw)
        elif ext == ".docx":
            text = docx_text(raw)
        elif ext == ".xlsx":
            text = xlsx_text(raw)
        elif ext == ".pptx":
            text = pptx_text(raw)
        else:
            raise BubsError(f"{name}: not a PDF, Word, Excel or PowerPoint file")
    except BubsError as e:
        raise BubsError(f"{name}: {e}") from None
    except (zipfile.BadZipFile, ET.ParseError, KeyError, zlib.error, ValueError, IndexError) as e:
        raise BubsError(f"{name}: the file looks damaged or isn't really a {ext[1:].upper()} file ({type(e).__name__})") from None
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not re.search(r"\w", re.sub(r"^## (Page|Slide|Sheet:?) ?\S*$", "", text, flags=re.M)):
        raise BubsError(f"{name}: no text found in it" + (
            " (scanned pages are pictures of text, which Bubs can't read; save it as text, or run it through "
            "a text-recognition (OCR) tool first)" if ext == ".pdf" else ""))
    return text[:MAX_TEXT]


# ---------------------------------------------------------------- Office (zip of XML)

class _Zip:
    """A zip that refuses to unpack more than MAX_UNPACKED bytes in all."""

    def __init__(self, raw):
        self.z = zipfile.ZipFile(io.BytesIO(raw))
        self.left = MAX_UNPACKED

    def names(self):
        return self.z.namelist()

    def read(self, name):
        info = self.z.getinfo(name)
        if info.file_size > self.left:
            raise BubsError("it unpacks to more than 100 MB")
        with self.z.open(info) as f:
            data = f.read(self.left + 1)
        if len(data) > self.left:
            raise BubsError("it unpacks to more than 100 MB")
        self.left -= len(data)
        return data


def _xml(data):
    if b"<!DOCTYPE" in data[:2048] or b"<!ENTITY" in data[:4096]:
        raise BubsError("it contains XML entity declarations, which Bubs refuses to expand")
    return ET.fromstring(data)


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def docx_text(raw):
    z = _Zip(raw)
    parts = ["word/document.xml"] + sorted(n for n in z.names() if re.match(r"word/(footnotes|endnotes)\.xml$", n))
    out = []
    for part in parts:
        if part not in z.names():
            if part == "word/document.xml":
                raise BubsError("no word/document.xml inside; is it really a .docx?")
            continue
        out.append(_word_body(_xml(z.read(part))))
    return "\n\n".join(t for t in out if t.strip())


def _word_body(root):
    lines = []

    def para(p):
        buf = []
        for el in p.iter():
            tag = _local(el.tag)
            if tag == "t" and el.text:
                buf.append(el.text)
            elif tag == "tab":
                buf.append("\t")
            elif tag in ("br", "cr"):
                buf.append("\n")
        return "".join(buf)

    def walk(el):
        for child in el:
            tag = _local(child.tag)
            if tag == "p":
                lines.append(para(child))
            elif tag == "tbl":
                for row in child.iter():
                    if _local(row.tag) == "tr":
                        cells = [" ".join(para(p) for p in c.iter() if _local(p.tag) == "p").strip()
                                 for c in row if _local(c.tag) == "tc"]
                        lines.append(" | ".join(cells))
                lines.append("")
            else:
                walk(child)
    walk(root)
    return "\n".join(lines)


def pptx_text(raw):
    z = _Zip(raw)
    slides = sorted((n for n in z.names() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                    key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    if not slides:
        raise BubsError("no slides inside; is it really a .pptx?")
    out = []
    for i, s in enumerate(slides, 1):
        paras = []
        for p in _xml(z.read(s)).iter():
            if _local(p.tag) == "p":
                t = "".join(r.text or "" for r in p.iter() if _local(r.tag) == "t")
                if t.strip():
                    paras.append(t)
        note = s.replace("slides/slide", "notesSlides/notesSlide")
        if note in z.names():
            notes = [r.text for r in _xml(z.read(note)).iter() if _local(r.tag) == "t" and r.text]
            notes = [n for n in notes if not n.strip().isdigit()]     # the slide-number placeholder
            if notes:
                paras.append("Notes: " + " ".join(notes))
        out.append(f"## Slide {i}\n" + "\n".join(paras))
    return "\n\n".join(out)


def xlsx_text(raw):
    """Each sheet as comma-separated rows (cached values: Bubs doesn't recalculate formulas)."""
    z = _Zip(raw)
    names = z.names()
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in _xml(z.read("xl/sharedStrings.xml")):
            if _local(si.tag) == "si":
                shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
    titles, rels = [], {}
    if "xl/workbook.xml" in names:
        for el in _xml(z.read("xl/workbook.xml")).iter():
            if _local(el.tag) == "sheet":
                rid = next((v for k, v in el.attrib.items() if _local(k) == "id"), None)
                titles.append((el.get("name") or "Sheet", rid))
    if "xl/_rels/workbook.xml.rels" in names:
        for el in _xml(z.read("xl/_rels/workbook.xml.rels")):
            target = el.get("Target", "")
            rels[el.get("Id")] = target.lstrip("/") if target.startswith("/") else "xl/" + target
    sheets = [(t, rels.get(rid)) for t, rid in titles if rels.get(rid) in names]
    if not sheets:
        sheets = [(f"Sheet {i}", n) for i, n in enumerate(sorted(n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)), 1)]
    if not sheets:
        raise BubsError("no sheets inside; is it really a .xlsx?")
    out = []
    for title, part in sheets:
        rows = []
        for row in _xml(z.read(part)).iter():
            if _local(row.tag) != "row":
                continue
            cells = {}
            for c in row:
                if _local(c.tag) != "c":
                    continue
                col = _col(c.get("r", ""))
                kind, val = c.get("t"), None
                for v in c:
                    if _local(v.tag) == "v":
                        val = v.text
                    elif _local(v.tag) == "is":
                        val = "".join(t.text or "" for t in v.iter() if _local(t.tag) == "t")
                if kind == "s" and val is not None:
                    val = shared[int(val)] if int(val) < len(shared) else ""
                elif kind == "b" and val is not None:
                    val = "TRUE" if val == "1" else "FALSE"
                if val is not None:
                    cells[col if col is not None else len(cells)] = val
            if cells:
                width = max(cells) + 1
                rows.append(",".join(_csv(cells.get(i, "")) for i in range(min(width, 200))))
        out.append(f"## Sheet: {title}\n" + "\n".join(rows))
    return "\n\n".join(out)


def _col(ref):
    m = re.match(r"([A-Z]+)", ref)
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _csv(v):
    v = str(v)
    return '"' + v.replace('"', '""') + '"' if any(ch in v for ch in ',"\n') else v


# ---------------------------------------------------------------- PDF

def pdf_text(raw):
    if not raw.lstrip()[:5].startswith(b"%PDF"):
        raise BubsError("it doesn't start like a PDF")
    try:
        import pypdf  # optional; better at unusual PDFs
    except Exception:
        pypdf = None
    if pypdf is not None:
        try:
            r = pypdf.PdfReader(io.BytesIO(raw))
            if r.is_encrypted:
                raise BubsError("it is password-protected; save an unprotected copy first")
            return "\n\n".join(f"## Page {i}\n{p.extract_text() or ''}" for i, p in enumerate(r.pages, 1))
        except BubsError:
            raise
        except Exception:
            pass                       # fall back to the built-in reader
    return _Pdf(raw).text()


_OBJ = re.compile(rb"(\d+)\s+(\d+)\s+obj\b")
_REF = rb"(\d+)\s+\d+\s+R"


class _Pdf:
    def __init__(self, raw):
        self.raw = raw
        self.budget = MAX_UNPACKED
        self.objs = {}                  # object number -> bytes (dictionary + stream, as written)
        for m in _OBJ.finditer(raw):
            end = raw.find(b"endobj", m.end())
            if end < 0:
                continue
            self.objs[int(m.group(1))] = raw[m.end():end]   # a later copy (an update) wins
        if re.search(rb"/Encrypt\s", raw[-4096:]) or re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", raw):
            raise BubsError("it is password-protected or encrypted; save an unprotected copy first")
        for num, body in list(self.objs.items()):           # objects packed inside object streams
            d = self.dict_of(body)
            if b"/ObjStm" in d:
                self._unpack(body, d)
        self.cmaps = {}

    # ---- low level
    @staticmethod
    def dict_of(body):
        i = body.find(b"stream")
        return body[:i] if i >= 0 else body

    def stream(self, body):
        d = self.dict_of(body)
        i = body.find(b"stream")
        if i < 0:
            return b""
        start = i + 6
        if body[start:start + 2] == b"\r\n":
            start += 2
        elif body[start:start + 1] in (b"\n", b"\r"):
            start += 1
        m = re.search(rb"/Length\s+(\d+)(\s+\d+\s+R)?", d)
        end = body.rfind(b"endstream")
        if m and not m.group(2) and start + int(m.group(1)) <= len(body):
            data = body[start:start + int(m.group(1))]
        else:
            data = body[start:end if end > 0 else len(body)].rstrip(b"\r\n")
        filters = re.findall(rb"/(FlateDecode|Fl|ASCIIHexDecode|AHx|ASCII85Decode|A85|LZWDecode|DCTDecode|JPXDecode|CCITTFaxDecode|JBIG2Decode)",
                             d.split(b"/DecodeParms")[0])
        for f in filters:
            if f in (b"FlateDecode", b"Fl"):
                data = self._inflate(data)
            elif f in (b"ASCIIHexDecode", b"AHx"):
                data = bytes.fromhex(re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0]).decode() + "0" * (len(re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])) % 2))
            else:
                return b""             # images and rare filters carry no text Bubs can read
        return data

    def _inflate(self, data):
        d = zlib.decompressobj()
        try:
            out = d.decompress(data, self.budget + 1)
        except zlib.error:
            out = zlib.decompressobj().decompress(data[:-1], self.budget + 1) if data else b""
        if len(out) > self.budget:
            raise BubsError("it unpacks to more than 100 MB")
        self.budget -= len(out)
        return out

    def _unpack(self, body, d):
        n = re.search(rb"/N\s+(\d+)", d)
        first = re.search(rb"/First\s+(\d+)", d)
        if not (n and first):
            return
        data = self.stream(body)
        head = data[:int(first.group(1))].split()
        offsets = [(int(head[i]), int(head[i + 1])) for i in range(0, min(len(head), 2 * int(n.group(1))) - 1, 2)]
        base = int(first.group(1))
        for k, (num, off) in enumerate(offsets):
            end = offsets[k + 1][1] if k + 1 < len(offsets) else len(data) - base
            self.objs.setdefault(num, data[base + off:base + end])

    def get(self, ref_or_body):
        if isinstance(ref_or_body, int):
            return self.objs.get(ref_or_body, b"")
        return ref_or_body

    def value(self, d, key):
        """The raw value of /key in a dictionary: a reference (int), a <<dict>>, or [array] bytes."""
        m = re.search(rb"/" + key + rb"(?![A-Za-z])\s*", d)
        if not m:
            return None
        rest = d[m.end():]
        r = re.match(_REF, rest)
        if r:
            return int(r.group(1))
        if rest.startswith(b"<<"):
            return _balanced(rest, b"<<", b">>")
        if rest.startswith(b"["):
            return _balanced(rest, b"[", b"]")
        return rest.split(None, 1)[0] if rest.strip() else None

    # ---- pages
    def pages(self):
        root = re.search(rb"/Root\s+" + _REF, self.raw)
        out, seen = [], set()

        def walk(num, inherited):
            if num in seen or len(seen) > 100000:
                return
            seen.add(num)
            d = self.dict_of(self.get(num))
            res = self.value(d, b"Resources") or inherited
            if re.search(rb"/Type\s*/Pages\b", d):
                kids = self.value(d, b"Kids")
                for k in re.findall(_REF, self._deref(kids) or b""):
                    walk(int(k), res)
            elif re.search(rb"/Type\s*/Page\b", d):
                out.append((num, d, res))
        cat = self.dict_of(self.get(int(root.group(1)))) if root else b""
        top = self.value(cat, b"Pages")
        if isinstance(top, int):
            walk(top, None)
        if not out:                     # no usable page tree: take every page object in file order
            for num, body in sorted(self.objs.items()):
                d = self.dict_of(body)
                if re.search(rb"/Type\s*/Page\b", d):
                    out.append((num, d, self.value(d, b"Resources")))
        return out

    def _deref(self, v):
        return self.dict_of(self.get(v)) if isinstance(v, int) else v

    def fonts(self, res):
        res = self._deref(res) or b""
        fd = self._deref(self.value(res, b"Font")) or b""
        out = {}
        for name, ref in re.findall(rb"/([^\s/<>\[\]()]+)\s+" + _REF, fd):
            num = int(ref)
            if num not in self.cmaps:
                fdict = self.dict_of(self.get(num))
                tu = self.value(fdict, b"ToUnicode")
                cmap = _cmap(self.stream(self.get(tu))) if isinstance(tu, int) else None
                two = b"Identity-H" in fdict or b"Identity-V" in fdict or b"/Type0" in fdict
                self.cmaps[num] = (cmap, two)
            out[name] = self.cmaps[num]
        return out

    def contents(self, d):
        c = self.value(d, b"Contents")
        if isinstance(c, int):
            body = self.get(c)
            inner = self.dict_of(body).strip()
            if inner.startswith(b"["):        # a reference to an array of streams
                return b"\n".join(self.stream(self.get(int(r))) for r in re.findall(_REF, inner))
            return self.stream(body)
        if c and c.startswith(b"["):
            return b"\n".join(self.stream(self.get(int(r))) for r in re.findall(_REF, c))
        return b""

    def text(self):
        pages = self.pages()
        if not pages:
            raise BubsError("no pages found in it")
        out, unreadable = [], 0
        for i, (num, d, res) in enumerate(pages, 1):
            fonts = self.fonts(res)
            t, bad = _page_text(self.contents(d), fonts, self, res)
            unreadable += bad
            out.append(f"## Page {i}\n{t.strip()}")
        text = "\n\n".join(out)
        letters = len(re.findall(r"\w", re.sub(r"## Page \d+", "", text)))
        if unreadable and letters < unreadable:
            raise BubsError("its fonts have no text map, so the words can't be read reliably. Install the optional "
                            "pypdf package (pip install pypdf), or save the PDF as text")
        return text if letters else ""


def _balanced(s, open_, close):
    depth, i = 0, 0
    while i < len(s):
        if s.startswith(open_, i):
            depth += 1
            i += len(open_)
            continue
        if s.startswith(close, i):
            depth -= 1
            i += len(close)
            if depth == 0:
                return s[:i]
            continue
        i += 1
    return s


def _cmap(data):
    """A ToUnicode CMap: code (bytes) -> text. bfchar and bfrange, the two forms PDF writers use."""
    m = {}
    text = data.decode("latin-1")
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            m[bytes.fromhex(_even(src))] = _utf16(dst)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]*>|\[[^\]]*\])", block):
            a, b, width = int(lo, 16), int(hi, 16), len(_even(lo)) // 2
            if b - a > 65535:
                continue
            if dst.startswith("["):
                for k, d in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", dst)):
                    m[(a + k).to_bytes(width, "big")] = _utf16(d)
            else:
                start = int(dst[1:-1] or "0", 16)
                nbytes = max(2, len(_even(dst[1:-1])) // 2)
                for k in range(b - a + 1):
                    try:
                        m[(a + k).to_bytes(width, "big")] = (start + k).to_bytes(nbytes, "big").decode("utf-16-be", "replace")
                    except OverflowError:
                        break
    return m


def _even(h):
    return h if len(h) % 2 == 0 else "0" + h


def _utf16(h):
    try:
        return bytes.fromhex(_even(h)).decode("utf-16-be", "replace")
    except ValueError:
        return ""


_TOKEN = re.compile(rb"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/\[\]()<>{}%]+|"
                    rb"-?\d*\.?\d+|[A-Za-z'\"*]+\d?\*?|<<|>>", re.S)
_ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}


def _literal(tok):
    s, out, i = tok[1:-1], bytearray(), 0
    while i < len(s):
        c = s[i:i + 1]
        if c == b"\\" and i + 1 < len(s):
            n = s[i + 1:i + 2]
            if n in _ESC:
                out += _ESC[n]
                i += 2
            elif n.isdigit():
                j = i + 1
                while j < len(s) and j < i + 4 and s[j:j + 1] in b"01234567":
                    j += 1
                out.append(int(s[i + 1:j], 8) & 255)
                i = j
            elif n in b"\r\n":
                i += 2
            else:
                out += n
                i += 2
        else:
            out += c
            i += 1
    return bytes(out)


def _decode(data, font):
    cmap, two = font if font else (None, False)
    if cmap:
        out, i = [], 0
        sizes = sorted({len(k) for k in cmap}, reverse=True) or [2 if two else 1]
        while i < len(data):
            for n in sizes:
                if data[i:i + n] in cmap:
                    out.append(cmap[data[i:i + n]])
                    i += n
                    break
            else:
                i += sizes[-1]
        return "".join(out), 0
    if two:
        return "", max(1, len(data) // 2)     # glyph numbers with no map: unreadable
    return data.decode("cp1252", "replace"), 0


def _page_text(content, fonts, pdf, res, depth=0):
    """Text from a content stream: Tj, TJ, ' and \" inside BT/ET, with line breaks from Td/TD/T*/Tm moves.
    Form XObjects (Do) are followed one level down, since some writers put a whole page in one."""
    out, font, stack, bad = [], None, [], 0
    last_y = None
    for m in _TOKEN.finditer(content):
        t = m.group(0)
        if t.startswith(b"(") or t.startswith(b"<") and not t.startswith(b"<<"):
            stack.append(t)
        elif t in (b"[", b"]") or t.startswith(b"/") or re.match(rb"-?\d*\.?\d+$", t):
            stack.append(t)
        else:
            op = t
            if op == b"Tf" and len(stack) >= 2 and stack[-2].startswith(b"/"):
                font = fonts.get(stack[-2][1:])
            elif op in (b"Tj", b"'", b'"') and stack:
                s = stack[-1]
                txt, b = _decode(_literal(s) if s.startswith(b"(") else bytes.fromhex(_even(re.sub(rb"\s", b"", s[1:-1]).decode())), font)
                bad += b
                if op != b"Tj":
                    out.append("\n")
                out.append(txt)
            elif op == b"TJ":
                parts = []
                for s in stack[stack.index(b"[") + 1 if b"[" in stack else 0:]:
                    if s.startswith(b"("):
                        txt, b = _decode(_literal(s), font)
                    elif s.startswith(b"<"):
                        txt, b = _decode(bytes.fromhex(_even(re.sub(rb"\s", b"", s[1:-1]).decode())), font)
                    elif re.match(rb"-?\d*\.?\d+$", s) and float(s) < -200:
                        txt, b = " ", 0               # a wide gap between words
                    else:
                        continue
                    bad += b
                    parts.append(txt)
                out.append("".join(parts))
            elif op in (b"Td", b"TD") and len(stack) >= 2:
                try:
                    dy = float(stack[-1])
                except ValueError:
                    dy = 0
                out.append("\n" if abs(dy) > 0.1 else " ")
            elif op == b"Tm" and len(stack) >= 6:
                try:
                    y = float(stack[-1])
                except ValueError:
                    y = None
                if last_y is not None and y is not None and abs(y - last_y) > 0.1:
                    out.append("\n")
                elif out and not out[-1].endswith((" ", "\n")):
                    out.append(" ")
                last_y = y
            elif op == b"T*":
                out.append("\n")
            elif op == b"ET":
                out.append("\n")
            elif op == b"Do" and stack and stack[-1].startswith(b"/") and depth < 3:
                xo = pdf._deref(pdf.value(pdf._deref(res) or b"", b"XObject")) or b""
                r = re.search(rb"/" + re.escape(stack[-1][1:]) + rb"\s+" + _REF, xo)
                if r:
                    body = pdf.get(int(r.group(1)))
                    d = pdf.dict_of(body)
                    if b"/Form" in d:
                        sub_res = pdf.value(d, b"Resources") or res
                        t2, b2 = _page_text(pdf.stream(body), pdf.fonts(sub_res), pdf, sub_res, depth + 1)
                        out.append(t2)
                        bad += b2
            stack = []
    text = "".join(out)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r" *\n *", "\n", text), bad
