#!/usr/bin/env python3
"""
VEIL redactor — scan text for secrets and PII, return redacted version
plus a manifest of items that should be sealed into the vault.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
from dataclasses import dataclass


@dataclass
class Match:
    start: int
    end: int
    kind: str
    provider: str = ""
    confidence: str = "high"

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass
class Pattern:
    name: str
    kind: str
    provider: str
    regex: re.Pattern[str]
    confidence: str = "high"


PATTERNS: list[Pattern] = [
    # Cloud / SaaS API keys (prefix-identifiable, high confidence)
    # Anthropic must be listed before OpenAI because both start with `sk-`;
    # overlap resolution prefers the longer match, and the OpenAI regex below
    # uses a negative lookahead to stay out of Anthropic's lane anyway.
    Pattern("anthropic", "api_key", "anthropic",
            re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b")),
    Pattern("openai", "api_key", "openai",
            re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_\-]{20,}\b")),
    Pattern("github-pat", "api_key", "github",
            re.compile(r"\bghp_[A-Za-z0-9]{36,}\b")),
    Pattern("github-srv", "api_key", "github",
            re.compile(r"\bghs_[A-Za-z0-9]{36,}\b")),
    Pattern("slack-bot", "api_key", "slack",
            re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
    Pattern("aws-akid", "api_key", "aws",
            re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    Pattern("google-api", "api_key", "google",
            re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    Pattern("stripe-secret", "api_key", "stripe",
            re.compile(r"\b(sk|rk)_(test|live)_[0-9A-Za-z]{24,}\b")),

    # JWTs
    Pattern("jwt", "token", "jwt",
            re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b")),

    # Blockchain: private keys / wallet addresses
    Pattern("solana-keypair", "private_key", "solana",
            re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{87,88}\b"),
            confidence="medium"),
    Pattern("evm-privkey", "private_key", "evm",
            re.compile(r"\b0x[a-fA-F0-9]{64}\b"),
            confidence="medium"),
    Pattern("pem-block", "private_key", "pem",
            re.compile(
                r"-----BEGIN (?:RSA |EC |OPENSSH |PGP |DSA )?PRIVATE KEY-----"
                r"[\s\S]+?"
                r"-----END (?:RSA |EC |OPENSSH |PGP |DSA )?PRIVATE KEY-----"
            )),

    # DB / service connection strings
    Pattern("pg-uri", "connection_string", "postgres",
            re.compile(r"\bpostgres(?:ql)?://[^\s'\"<>]+:[^\s'\"<>]+@[^\s'\"<>]+\b")),
    Pattern("mysql-uri", "connection_string", "mysql",
            re.compile(r"\bmysql://[^\s'\"<>]+:[^\s'\"<>]+@[^\s'\"<>]+\b")),
    Pattern("mongo-uri", "connection_string", "mongo",
            re.compile(r"\bmongodb(?:\+srv)?://[^\s'\"<>]+:[^\s'\"<>]+@[^\s'\"<>]+\b")),
    Pattern("redis-uri", "connection_string", "redis",
            re.compile(r"\bredis://[^\s'\"<>]*:[^\s'\"<>]+@[^\s'\"<>]+\b")),

    # PII
    Pattern("email", "pii", "email",
            re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
            confidence="low"),
    Pattern("solana-addr", "pii", "solana-address",
            re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b"),
            confidence="low"),
    Pattern("evm-addr", "pii", "evm-address",
            re.compile(r"\b0x[a-fA-F0-9]{40}\b"),
            confidence="low"),

    # Generic bearer tokens
    Pattern("generic-bearer", "token", "generic",
            re.compile(r"\bBearer\s+[A-Za-z0-9_\-\.]{20,}\b"),
            confidence="medium"),
]


EXPLICIT_CUES = re.compile(
    r"\b(password|passphrase|secret|token|api[\s\-_]?key|private[\s\-_]?key|"
    r"credentials?|connection[\s\-_]?string|seed[\s\-_]?phrase|mnemonic|"
    r"remember\s+privately|store\s+securely|don['\u2019]t\s+(log|share|send))\b",
    re.IGNORECASE,
)

FINANCIAL_CUES = re.compile(
    r"\$[\d,]+|\b\d+(?:[.,]\d+)?\s*(?:usd|usdc|eth|sol|btc|€|£|eur)\b|"
    r"\b(paid|pays|payment|invoice|owes|revenue|salary|fee)\b",
    re.IGNORECASE,
)


def _overlaps(a: Match, b: Match) -> bool:
    return not (a.end <= b.start or b.end <= a.start)


def find_matches(text: str) -> list[Match]:
    raw: list[Match] = []
    for pat in PATTERNS:
        for m in pat.regex.finditer(text):
            raw.append(Match(m.start(), m.end(), kind=pat.kind,
                             provider=pat.provider, confidence=pat.confidence))

    has_financial = bool(FINANCIAL_CUES.search(text))
    for m in raw:
        if m.confidence == "low" and m.kind == "pii" and has_financial:
            m.confidence = "high"

    has_explicit = bool(EXPLICIT_CUES.search(text))
    if has_explicit:
        for m in raw:
            if m.confidence != "high":
                m.confidence = "high"

    keep = [m for m in raw if m.confidence in ("high", "medium")]

    keep.sort(key=lambda m: (m.confidence == "high", m.length), reverse=True)
    chosen: list[Match] = []
    for m in keep:
        if not any(_overlaps(m, c) for c in chosen):
            chosen.append(m)

    chosen.sort(key=lambda m: m.start)
    return chosen


def make_ref(kind: str, provider: str, plaintext: str) -> str:
    slug = (provider or kind).replace("_", "-").lower()[:16]
    suffix = secrets.token_hex(2)
    return f"{slug}-{suffix}"


def redact(text: str) -> dict:
    matches = find_matches(text)
    if not matches:
        return {"has_sensitive": False, "redacted": text, "items": []}

    items = []
    out_parts = []
    cursor = 0
    for m in matches:
        out_parts.append(text[cursor:m.start])
        plaintext = text[m.start:m.end]
        ref = make_ref(m.kind, m.provider, plaintext)
        out_parts.append(f"{{{{veil:{ref}}}}}")
        items.append({
            "ref": ref,
            "kind": m.kind,
            "provider": m.provider,
            "plaintext_len": len(plaintext),
            "plaintext": plaintext,
            "sha256_pt": hashlib.sha256(plaintext.encode("utf-8")).hexdigest(),
        })
        cursor = m.end
    out_parts.append(text[cursor:])

    return {
        "has_sensitive": True,
        "redacted": "".join(out_parts),
        "items": items,
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Detect and redact sensitive content")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--input", help="input text (inline)")
    g.add_argument("--stdin", action="store_true", help="read input from stdin")
    p.add_argument("--no-plaintext", action="store_true",
                   help="omit plaintext from items (inspection mode)")
    args = p.parse_args(argv)

    text = args.input if args.input is not None else sys.stdin.read()
    result = redact(text)

    if args.no_plaintext:
        for item in result["items"]:
            item.pop("plaintext", None)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
