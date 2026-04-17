# On-Chain Audit Log (Optional)

## What this solves

Local encryption prevents an attacker from reading the vault. It does not
prevent tampering: an attacker with write access to `vault.age` can
replace entries with entries encrypted under a passphrase *they* control,
then wait for the user to notice that "the old passphrase stopped
working" and reset it. That loss-of-integrity scenario is invisible to
standalone AEAD.

The on-chain audit log closes the gap by publishing a cryptographic
summary of every vault mutation to a public chain that the user cannot
silently rewrite. Comparing the locally-recomputed summary against the
chain catches tamper.

## Design choices

- **Merkle roots, not per-operation transactions.** One Memo transaction
  publishes a 32-byte root that covers all audit entries since the
  previous publish. This keeps cost and metadata leakage sub-linear in
  vault activity.
- **Solana, not Bitcoin or Ethereum.** Transaction finality in under a
  second, transaction cost near $0.001, the SPL Memo program at
  `MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr` accepts arbitrary
  payloads up to 566 bytes without requiring custom program deployment.
- **Opt-in.** Disabled by default. Enable via
  `veil.onchain_enabled: true` in `config.yaml` and set
  `VEIL_SOLANA_KEYPAIR_PATH` to a funded keypair.

## Data format

### Local audit.log (newline-delimited JSON)

Stored at `~/.hermes/.veil/audit.log`. One line per vault mutation:

```json
{"seq": 14, "ts": 1712345678, "op": "seal",
 "ref_hash": "9f2a...e1", "vault_hash": "8c3d...07"}
```

- `seq` — monotonic counter starting at 1
- `ts` — Unix timestamp in seconds
- `op` — one of `seal`, `rotate`, `scrub`
- `ref_hash` — SHA-256 of the ref name (not the plaintext, not the ref
  itself — we do not even want to leak the ref slug to chain observers)
- `vault_hash` — SHA-256 of the entire vault file immediately after the
  operation completed

### Memo program payload

A UTF-8 string of the form:

```
veil-audit v1|<root_hex>|<seq_start>|<seq_end>
```

- `v1` — payload schema version so future versions can extend without
  ambiguity
- `<root_hex>` — hex-encoded 32-byte merkle root over all audit.log
  entries from `seq_start` through `seq_end` inclusive
- `<seq_start>` / `<seq_end>` — the range covered by this publish

Typical payload length: ~95 bytes, well under the Memo program limit.

## Merkle tree construction

Pairwise SHA-256, Bitcoin-style: if a level has an odd number of nodes,
duplicate the last node before pairing. Leaves are the raw JSON lines
of `audit.log` (so leaf hashing also covers whitespace and key order,
making the proof fragile to any reformatting — which is what we want).

```
leaves = [ sha256(line_i_raw) for line_i_raw in audit.log ]
while len(level) > 1:
    if len(level) % 2 == 1: level.append(level[-1])
    level = [ sha256(level[i] + level[i+1]) for i in range(0, len(level), 2) ]
root = level[0]
```

Reference implementation in `scripts/onchain.py::merkle_root`.

## Publishing flow

1. After a mutating operation (`seal`/`rotate`/`scrub`), `veil.py`
   appends a new line to `audit.log`.
2. If `VEIL_ONCHAIN_PUBLISH=1`, `onchain.append_audit` is invoked.
3. It computes the merkle root over all of `audit.log` and constructs
   a Solana Memo instruction with the payload shown above.
4. The transaction is signed by the keypair at
   `VEIL_SOLANA_KEYPAIR_PATH`, sent to the configured RPC endpoint, and
   confirmed at the `confirmed` commitment level.
5. The resulting slot number is returned to the caller and can be
   included in `veil.py seal` output.

Failures during publish do not roll back the local vault write — the
seal succeeded, the audit publish is best-effort, and a warning is
printed. Unpublished entries remain in `audit.log` and will be covered
by the next successful publish.

## Verification flow

```bash
python scripts/onchain.py verify ~/.hermes/.veil/vault.age
```

Local verification recomputes the vault hash and confirms it matches
the latest `audit.log` entry. If they diverge, the vault has been
modified outside of `veil.py` since the last audit write.

On-chain verification (planned for v0.2) will query the publishing
keypair's transaction history, parse Memo payloads, and confirm the
published roots match local recomputation. Until then, operators can
do this manually: look up the transaction on Solana Explorer, copy the
Memo data, and compare the root to
`onchain.merkle_root(audit_log_leaves).hex()`.

## Costs

Per-publish transaction cost on Solana mainnet-beta as of April 2026
is approximately 5000 lamports (~$0.001 USD at current prices). A user
who publishes after every vault mutation and makes 50 mutations a month
spends roughly $0.05 per month. Users who batch publishes via
`veil.py audit --flush` pay proportionally less.

The keypair at `VEIL_SOLANA_KEYPAIR_PATH` must be funded with at least
a few thousandths of a SOL. The skill does not manage this funding;
top it up manually or via a scheduled job.

## Privacy implications

The Memo payload reveals:

- The fact that a vault exists and is being modified
- The approximate timing of modification batches
- The schema version and sequence-number range

It does **not** reveal:

- Individual ref names, kinds, or plaintexts
- The number of entries in a single publish (merkle root is constant-
  size regardless of leaves)
- The identity of the user, unless the publishing keypair is linked to
  other on-chain activity

If the timing of vault modifications is itself sensitive (for example,
a journalist protecting source-contact patterns), do not enable on-
chain audit. The local vault's AEAD guarantees are sufficient for
confidentiality; tamper-evidence via chain is strictly an add-on for
users whose threat model includes a local adversary.

## Why this is not a blockchain project

VEIL works identically without on-chain audit enabled. The chain is one
optional integrity oracle among several possible ones — future versions
may add git-commit-based audit, trusted-timestamp RFC 3161, or
Sigsum-style log submission. The choice of Solana here is pragmatic
(cheap, fast, Memo program available) and not ideological.
