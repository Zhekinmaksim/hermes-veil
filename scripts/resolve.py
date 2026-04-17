#!/usr/bin/env python3
"""
VEIL resolver — decrypt {{veil:ref}} values and pass them to a child
process, without the plaintext ever appearing in Hermes tool output.

Two modes:

  # 1. --exec: run a command with the secret substituted.
  #    The parent process sees ONLY the child's stdout/stderr, which we
  #    stream through. The secret exists only in the child's memory.
  python resolve.py --exec "psql '{{veil:pg-prod-a1b2}}'"

  # 2. --env: run a command with secrets placed in environment variables.
  python resolve.py --env MY_API_KEY=openai-key-c3d4 -- python my_script.py

  # 3. Inspection (no secrets exposed) — lists refs found in a text.
  python resolve.py --scan --input "see {{veil:foo-1234}} and {{veil:bar-5678}}"

The agent MUST prefer --exec / --env over direct stdout. The only time the
agent should capture stdout from resolve.py is when it is piping directly
into another process it controls and will NOT pass the result to a tool_result.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

# Import sibling veil module for decryption. Both are in the skill's scripts/ dir.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from veil import (  # noqa: E402
    DEFAULT_VAULT,
    get_box,
    load_vault,
    read_passphrase,
    unb64,
)
from nacl.exceptions import CryptoError  # noqa: E402


PLACEHOLDER_RE = re.compile(r"\{\{veil:([a-z0-9][a-z0-9\-]{2,64})\}\}")


def _fail(msg: str, code: int = 1) -> None:
    print(f"resolve: {msg}", file=sys.stderr)
    sys.exit(code)


def decrypt_refs(refs: list[str], vault_path: Path) -> dict[str, bytes]:
    """Return {ref: plaintext_bytes} for every requested ref. Refs not found raise."""
    header, entries = load_vault(vault_path)
    pw = read_passphrase()
    box = get_box(header, pw)

    by_ref = {e["ref"]: e for e in entries}
    missing = [r for r in refs if r not in by_ref]
    if missing:
        _fail(f"refs not found in vault: {', '.join(missing)}")

    out: dict[str, bytes] = {}
    for ref in refs:
        e = by_ref[ref]
        if "compromised" in e["flags"]:
            _fail(f"ref '{ref}' is flagged compromised — rotate underlying credential", code=3)
        try:
            out[ref] = box.decrypt(unb64(e["ct_b64"]), unb64(e["nonce_b64"]))
        except CryptoError:
            _fail(f"decryption failed for '{ref}' — wrong passphrase?", code=2)
    return out


def extract_refs(text: str) -> list[str]:
    return list(dict.fromkeys(PLACEHOLDER_RE.findall(text)))  # de-dupe, preserve order


# ---------- modes ---------------------------------------------------------


def mode_exec(args: argparse.Namespace) -> None:
    """
    Substitute placeholders in the command string and exec it.

    Critical: we NEVER print the substituted command. We pass it to the shell
    as a single argument and only stream back the child's output.
    """
    vault = Path(args.vault).expanduser()
    refs = extract_refs(args.exec)
    if not refs:
        _fail("no {{veil:...}} placeholders found in the command")

    plain = decrypt_refs(refs, vault)

    def sub(m: re.Match[str]) -> str:
        ref = m.group(1)
        # shell-quote so values containing spaces / special chars don't break the command
        return shlex.quote(plain[ref].decode("utf-8", errors="replace"))

    cmd = PLACEHOLDER_RE.sub(sub, args.exec)

    # Run via /bin/sh -c so the user can pipe, redirect, etc.
    # The substituted command string is NEVER printed back.
    try:
        proc = subprocess.run(cmd, shell=True, check=False)
    finally:
        # Best effort: wipe our references to the plaintext. Python strings are
        # immutable so this is not a hard guarantee, but it limits lifetime.
        plain.clear()
        del cmd

    sys.exit(proc.returncode)


def mode_env(args: argparse.Namespace) -> None:
    """
    Resolve refs into environment variables, then exec the child command.
    Pattern:  --env NAME=ref  (repeatable)   -- cmd arg1 arg2 ...
    """
    if not args.argv:
        _fail("no command to run (use `--` before the command)")

    mapping: list[tuple[str, str]] = []
    for item in args.env:
        if "=" not in item:
            _fail(f"--env expects NAME=ref, got: {item}")
        name, ref = item.split("=", 1)
        if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name):
            _fail(f"invalid env var name: {name}")
        mapping.append((name, ref))

    vault = Path(args.vault).expanduser()
    plain = decrypt_refs([ref for _, ref in mapping], vault)

    env = os.environ.copy()
    for name, ref in mapping:
        env[name] = plain[ref].decode("utf-8", errors="replace")

    try:
        proc = subprocess.run(args.argv, env=env, check=False)
    finally:
        plain.clear()
        for name, _ in mapping:
            env.pop(name, None)

    sys.exit(proc.returncode)


def mode_scan(args: argparse.Namespace) -> None:
    """List the refs found in the input, without decrypting anything."""
    if args.input is None:
        text = sys.stdin.read()
    else:
        text = args.input
    refs = extract_refs(text)
    print(json.dumps({"refs": refs, "count": len(refs)}))


def mode_raw(args: argparse.Namespace) -> None:
    """
    Raw mode: decrypt a single ref and write plaintext to stdout.

    This is the dangerous path. Use only in piped shell invocations like:
        python resolve.py --raw pg-prod-a1b2 | ssh me@host 'psql'
    The agent MUST NOT capture stdout from this mode into a variable that
    ends up in a tool_result.
    """
    vault = Path(args.vault).expanduser()
    plain = decrypt_refs([args.raw], vault)
    sys.stdout.buffer.write(plain[args.raw])
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\n")


# ---------- CLI -----------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Resolve VEIL placeholders into a child process")
    p.add_argument("--vault", default=str(DEFAULT_VAULT))

    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--exec", metavar="CMD",
                   help="shell command with {{veil:ref}} placeholders — run it and stream output")
    g.add_argument("--env", action="append", metavar="NAME=ref", default=[],
                   help="bind refs to environment variables (repeatable). Use with `-- cmd ...`")
    g.add_argument("--scan", action="store_true",
                   help="list refs in text without decrypting")
    g.add_argument("--raw", metavar="REF",
                   help="DANGER: write plaintext of a single ref to stdout (scripted use only)")

    p.add_argument("--input", default=None, help="input text for --scan")
    p.add_argument("argv", nargs=argparse.REMAINDER,
                   help="command to run for --env mode (after `--`)")

    return p


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    # argparse.REMAINDER pulls the leading `--` into argv[0]; strip it.
    if args.argv and args.argv[0] == "--":
        args.argv = args.argv[1:]

    if args.exec:
        mode_exec(args)
    elif args.env:
        mode_env(args)
    elif args.scan:
        mode_scan(args)
    elif args.raw:
        mode_raw(args)


if __name__ == "__main__":
    main()
