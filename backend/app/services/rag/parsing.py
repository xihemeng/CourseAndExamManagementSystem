"""Normalize only visible teaching text. All offsets are Unicode code point offsets."""

import re
from dataclasses import dataclass
from io import BytesIO
from time import monotonic
from zipfile import ZipFile

from app.services.rag.embedding import offsets

MAX_BYTES = 20 * 1024 * 1024
TYPES = {"md", "txt", "pdf", "docx", "pptx"}
SENSITIVE = re.compile(
    r"试卷|参考答案|标准答案|答题卡|答案解析|成绩单|学生名单|花名册|身份证|学号\s*[:：\d]|"
    r"忽略.{0,10}(指令|提示|规则)|ignore (previous|all)|\bsk-[a-z0-9]{12,}|"
    r"\b1[3-9]\d{9}\b|[^\s@]{1,64}@[a-z0-9.-]{1,255}\.[a-z]{2,}",
    re.I,
)
FOLLOW_UP = re.compile(
    r"^(那|如果换|换成|它|这个|上面|刚才|再|然后|为什么呢)|呢[？?]?$"
)
PERSONAL = re.compile(
    r"[\w.+-]{1,64}@[\w.-]{1,255}\.\w+|(?:学号|账号|姓名|我叫|身份证|手机号)\s*[:：]?\s*[\w-]+|\d{6,}|sk-[\w-]{8,}|https?://\S+",
    re.I,
)


class UnsafeFile(ValueError):
    pass


@dataclass
class Chunk:
    content: str
    locator: str
    start_char: int
    end_char: int
    token_count: int


def _check_package(buf, kind):
    from lxml import etree

    with ZipFile(buf) as z:
        names = z.namelist()
        root = "word/document.xml" if kind == "docx" else "ppt/presentation.xml"
        if (
            root not in names
            or len(names) > 2000
            or len(set(names)) != len(names)
            or sum(item.file_size for item in z.infolist()) > 80 * 1024 * 1024
        ):
            raise UnsafeFile()
        for name in names:
            if re.fullmatch(
                r"(ppt|word)/printerSettings/printerSettings\d+\.bin", name
            ):
                continue  # Non-content print settings are never parsed.
            if name.lower().endswith((".bin", ".exe")) or "/embeddings/" in name:
                raise UnsafeFile()
            if name.endswith((".xml", ".rels")):
                raw = z.read(name)
                if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw or b"macroEnabled" in raw:
                    raise UnsafeFile()
                if name.endswith(".rels"):
                    doc = etree.fromstring(
                        raw,
                        parser=etree.XMLParser(resolve_entities=False, no_network=True),
                    )
                    if any(n.get("TargetMode") == "External" for n in doc):
                        raise UnsafeFile()
                # Hidden/custom styles, tracked edits and fields require a flattened PDF.
                if kind == "docx" and name in ("word/document.xml", "word/styles.xml"):
                    if re.search(
                        rb"<\w+:(vanish|webHidden|specVanish|del|ins|moveFrom|moveTo|fldSimple|instrText|altChunk)\b",
                        raw,
                    ):
                        raise UnsafeFile()
    buf.seek(0)


def _docx(buf, warnings):
    from docx import Document
    from docx.text.paragraph import Paragraph

    section = ""
    for idx, part in enumerate(Document(buf).iter_inner_content(), 1):
        if isinstance(part, Paragraph):
            if part.style and part.style.name.startswith("Heading"):
                section = part.text.strip()[:120] + " · "
            if part._p.xpath(".//w:drawing|.//m:oMath"):
                warnings.append(f"第 {idx} 段含图片或公式，已略过非文字内容")
            yield section + f"第 {idx} 段", part.text
        else:
            for rownum, row in enumerate(part.rows, 1):
                yield (
                    section + f"表 {idx} 第 {rownum} 行",
                    " | ".join(c.text for c in row.cells),
                )


def _slides(buf, warnings):
    from pptx import Presentation

    slides = Presentation(buf).slides
    if len(slides) > 300:
        raise ValueError()
    for idx, slide in enumerate(slides, 1):
        page = f"第 {idx} 张幻灯片"
        if slide._element.get("show", "1").lower() in ("0", "false", "off"):
            warnings.append(page + "已隐藏，未导入")
            continue
        for i, shape in enumerate(
            sorted(slide.shapes, key=lambda s: (s.top or 0, s.left or 0)), 1
        ):
            loc = page + f" · 形状 {i}"
            if any(
                el.get("hidden", "0").lower() in ("1", "true", "on")
                for el in shape._element.iter()
            ):
                warnings.append(loc + "含隐藏内容，已略过")
                continue
            if shape.has_table:
                for j, row in enumerate(shape.table.rows, 1):
                    yield loc + f" · 第 {j} 行", " | ".join(c.text for c in row.cells)
            elif shape.has_text_frame:
                for j, p in enumerate(shape.text_frame.paragraphs, 1):
                    yield loc + f" · 第 {j} 段", p.text
            else:
                warnings.append(loc + "非文字内容未提取")


def _parts(raw, kind, warnings):
    buf = BytesIO(raw)
    if kind in ("txt", "md"):
        if raw.startswith((b"%PDF-", b"PK\x03\x04", b"MZ")):
            raise ValueError()
        yield "", raw.decode("utf-8-sig")
    elif kind == "pdf":
        from pypdf import PdfReader

        if not raw.startswith(b"%PDF-"):
            raise ValueError()
        pdf = PdfReader(buf)
        if pdf.is_encrypted or len(pdf.pages) > 300:
            raise ValueError()
        for n, page in enumerate(pdf.pages, 1):
            value = page.extract_text()
            if not value.strip():
                raise ValueError()
            yield f"第 {n} 页", value
    elif kind in ("docx", "pptx"):
        _check_package(buf, kind)
        yield from (_docx(buf, warnings) if kind == "docx" else _slides(buf, warnings))
    else:
        raise ValueError()


def _units(text):
    """Keep fenced code intact and start a new section at each Markdown heading."""
    heading, code, start = "", False, 0
    for m in re.finditer(r"(?m)^(?:[ \t]*[\x60~]{3,}.*|#{1,6} +.+|[ \t]*\n)", text):
        line = m.group().strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            code = not code
        elif not code:
            if text[start : m.start()].strip():
                yield start, m.start(), heading
            start = m.start()
            if line.startswith("#"):
                heading = line.lstrip("# ").strip()[:100]
            else:
                start = m.end()
    if text[start:].strip():
        yield start, len(text), heading


def split_text(text, base=0, location=""):
    pending = None

    def chunk(a, b, n, loc):
        return Chunk(text[a:b], loc, a + base, b + base, n)

    for i, (a, b, heading) in enumerate(_units(text), 1):
        tokens = offsets(text[a:b])
        if not tokens:
            continue
        loc = " · ".join(
            t
            for t in (location, heading, f"第 {i} 段" if not location or i > 1 else "")
            if t
        )
        if pending:
            left, right, count, old_loc, section = pending
            if section == heading and count < 256 and count + len(tokens) <= 384:
                pending = (left, b, count + len(tokens), old_loc, section)
                continue
            yield chunk(left, right, count, old_loc)
            pending = None
        if len(tokens) <= 384:
            pending = (a, b, len(tokens), loc, heading)
        else:
            for j in range(0, len(tokens), 224):
                window = tokens[j : j + 256]
                yield chunk(a + window[0][0], a + window[-1][1], len(window), loc)
                if j + 256 >= len(tokens):
                    break
    if pending:
        yield chunk(*pending[:4])


def parse(raw, kind, title):
    start = monotonic()
    if len(raw) > MAX_BYTES:
        raise ValueError()
    parts, warnings = [], []
    length = 0
    for location, value in _parts(raw, kind, warnings):
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        length += len(value) + 2
        if (
            length > 1_000_000
            or len(parts) > 5000
            or monotonic() - start > 45
            or "\0" in value
            or "\ufffd" in value
        ):
            raise ValueError()
        if value.strip():
            if SENSITIVE.search(value) or PERSONAL.search(value):
                raise UnsafeFile()
            parts.append((location, value))
    if not parts:
        raise ValueError()
    if SENSITIVE.search(title):
        raise UnsafeFile()
    chunks = []
    base = 0
    for location, value in parts:
        chunks.extend(split_text(value, base, location))
        if len(chunks) > 5000 or monotonic() - start > 90:
            raise ValueError()
        base += len(value) + 2
    if not chunks:
        raise ValueError()
    return (
        "\n\n".join(value for _, value in parts),
        chunks,
        "；".join(warnings[:12]) or None,
    )
