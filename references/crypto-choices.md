# Why These Crypto Choices

VEIL uses deliberately boring crypto: XChaCha20-Poly1305 AEAD, Argon2id
key derivation, SHA-256 merkle tree for the audit log. Every one of
those choices was picked over a flashier alternative for a specific
reason.

## AEAD: XChaCha20-Poly1305 (via libsodium/PyNaCl)

- **24-byte random nonces.** The extended-nonce variant means random
  per-entry nonces are safe without a counter. A counter would require
  persistent state; persistent state breaks on race conditions during
  `rotate` and `scrub`.
- **Constant-time authenticator.** Poly1305 is not a hash; forging a tag
  without the key requires breaking 128 bits. On a failed decrypt we
  return a flat error — no timing gap between "wrong passphrase" and
  "corrupted ciphertext", because both paths call `decrypt` and catch
  the same exception.
- **Not AES-GCM.** AES-GCM's 96-bit nonce is too short for random
  generation at scale and the reuse penalty is catastrophic (key
  recovery, not just plaintext recovery). Given the vault could see
  thousands of entries over its lifetime with arbitrary user-supplied
  keys, the XChaCha20 variant is the responsible default.

## KDF: Argon2id MODERATE (OPSLIMIT=6, MEMLIMIT=256 MiB)

- **Why a KDF at all.** Users pick short passphrases. Without a slow
  KDF, the vault is brute-forceable at tens of billions of guesses per
  second on consumer GPUs. Argon2id gets us down to roughly thousands
  per second with modest hardware cost.
- **Why MODERATE and not SENSITIVE.** SENSITIVE derivation takes
  ~3–6 seconds on a laptop and well over ten on a $5 VPS. That latency
  lands on every single `seal` and `unseal` — even with keyring caching,
  cold-start matters. MODERATE (~0.5–1.5s typical) is the point where
  the cost is tolerable and the guess rate is still low enough that a
  strong passphrase buys decades of safety.
- **Why Argon2id and not scrypt or PBKDF2.** Argon2id is the 2015 PHC
  winner, hybrid memory- and time-hard, resistant to both GPU
  parallelism and cache-timing attacks. PBKDF2 is memory-cheap and thus
  GPU-friendly; scrypt is fine but Argon2id has more modern analysis
  behind it and is what libsodium ships as its default.
- **Why fixed parameters per vault and not adaptive.** The header stores
  the parameters used, so a future VEIL version can upgrade to
  SENSITIVE during `rotate` without breaking old vaults. We do not
  silently re-derive at higher cost, because that would let an attacker
  slow-grind the user's machine by triggering lots of unseals.

## Audit log: SHA-256 merkle tree, Solana Memo program

- **Why merkle roots, not per-operation transactions.** Publishing each
  `seal` individually would cost ~5000 lamports × N operations and
  would leak the exact operation count/timing to any on-chain
  observer. Batching into a root preserves tamper-evidence while
  letting the user choose the publish cadence.
- **Why Solana and not Bitcoin or Ethereum.** Transaction finality in
  seconds, per-tx cost near $0.001, and the Memo program is a
  well-understood no-op target for arbitrary payloads. Bitcoin
  OP_RETURN would cost dollars per entry; Ethereum calldata likewise.
- **Why SHA-256 leaves and not Poseidon or Keccak.** SHA-256 has
  hardware acceleration on every modern CPU and no ambiguous
  specification corners. The merkle tree is not being proved inside a
  SNARK; exotic hash functions buy us nothing and cost us auditability.
- **Odd-leaf handling.** Duplicate the last leaf. This is the Bitcoin
  convention and means verifiers can reconstruct without extra metadata.

## What we chose not to use and why

### Fully-homomorphic encryption (Fhenix, Zama, etc.)

The pitch would be: encrypt `MEMORY.md` such that the LLM can "compute
over it". This is not a thing. The LLM is a transformer that reads
plaintext tokens; handing it a ciphertext produces garbage. FHE is
useful when the *computation itself* can be performed by a
ciphertext-native circuit, which is not the case for language-model
inference. VEIL's model — redact at write, resolve at tool-execute —
matches the actual trust boundary.

### Shamir secret sharing for passphrase recovery

Out of scope for v0.1. Adding a k-of-n recovery scheme is a legitimate
v0.2 feature for shared team vaults, but today VEIL is a personal-use
tool and a recovery mechanism is just an attack surface with nobody
using it yet.

### Age format literally

The file extension `.age` is aspirational — it is a nod to the age
encryption tool and a hint about what the vault contains. The current
serialization is newline-delimited JSON because it is trivial to inspect
and debug. A future version may switch to actual age containers if
Hermes ships an age dependency natively.

### Hardware-backed keys (Secure Enclave, TPM)

Worth doing, but platform-specific and brittle. The OS keyring
integration is the pragmatic middle ground: on macOS the Keychain is
Secure Enclave-backed already, on GNOME Keyring is libsecret-backed, on
Windows it is DPAPI-backed. Users who need hardware guarantees should
provision the master passphrase from a hardware keyfile (YubiKey +
`ykchalresp`) and pass it via `VEIL_MASTER_PASSPHRASE`.

## Rotation strategy

`rotate` re-encrypts every entry under a new Argon2id-derived key with a
new salt. It does not change ciphertext kind, ref, or created timestamp.
It is safe to run at any time, survives interrupts (vault writes are
atomic via rename), and invalidates all older backups — which is
exactly what you want after a suspected passphrase compromise.

## What would change this design

If Hermes shipped a trusted-execution-environment memory layer (Intel
TDX, AMD SEV-SNP, Apple Secure Enclave APIs) that the LLM could read
through but host-OS processes could not, VEIL's threat model would
shift and the redact-at-write approach would no longer be necessary.
That is not the world we live in in 2026.
