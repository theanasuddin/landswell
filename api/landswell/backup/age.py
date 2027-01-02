"""Locking a file with a password, in the format of age (https://age-encryption.org/v1).

Other people's tools know this format, so a copy opens with `age -d` as well, when there's nothing
left of Landswell but the copy and the password. Only the part of it for passwords is here.
"""

import base64
import hashlib
import hmac
import os
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_VERSION = b"age-encryption.org/v1"
_LABEL = b"age-encryption.org/v1/scrypt"
# Trying one password takes 128 MB and about half a second. That's what slows down guessing.
_WORK = 17
# A file could ask for more work than we'd ever want to do.
_MOST_WORK = 20
_CHUNK, _TAG = 64 * 1024, 16
_SALT = _FILE_KEY = _NONCE = 16

_HEADER = re.compile(
    rb"\A(?P<signed>age-encryption\.org/v1\n"
    rb"-> scrypt (?P<salt>[A-Za-z0-9+/]{22}) (?P<work>[1-9][0-9]?)\n"
    rb"(?P<key>[A-Za-z0-9+/]{43})\n"
    rb"---) (?P<mac>[A-Za-z0-9+/]{43})\n"
)


class CannotOpen(Exception):
    """It's another password, or the file isn't what we locked."""


def lock(data: bytes, password: str) -> bytes:
    file_key, salt, nonce = os.urandom(_FILE_KEY), os.urandom(_SALT), os.urandom(_NONCE)
    wrapped = ChaCha20Poly1305(_from_password(password, salt, _WORK)).encrypt(
        bytes(12), file_key, None
    )
    signed = b"\n".join(
        (_VERSION, b"-> scrypt %s %d" % (_base64(salt), _WORK), _base64(wrapped), b"---")
    )
    parts = [signed, b" ", _base64(_mac(file_key, signed)), b"\n", nonce]
    cipher = ChaCha20Poly1305(_derived(file_key, b"payload", nonce))
    starts = range(0, max(len(data), 1), _CHUNK)
    for number, start in enumerate(starts):
        chunk = data[start : start + _CHUNK]
        parts.append(cipher.encrypt(_counter(number, last=number == len(starts) - 1), chunk, None))
    return b"".join(parts)


def unlock(locked: bytes, password: str) -> bytes:
    """Raises CannotOpen."""
    header = _HEADER.match(locked)
    if header is None or int(header["work"]) > _MOST_WORK:
        raise CannotOpen("This isn't a file that was locked with a password.")
    wrapping = _from_password(password, _bytes(header["salt"]), int(header["work"]))
    try:
        file_key = ChaCha20Poly1305(wrapping).decrypt(bytes(12), _bytes(header["key"]), None)
    except InvalidTag as exc:
        raise CannotOpen("It was locked with another password.") from exc
    if not hmac.compare_digest(_mac(file_key, header["signed"]), _bytes(header["mac"])):
        raise CannotOpen("Its beginning was changed.")
    rest = locked[header.end() :]
    nonce, body = rest[:_NONCE], rest[_NONCE:]
    cipher = ChaCha20Poly1305(_derived(file_key, b"payload", nonce))
    starts = range(0, max(len(body), 1), _CHUNK + _TAG)
    try:
        return b"".join(
            cipher.decrypt(
                _counter(number, last=number == len(starts) - 1),
                body[start : start + _CHUNK + _TAG],
                None,
            )
            for number, start in enumerate(starts)
        )
    except InvalidTag as exc:
        raise CannotOpen("Part of it is missing or was changed.") from exc


def _from_password(password: str, salt: bytes, work: int) -> bytes:
    return Scrypt(salt=_LABEL + salt, length=32, n=2**work, r=8, p=1).derive(password.encode())


def _derived(file_key: bytes, what_for: bytes, salt: bytes | None = None) -> bytes:
    return HKDF(SHA256(), length=32, salt=salt, info=what_for).derive(file_key)


def _mac(file_key: bytes, signed: bytes) -> bytes:
    return hmac.new(_derived(file_key, b"header"), signed, hashlib.sha256).digest()


def _counter(number: int, *, last: bool) -> bytes:
    return number.to_bytes(11, "big") + bytes([last])


def _base64(data: bytes) -> bytes:
    return base64.b64encode(data).rstrip(b"=")


def _bytes(text: bytes) -> bytes:
    return base64.b64decode(text + b"=" * (-len(text) % 4))
