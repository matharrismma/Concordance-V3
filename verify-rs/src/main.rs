#![forbid(unsafe_code)]
//! `concordance-verify <receipt.json | -> [--json] [--public-key <b64url>] [--pq-public-key <b64url>]`
//! Exit 0 VERIFIED, 1 BROKEN, 3 INCOMPLETE/usage. Pin the issuer's published keys to prove who signed;
//! without them the receipt's own keys are used and only its internal consistency is proven.

use std::io::Read;
use std::process::exit;

fn main() {
    const USAGE: &str = "usage: concordance-verify <receipt.json | -> [--json] [--public-key <b64url>] [--pq-public-key <b64url>]";
    let mut json_out = false;
    let mut path: Option<String> = None;
    let mut opts = concordance_verify::Options::default();
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--json" => json_out = true,
            "--public-key" | "--pq-public-key" => {
                let Some(v) = args.next() else {
                    eprintln!("{a} needs a value\n{USAGE}");
                    exit(3);
                };
                if a == "--public-key" {
                    opts.public_key = Some(v);
                } else {
                    opts.pq_public_key = Some(v);
                }
            }
            "-" => path = Some(a),
            _ if a.starts_with("--") => {
                eprintln!("unknown option {a}\n{USAGE}");
                exit(3);
            }
            _ => path = Some(a),
        }
    }

    let data = match path.as_deref() {
        None => {
            eprintln!("{USAGE}");
            exit(3);
        }
        Some("-") => {
            let mut s = String::new();
            if std::io::stdin().read_to_string(&mut s).is_err() {
                eprintln!("could not read stdin");
                exit(3);
            }
            s
        }
        Some(p) => match std::fs::read_to_string(p) {
            Ok(s) => s,
            Err(e) => {
                eprintln!("cannot read {p}: {e}");
                exit(3);
            }
        },
    };

    let value: serde_json::Value = match serde_json::from_str(&data) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            exit(3);
        }
    };

    let report = concordance_verify::verify_receipt_with(&value, &opts);
    if json_out {
        println!("{}", report.to_json());
    } else {
        println!("{}", report.verdict);
        for c in &report.checks {
            let mark = match c.status {
                concordance_verify::Status::Pass => "ok",
                concordance_verify::Status::Fail => "XX",
                concordance_verify::Status::Gap => "··",
            };
            println!("  [{mark}] {} — {}", c.name, c.detail);
        }
    }
    exit(report.exit_code());
}
