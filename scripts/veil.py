#!/usr/bin/env python3
"""
VEIL — encrypted vault for Hermes Agent.

Subcommands:
  init      Create a new vault.
  seal      Encrypt a value and store under a reference.
  unseal    Decrypt a single reference (prints to stdout — for scripts only).
  list      List refs and metadata (no plaintext).
  verify    Check that a ref decrypts and its hash matches records.
  rotate    Re-encrypt the whole vault under a new passphrase.
  scrub     Mark a ref as compromised (vault keeps it but flags it).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

try:
    from nacl import pwhash, secret, utils
    from nacl.exceptions import CryptoError
except ImportError:
    print(
        "VEIL requires PyNaCl. Install with:\n"
        "    pip install pynacl --break-system-packages\n",
        file=sys.stderr,
    )
    sys.exit(2)


# ---------- configuration --------------------------------------------------

DEFAULT_VAULT = Path.home() / ".hermes" / ".veil" / "vault.age"
DEFAULT_PARAMS = {
    # Argon2id — tuned for laptop-class hardware (~1–3s first unlock).
    "ops": pwhash.argon2id.OPSLIMIT_MODERATE,
    "mem": pwhash.argon2id.MEMLIMIT_MODERATE,
}
ENV_PASSPHRASE = "VEIL_MASTER_PASSPHRASE"
KEYRING_SERVICE = "hermes-veil"
KEYRING_KEY = "vault-key-b64"


# ---------- helpers --------------------------------------------------------


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def fail(msg: str, code: int = 1) -> "None":
    print(f"veil: {msg}", file=sys.stderr)
    sys.exit(code)


def read_passphrase() -> bytes:
    """
    Passphrase resolution order:
    1. $VEIL_MASTER_PASSPHRASE env var
    2. OS keyring entry (if `keyring` package is installed)
    3. Interactive prompt (only if stdin is a TTY)
    """
    pw = os.environ.get(ENV_PASSPHRASE)
    if pw:
        return pw.encode("utf-8")

    try:
        import keyring  # type: ignore

        cached = keyring.get_password(KEYRING_SERVICE, KEYRING_KEY)
        if cached:
            return cached.encode("utf-8")
    except ImportError:
        pass

    if sys.stdin.isatty():
        import getpass

        return getpass.getpass("VEIL master passphrase: ").encode("utf-8")

    fail(
        f"no passphrase found: set ${ENV_PASSPHRASE} or install `keyring` and "
        f"run `veil.py init` in a terminal first"
    )
    return b""  # unreachable, for type-checkers


def cache_passphrase(pw: bytes) -> None:
    """Store passphrase in OS keyring if possible (best-effort, non-fatal).

    Module-level so tests can monkeypatch `veil.cache_passphrase`.
    """
    try:
        import keyring  # type: ignore

        keyring.set_password(KEYRING_SERVICE, KEYRING_KEY, pw.decode("utf-8"))
    except Exception:
        pass


def derive_key(passphrase: bytes, salt: bytes, params: dict[str, int]) -> bytes:
    return pwhash.argon2id.kdf(
        secret.SecretBox.KEY_SIZE,
        passphrase,
        salt,
        opslimit=params["ops"],
        memlimit=params["mem"],
    )


def load_vault(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not path.exists():
        fail(f"vault not found at {path}. Run `veil.py init` first.")
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        fail(f"vault at {path} is empty or corrupt")
    header = json.loads(lines[0])
    entries = [json.loads(line) for line in lines[1:] if line.strip()]
    return header, entries


def write_vault(
    path: Path, header: dict[str, Any], entries: list[dict[str, Any]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(json.dumps(header) + "\n")
        for e in entries:
            f.write(json.dumps(e) + "\n")
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def get_box(header: dict[str, Any], passphrase: bytes) -> secret.SecretBox:
    salt = unb64(header["kdf_salt_b64"])
    params = {
        "ops": header["kdf_params"]["ops"],
        "mem": header["kdf_params"]["mem"],
    }
    key = derive_key(passphrase, salt, params)
    return secret.SecretBox(key)


# ---------- subcommands ----------------------------------------------------


def cmd_init(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    if path.exists() and not args.force:
        fail(f"vault already exists at {path}. Use --force to overwrite.")

    pw = read_passphrase()
    if len(pw) < 12:
        fail("passphrase is too short — use 12+ characters")

    salt = utils.random(pwhash.argon2id.SALTBYTES)
    params = DEFAULT_PARAMS
    header = {
        "veil_version": 1,
        "created": int(time.time()),
        "kdf": "argon2id",
        "kdf_salt_b64": b64(salt),
        "kdf_params": {"ops": params["ops"], "mem": params["mem"]},
        "cipher": "xchacha20poly1305",
    }

    t0 = time.time()
    _ = derive_key(pw, salt, params)
    dt = time.time() - t0

    write_vault(path, header, [])
    cache_passphrase(pw)

    print(f"veil: created vault at {path}")
    print(f"veil: argon2id derivation took {dt:.2f}s")
    print("veil: BACK UP THIS FILE. Without it your secrets are unrecoverable.")


def cmd_seal(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    header, entries = load_vault(path)

    if args.value is not None:
        pt = args.value.encode("utf-8")
    elif not sys.stdin.isatty():
        pt = sys.stdin.buffer.read().rstrip(b"\n")
    else:
        fail("no value provided — use --value or pipe on stdin")

    if not pt:
        fail("empty value")

    if any(e["ref"] == args.ref for e in entries):
        if not args.replace:
            fail(f"ref '{args.ref}' already exists. Use --replace to overwrite.")
        entries = [e for e in entries if e["ref"] != args.ref]

    pw = read_passphrase()
    box = get_box(header, pw)
    nonce = utils.random(secret.SecretBox.NONCE_SIZE)
    ct = box.encrypt(pt, nonce).ciphertext

    entry = {
        "ref": args.ref,
        "kind": args.kind,
        "created": int(time.time()),
        "nonce_b64": b64(nonce),
        "ct_b64": b64(ct),
        "sha256_pt": hashlib.sha256(pt).hexdigest(),
        "flags": [],
    }
    entries.append(entry)
    write_vault(path, header, entries)
    cache_passphrase(pw)

    if args.onchain:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from onchain import append_audit  # type: ignore

            slot = append_audit(op="seal", ref=args.ref, vault_path=path)
            print(f"veil: on-chain audit appended at slot {slot}")
        except Exception as e:
            print(
                f"veil: on-chain audit FAILED ({e}) — vault write still succeeded",
                file=sys.stderr,
            )

    print(json.dumps({"ok": True, "ref": args.ref, "kind": args.kind}))


def cmd_unseal(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    header, entries = load_vault(path)
    pw = read_passphrase()
    box = get_box(header, pw)

    entry = next((e for e in entries if e["ref"] == args.ref), None)
    if entry is None:
        fail(f"ref '{args.ref}' not found")
    if "compromised" in entry["flags"]:
        fail(f"ref '{args.ref}' is flagged compromised — rotate the underlying credential")

    nonce = unb64(entry["nonce_b64"])
    ct = unb64(entry["ct_b64"])
    try:
        pt = box.decrypt(ct, nonce)
    except CryptoError:
        fail("decryption failed — wrong passphrase or corrupted vault", code=3)

    cache_passphrase(pw)
    sys.stdout.buffer.write(pt)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\n")


def cmd_list(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    _, entries = load_vault(path)
    out = [
        {"ref": e["ref"], "kind": e["kind"], "created": e["created"], "flags": e["flags"]}
        for e in entries
    ]
    print(json.dumps(out, indent=2))


def cmd_verify(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    header, entries = load_vault(path)
    pw = read_passphrase()
    box = get_box(header, pw)

    if args.ref:
        targets = [e for e in entries if e["ref"] == args.ref]
        if not targets:
            fail(f"ref '{args.ref}' not found")
    else:
        targets = entries

    errors = []
    for e in targets:
        try:
            pt = box.decrypt(unb64(e["ct_b64"]), unb64(e["nonce_b64"]))
            if hashlib.sha256(pt).hexdigest() != e["sha256_pt"]:
                errors.append(f"{e['ref']}: plaintext hash mismatch")
        except CryptoError:
            errors.append(f"{e['ref']}: decryption failed")

    cache_passphrase(pw)

    if errors:
        for err in errors:
            print(f"FAIL {err}", file=sys.stderr)
        sys.exit(4)
    print(f"OK: {len(targets)} ref(s) verified")


def cmd_rotate(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    header, entries = load_vault(path)

    old_pw = read_passphrase()
    old_box = get_box(header, old_pw)

    new_pw = os.environ.get("VEIL_NEW_PASSPHRASE")
    if not new_pw:
        if sys.stdin.isatty():
            import getpass
            new_pw = getpass.getpass("New passphrase: ")
            confirm = getpass.getpass("Confirm new passphrase: ")
            if new_pw != confirm:
                fail("passphrases do not match")
        else:
            fail("set $VEIL_NEW_PASSPHRASE or run in a TTY")
    new_pw_b = new_pw.encode("utf-8")
    if len(new_pw_b) < 12:
        fail("new passphrase too short — 12+ chars")

    new_salt = utils.random(pwhash.argon2id.SALTBYTES)
    new_params = DEFAULT_PARAMS
    new_header = {
        "veil_version": 1,
        "created": header["created"],
        "rotated": int(time.time()),
        "kdf": "argon2id",
        "kdf_salt_b64": b64(new_salt),
        "kdf_params": {"ops": new_params["ops"], "mem": new_params["mem"]},
        "cipher": "xchacha20poly1305",
    }
    new_box = secret.SecretBox(derive_key(new_pw_b, new_salt, new_params))

    new_entries = []
    for e in entries:
        pt = old_box.decrypt(unb64(e["ct_b64"]), unb64(e["nonce_b64"]))
        nonce = utils.random(secret.SecretBox.NONCE_SIZE)
        ct = new_box.encrypt(pt, nonce).ciphertext
        new_entries.append({**e, "nonce_b64": b64(nonce), "ct_b64": b64(ct)})

    write_vault(path, new_header, new_entries)
    cache_passphrase(new_pw_b)
    print(f"veil: rotated {len(new_entries)} entries under new passphrase")


def cmd_scrub(args: argparse.Namespace) -> None:
    path = Path(args.vault).expanduser()
    header, entries = load_vault(path)
    found = False
    for e in entries:
        if e["ref"] == args.ref:
            if "compromised" not in e["flags"]:
                e["flags"].append("compromised")
            e["scrubbed"] = int(time.time())
            found = True
            break
    if not found:
        fail(f"ref '{args.ref}' not found")
    write_vault(path, header, entries)
    print(f"veil: ref '{args.ref}' flagged compromised — rotate the real credential now")


# ---------- argparse plumbing ----------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="VEIL encrypted vault for Hermes")
    p.add_argument("--vault", default=str(DEFAULT_VAULT),
                   help=f"vault path (default: {DEFAULT_VAULT})")
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("init", help="create a new vault")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    s = sp.add_parser("seal", help="encrypt a value under a ref")
    s.add_argument("--ref", required=True)
    s.add_argument("--kind", default="generic",
                   help="semantic tag: secret, api_key, connection_string, pii, ...")
    s.add_argument("--value", default=None,
                   help="plaintext (use stdin instead for real secrets)")
    s.add_argument("--replace", action="store_true")
    s.add_argument("--onchain", action="store_true",
                   help="also append to Solana audit log")
    s.set_defaults(func=cmd_seal)

    s = sp.add_parser("unseal", help="decrypt a ref (prints plaintext)")
    s.add_argument("ref")
    s.set_defaults(func=cmd_unseal)

    s = sp.add_parser("list", help="list refs and metadata (no plaintext)")
    s.set_defaults(func=cmd_list)

    s = sp.add_parser("verify", help="verify integrity of one or all refs")
    s.add_argument("--ref", default=None)
    s.set_defaults(func=cmd_verify)

    s = sp.add_parser("rotate", help="re-encrypt vault under new passphrase")
    s.set_defaults(func=cmd_rotate)

    s = sp.add_parser("scrub", help="flag a ref as compromised")
    s.add_argument("ref")
    s.set_defaults(func=cmd_scrub)

    return p


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
