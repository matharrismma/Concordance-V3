//! Conformance against the repo's golden receipt (`tests/fixtures/receipt_golden.json`, minted by
//! `tools/mint_golden_receipt.py`) — the same file `tests/test_receipt_conformance.py` pins for the Python
//! reference verifier. The genuine receipt must VERIFY; every tamper below must come out BROKEN (or
//! INCOMPLETE where nothing is provably wrong), the same verdicts `docs/verify_receipt.py` gives.
//!
//! Forged statements are signed here with fixed test keys, so each case isolates one check: the signature
//! itself verifies, and only the rule under test can reject it.

use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use base64::Engine;
use ciborium::value::{Integer, Value as Cbor};
use concordance_verify::{verify_receipt, verify_receipt_with, Options, Report, Status};
use ed25519_dalek::{Signer, SigningKey};
use serde_json::Value;

fn golden() -> Value {
    let p = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../tests/fixtures/receipt_golden.json"
    );
    serde_json::from_str(&std::fs::read_to_string(p).expect("read golden")).expect("parse golden")
}

fn trace(r: &Report) -> String {
    r.checks
        .iter()
        .map(|c| {
            let m = match c.status {
                Status::Pass => "ok",
                Status::Fail => "XX",
                Status::Gap => "..",
            };
            format!("[{m}] {}: {}", c.name, c.detail)
        })
        .collect::<Vec<_>>()
        .join("  |  ")
}

fn status(r: &Report, name: &str) -> Option<Status> {
    r.checks.iter().find(|c| c.name == name).map(|c| c.status)
}

fn assert_verdict(r: &Report, want: &str) {
    assert_eq!(r.verdict, want, "{}", trace(r));
}

fn assert_fails(r: &Report, check: &str) {
    assert_verdict(r, "BROKEN");
    assert!(
        status(r, check) == Some(Status::Fail),
        "expected {check} to fail: {}",
        trace(r)
    );
}

fn env_key(v: &Value) -> String {
    v["attest"]["envelope"]["public_key"]
        .as_str()
        .unwrap()
        .to_string()
}

fn pq_key(v: &Value) -> String {
    v["attest"]["pq"]["public_key"]
        .as_str()
        .unwrap()
        .to_string()
}

// ── COSE helpers: open the golden statement, change it, re-sign it with a test key ─────────────────

fn attacker() -> SigningKey {
    SigningKey::from_bytes(&[7u8; 32])
}

fn b64u(b: &[u8]) -> String {
    URL_SAFE_NO_PAD.encode(b)
}

/// (protected header map, payload) of the golden COSE_Sign1.
fn open_statement(v: &Value) -> (Vec<(Cbor, Cbor)>, Vec<u8>) {
    let raw = STANDARD
        .decode(v["attest"]["envelope"]["cose_sign1_b64"].as_str().unwrap())
        .unwrap();
    let Cbor::Tag(18, inner) = ciborium::from_reader::<Cbor, _>(&raw[..]).unwrap() else {
        panic!("not tag 18")
    };
    let Cbor::Array(a) = *inner else {
        panic!("not an array")
    };
    let (Cbor::Bytes(p), Cbor::Bytes(payload)) = (&a[0], &a[2]) else {
        panic!("bad COSE")
    };
    let Cbor::Map(hdr) = ciborium::from_reader::<Cbor, _>(&p[..]).unwrap() else {
        panic!("header not a map")
    };
    (hdr, payload.clone())
}

/// A COSE_Sign1 (base64) over (hdr, payload), signed by `sk`; `tag` false leaves it untagged.
fn seal_statement(hdr: Vec<(Cbor, Cbor)>, payload: Vec<u8>, sk: &SigningKey, tag: bool) -> String {
    let mut protected = Vec::new();
    ciborium::into_writer(&Cbor::Map(hdr), &mut protected).unwrap();
    let tbs_v = Cbor::Array(vec![
        Cbor::Text("Signature1".into()),
        Cbor::Bytes(protected.clone()),
        Cbor::Bytes(vec![]),
        Cbor::Bytes(payload.clone()),
    ]);
    let mut tbs = Vec::new();
    ciborium::into_writer(&tbs_v, &mut tbs).unwrap();
    let sig = sk.sign(&tbs).to_bytes().to_vec();
    let arr = Cbor::Array(vec![
        Cbor::Bytes(protected),
        Cbor::Map(vec![]),
        Cbor::Bytes(payload),
        Cbor::Bytes(sig),
    ]);
    let top = if tag {
        Cbor::Tag(18, Box::new(arr))
    } else {
        arr
    };
    let mut out = Vec::new();
    ciborium::into_writer(&top, &mut out).unwrap();
    STANDARD.encode(out)
}

fn int(i: i64) -> Cbor {
    Cbor::Integer(Integer::from(i))
}

fn set(hdr: &mut [(Cbor, Cbor)], label: i64, val: Cbor) {
    let slot = hdr
        .iter_mut()
        .find(|(k, _)| *k == int(label))
        .expect("label present");
    slot.1 = val;
}

fn map_mut(hdr: &mut [(Cbor, Cbor)], label: i64) -> &mut Vec<(Cbor, Cbor)> {
    match &mut hdr
        .iter_mut()
        .find(|(k, _)| *k == int(label))
        .expect("label present")
        .1
    {
        Cbor::Map(m) => m,
        _ => panic!("label {label} is not a map"),
    }
}

/// Replace the envelope with one re-signed by the attacker key (whose public key is put in the envelope).
fn resign(v: &mut Value, hdr: Vec<(Cbor, Cbor)>, payload: Vec<u8>, tag: bool) {
    let sk = attacker();
    v["attest"]["envelope"]["cose_sign1_b64"] =
        Value::String(seal_statement(hdr, payload, &sk, tag));
    v["attest"]["envelope"]["public_key"] = Value::String(b64u(sk.verifying_key().as_bytes()));
}

fn attacker_pin() -> Options {
    Options {
        public_key: Some(b64u(attacker().verifying_key().as_bytes())),
        pq_public_key: None,
    }
}

// ── the genuine receipt ────────────────────────────────────────────────────────────────────────────

#[test]
fn golden_verifies_every_check() {
    let r = verify_receipt(&golden());
    assert_verdict(&r, "VERIFIED");
    for name in ["hash", "signature", "in_toto", "pq"] {
        assert!(
            status(&r, name) == Some(Status::Pass),
            "{name} did not pass: {}",
            trace(&r)
        );
    }
}

#[test]
fn golden_verifies_under_its_pinned_keys() {
    let v = golden();
    let opts = Options {
        public_key: Some(env_key(&v)),
        pq_public_key: Some(pq_key(&v)),
    };
    let r = verify_receipt_with(&v, &opts);
    assert_verdict(&r, "VERIFIED");
    assert!(
        r.checks.iter().any(|c| c.detail.contains("pinned key")),
        "{}",
        trace(&r)
    );
}

#[test]
fn record_wrapper_shape_is_accepted() {
    let mut v = golden();
    let attest = v.as_object_mut().unwrap().remove("attest").unwrap();
    let wrapped = serde_json::json!({ "record": v, "attest": attest });
    assert_verdict(&verify_receipt(&wrapped), "VERIFIED");
}

// ── tampered record ────────────────────────────────────────────────────────────────────────────────

#[test]
fn tampered_record_is_broken() {
    let mut v = golden();
    v["overall"] = Value::String("FAIL".into()); // a hashed field → hash mismatch, and pq signs other bytes
    let r = verify_receipt(&v);
    assert_fails(&r, "hash");
    assert_fails(&r, "pq");
}

#[test]
fn tampered_record_with_rehashed_content_hash_is_broken() {
    // The forger recomputes content_hash so the HASH check passes; both signatures still name the old record.
    let mut v = golden();
    v["overall"] = Value::String("FAIL".into());
    let new_hash =
        concordance_verify::canonical::content_hash_excluding(&v, &["content_hash", "attest"]);
    v["content_hash"] = Value::String(new_hash);
    let r = verify_receipt(&v);
    assert!(status(&r, "hash") == Some(Status::Pass), "{}", trace(&r));
    assert_fails(&r, "signature");
    assert_fails(&r, "pq");
}

// ── Ed25519 / COSE_Sign1 ───────────────────────────────────────────────────────────────────────────

#[test]
fn wrong_issuer_key_is_broken() {
    let mut v = golden();
    let other = SigningKey::from_bytes(&[3u8; 32]);
    v["attest"]["envelope"]["public_key"] = Value::String(b64u(other.verifying_key().as_bytes()));
    assert_fails(&verify_receipt(&v), "signature");
}

#[test]
fn malformed_issuer_key_is_broken() {
    let mut v = golden();
    v["attest"]["envelope"]["public_key"] = Value::String("AAAA".into());
    assert_fails(&verify_receipt(&v), "signature");
}

#[test]
fn pinned_key_that_did_not_sign_is_broken() {
    let v = golden();
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert_fails(&r, "in_toto"); // the pin applies to the DSSE statement too
}

#[test]
fn flipped_signature_byte_is_broken() {
    let mut v = golden();
    let mut raw = STANDARD
        .decode(v["attest"]["envelope"]["cose_sign1_b64"].as_str().unwrap())
        .unwrap();
    let last = raw.len() - 1; // the signature is the last byte string in the array
    raw[last] ^= 0x01;
    v["attest"]["envelope"]["cose_sign1_b64"] = Value::String(STANDARD.encode(raw));
    assert_fails(&verify_receipt(&v), "signature");
}

#[test]
fn resigned_by_another_key_verifies_only_without_a_pin() {
    // A forger re-signs the genuine statement with its own key and swaps the envelope key. Without a pinned
    // key the receipt is internally consistent (that is all a self-contained check can prove); with the
    // issuer's key pinned it is BROKEN. This is why the CLI says to pin the key.
    let golden_v = golden();
    let issuer = env_key(&golden_v);
    let mut v = golden_v;
    let (hdr, payload) = open_statement(&v);
    resign(&mut v, hdr, payload, true);
    v["attest"].as_object_mut().unwrap().remove("in_toto");
    assert_verdict(&verify_receipt(&v), "VERIFIED");
    let pinned = Options {
        public_key: Some(issuer),
        pq_public_key: None,
    };
    assert_fails(&verify_receipt_with(&v, &pinned), "signature");
}

#[test]
fn wrong_alg_in_protected_header_is_broken() {
    let mut v = golden();
    let (mut hdr, payload) = open_statement(&v);
    set(&mut hdr, 1, int(-7)); // ES256, not EdDSA
    resign(&mut v, hdr, payload, true);
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert!(trace(&r).contains("want EdDSA"), "{}", trace(&r));
}

#[test]
fn header_claim_set_naming_another_hash_is_broken() {
    let mut v = golden();
    let (mut hdr, payload) = open_statement(&v);
    let claims = map_mut(&mut hdr, -70001);
    let slot = claims
        .iter_mut()
        .find(|(k, _)| *k == Cbor::Text("content_hash".into()))
        .unwrap();
    slot.1 = Cbor::Text("0".repeat(64));
    resign(&mut v, hdr, payload, true);
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert!(trace(&r).contains("header claims"), "{}", trace(&r));
}

#[test]
fn cwt_subject_naming_another_hash_is_broken() {
    let mut v = golden();
    let (mut hdr, payload) = open_statement(&v);
    let cwt = map_mut(&mut hdr, 15);
    let slot = cwt.iter_mut().find(|(k, _)| *k == int(2)).unwrap();
    slot.1 = Cbor::Text("f".repeat(64));
    resign(&mut v, hdr, payload, true);
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert!(trace(&r).contains("CWT sub"), "{}", trace(&r));
}

#[test]
fn statement_about_another_record_is_broken() {
    // A valid statement whose payload, claim set and CWT sub all agree — about a different record.
    let mut v = golden();
    let (mut hdr, _payload) = open_statement(&v);
    let other_payload = b"{\"overall\":\"PASS\"}".to_vec();
    let other_hash = hex::encode(<sha2::Sha256 as sha2::Digest>::digest(&other_payload));
    let claims = map_mut(&mut hdr, -70001);
    claims
        .iter_mut()
        .find(|(k, _)| *k == Cbor::Text("content_hash".into()))
        .unwrap()
        .1 = Cbor::Text(other_hash.clone());
    map_mut(&mut hdr, 15)
        .iter_mut()
        .find(|(k, _)| *k == int(2))
        .unwrap()
        .1 = Cbor::Text(other_hash);
    resign(&mut v, hdr, other_payload, true);
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert!(trace(&r).contains("different record"), "{}", trace(&r));
}

#[test]
fn untagged_cose_is_broken() {
    let mut v = golden();
    let (hdr, payload) = open_statement(&v);
    resign(&mut v, hdr, payload, false);
    let r = verify_receipt_with(&v, &attacker_pin());
    assert_fails(&r, "signature");
    assert!(trace(&r).contains("tag 18"), "{}", trace(&r));
}

#[test]
fn garbage_statement_is_broken() {
    let mut v = golden();
    v["attest"]["envelope"]["cose_sign1_b64"] =
        Value::String(STANDARD.encode(b"not cbor at all \xff"));
    assert_fails(&verify_receipt(&v), "signature");
}

#[test]
fn no_envelope_is_incomplete_not_verified() {
    let mut v = golden();
    let att = v["attest"].as_object_mut().unwrap();
    att.remove("envelope");
    att.remove("in_toto");
    att.remove("pq");
    let r = verify_receipt(&v);
    assert_verdict(&r, "INCOMPLETE");
    assert_eq!(r.exit_code(), 3);
}

// ── in-toto DSSE ───────────────────────────────────────────────────────────────────────────────────

#[test]
fn tampered_in_toto_payload_is_broken() {
    let mut v = golden();
    let p = v["attest"]["in_toto"]["payload"].as_str().unwrap();
    let mut body = STANDARD.decode(p).unwrap();
    body[10] ^= 0x01;
    v["attest"]["in_toto"]["payload"] = Value::String(STANDARD.encode(body));
    assert_fails(&verify_receipt(&v), "in_toto");
}

// ── ML-DSA-65 ──────────────────────────────────────────────────────────────────────────────────────

fn other_pq_key() -> String {
    use ml_dsa::signature::Keypair;
    use ml_dsa::{KeyExport, MlDsa65, SigningKey as PqSigningKey};
    let sk = PqSigningKey::<MlDsa65>::from_seed(&[5u8; 32].into());
    b64u(&sk.verifying_key().to_bytes())
}

#[test]
fn flipped_pq_signature_is_broken() {
    let mut v = golden();
    let mut sig = URL_SAFE_NO_PAD
        .decode(v["attest"]["pq"]["signature"].as_str().unwrap())
        .unwrap();
    sig[0] ^= 0x01;
    v["attest"]["pq"]["signature"] = Value::String(b64u(&sig));
    assert_fails(&verify_receipt(&v), "pq");
}

#[test]
fn wrong_pq_key_is_broken() {
    let mut v = golden();
    v["attest"]["pq"]["public_key"] = Value::String(other_pq_key());
    assert_fails(&verify_receipt(&v), "pq");
}

#[test]
fn pinned_pq_key_that_did_not_sign_is_broken() {
    let v = golden();
    let opts = Options {
        public_key: Some(env_key(&v)),
        pq_public_key: Some(other_pq_key()),
    };
    let r = verify_receipt_with(&v, &opts);
    assert_fails(&r, "pq");
    assert!(
        status(&r, "signature") == Some(Status::Pass),
        "{}",
        trace(&r)
    );
}

#[test]
fn truncated_pq_key_is_broken() {
    let mut v = golden();
    v["attest"]["pq"]["public_key"] = Value::String(b64u(&[0u8; 32]));
    assert_fails(&verify_receipt(&v), "pq");
}

#[test]
fn pq_block_naming_another_hash_is_broken() {
    let mut v = golden();
    v["attest"]["pq"]["content_hash"] = Value::String("0".repeat(64));
    let r = verify_receipt(&v);
    assert_fails(&r, "pq");
    assert!(trace(&r).contains("pq content_hash"), "{}", trace(&r));
}

#[test]
fn no_pq_block_still_verifies_and_says_so() {
    let mut v = golden();
    v["attest"].as_object_mut().unwrap().remove("pq");
    let r = verify_receipt(&v);
    assert_verdict(&r, "VERIFIED");
    assert!(status(&r, "pq") == Some(Status::Gap), "{}", trace(&r));
}
