"""AES and 3DES from the OpenSSL that Python itself was built with, for a remote proxy.

The proxy is one file that needs nothing installed (ADR #512), and the standard library has no
cipher. It has OpenSSL, though: `ssl` cannot work without it. SNMPv3's privacy uses that same
library through `ctypes`, so no cipher is written here and nothing is added to the customer's host.
Where OpenSSL cannot be reached this way, :class:`NoCipherError` says so and nothing is sent.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
from functools import lru_cache
from typing import Any

__all__ = ["NoCipherError", "cipher"]

_NAMES = {
    ("aes-cfb", 16): "EVP_aes_128_cfb128",
    ("aes-cfb", 24): "EVP_aes_192_cfb128",
    ("aes-cfb", 32): "EVP_aes_256_cfb128",
    ("3des-cbc", 24): "EVP_des_ede3_cbc",
}


class NoCipherError(Exception):
    """This Python gives no way to its OpenSSL, or that OpenSSL refused."""


def _candidates() -> list[str]:
    import _ssl

    # The extension module first: the library it is linked to is found through it.
    found = [getattr(_ssl, "__file__", None), ctypes.util.find_library("crypto")]
    if sys.platform == "win32":
        found += ["libcrypto-3-x64.dll", "libcrypto-3.dll"]
    return [name for name in found if name]


@lru_cache(maxsize=1)
def _library() -> Any:
    for name in _candidates():
        try:
            library = ctypes.CDLL(name)
            for function, answer, takes in (
                ("EVP_CIPHER_CTX_new", ctypes.c_void_p, []),
                ("EVP_CIPHER_CTX_free", None, [ctypes.c_void_p]),
                (
                    "EVP_CipherInit_ex",
                    ctypes.c_int,
                    [ctypes.c_void_p] * 3 + [ctypes.c_char_p] * 2 + [ctypes.c_int],
                ),
                ("EVP_CIPHER_CTX_set_padding", ctypes.c_int, [ctypes.c_void_p, ctypes.c_int]),
                (
                    "EVP_CipherUpdate",
                    ctypes.c_int,
                    [
                        ctypes.c_void_p,
                        ctypes.c_char_p,
                        ctypes.POINTER(ctypes.c_int),
                        ctypes.c_char_p,
                        ctypes.c_int,
                    ],
                ),
                *((known, ctypes.c_void_p, []) for known in _NAMES.values()),
            ):
                entry = getattr(library, function)
                entry.restype, entry.argtypes = answer, takes
            return library
        except (OSError, AttributeError) as exc:
            tried = exc  # noqa: F841 - the next one may do
    raise NoCipherError("this Python gives no access to OpenSSL, which SNMPv3 privacy needs")


def cipher(name: str, key: bytes, iv: bytes, data: bytes, encrypt: bool) -> bytes:
    """`usmcore.Cipher`: ``data`` ciphered or deciphered, the same length as it came."""
    library = _library()
    context = library.EVP_CIPHER_CTX_new()
    if not context:
        raise NoCipherError("OpenSSL gave no cipher context")
    try:
        kind = getattr(library, _NAMES[name, len(key)])()
        out = ctypes.create_string_buffer(len(data) + 32)
        written = ctypes.c_int(0)
        done = (
            library.EVP_CipherInit_ex(context, kind, None, key, iv, int(encrypt))
            and library.EVP_CIPHER_CTX_set_padding(context, 0)
            and library.EVP_CipherUpdate(context, out, ctypes.byref(written), data, len(data))
        )
        if not done or written.value != len(data):
            raise NoCipherError(f"OpenSSL refused {name}")
        return out.raw[: written.value]
    finally:
        library.EVP_CIPHER_CTX_free(context)
