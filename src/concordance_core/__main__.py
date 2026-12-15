"""Run the engine from the command line.

    python -m concordance_core serve [--host H] [--port N]     HTTP API + MCP at /mcp
    python -m concordance_core mcp                             MCP server over stdio
    python -m concordance_core mcp --list-tools
    python -m concordance_core verify '<json: {steps|mode,params|claim}>'
    python -m concordance_core keygen                          print a fresh issuer key (CONCORDANCE_ISSUER_KEY) + kid
    python -m concordance_core notary register <store> <public_key> [--data-dir D]    bind a store's name to its key
    python -m concordance_core notary retire <store> [--data-dir D]                   no new checkpoints; the name stays used
    python -m concordance_core notary list [--data-dir D]
    python -m concordance_core notary verify <store> [--key <V3 public key>] [--data-dir D]
                                                          (docs/NOTARY.md; --data-dir defaults to CONCORDANCE_DATA_DIR)
"""
from __future__ import annotations

import json
import sys


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "serve":
        from .http_api import serve
        host, port = "127.0.0.1", 8000
        for j, o in enumerate(argv):
            if o == "--host" and j + 1 < len(argv):
                host = argv[j + 1]
            if o == "--port" and j + 1 < len(argv):
                port = int(argv[j + 1])
        serve(host, port)
        return 0
    if argv[0] == "mcp":
        if "--list-tools" in argv:
            from .mcp.server import list_tools
            for t in list_tools():
                print(t["name"])
            return 0
        from .mcp.server import serve_stdio
        serve_stdio()
        return 0
    if argv[0] == "keygen":
        from . import signing
        priv, pub = signing.generate_keypair()
        print(f"CONCORDANCE_ISSUER_KEY={priv}")
        print(f"# public key (b64url raw Ed25519): {pub}")
        import hashlib
        print(f"# kid: ed25519:{hashlib.sha256(signing._b64u_decode(pub)).hexdigest()[:16]}")
        print("# keep the private line in the service's EnvironmentFile (mode 0600); publish the public key beside your receipts")
        return 0
    if argv[0] == "notary":
        from .notary import cli
        return cli(argv[1:])
    if argv[0] == "verify" and len(argv) > 1:
        from .config import EngineConfig
        from .mcp.server import _call_tool
        print(json.dumps(_call_tool("verify", json.loads(argv[1]), EngineConfig()), indent=1, default=str))
        return 0
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
