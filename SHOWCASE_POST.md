# Showcase post — VEIL v0.1.0

Material for the Nous Research Discord `#community-projects-showcase`
thread, plus a Twitter/X thread variant.

---

## Discord post — copy/paste into `#community-projects-showcase`

**Title:** `VEIL — stop leaking secrets through Hermes memory`

**Body:**

Everything in `MEMORY.md` and `USER.md` gets shipped to your LLM
provider on every single turn. If you ever said "remember my Postgres
password" to Hermes, OpenAI / OpenRouter / Nous Portal have it now.

**VEIL** is a Hermes skill that intercepts sensitive values before
they reach memory, encrypts them locally (XChaCha20-Poly1305 +
Argon2id), and resolves them back to plaintext only inside child
processes the agent spawns. The LLM never sees the real value — only
a `{{veil:ref}}` placeholder.

Optional: mirror vault integrity to Solana via the Memo program for
tamper-evidence. ~$0.001 per publish.

**What I tested:**
- 34 / 34 pytest unit tests
- 18 / 18 smoke tests on a clean Ubuntu VPS (Docker)
- 4 / 4 LLM trigger tests against `claude-sonnet-4.6`, including the
  critical negative test (non-sensitive data must NOT be sealed — it
  wasn't, and the agent explained itself: *"Saved in plain memory — no
  sensitive data there."*)

**Install:**
```
hermes skills install github:Zhekinmaksim/hermes-veil
hermes /veil init
```

Repo, threat model, demo script: https://github.com/Zhekinmaksim/hermes-veil

MIT. Feedback welcome — especially on patterns missing from the
detector.

---

## Screenshot order (attach these in this sequence)

Discord lets you attach images in order. Five screenshots tell the
whole story without captions, in this sequence:

1. **`veil-test-1-openai-key.png`** — first trigger test. Full agent
   reasoning-trail from `remember privately` to the `{{veil:…}}`
   placeholder landing in USER.md.
   *Alt-text: Hermes chat session. User types "remember privately: my
   openai test key is sk-proj-...". Agent loads the veil skill, runs
   veil.py seal, then memory add with a placeholder instead of the
   key.*

2. **`veil-test-2-github-pat.png`** — pattern-only trigger, no
   explicit privacy cue.
   *Alt-text: Hermes chat. User says "can you save this for later:
   ghp_...". Agent still triggers VEIL, seals the GitHub token, and
   writes a placeholder instead of the raw PAT.*

3. **`veil-test-3-pii-financial.png`** — PII + financial context.
   Shows `--kind pii` being set automatically and the seal under
   `client-michael-tokyocorp`.
   *Alt-text: Hermes chat. User mentions a client by name, email, and
   payment amount. Agent seals as kind=pii and writes placeholder.*

4. **`veil-test-4-benign-no-seal.png`** — the money shot. Non-
   sensitive data, no VEIL call, agent explicitly says "no sensitive
   data there".
   *Alt-text: Hermes chat. User says "remember that I prefer typescript
   and my main project is at ~/code/api". Agent writes it in plain
   memory with no VEIL involvement.*

5. **`veil-final-vaultlist.png`** — final state. Vault contains exactly
   the sensitive things, nothing else.
   *Alt-text: Terminal showing veil.py list output with 4 refs:
   openai-test-key (generic), github-pat (generic), client-alice-
   contract (pii), client-michael-tokyocorp (pii). The TypeScript
   preference is not in the vault.*

---

## Twitter / X thread variant (if you cross-post)

**1/5**
Hermes Agent injects MEMORY.md into every LLM request.
Whatever you told it — API keys, client emails, staging passwords —
gets sent to your provider every single turn.

Built a skill to fix that. ↓

**2/5**
VEIL intercepts secrets before they reach memory.
It redacts by pattern (sk-, ghp_, xoxb-, AKIA, PEM…) or explicit cue
(`remember privately: …`), seals the plaintext locally with
XChaCha20-Poly1305, writes only a `{{veil:ref}}` placeholder.

[screenshot 1]

**3/5**
When the agent actually needs the value — to run psql, hit an API,
whatever — it resolves inside a subprocess. The LLM sees the
placeholder; the plaintext never crosses the tool-output boundary.

[screenshot 3]

**4/5**
The part that took the longest: making it *selective*.
A privacy skill that redacts everything is worse than none at all.
VEIL correctly ignores non-sensitive preferences. The agent itself
said "no sensitive data there — saved in plain memory."

[screenshot 4]

**5/5**
Optional: vault mutations publish a merkle root to Solana via the
Memo program for tamper-evidence. ~$0.001 per publish.

Tested against claude-sonnet-4.6 on a clean Ubuntu VPS. 34 unit tests
+ 18 smoke + 4 real-LLM trigger tests, all green.

MIT. https://github.com/Zhekinmaksim/hermes-veil

[screenshot 4]

---

## After posting — follow-ups to prepare for

People will ask. Prepared answers:

**"Why not just use 1Password / HashiCorp Vault / age?"**
VEIL's value isn't encryption — that's a solved problem. It's the
*placement* of encryption: right at the skill-invocation point, so the
agent's own memory layer is protected without you having to manually
wrap every command. You can absolutely layer 1Password *under* VEIL
(seal the 1Password unlock token), and that's the intended
composition.

**"This doesn't help if my passphrase is weak."**
Correct, and the threat model says exactly that. Argon2id MODERATE
buys time, not miracles. Pick a long passphrase.

**"Does this work with local models?"**
Yes. The boundary VEIL protects is Hermes' memory → LLM request body.
That boundary exists regardless of where the LLM runs. Local Ollama
users benefit less from protection against the *provider*, but the
tamper-evidence and vault discipline are still useful.

**"Why Solana?"**
Memo program, cheap, fast finality. Not ideological. The integrity
oracle is swappable — future versions may support git-commit hashing
or RFC 3161 trusted timestamps.

**"The Anthropic key pattern conflicts with the OpenAI one."**
Fixed. Anthropic is checked first, OpenAI uses a negative lookahead
(`(?!ant-)`). Test coverage for this specific overlap is in
`tests/test_veil.py::TestRedactSecrets::test_anthropic_key_detected`.
