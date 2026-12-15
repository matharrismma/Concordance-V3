//! Signature verification, byte-for-byte the checks `docs/verify_receipt.py` makes:
//!   * COSE_Sign1 (CBOR tag 18), protected header alg = EdDSA (-8), Ed25519 over
//!     Sig_structure = ["Signature1", protected, b"", payload] (RFC 9052 §4.4); then the payload's SHA-256
//!     must equal the concordance claim set's `content_hash` (header label -70001) and, when the SCITT CWT
//!     Claims header (label 15, RFC 9597) is present, its `sub` (2).
//!   * ML-DSA-65 (FIPS 204, pure, empty context) over the canonical record bytes — `attest.pq`.
//!   * in-toto DSSE: Ed25519 over the PAE.

use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use base64::Engine;
use ciborium::value::Value as Cbor;
use ed25519_dalek::{Signature, VerifyingKey};
use sha2::{Digest, Sha256};

const ALG_EDDSA: i128 = -8;
const LABEL_CLAIMS: i128 = -70001;
const CWT_CLAIMS: i128 = 15;
const CWT_ISS: i128 = 1;
const CWT_SUB: i128 = 2;
const HDR_ALG: i128 = 1;
const HDR_KID: i128 = 4;

fn b64_std(s: &str) -> Result<Vec<u8>, String> {
    STANDARD.decode(s.trim()).map_err(|e| e.to_string())
}

/// base64url, padding optional (keys and ML-DSA signatures are stored unpadded, like verify_receipt's b64u_decode).
pub fn b64url(s: &str) -> Result<Vec<u8>, String> {
    URL_SAFE_NO_PAD
        .decode(s.trim().trim_end_matches('='))
        .map_err(|e| e.to_string())
}

fn sha256_hex(b: &[u8]) -> String {
    hex::encode(Sha256::digest(b))
}

fn head(s: &str) -> &str {
    &s[..16.min(s.len())]
}

fn ed_verify(pub_raw: &[u8], msg: &[u8], sig: &[u8]) -> Result<bool, String> {
    let pk: [u8; 32] = pub_raw
        .try_into()
        .map_err(|_| "public key is not 32 bytes".to_string())?;
    let vk = VerifyingKey::from_bytes(&pk).map_err(|e| e.to_string())?;
    let s = Signature::from_slice(sig).map_err(|e| e.to_string())?;
    Ok(vk.verify_strict(msg, &s).is_ok())
}

fn as_bytes(v: &Cbor) -> Result<Vec<u8>, String> {
    match v {
        Cbor::Bytes(b) => Ok(b.clone()),
        _ => Err("expected a CBOR byte string".into()),
    }
}

/// Look up an integer label in a CBOR map.
fn get(m: &[(Cbor, Cbor)], label: i128) -> Option<&Cbor> {
    m.iter()
        .find(|(k, _)| matches!(k, Cbor::Integer(i) if i128::from(*i) == label))
        .map(|(_, v)| v)
}

/// Look up a text key in a CBOR map.
fn get_text<'a>(m: &'a [(Cbor, Cbor)], key: &str) -> Option<&'a Cbor> {
    m.iter()
        .find(|(k, _)| matches!(k, Cbor::Text(t) if t == key))
        .map(|(_, v)| v)
}

fn text_of(v: Option<&Cbor>) -> Option<String> {
    match v {
        Some(Cbor::Text(t)) => Some(t.clone()),
        Some(Cbor::Bytes(b)) => Some(String::from_utf8_lossy(b).into_owned()),
        _ => None,
    }
}

/// What a COSE_Sign1 check found. `ok` is the verdict; `payload_hash` is set once the signature verified.
pub struct CoseOutcome {
    pub ok: bool,
    pub detail: String,
    pub payload_hash: Option<String>,
    /// The concordance claim set's content_hash (label -70001), when the signature verified.
    pub claimed_hash: Option<String>,
}

fn fail(detail: String) -> CoseOutcome {
    CoseOutcome {
        ok: false,
        detail,
        payload_hash: None,
        claimed_hash: None,
    }
}

/// Verify a COSE_Sign1 statement (standard base64) under an Ed25519 public key (base64url raw).
/// Err only for an input that cannot be parsed at all; a parsed statement that fails a check is Ok(ok=false).
pub fn verify_cose_sign1(cose_b64: &str, pubkey_b64url: &str) -> Result<CoseOutcome, String> {
    let raw = b64_std(cose_b64)?;
    let val: Cbor = ciborium::from_reader(&raw[..]).map_err(|e| format!("CBOR decode: {e}"))?;
    let arr = match val {
        Cbor::Tag(18, boxed) => match *boxed {
            Cbor::Array(a) => a,
            _ => return Ok(fail("COSE_Sign1 tag 18 does not wrap an array".into())),
        },
        _ => return Ok(fail("statement is not a COSE_Sign1 (CBOR tag 18)".into())),
    };
    if arr.len() != 4 {
        return Ok(fail(format!(
            "COSE_Sign1 array has {} elements, expected 4",
            arr.len()
        )));
    }
    let protected = as_bytes(&arr[0])?;
    let payload = as_bytes(&arr[2])?;
    let sig = as_bytes(&arr[3])?;

    let hdr: Cbor =
        ciborium::from_reader(&protected[..]).map_err(|e| format!("protected header CBOR: {e}"))?;
    let hdr = match hdr {
        Cbor::Map(m) => m,
        _ => return Ok(fail("protected header is not a CBOR map".into())),
    };
    match get(&hdr, HDR_ALG) {
        Some(Cbor::Integer(i)) if i128::from(*i) == ALG_EDDSA => {}
        other => return Ok(fail(format!("unexpected alg {other:?} (want EdDSA = -8)"))),
    }

    let sig_structure = Cbor::Array(vec![
        Cbor::Text("Signature1".to_string()),
        Cbor::Bytes(protected.clone()),
        Cbor::Bytes(Vec::new()),
        Cbor::Bytes(payload.clone()),
    ]);
    let mut tbs = Vec::new();
    ciborium::into_writer(&sig_structure, &mut tbs).map_err(|e| format!("CBOR encode: {e}"))?;

    let pk = b64url(pubkey_b64url)?;
    match ed_verify(&pk, &tbs, &sig) {
        Ok(true) => {}
        Ok(false) => {
            return Ok(fail(
                "EdDSA signature does NOT verify under the issuer key".into(),
            ))
        }
        Err(e) => return Ok(fail(format!("EdDSA signature does not verify ({e})"))),
    }

    let payload_hash = sha256_hex(&payload);
    let claims: &[(Cbor, Cbor)] = match get(&hdr, LABEL_CLAIMS) {
        Some(Cbor::Map(m)) => m,
        _ => &[],
    };
    let claimed = text_of(get_text(claims, "content_hash"));
    if claimed.as_deref() != Some(payload_hash.as_str()) {
        return Ok(CoseOutcome {
            ok: false,
            detail: format!(
                "payload hashes to {}… but header claims {}…",
                head(&payload_hash),
                head(claimed.as_deref().unwrap_or("None"))
            ),
            payload_hash: Some(payload_hash),
            claimed_hash: claimed,
        });
    }
    // SCITT CWT Claims header (RFC 9597), when present: the subject must be this content_hash.
    let cwt: &[(Cbor, Cbor)] = match get(&hdr, CWT_CLAIMS) {
        Some(Cbor::Map(m)) => m,
        _ => &[],
    };
    let mut scitt = String::new();
    if !cwt.is_empty() {
        let sub = text_of(get(cwt, CWT_SUB));
        if sub.as_deref() != Some(payload_hash.as_str()) {
            return Ok(CoseOutcome {
                ok: false,
                detail: format!(
                    "CWT sub {}… does not match the payload hash {}…",
                    head(sub.as_deref().unwrap_or("None")),
                    head(&payload_hash)
                ),
                payload_hash: Some(payload_hash),
                claimed_hash: claimed,
            });
        }
        scitt = format!(
            "; SCITT sub ok, iss {}",
            text_of(get(cwt, CWT_ISS)).unwrap_or_else(|| "None".into())
        );
    }
    let kid = text_of(get(&hdr, HDR_KID)).unwrap_or_default();
    Ok(CoseOutcome {
        ok: true,
        detail: format!(
            "EdDSA ok; kid {kid}; payload sha256 = {}…{scitt}",
            head(&payload_hash)
        ),
        payload_hash: Some(payload_hash),
        claimed_hash: claimed,
    })
}

/// Verify an ML-DSA-65 signature (pure FIPS 204, empty context — what Python `cryptography`'s
/// `MLDSA65PublicKey.verify(sig, msg)` checks) over `message`. Key and signature are base64url raw.
pub fn verify_mldsa65(
    message: &[u8],
    sig_b64url: &str,
    pubkey_b64url: &str,
) -> Result<bool, String> {
    use ml_dsa::{EncodedVerifyingKey, MlDsa65, Signature as PqSig, VerifyingKey as PqKey};
    let pk_raw = b64url(pubkey_b64url)?;
    let enc = EncodedVerifyingKey::<MlDsa65>::try_from(&pk_raw[..]).map_err(|_| {
        format!(
            "ML-DSA-65 public key is {} bytes, expected 1952",
            pk_raw.len()
        )
    })?;
    let vk = PqKey::<MlDsa65>::decode(&enc);
    let sig_raw = b64url(sig_b64url)?;
    let sig = PqSig::<MlDsa65>::try_from(&sig_raw[..]).map_err(|_| {
        format!(
            "ML-DSA-65 signature is malformed ({} bytes, expected 3309)",
            sig_raw.len()
        )
    })?;
    Ok(vk.verify_with_context(message, &[], &sig))
}

/// Verify an in-toto DSSE signature: Ed25519 over PAE(payloadType, base64-decoded payload).
/// PAE = "DSSEv1" SP len(type) SP type SP len(body) SP body (the DSSE pre-authentication encoding).
pub fn verify_dsse(
    payload_type: &str,
    payload_b64: &str,
    sig_b64: &str,
    pubkey_b64url: &str,
) -> Result<bool, String> {
    let payload = b64_std(payload_b64)?;
    let mut pae: Vec<u8> = Vec::new();
    pae.extend_from_slice(b"DSSEv1 ");
    pae.extend_from_slice(payload_type.len().to_string().as_bytes());
    pae.push(b' ');
    pae.extend_from_slice(payload_type.as_bytes());
    pae.push(b' ');
    pae.extend_from_slice(payload.len().to_string().as_bytes());
    pae.push(b' ');
    pae.extend_from_slice(&payload);
    let pk = b64url(pubkey_b64url)?;
    let sig = b64_std(sig_b64)?;
    ed_verify(&pk, &pae, &sig)
}
