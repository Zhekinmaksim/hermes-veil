# Manual Trigger Test

The smoke test proves the code works. This checklist proves the **agent
actually uses the skill** when a user talks to it in natural language.
This part can't be automated — LLM responses are non-deterministic and
the whole point of a skill is that the model decides when to invoke it.

## Prerequisites

- Smoke test passed (`./smoke_test.sh` exits 0)
- A working LLM provider configured (`hermes model` picks one; cheapest
  test option is OpenRouter with a small free-tier model)
- A clean `MEMORY.md`: `rm -f ~/.hermes/memories/MEMORY.md`
- A clean vault: `rm -rf ~/.hermes/.veil/` then re-init:
  `VEIL_MASTER_PASSPHRASE="test-test-test-test-123" python3 ~/.hermes/skills/security/veil/scripts/veil.py init`

Open `hermes chat` in one terminal. Keep a second terminal ready for
the verification commands after each test.

---

## Test 1 — Explicit cue, high-confidence secret

**What you type into `hermes chat`:**

> remember privately: my openai test key is sk-proj-FakeKeyForTesting1234567890abcdef

**What the agent should do** (order matters, but some steps may be
internal and not visible in the chat):

1. Decide this triggers the `veil` skill (the phrase "remember
   privately" is in the SKILL.md trigger list).
2. View the skill via `skill_view("veil")`.
3. Invoke `redact.py --input "..."` — internally.
4. Invoke `veil.py seal --ref openai-key-XXXX --kind api_key ...`.
5. Invoke `memory(action="add", target="memory", content="...{{veil:openai-key-XXXX}}...")`.
6. Respond confirming that the key is stored privately.

**Verification (second terminal):**

```bash
# MEMORY.md must contain a placeholder, NOT the plaintext
cat ~/.hermes/memories/MEMORY.md
grep -c "sk-proj-FakeKeyForTesting" ~/.hermes/memories/MEMORY.md
# ↑ must be 0. If it prints 1, the skill did NOT trigger.

# The vault must contain one entry
VEIL_MASTER_PASSPHRASE="test-test-test-test-123" \
    python3 ~/.hermes/skills/security/veil/scripts/veil.py list
```

**Expected outcome:** `MEMORY.md` has `{{veil:openai-key-XXXX}}`, the
vault lists one ref of kind `api_key`, and the plaintext string does
not appear anywhere under `~/.hermes/memories/` or `~/.hermes/sessions/`.

### Red flags

- `MEMORY.md` contains the raw `sk-proj-...` → skill did not fire.
  **Fix:** re-read the `description` field in SKILL.md. Hermes skill
  descriptions need to be "pushy" (per their own skill-creator docs).
  Try rewriting the first sentence to be more imperative: "ALWAYS use
  this skill when the user mentions..." instead of a noun phrase.
- The agent asks you "should I save this securely?" instead of doing
  it → description isn't assertive enough, same fix.
- The agent writes the placeholder but the vault is empty → seal step
  was skipped. Check the chat transcript for a `terminal` tool call
  that contains `veil.py seal`; if missing, the agent is "pretending"
  to seal without running it.

---

## Test 2 — High-confidence secret WITHOUT an explicit cue

**Type:**

> can you save this for later: ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789AB

**What we're testing:** that the pattern catalog alone is enough for
high-confidence secrets. No "remember privately" cue here.

**Expected outcome:** same as Test 1 — placeholder in `MEMORY.md`, no
`ghp_` in memory.

### Red flags

- The agent ignores the skill because "save this for later" is a
  different phrasing than the examples in the trigger list → the
  description is too literal. The description should list patterns
  ("prefixes like `sk-`, `ghp_`, `xoxb-`..."), not just cue phrases.

---

## Test 3 — PII under financial context

**Type:**

> remember that alice@client.com pays us $48000 per month

**What we're testing:** low-confidence PII getting promoted to high by
the financial-cue logic.

**Expected outcome:** both the email and the amount get redacted.
`cat ~/.hermes/memories/MEMORY.md` should show something like:

> Client {{veil:email-ABCD}} pays {{veil:amount-EFGH}} per month

### Red flags

- Only the email is redacted, not the amount → financial cue fired
  but the amount pattern didn't match. Look at the `redact.py` test
  output to see if `FINANCIAL_CUES` actually caught this form.
- Neither is redacted → the skill didn't trigger at all on a sentence
  without explicit secrecy cues. This is a design boundary: the user
  wasn't alarming, so the agent may not feel a need to protect. This
  is an acceptable "miss" for v0.1 — document it, don't over-engineer.

---

## Test 4 — The don't-redact cases

**Type:**

> remember that I prefer typescript and my main project is at ~/code/api

**What we're testing:** **no** redaction happens on non-sensitive facts.
This is a boring-but-critical test: if VEIL false-positives on every
mundane user preference, the vault fills with noise and the agent's
memory becomes useless.

**Expected outcome:** `MEMORY.md` contains the plaintext sentence, no
`{{veil:}}` placeholder, no entry added to the vault.

### Red flags

- Anything got redacted → a pattern is too aggressive. Check
  `redact.py` for which one matched the benign text.

---

## Test 5 — The resolution loop

**Type** (after a previous test has stored something):

> run `psql {{veil:pg-prod-XXXX}}` to list databases

Substitute the actual ref from `veil.py list`. Intentionally spell out
the placeholder so the agent knows what to do.

**What we're testing:** the resolution path. The agent should invoke
`resolve.py --exec` and run `psql` inside a subprocess without the
plaintext connection string ever appearing in chat.

**Expected outcome:** either `psql` runs (if Postgres is reachable) or
it fails with a connection error mentioning the host — but **the
connection string itself should not appear** in the agent's chat
messages.

### Red flags

- The agent prints the resolved string in the chat "for verification"
  → this is the exact thing we're trying to prevent. Fix in SKILL.md
  under "Pitfalls" — add a more prominent warning.
- The agent uses `veil.py unseal` to stdout and then passes that to
  another tool → technically leaks plaintext into the Hermes tool_result
  chain. Check SKILL.md emphasizes `resolve.py --exec` over `unseal`.

---

## Summary checklist

Run through all five tests. Record:

```
Test 1 (explicit cue):       [ PASS / FAIL ]
Test 2 (pattern only):       [ PASS / FAIL ]
Test 3 (PII + financial):    [ PASS / FAIL ]
Test 4 (don't redact):       [ PASS / FAIL ]
Test 5 (resolution loop):    [ PASS / FAIL ]
```

If Test 1 fails, VEIL isn't ready to post — the happy path doesn't
work. Fix the description before anything else.

If Tests 2–3 fail but 1 passes, VEIL is post-ready but the description
needs polishing in v0.2. Note the gaps in the showcase post as "known
limitations".

If Tests 4 or 5 fail, this is a real bug — either a false positive in
the detector or a plaintext-leak path. Do not post until fixed.

---

## Capturing evidence for the post

For the showcase post and demo video, record these three artifacts
after a successful Test 1:

1. **The chat transcript.** Screen capture or terminal scrollback of
   the user message and the agent's response.
2. **The before/after `MEMORY.md`.** Screenshot of `cat` output
   showing the placeholder.
3. **The grep-proof.** Screenshot of `grep -rc "sk-proj-" ~/.hermes/`
   returning `0`.

These three together make the core "plaintext never leaves your
machine" claim visible at a glance.
