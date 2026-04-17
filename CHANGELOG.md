# Changelog

All notable changes to VEIL are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-04-17

First public release.

### Added

- **`scripts/veil.py`** — vault CLI with seven subcommands: `init`,
  `seal`, `unseal`, `list`, `verify`, `rotate`, `scrub`. Argon2id KDF
  (MODERATE parameters, ~1s on laptop), XChaCha20-Poly1305 AEAD via
  libsodium. Vault file created at `0o600` permissions.
- **`scripts/redact.py`** — detection catalog covering ~15 high-
  confidence patterns: OpenAI / Anthropic / GitHub / Slack / AWS /
  Google / Stripe API keys, JWTs, PEM blocks, Solana and EVM private
  keys, Postgres / MySQL / MongoDB / Redis connection strings with
  embedded credentials, and PII (emails, wallet addresses) with
  context-based confidence promotion (explicit cues, financial context).
- **`scripts/resolve.py`** — the privacy-critical component. Four
  modes: `--exec` (substitutes placeholders into a shell command),
  `--env` (binds refs to environment variables for a child process),
  `--scan` (lists refs in text without decrypting), `--raw`
  (dangerous: decrypts to stdout, scripted use only). Plaintext never
  crosses the Hermes tool-output boundary in `--exec` and `--env` modes.
- **`scripts/onchain.py`** — optional Solana Memo-program merkle audit
  log. Publishes the merkle root of vault mutations (not the mutations
  themselves) for offline tamper-evidence. ~$0.001 per publish.
  Disabled by default.
- **`SKILL.md`** — Hermes agent skill manifest with `agentskills.io`-
  compatible frontmatter. Triggers on explicit privacy cues
  (`remember privately`, `don't log this`) AND on high-confidence secret
  patterns (`sk-`, `ghp_`, `xoxb-`, `AKIA`, `AIza`, PEM blocks).
- **`references/threat-model.md`** — explicit list of what VEIL protects
  against and what it does not. Deliberately honest about limits:
  weak passphrase = weak vault, running Hermes with unlocked keyring is
  vulnerable to prompt injection, pre-existing plaintext in memory
  cannot be unshipped from the provider.
- **`references/crypto-choices.md`** — justification for each primitive
  (XChaCha20-Poly1305 vs AES-GCM, Argon2id MODERATE vs SENSITIVE vs
  scrypt, merkle root vs per-operation tx, SHA-256 vs Poseidon).
- **`references/patterns.md`** — full regex catalog with confidence
  logic and overlap resolution rules.
- **`references/onchain.md`** — Solana audit log protocol, payload
  format (`veil-audit v1|<root>|<start>|<end>`), privacy implications
  (timing metadata is public).
- **`tests/test_veil.py`** — 34 unit tests covering vault lifecycle,
  wrong-passphrase failure, scrub blocking, rotation, every secret
  pattern class, PII context promotion, resolver non-leak guarantee,
  merkle determinism, and the full end-to-end seal-and-resolve flow.
- **`veil-test/`** — Docker-based smoke test harness for clean-VPS
  validation: `Dockerfile` with Hermes + VEIL preinstalled,
  `smoke_test.sh` with 18 non-interactive checks (including the
  critical "wrong passphrase must fail" and "resolver must not leak"
  assertions), `trigger_test.md` with a 5-test manual checklist for
  LLM-driven end-to-end validation, and `RUN.md` as a copy-paste VPS
  runbook.
- **`demo/script.md`** and **`demo/script-ru.md`** — 90-second demo
  video scripts (English and Russian with English subtitles), with
  shot list, timing grid, SRT subtitle block, and production notes.

### Validation

- **34 / 34 pytest unit tests** green on Ubuntu 24.04 Python 3.12.
- **18 / 18 smoke tests** green inside a clean Docker container built
  from scratch via the official Hermes installer.
- **4 / 4 LLM trigger tests** green against
  `anthropic/claude-sonnet-4.6` via OpenRouter on Hermes Agent v0.10.0.
  Test 4 (the negative test — non-sensitive data must NOT trigger the
  skill) passed cleanly, confirming the skill is selective.

### Known limitations

- **One cosmetic bug** in `veil-test/smoke_test.sh` section 6: the
  Hermes-side discovery check uses `2>/dev/null` which loses the match
  in some Docker-TTY configurations. The skill itself is registered
  correctly — this is a bug in the checker script. Will be fixed in
  v0.1.1.
- The agent sometimes passes `--kind generic` instead of a semantic
  kind (`api_key`, `token`, `connection_string`) when sealing secrets.
  This does not affect correctness — the data is still encrypted — but
  makes `veil.py list` output less informative. A more explicit hint
  in SKILL.md's Procedure section will nudge the agent toward semantic
  kinds in v0.1.1.
- The documentation originally referred only to `MEMORY.md`. Hermes
  actually splits memory between `MEMORY.md` (agent's environment
  notes) and `USER.md` (user profile facts), and the agent routes to
  whichever is appropriate. VEIL protects both equally, but this was
  made explicit in README and SKILL.md only during v0.1.0 testing.
