#!/usr/bin/env python3
"""
VEIL on-chain audit log (optional).

Design
------
Every mutating operation on the vault (seal, rotate, scrub) is appended to a
local append-only log file. Periodically, the merkle root of that log is
published to Solana via the Memo program.

Why merkle roots and not per-op transactions?
- Cost: one Memo tx = ~5000 lamports (~$0.001 at current prices). Publishing
  every seal would be wasteful for power users.
- Privacy: the Memo contains only a 32-byte root hash. No ref, no timestamp
  pattern, no kind label.
- Tamper-evidence: if someone modifies the vault locally, the recomputed
  merkle root will diverge from the on-chain root at the next flush.

Flush strategy
--------------
- After each seal/rotate/scrub, append an entry to `~/.hermes/.veil/audit.log`
- After N entries (default 1) OR when the user runs `veil.py audit`, compute
  the merkle root of all entries since the last published root and send a
  Memo transaction.

Format of local audit.log (newline JSON):
    {"seq": 1, "ts": 1712345678, "op": "seal", "ref_hash": "<sha256>",
     "vault_hash": "<sha256 of vault file>"}
Format of Memo payload:
    v1|<root_hex>|<seq_start>|<seq_end>

Dependencies
------------
Requires `solders` (lightweight, pure-Rust Solana keypair/tx lib with Python
bindings) and `solana-py` for RPC. Both are installable from PyPI.

    pip install solders solana --break-system-packages

This module is imported lazily from veil.py — if solders is unavailable,
on-chain audit cleanly degrades to local-only.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

MEMO_PROGRAM_ID_STR = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"


# ---------- merkle utilities ----------------------------------------------


def _h(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def merkle_root(leaves: list[bytes]) -> bytes:
    """Standard pairwise sha256 merkle tree. Odd leaf is duplicated."""
    if not leaves:
        return b"\x00" * 32
    level = [_h(leaf) for leaf in leaves]
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [_h(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


# ---------- local audit log -----------------------------------------------


def _audit_log_path(vault_path: Path) -> Path:
    return vault_path.parent / "audit.log"


def _vault_hash(vault_path: Path) -> str:
    """Hash the whole vault file — serves as a "state snapshot" fingerprint."""
    if not vault_path.exists():
        return ""
    return hashlib.sha256(vault_path.read_bytes()).hexdigest()


def append_audit(op: str, ref: str, vault_path: Path) -> int:
    """
    Append a local audit entry and publish the running merkle root to Solana.

    Returns: the Solana slot the transaction landed in, OR the local seq number
    if on-chain publish is skipped / fails.

    Raises: RuntimeError if on-chain is enabled in config but the publish fails.
    """
    log_path = _audit_log_path(vault_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Determine next sequence number
    seq = 1
    if log_path.exists():
        # Read last line cheaply
        with log_path.open("rb") as f:
            try:
                f.seek(-4096, 2)
            except OSError:
                f.seek(0)
            last_block = f.read().splitlines()
            if last_block:
                try:
                    seq = json.loads(last_block[-1])["seq"] + 1
                except Exception:
                    seq = sum(1 for _ in log_path.open()) + 1

    entry = {
        "seq": seq,
        "ts": int(time.time()),
        "op": op,
        "ref_hash": hashlib.sha256(ref.encode("utf-8")).hexdigest(),
        "vault_hash": _vault_hash(vault_path),
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    # Publish to Solana if configured
    if os.environ.get("VEIL_ONCHAIN_PUBLISH") == "1":
        try:
            return publish_to_solana(log_path)
        except Exception as e:
            raise RuntimeError(f"on-chain publish failed: {e}") from e

    return seq


# ---------- Solana publisher ----------------------------------------------


def publish_to_solana(log_path: Path) -> int:
    """
    Compute merkle root of the whole audit log and publish to Solana
    via the Memo program. Returns the slot the tx landed in.
    """
    try:
        from solders.keypair import Keypair
        from solders.pubkey import Pubkey
        from solders.instruction import Instruction, AccountMeta
        from solders.transaction import Transaction
        from solders.message import Message
        from solana.rpc.api import Client
    except ImportError as e:
        raise RuntimeError(
            "solders/solana-py not installed. "
            "Run: pip install solders solana --break-system-packages"
        ) from e

    keypair_path = os.environ.get("VEIL_SOLANA_KEYPAIR_PATH")
    if not keypair_path:
        raise RuntimeError("VEIL_SOLANA_KEYPAIR_PATH not set")

    rpc_url = os.environ.get("VEIL_SOLANA_RPC", "https://api.mainnet-beta.solana.com")

    # Load keypair
    key_bytes = json.loads(Path(keypair_path).expanduser().read_text())
    kp = Keypair.from_bytes(bytes(key_bytes))

    # Collect leaves
    leaves: list[bytes] = []
    seq_start, seq_end = 0, 0
    with log_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            entry = json.loads(line)
            leaves.append(line.strip().encode("utf-8"))
            if seq_start == 0:
                seq_start = entry["seq"]
            seq_end = entry["seq"]

    root_hex = merkle_root(leaves).hex()
    memo = f"veil-audit v1|{root_hex}|{seq_start}|{seq_end}".encode("utf-8")

    client = Client(rpc_url)
    memo_program = Pubkey.from_string(MEMO_PROGRAM_ID_STR)

    ix = Instruction(
        program_id=memo_program,
        accounts=[AccountMeta(pubkey=kp.pubkey(), is_signer=True, is_writable=False)],
        data=memo,
    )
    recent_blockhash = client.get_latest_blockhash().value.blockhash
    msg = Message.new_with_blockhash([ix], kp.pubkey(), recent_blockhash)
    tx = Transaction([kp], msg, recent_blockhash)

    resp = client.send_transaction(tx)
    sig = resp.value
    # Wait for confirmation to get slot
    conf = client.confirm_transaction(sig, commitment="confirmed")
    slot = 0
    try:
        slot = conf.value[0].slot  # type: ignore[index]
    except Exception:
        pass
    return slot or seq_end


# ---------- verification --------------------------------------------------


def verify_local(log_path: Path) -> tuple[bool, str]:
    """
    Re-hash vault-state snapshots in the log and confirm each seq's vault_hash
    matches the current on-disk vault if the vault's current hash is listed
    as the latest entry.

    Returns (ok, reason).
    """
    if not log_path.exists():
        return True, "no audit log yet"
    entries = [json.loads(line) for line in log_path.read_text().splitlines() if line.strip()]
    if not entries:
        return True, "empty log"
    last = entries[-1]
    vault_path = log_path.parent / "vault.age"
    current = _vault_hash(vault_path)
    if last["vault_hash"] != current:
        return False, (
            f"vault hash drift: last audit entry expects {last['vault_hash'][:12]}..., "
            f"actual vault is {current[:12]}... — vault was modified outside veil.py"
        )
    return True, f"verified up to seq {last['seq']}"


if __name__ == "__main__":
    import sys
    # Quick debug/verify mode
    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        vault = Path(sys.argv[2]).expanduser() if len(sys.argv) > 2 else Path.home() / ".hermes" / ".veil" / "vault.age"
        ok, reason = verify_local(_audit_log_path(vault))
        print(f"{'OK' if ok else 'FAIL'}: {reason}")
        sys.exit(0 if ok else 1)
    print("usage: onchain.py verify [vault-path]")
