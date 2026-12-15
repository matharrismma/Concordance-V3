#![forbid(unsafe_code)]
//! concordance-verify — an INDEPENDENT re-check of a `concordance-receipt/3.x` seal.
//!
//! Wired to V3's envelope and validated against `tests/fixtures/receipt_golden.json`:
//!   HASH       canonical(record minus content_hash+attest) re-hashes (SHA-256) to content_hash.
//!   SIGNATURE  Ed25519 COSE_Sign1 over Sig_structure; its payload hashes to the content_hash.
//!   IN-TOTO    the DSSE Ed25519 statement verifies over its PAE.
//!   CERTIFICATE any independently-checkable certificate carried in the record re-checks (concordance-2
//!              style; V3 receipts carry refutation bands instead, so this is usually absent).
//!   PQ         ML-DSA-65 (FIPS 204) over the same canonical record bytes, when `attest.pq` is present.
//! Surfaced but not asserted: the Rekor log (needs network; docs/verify_receipt.py fetches it). Honest-by-construction: VERIFIED only when HASH and SIGNATURE both pass; any provable
//! failure → BROKEN; otherwise INCOMPLETE. A gap never becomes a false VERIFIED.

pub mod canonical;
pub mod certificate;
pub mod sig;

use serde_json::Value;
use sha2::{Digest, Sha256};

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Status {
    Pass,
    Fail,
    Gap,
}

pub struct Check {
    pub name: String,
    pub status: Status,
    pub detail: String,
}

pub struct Report {
    pub verdict: String,
    pub checks: Vec<Check>,
}

impl Report {
    pub fn exit_code(&self) -> i32 {
        match self.verdict.as_str() {
            "VERIFIED" => 0,
            "BROKEN" => 1,
            _ => 3,
        }
    }

    pub fn to_json(&self) -> String {
        let checks: Vec<Value> = self
            .checks
            .iter()
            .map(|c| {
                serde_json::json!({
                    "name": c.name,
                    "ok": match c.status {
                        Status::Pass => Value::Bool(true),
                        Status::Fail => Value::Bool(false),
                        Status::Gap => Value::Null,
                    },
                    "detail": c.detail,
                })
            })
            .collect();
        serde_json::json!({ "verdict": self.verdict, "checks": checks }).to_string()
    }
}

fn sha256_hex(b: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(b);
    hex::encode(h.finalize())
}

fn head(s: &str) -> &str {
    &s[..16.min(s.len())]
}

/// Trust anchors. Without them the keys are taken from the receipt itself, which proves the receipt is
/// internally consistent but not WHO signed it — pin the issuer's published keys for that.
#[derive(Default, Clone)]
pub struct Options {
    /// Issuer Ed25519 public key, base64url raw (overrides the envelope's and in_toto's `public_key`).
    pub public_key: Option<String>,
    /// Issuer ML-DSA-65 public key, base64url raw (overrides `attest.pq.public_key`).
    pub pq_public_key: Option<String>,
}

pub fn verify_receipt(data: &Value) -> Report {
    verify_receipt_with(data, &Options::default())
}

pub fn verify_receipt_with(data: &Value, opts: &Options) -> Report {
    let mut checks: Vec<Check> = Vec::new();
    let record = data.get("record").unwrap_or(data);
    let att = data.get("attest").unwrap_or(data);
    let record_hash = record
        .get("content_hash")
        .and_then(|v| v.as_str())
        .map(|s| s.to_string());

    // 1. HASH — canonical(record minus content_hash, attest) == content_hash
    match record_hash.as_deref() {
        None => checks.push(Check {
            name: "hash".into(),
            status: Status::Gap,
            detail: "record has no content_hash".into(),
        }),
        Some(claimed) => {
            let got = canonical::content_hash_excluding(record, &["content_hash", "attest"]);
            let ok = got == claimed;
            checks.push(Check {
                name: "hash".into(),
                status: if ok { Status::Pass } else { Status::Fail },
                detail: format!(
                    "sha256(canonical record) {}… vs claimed {}…",
                    head(&got),
                    head(claimed)
                ),
            });
        }
    }

    // 2. SIGNATURE — Ed25519 COSE_Sign1; header alg, claim set and CWT sub; payload must be this record
    let env = att.get("envelope");
    match env
        .and_then(|e| e.get("cose_sign1_b64"))
        .and_then(|v| v.as_str())
    {
        Some(cose) => {
            let pubkey = opts
                .public_key
                .as_deref()
                .or_else(|| {
                    env.and_then(|e| e.get("public_key"))
                        .and_then(|v| v.as_str())
                })
                .unwrap_or("");
            let pinned = if opts.public_key.is_some() {
                " (pinned key)"
            } else {
                " (key from the envelope — pin it with --public-key)"
            };
            match sig::verify_cose_sign1(cose, pubkey) {
                Ok(o) if !o.ok => checks.push(Check {
                    name: "signature".into(),
                    status: Status::Fail,
                    detail: o.detail,
                }),
                Ok(o) => {
                    let ph = o.payload_hash.unwrap_or_default();
                    match record_hash.as_deref() {
                        Some(rh) if rh != ph || o.claimed_hash.as_deref() != Some(rh) => checks.push(Check {
                            name: "signature".into(),
                            status: Status::Fail,
                            detail: format!("signature verifies, but the statement is about a different record (payload {}… vs record {}…)", head(&ph), head(rh)),
                        }),
                        _ => checks.push(Check { name: "signature".into(), status: Status::Pass, detail: format!("{}{pinned}", o.detail) }),
                    }
                }
                Err(e) => checks.push(Check {
                    name: "signature".into(),
                    status: Status::Fail,
                    detail: format!("COSE parse error: {e}"),
                }),
            }
        }
        None => checks.push(Check {
            name: "signature".into(),
            status: Status::Gap,
            detail: "no envelope — record is self-attested (content-addressed only)".into(),
        }),
    }

    // 3. IN-TOTO DSSE — a second Ed25519 statement over the PAE (under the pinned key when one is given)
    if let Some(it) = att.get("in_toto") {
        let pt = it.get("payloadType").and_then(|v| v.as_str()).unwrap_or("");
        let payload_b64 = it.get("payload").and_then(|v| v.as_str()).unwrap_or("");
        let pubkey = opts
            .public_key
            .as_deref()
            .or_else(|| it.get("public_key").and_then(|v| v.as_str()))
            .unwrap_or("");
        let sig0 = it
            .get("signatures")
            .and_then(|v| v.as_array())
            .and_then(|a| a.first())
            .and_then(|s| s.get("sig"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        match sig::verify_dsse(pt, payload_b64, sig0, pubkey) {
            Ok(true) => checks.push(Check {
                name: "in_toto".into(),
                status: Status::Pass,
                detail: "DSSE Ed25519 over PAE verifies".into(),
            }),
            Ok(false) => checks.push(Check {
                name: "in_toto".into(),
                status: Status::Fail,
                detail: "DSSE signature does not verify".into(),
            }),
            Err(e) => checks.push(Check {
                name: "in_toto".into(),
                status: Status::Fail,
                detail: format!("DSSE error: {e}"),
            }),
        }
    }

    // 4. PQ — ML-DSA-65 over the canonical record bytes (the same bytes the Ed25519 payload carries)
    match att.get("pq").filter(|p| p.get("signature").is_some()) {
        Some(pq) => {
            let payload = canonical::record_bytes_excluding(record, &["content_hash", "attest"]);
            let ph = sha256_hex(&payload);
            let pubkey = opts
                .pq_public_key
                .as_deref()
                .or_else(|| pq.get("public_key").and_then(|v| v.as_str()))
                .unwrap_or("");
            let sig_b64 = pq.get("signature").and_then(|v| v.as_str()).unwrap_or("");
            let pq_claim = pq.get("content_hash").and_then(|v| v.as_str());
            let kid = pq.get("kid").and_then(|v| v.as_str()).unwrap_or("");
            let (status, detail) = match sig::verify_mldsa65(&payload, sig_b64, pubkey) {
                Err(e) => (Status::Fail, format!("ML-DSA error: {e}")),
                Ok(false) => (Status::Fail, "ML-DSA signature does not verify".to_string()),
                Ok(true) if pq_claim.is_some_and(|c| c != ph) => (
                    Status::Fail,
                    format!(
                        "pq content_hash {}… != record hash {}…",
                        head(pq_claim.unwrap_or("")),
                        head(&ph)
                    ),
                ),
                Ok(true) if record_hash.as_deref().is_some_and(|rh| rh != ph) => (
                    Status::Fail,
                    "the signature is about a different record than the one supplied".to_string(),
                ),
                Ok(true) => (
                    Status::Pass,
                    format!("ML-DSA-65 ok; kid {kid}; payload sha256 = {}…", head(&ph)),
                ),
            };
            checks.push(Check {
                name: "pq".into(),
                status,
                detail,
            });
        }
        None => checks.push(Check {
            name: "pq".into(),
            status: Status::Gap,
            detail:
                "no post-quantum signature (Ed25519 only — not durable past a quantum adversary)"
                    .into(),
        }),
    }

    // LOG — a Rekor claim is noted, not checked: that needs the network (docs/verify_receipt.py fetches it).
    if let Some(log) = att.get("log").filter(|l| l.get("uuid").is_some()) {
        let idx = log
            .get("index")
            .or_else(|| log.get("logIndex"))
            .map(|v| v.to_string())
            .unwrap_or_default();
        checks.push(Check {
            name: "log".into(),
            status: Status::Gap,
            detail: format!("Rekor entry {idx} claimed; not fetched by this offline checker (docs/verify_receipt.py checks it live)"),
        });
    }

    // 5. CERTIFICATES — any independently-checkable certificate carried in the record
    for r in certificate::recheck_all(data) {
        let label = if r.name.is_empty() {
            r.kind.clone()
        } else {
            r.name.clone()
        };
        checks.push(Check {
            name: format!("certificate:{label}"),
            status: if r.ok { Status::Pass } else { Status::Fail },
            detail: r.detail,
        });
    }

    // verdict: any provable failure => BROKEN; else VERIFIED iff hash AND signature both passed; else INCOMPLETE.
    let any_fail = checks.iter().any(|c| c.status == Status::Fail);
    let hash_ok = checks
        .iter()
        .any(|c| c.name == "hash" && c.status == Status::Pass);
    let sig_ok = checks
        .iter()
        .any(|c| c.name == "signature" && c.status == Status::Pass);
    let verdict = if any_fail {
        "BROKEN"
    } else if hash_ok && sig_ok {
        "VERIFIED"
    } else {
        "INCOMPLETE"
    };
    Report {
        verdict: verdict.to_string(),
        checks,
    }
}
