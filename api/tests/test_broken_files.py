"""Files that got damaged on their way, or were made to do damage.

Whoever adds one hears what's wrong with it in our own words, and nobody waits for long.
"""

import io
import random
import re
import time
import uuid
import zipfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

import httpx
import pypdfium2 as pdfium
import pytest
import respx
from fastapi import FastAPI
from PIL import Image

from landswell.ads.files import UnknownKind, open_files
from landswell.attachments.pages import from_photos, lighter, look_through, picture
from landswell.documents.extract import UnreadableFile, extract
from landswell.documents.parts import parts_of_pdf
from tests.conftest import TokenFactory, auth
from tests.files_helpers import photo_of

type Read = Callable[[bytes], Any]

FILES = Path(__file__).parent / "fixtures"
CV = (FILES / "cv/two_columns.pdf").read_bytes()
WORD = (FILES / "cv/word_tables.docx").read_bytes()
AD = (FILES / "ads/printed.pdf").read_bytes()
PHOTO = photo_of(CV, turned=True)
PAGE = (
    b"<!doctype html><html><head><title>Sailor</title></head><body><h1>Sailor</h1>"
    + b"<p>We sail boats between the islands, and we need you.</p>" * 10
)
EMAIL = (
    b"From: boats@example.com\nSubject: A job\nMIME-Version: 1.0\n"
    b"Content-Type: multipart/alternative; boundary=xx\n\n--xx\n"
    b"Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: quoted-printable\n\n"
    + b"We sail boats =C3=A4 and we need you.\n"
    * 10
    + b"--xx\nContent-Type: text/html; charset=iso-8859-1\nContent-Transfer-Encoding: base64\n\n"
    b"PGgxPlNhaWxvcjwvaDE+\n--xx--\n"
)


def as_photos(data: bytes) -> bytes:
    return from_photos([data])


def as_an_ad(data: bytes) -> Any:
    return open_files([data])


def as_a_certificate(data: bytes) -> None:
    look_through(data)
    picture(data, 0, 300)
    lighter(data)


def damaged(data: bytes, chance: random.Random) -> bytes:
    """With some of its bytes changed, lost, doubled, moved or emptied."""
    changed = bytearray(data)
    for _ in range(chance.choice((1, 2, 5, 20, 100))):
        at, size = chance.randrange(len(changed)), chance.choice((1, 4, 32, 400))
        match chance.randrange(5):
            case 0:
                changed[at] = chance.randrange(256)
            case 1 if len(changed) > 1000:
                del changed[at : at + size]
            case 2:
                changed[at:at] = changed[at : at + size]
            case 3:
                changed[at : at + size] = bytes(size)
            case _:
                changed[at : at + 4] = chance.choice((b"\xff\xff\xff\xff", b"9999", b"-1 0"))
    return bytes(changed[: chance.randrange(len(changed))] if chance.random() < 0.1 else changed)


def damaged_inside(data: bytes, chance: random.Random) -> bytes:
    """A Word file is a folder of files. This one still opens, and one of them is damaged."""
    file = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(file, "w") as after:
        which = chance.choice(before.namelist())
        for name in before.namelist():
            part = before.read(name)
            after.writestr(name, damaged(part, chance) if name == which and part else part)
    return file.getvalue()


@pytest.mark.parametrize(
    ("read", "data", "how"),
    [
        (extract, CV, damaged),
        (extract, WORD, damaged),
        (extract, WORD, damaged_inside),
        (as_a_certificate, CV, damaged),
        (as_photos, PHOTO, damaged),
        (as_an_ad, AD, damaged),
        (as_an_ad, WORD, damaged_inside),
        (as_an_ad, PAGE, damaged),
        (as_an_ad, EMAIL, damaged),
    ],
)
@pytest.mark.filterwarnings("ignore::UserWarning:PIL")
def test_a_damaged_file_gets_read_or_refused(
    read: Read, data: bytes, how: Callable[[bytes, random.Random], bytes]
) -> None:
    for number in range(25):
        chance = random.Random(f"{read.__name__} {number}")  # noqa: S311
        try:
            with suppress(UnreadableFile, UnknownKind):
                read(how(data, chance))
        except Exception as exc:
            pytest.fail(f"Number {number}: {exc!r}")


def test_words_that_stand_nowhere() -> None:
    """Made from two very large numbers, as they come from damaged files."""
    large = b"1e38 0 0 1e38 1e38 1e38 cm "
    drawn = b"BT /F 12 Tf 72 700 Td (We sail boats) Tj ET " + large * 3
    drawn += b"BT /F 12 Tf 72 680 Td (Nowhere) Tj ET"
    pdf = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        b"/Resources<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj\n"
        b"4 0 obj<</Length " + str(len(drawn)).encode() + b">>stream\n" + drawn + b"\nendstream "
        b"endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
    )
    assert [part.text for part in parts_of_pdf(pdf).parts] == ["We sail boats"]


WORDS = (
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
)
BOAT = "<w:p><w:r><w:t>boat</w:t></w:r></w:p>"


def word_with(body: str, *, parts: int = 0) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as folder:
        folder.writestr("word/document.xml", body)
        for number in range(parts):
            folder.writestr(f"word/{number}", "")
    return file.getvalue()


def pdf_of(pages: int, *size: float) -> bytes:
    file = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        for _ in range(pages):
            document.new_page(*size)
        document.save(file)
    return file.getvalue()


def drawing(wide: int, high: int) -> bytes:
    file = io.BytesIO()
    Image.new("1", (wide, high)).save(file, "PNG")
    return file.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(word_with(f"{WORDS}{'a' * 60_000_000}"), id="60 MB in a small Word file"),
        pytest.param(
            word_with(
                f'<!DOCTYPE a [<!ENTITY a "boat"><!ENTITY b "{"&a;" * 50}">]>{WORDS}'
                f"<w:p><w:r><w:t>{'&b;' * 50}</w:t></w:r></w:p></w:body></w:document>"
            ),
            id="words made of words",
        ),
        pytest.param(word_with(WORDS + "<w:p>" * 100_000), id="paragraphs in paragraphs"),
        pytest.param(word_with(WORDS + BOAT * 20_000, parts=5_000), id="5,000 parts"),
        pytest.param(pdf_of(2_000, 595, 842), id="2,000 pages"),
        pytest.param(pdf_of(1, 14_400, 14_400), id="a page of five metres"),
        pytest.param(pdf_of(1, 14_400, 1), id="a page like a thread"),
        pytest.param(drawing(20_000, 20_000), id="a picture of 400 megapixels"),
        pytest.param(drawing(1, 60_000), id="a picture like a thread"),
        pytest.param(b"<!doctype html><body>" + b"<div>" * 200_000 + b"boat", id="200,000 boxes"),
        pytest.param(b"<!doctype html><body><p>" + b"a" * 4_000_000, id="one endless word"),
        pytest.param(b"We sail boats and we need you.\n" * 130_000, id="4 MB of text"),
        pytest.param(
            b"From: a@example.com\nContent-Type: multipart/mixed; boundary=a\n\n"
            + b"--a\nContent-Type: multipart/mixed; boundary=a\n\n" * 20_000,
            id="emails in emails",
        ),
        pytest.param(b"A: b\n" * 700_000, id="an email of headers"),
        pytest.param(b"%PDF-", id="only the beginning"),
        pytest.param(b"", id="nothing"),
    ],
)
def test_nobody_waits_for_a_huge_file(data: bytes) -> None:
    for read in (extract, as_a_certificate, as_photos, as_an_ad):
        began = time.perf_counter()
        with suppress(UnreadableFile, UnknownKind):
            read(data)
        assert time.perf_counter() - began < 10, read.__name__


STRANGE_NAMES = (
    b"../../etc/passwd",
    b"cv\0.pdf",
    "\u202efdp.vc".encode(),
    b"cv\xff\xfe.pdf",
    b"cv\\r\\nX-Mine: yes.pdf",
    b"\xf0\x9f\x9a\xa2" * 300,
    b"a" * 5_000,
    b"",
)


@pytest.mark.db
@pytest.mark.usefixtures("db")
@pytest.mark.parametrize("name", STRANGE_NAMES)
async def test_strange_names_of_files(app: FastAPI, make_token: TokenFactory, name: bytes) -> None:
    headers = {
        **auth(make_token(user_id=uuid.uuid4())),
        "Content-Type": "multipart/form-data; boundary=here",
    }
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    with respx.mock(assert_all_called=False) as net:
        net.route(host="test").pass_through()
        net.route(path__startswith="/storage/").respond(200, json={})
        net.route().respond(503)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for path, field in [
                ("/documents", b"file"), ("/attachments", b"files"), ("/jobs/look/files", b"files"),
                ("/writing/samples/file", b"file"),
            ]:  # fmt: skip
                body = (
                    b'--here\r\nContent-Disposition: form-data; name="' + field + b'"; filename="'
                    + name + b'"\r\n\r\n' + CV + b"\r\n--here--\r\n"
                )  # fmt: skip
                response = await client.post(path, headers=headers, content=body)
                assert response.status_code in {200, 400}, (path, response.text)
                # The name came along without its folders and without what nobody sees.
                assert not re.search(r"etc/passwd|\\u0000|\\ufffd|\u202e", response.text), path
