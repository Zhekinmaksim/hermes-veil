# Detection Patterns

`redact.py` runs a pattern catalog over candidate text and decides which
spans to replace with `{{veil:ref}}` placeholders before anything is
written to `MEMORY.md`. This document is the catalog.

## How confidence works

Every pattern has one of three confidence levels:

- **high** — the span is so distinctive it is safe to redact on sight
- **medium** — the shape is right but false positives exist (e.g. a
  64-char hex string could be an EVM key, a block hash, a SHA-256 digest,
  or a transaction ID); redact anyway, losing one of these to a
  placeholder is cheaper than shipping it to the provider
- **low** — the span looks potentially sensitive but is common in benign
  contexts (bare emails, bare wallet addresses); redact only when
  contextual cues promote the confidence

Two kinds of context cue promote `low` to `high`:

1. **Explicit cue** — the text contains words like `password`, `secret`,
   `remember privately`, `store securely`, `don't share`, `don't log`.
   These are a direct user signal that the surrounding content is
   sensitive. Everything `low` or `medium` in the same message is
   promoted to `high`.
2. **Financial cue** — the text contains monetary amounts (`$1,200`,
   `5 ETH`, `50 USDC`) or transactional verbs (`pays`, `invoice`,
   `owes`, `revenue`, `salary`, `fee`). PII-kind spans (`email`,
   wallet addresses) specifically get promoted when financial cues are
   nearby, because "client_name + wallet + amount" is the exact shape
   of a data leak that causes business harm.

## The catalog

### Cloud / SaaS API keys — all `high` confidence

| Name             | Provider  | Regex                                                                 |
| ---------------- | --------- | --------------------------------------------------------------------- |
| `anthropic`      | Anthropic | `\bsk-ant-[A-Za-z0-9_\-]{20,}\b`                                      |
| `openai`         | OpenAI    | `\bsk-(?!ant-)(?:proj-\|svcacct-)?[A-Za-z0-9_\-]{20,}\b`              |
| `github-pat`     | GitHub    | `\bghp_[A-Za-z0-9]{36,}\b`                                            |
| `github-srv`     | GitHub    | `\bghs_[A-Za-z0-9]{36,}\b`                                            |
| `slack-bot`      | Slack     | `\bxox[baprs]-[A-Za-z0-9\-]{10,}\b`                                   |
| `aws-akid`       | AWS       | `\b(AKIA\|ASIA)[0-9A-Z]{16}\b`                                        |
| `google-api`     | Google    | `\bAIza[0-9A-Za-z_\-]{35}\b`                                          |
| `stripe-secret`  | Stripe    | `\b(sk\|rk)_(test\|live)_[0-9A-Za-z]{24,}\b`                          |

Anthropic is listed **before** OpenAI because both start with `sk-`. The
OpenAI pattern also carries a negative lookahead `(?!ant-)` so the two
patterns cannot fire on the same span.

### Tokens — `high` unless noted

| Name              | Kind    | Regex                                                                                              |
| ----------------- | ------- | -------------------------------------------------------------------------------------------------- |
| `jwt`             | `token` | `\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b`                                      |
| `generic-bearer`  | `token` | `\bBearer\s+[A-Za-z0-9_\-\.]{20,}\b`  *(medium — any long bearer-shaped string will match)*        |

### Private keys and keypairs

| Name               | Kind          | Regex                                                                                    | Conf    |
| ------------------ | ------------- | ---------------------------------------------------------------------------------------- | ------- |
| `pem-block`        | `private_key` | full `-----BEGIN ... PRIVATE KEY-----` block                                             | high    |
| `solana-keypair`   | `private_key` | `\b[1-9A-HJ-NP-Za-km-z]{87,88}\b` *(base58, keypair JSON dump length)*                   | medium  |
| `evm-privkey`      | `private_key` | `\b0x[a-fA-F0-9]{64}\b` *(also matches block hashes and sha256 digests — deliberate)*    | medium  |

The `medium` confidence on the blockchain patterns is intentional: a
raw 64-char hex is sometimes a transaction hash and sometimes a private
key, and from the perspective of the scanner it cannot tell the
difference without context. Redacting a tx hash by mistake costs the
user nothing. Shipping a private key to the provider costs the user
everything.

### Connection strings — all `high`

| Name          | Protocol      | Regex                                                              |
| ------------- | ------------- | ------------------------------------------------------------------ |
| `pg-uri`      | Postgres      | `\bpostgres(?:ql)?://[^\s'"<>]+:[^\s'"<>]+@[^\s'"<>]+\b`            |
| `mysql-uri`   | MySQL         | `\bmysql://[^\s'"<>]+:[^\s'"<>]+@[^\s'"<>]+\b`                     |
| `mongo-uri`   | MongoDB       | `\bmongodb(?:\+srv)?://[^\s'"<>]+:[^\s'"<>]+@[^\s'"<>]+\b`         |
| `redis-uri`   | Redis         | `\bredis://[^\s'"<>]*:[^\s'"<>]+@[^\s'"<>]+\b`                     |

All require a `user:password@host` shape — bare `postgres://host/db`
without credentials is not matched, since there is nothing secret in it.

### PII — all `low` by default

| Name            | Regex                                                |
| --------------- | ---------------------------------------------------- |
| `email`         | `\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b` |
| `solana-addr`   | `\b[1-9A-HJ-NP-Za-km-z]{32,44}\b`                    |
| `evm-addr`      | `\b0x[a-fA-F0-9]{40}\b`                              |

These patterns match far too broadly to redact unconditionally —
`alice@example.com` in a docs paragraph is not sensitive, and
`0x0000000000000000000000000000000000000001` is a public EIP-1014
address. Promotion rules handle them:

- Email or wallet **in the same message as a financial cue** → redacted
- Email or wallet **under an explicit cue** (`remember privately: ...`)
  → redacted
- Otherwise → left alone

## Overlap resolution

When multiple patterns fire on overlapping spans:

1. Sort candidates by `(confidence == "high", length_of_span)`, descending.
2. Walk the list, keeping each candidate only if it does not overlap
   something already kept.
3. Sort survivors by start offset for deterministic output.

Concretely: a private key embedded inside a Postgres URI gets redacted
as one connection-string span, not two nested placeholders.

## Tuning and extension

All patterns live at the top of `scripts/redact.py` as `Pattern`
dataclass instances. Adding a new provider is five lines:

```python
Pattern("myservice", "api_key", "myservice",
        re.compile(r"\bms_[A-Za-z0-9]{40}\b")),
```

Keep the list ordered most-specific to least-specific, and add a test to
`tests/test_veil.py::TestRedactSecrets` before shipping.

## What this catalog deliberately does not detect

- Free-form prose that happens to describe a secret (`"my password is
  the name of my first dog"`) — no reasonable regex catches that, and
  false positives would destroy signal.
- Hashed or already-encrypted values — they are already protected.
- IP addresses — often sensitive, but too false-positive-prone without
  the explicit cue doing the work anyway.
- Passwords as standalone words — a user typing `hunter2` into chat
  gets no redaction unless they also write `my password is hunter2`.
  This is a gap; the explicit cue is doing all the work here and is
  worth relying on because the alternative (entropy-based detection of
  any short high-entropy string) has a catastrophic false-positive
  rate on normal technical conversation.

For gaps you can close in your own deployment, see `config.yaml`:

```yaml
skills:
  veil:
    extra_patterns:
      - name: my-internal-token
        kind: api_key
        regex: '\bint_[A-Za-z0-9]{32}\b'
        confidence: high
```

(Planned for v0.2.)
