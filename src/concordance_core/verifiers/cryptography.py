"""Cryptography verifier (information/encoding grid axis — sibling to
genetics and computer_science).

Per Matt 2026-05-02: "they form a grid. Genetics, cryptology, computer
science." All three live on the encoding/transmission/integrity axis;
this verifier wraps Python stdlib hashlib / hmac / base64 / binascii to
expose that axis to the engine.

All checks use stdlib primitives only — no external dependency. NIST /
public-domain hash strength classifications.

Checks performed:

  * cryptography.hash_match
      Claimed message digest matches the recomputed digest for a given
      algorithm (sha256/sha512/sha1/md5/sha3_256, etc.).
  * cryptography.hash_strength
      Algorithm classified per NIST guidance: md5 / sha1 = broken;
      sha224 / sha256 / sha384 / sha512 / sha3_* / blake2 = strong.
      Claim ('strong'/'weak'/'broken') matches.
  * cryptography.hmac_match
      HMAC(key, data, algo) matches the claimed tag.
  * cryptography.encoding_roundtrip
      base64 or hex decoding of the encoded form yields the claimed
      plaintext bytes (or string, when decoded as utf-8).
  * cryptography.key_strength
      Symmetric key length in {128, 192, 256} for AES; or asymmetric
      RSA modulus length >= 2048 bits per NIST current guidance. Claim
      ('strong'/'weak') matches. The verdict is dated: it names the
      years it holds for, and `as_of` judges one year, where the claim
      may also be NIST's own word (acceptable, deprecated, disallowed).

CRYPTO_VERIFY packet shape (any subset of fields):
    {
      "hash_algorithm": "sha256",
      "data": "hello world",
      "claimed_hash_hex": "b94d27b9...",

      "hash_strength_algorithm": "md5",
      "claimed_hash_strength": "broken",

      "hmac_algorithm": "sha256",
      "hmac_key": "secret",
      "hmac_data": "hello",
      "claimed_hmac_hex": "...",

      "encoded": "aGVsbG8=",
      "encoded_form": "base64",         # base64 | hex
      "claimed_decoded": "hello",       # accept str (utf-8) or hex bytes

      "cipher": "AES",                  # AES | RSA
      "key_bits": 256,
      "claimed_key_strength": "strong",
      "as_of": 2031,                    # optional: a year, "YYYY" or "YYYY-MM-DD"
    }
"""
from __future__ import annotations
import base64
import binascii
import hashlib
import hmac
import re
from datetime import date as _date
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error
from .base import dispatch  # declarative run() driver
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)


# NIST hash classification (informal — based on current public guidance).
# md5 / sha1 are deprecated for security use; treated as broken.
_HASH_STRENGTH = {
    "md5": "broken",
    "sha1": "broken",
    "sha224": "strong",
    "sha256": "strong",
    "sha384": "strong",
    "sha512": "strong",
    "sha3_224": "strong",
    "sha3_256": "strong",
    "sha3_384": "strong",
    "sha3_512": "strong",
    "blake2b": "strong",
    "blake2s": "strong",
}


_AES_VALID_KEY_BITS = {128, 192, 256}
_RSA_MIN_BITS_NIST = 2048

# A KEY'S STRENGTH HAS A DATE (2026-12-13). The same RSA modulus is acceptable in one year and disallowed in another,
# so a key-strength verdict names the years it holds for, and `as_of` judges one year. NIST's schedule, as held here:
#   RSA, modulus < 2048 bits (< 112 bits of security): disallowed after 2013 (SP 800-131A, January 2011; Rev. 2,
#       March 2019: "disallowed if len(n) < 2048").
#   RSA, modulus >= 2048 bits (>= 112 bits): deprecated after 2030 and disallowed after 2035 (NIST IR 8547, October
#       2026, Table 2 for signatures and Table 4 for key establishment; it replaces SP 800-57's projected 2031 end of
#       112-bit public keys).
#   AES-128, -192, -256: no transition (IR 8547 Table 6).
# The schedule held begins in 2014, the first year after the 1024-bit transition; a year before it is not decided.
_SCHEDULE_FROM = 2014
_RSA_ACCEPTABLE_THROUGH = 2030
_RSA_DEPRECATED_THROUGH = 2035
_NIST_STATUS = ("acceptable", "deprecated", "disallowed")


def _key_schedule(cipher: str, bits: int) -> tuple:
    """(the source of this key's schedule, the schedule in words)."""
    if cipher == "AES":
        return "NIST IR 8547 (October 2026), Table 6", "acceptable, with no transition"
    if bits < _RSA_MIN_BITS_NIST:
        return ("NIST SP 800-131A (January 2011; Rev. 2, March 2019)",
                f"disallowed after {_SCHEDULE_FROM - 1}")
    return ("NIST IR 8547 (October 2026), Tables 2 and 4",
            f"acceptable through {_RSA_ACCEPTABLE_THROUGH}, deprecated after {_RSA_ACCEPTABLE_THROUGH} and "
            f"disallowed after {_RSA_DEPRECATED_THROUGH}")


def _key_periods(cipher: str, bits: int) -> List[Dict[str, Any]]:
    """The years each NIST status holds for this key, from the first year of the schedule held (None: no end)."""
    if cipher == "RSA" and bits >= _RSA_MIN_BITS_NIST:
        return [{"from": _SCHEDULE_FROM, "through": _RSA_ACCEPTABLE_THROUGH, "status": "acceptable"},
                {"from": _RSA_ACCEPTABLE_THROUGH + 1, "through": _RSA_DEPRECATED_THROUGH, "status": "deprecated"},
                {"from": _RSA_DEPRECATED_THROUGH + 1, "through": None, "status": "disallowed"}]
    return [{"from": _SCHEDULE_FROM, "through": None, "status": "disallowed" if cipher == "RSA" else "acceptable"}]


def _key_status(periods: List[Dict[str, Any]], year: int) -> str:
    for p in periods:
        if p["from"] <= year and (p["through"] is None or year <= p["through"]):
            return p["status"]
    raise ValueError(f"{year} is before the schedule held")   # the caller refuses such a year first


def _as_of_year(value: Any) -> int:
    """`as_of` as a year: an integer, or text "YYYY" or "YYYY-MM-DD" (a real date)."""
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"\d{4}", text):
            return _exact_integer(text, "as_of")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return _date.fromisoformat(text).year       # raises ValueError on a day that is no day
        raise ValueError(f"as_of must be a year or a date YYYY-MM-DD, got {value!r}")
    return _exact_integer(value, "as_of")


def _data_to_bytes(data: Any) -> bytes:
    """Coerce str or bytes to bytes (utf-8)."""
    if isinstance(data, bytes):
        return data
    return str(data).encode("utf-8")


def verify_hash_match(spec: Dict[str, Any]) -> VerifierResult:
    """Recompute a digest and compare to the claim."""
    name = "cryptography.hash_match"
    algo = (spec.get("hash_algorithm") or "").lower().strip()
    data = spec.get("data")
    claimed = spec.get("claimed_hash_hex")
    if not algo or data is None or claimed is None:
        return na(name)
    if algo not in hashlib.algorithms_available:
        return error(name, f"unknown hash algorithm {algo!r}")
    try:
        h = hashlib.new(algo)
        h.update(_data_to_bytes(data))
        actual = h.hexdigest().lower()
    except Exception as e:
        return error(name, f"hash failure: {type(e).__name__}: {e}")
    claim_norm = str(claimed).lower().strip().replace(" ", "")
    # Constant-time compare to avoid timing-side-channel even though we're
    # in test mode — habit matters.
    if hmac.compare_digest(actual, claim_norm):
        return confirm(name,
                       f"{algo}({data!r}) = {actual} (matches claim)",
                       {"algorithm": algo, "actual": actual})
    return mismatch(name,
                    f"{algo}({data!r}) = {actual}, claimed {claim_norm}",
                    {"algorithm": algo, "actual": actual, "claimed": claim_norm})


def verify_hash_strength(spec: Dict[str, Any]) -> VerifierResult:
    """Algorithm strength (broken/weak/strong) matches claim."""
    name = "cryptography.hash_strength"
    algo = (spec.get("hash_strength_algorithm") or "").lower().strip()
    claim = (spec.get("claimed_hash_strength") or "").lower().strip()
    if not algo or not claim:
        return na(name)
    if algo not in _HASH_STRENGTH:
        return na(name, f"no NIST classification for {algo!r}")
    actual = _HASH_STRENGTH[algo]
    data = {"algorithm": algo, "actual": actual, "claimed": claim}
    if claim == actual:
        return confirm(name, f"{algo} is {actual} (matches claim)", data)
    return mismatch(name,
                    f"{algo} is {actual} per NIST guidance, claimed {claim}",
                    data)


def verify_hmac_match(spec: Dict[str, Any]) -> VerifierResult:
    """HMAC of (key, data, algo) matches the claimed tag."""
    name = "cryptography.hmac_match"
    algo = (spec.get("hmac_algorithm") or "").lower().strip()
    key = spec.get("hmac_key")
    data = spec.get("hmac_data")
    claimed = spec.get("claimed_hmac_hex")
    if not algo or key is None or data is None or claimed is None:
        return na(name)
    if algo not in hashlib.algorithms_available:
        return error(name, f"unknown hash algorithm {algo!r}")
    try:
        actual = hmac.new(_data_to_bytes(key), _data_to_bytes(data), algo).hexdigest().lower()
    except Exception as e:
        return error(name, f"hmac failure: {type(e).__name__}: {e}")
    claim_norm = str(claimed).lower().strip().replace(" ", "")
    if hmac.compare_digest(actual, claim_norm):
        return confirm(name,
                       f"hmac-{algo} matches claim",
                       {"algorithm": algo, "actual": actual})
    return mismatch(name,
                    f"hmac-{algo} = {actual}, claimed {claim_norm}",
                    {"algorithm": algo, "actual": actual, "claimed": claim_norm})


def verify_encoding_roundtrip(spec: Dict[str, Any]) -> VerifierResult:
    """Decoded(encoded) yields the claimed plaintext."""
    name = "cryptography.encoding_roundtrip"
    encoded = spec.get("encoded")
    form = (spec.get("encoded_form") or "").lower().strip()
    claimed = spec.get("claimed_decoded")
    if encoded is None or not form or claimed is None:
        return na(name)
    try:
        if form == "base64":
            actual_bytes = base64.b64decode(encoded, validate=True)
        elif form == "hex":
            actual_bytes = binascii.unhexlify(str(encoded))
        else:
            return error(name, f"unknown encoded_form {form!r}; expected base64 or hex")
    except (binascii.Error, ValueError) as e:
        return error(name, f"decode failure: {type(e).__name__}: {e}")
    # Allow comparison against str (utf-8 decode) or hex.
    try:
        actual_str = actual_bytes.decode("utf-8")
    except UnicodeDecodeError:
        actual_str = None
    claim_str = str(claimed)
    matched = (actual_str == claim_str) or (actual_bytes.hex() == claim_str.lower())
    data = {"form": form, "encoded": encoded,
            "decoded_bytes_hex": actual_bytes.hex(),
            "decoded_str": actual_str, "claimed": claim_str}
    if matched:
        return confirm(name,
                       f"{form} round-trip yields {actual_str!r} (matches claim)",
                       data)
    return mismatch(name,
                    f"{form} decode = {actual_str!r} (or hex {actual_bytes.hex()}), "
                    f"claimed {claim_str!r}",
                    data)


def verify_key_strength(spec: Dict[str, Any]) -> VerifierResult:
    """Cipher key length within standard ranges."""
    name = "cryptography.key_strength"
    cipher = (spec.get("cipher") or "").upper().strip()
    bits = spec.get("key_bits")
    claim = (spec.get("claimed_key_strength") or "").lower().strip()
    if not cipher or bits is None or not claim:
        return na(name)
    try:                                   # an input (THE RULE)
        b = _exact_integer(bits, "key_bits")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if b <= 0:
        return error(name, f"key_bits must be positive, got {b}")
    if cipher == "AES":
        actual = "strong" if b in _AES_VALID_KEY_BITS else "weak"
    elif cipher == "RSA":
        actual = "strong" if b >= _RSA_MIN_BITS_NIST else "weak"
    else:
        return na(name, f"no strength classification for cipher {cipher!r}")
    periods = _key_periods(cipher, b)
    source, schedule = _key_schedule(cipher, b)
    aes_size = cipher != "AES" or b in _AES_VALID_KEY_BITS
    if spec.get("as_of") is None:
        if claim in _NIST_STATUS:
            return na(name, f"a key's NIST status depends on the year: give as_of (a year or YYYY-MM-DD) to judge "
                            f"{cipher}-{b} {claim}")
        data = {"cipher": cipher, "key_bits": b, "actual": actual, "claimed": claim}
        dated = ""
        if aes_size:                                  # an AES size that is none of FIPS 197's has no schedule
            # the years this verdict holds for, so that a seal of it says when it goes stale
            holds_through = periods[0]["through"] if actual == "strong" else None
            data.update(periods=periods, holds_through=holds_through, source=source)
            dated = f"; {cipher}-{b} is {schedule} ({source})"
            if holds_through is not None:
                dated += "; give as_of to judge a year"
        if claim == actual:
            return confirm(name,
                           f"{cipher}-{b} is {actual} (matches claim){dated}",
                           data)
        return mismatch(name,
                        f"{cipher}-{b} is {actual}, claimed {claim}{dated}",
                        data)
    try:                                   # an input (THE RULE), a year or a date
        year = _as_of_year(spec.get("as_of"))
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if year < _SCHEDULE_FROM:
        return na(name, f"the NIST schedule held here begins in {_SCHEDULE_FROM}; {year} is before it")
    if not aes_size:
        return error(name, f"AES keys are 128, 192 or 256 bits (FIPS 197), not {b}")
    status = _key_status(periods, year)
    data = {"cipher": cipher, "key_bits": b, "as_of": year, "status": status, "claimed": claim,
            "periods": periods, "source": source}
    if claim in _NIST_STATUS:
        held = claim == status
    elif claim in ("strong", "weak"):
        if status == "deprecated":            # usable with some security risk: NIST's word, neither of these
            return na(name, f"{cipher}-{b} is deprecated in {year}, usable with some security risk ({source}), "
                            f"so neither strong nor weak: claim it as deprecated")
        held = claim == ("strong" if status == "acceptable" else "weak")
    else:
        held = False
    if held:
        return confirm(name, f"{cipher}-{b} is {status} in {year} (matches claim); {source}", data)
    return mismatch(name, f"{cipher}-{b} is {status} in {year}, claimed {claim}; {source}", data)


_RULES = [
    (lambda cv: ("claimed_hash_hex" in cv), verify_hash_match),
    (lambda cv: ("claimed_hash_strength" in cv), verify_hash_strength),
    (lambda cv: ("claimed_hmac_hex" in cv), verify_hmac_match),
    (lambda cv: ("claimed_decoded" in cv), verify_encoding_roundtrip),
    (lambda cv: ("claimed_key_strength" in cv), verify_key_strength),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'CRYPTO_VERIFY', _RULES, domain='cryptography', none_reason='no CRYPTO_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "password", "passphrase", "encryption", "encrypt", "brute force", "cipher", "key length", "entropy bits",
)
