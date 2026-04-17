# VEIL Demo Video — Script

**Target length:** 75–90 seconds. No voice-over. Terminal + a single
browser tab. Same ethos as the README — no music, no zooms, no
kinetic-typography titles. Newsreader + Geist Mono, cream background.

## Framing

**Setup shot (3s).** Hermes CLI open, `cat ~/.hermes/memories/MEMORY.md`
showing three plaintext secrets. Full-screen terminal.

**On-screen caption at t=0:** `Hermes sends MEMORY.md to your LLM
provider on every request.`

## Beat 1 — The leak (t=3 to t=18)

Show that the secrets are actually going over the wire. Options:

- **Preferred:** mitmproxy intercept of the outbound request, with the
  request body on screen, `sk-proj-...` clearly visible. Paste the
  raw JSON on screen for two seconds.
- **Fallback if mitmproxy setup is heavy:** `grep -r "sk-proj-" ~/.hermes/
  sessions/` showing the key plastered across session logs.

Caption: `This is fine for "I prefer TypeScript". It's not fine for
your Postgres password.`

## Beat 2 — Install (t=18 to t=28)

```bash
hermes skills install github:Zhekinmaksim/hermes-veil
hermes /veil init
# prompt appears, type a passphrase — show the passphrase being
# obscured, don't show the keystrokes
```

Terminal shows:

```
veil: created vault at ~/.hermes/.veil/vault.age
veil: argon2id derivation took 0.94s
veil: BACK UP THIS FILE.
```

No caption needed. The output speaks.

## Beat 3 — The magic moment (t=28 to t=55)

The user types into Hermes:

```
remember privately: my postgres prod url is
postgres://admin:hunter2@10.0.1.50:5432/prod
and my OpenAI test key is sk-proj-AbCdEfGhIjKlMnOpQrStUv
```

Hermes responds (the skill triggered, the redactor ran, two seals
happened). Caption: `Two seals, one memory write.`

Then, split screen or two quick cuts:

**Left / cut A:** `cat ~/.hermes/memories/MEMORY.md`

```
User's Postgres prod creds: {{veil:postgres-a7f2}}
User's testing OpenAI key: {{veil:openai-key-9c1e}}
Resolve with /veil resolve <ref> before use.
```

**Right / cut B:** mitmproxy or session-log grep again, but this time:

```
$ grep -r "sk-proj-" ~/.hermes/sessions/ | wc -l
0
$ grep -r "hunter2" ~/.hermes/sessions/ | wc -l
0
```

Caption: `Placeholders travel. Plaintext stays home.`

## Beat 4 — Resolution (t=55 to t=70)

The user asks Hermes: `connect to my prod DB and count users`.

The agent runs:

```
python scripts/resolve.py --exec "psql '{{veil:postgres-a7f2}}' -c 'select count(*) from users;'"
```

Terminal shows the actual result:

```
 count
-------
  4128
(1 row)
```

Caption: `The agent got the answer. The LLM never got the password.`

## Beat 5 — The twist (t=70 to t=85)

Switch to browser. Solana Explorer, showing a recent Memo transaction
from the publishing keypair. The Memo data is visible:

```
veil-audit v1|a3f8c9d...|1|2
```

Back to terminal:

```bash
python scripts/onchain.py verify ~/.hermes/.veil/vault.age
OK: verified up to seq 2
```

Caption: `Tamper-evident. The chain doesn't know what's inside.`

## Outro (t=85 to t=90)

Static card. Same cream background. Three lines only:

```
  VEIL
  privacy layer for Hermes Agent
  github.com/Zhekinmaksim/hermes-veil
```

Fade to cream. End.

---

## Production notes

- **Recording tool.** `asciinema` for terminal, `OBS` for full-screen
  mixed-source. Export asciinema to SVG with the stock Geist Mono
  rendition for web embedding; use the OBS mp4 for Twitter/X and the
  Discord showcase.
- **Typeface.** Geist Mono 14pt in terminal. Newsreader 24pt for
  captions. Caption layer: semi-opaque cream box, hard edge, no blur,
  no drop shadow.
- **Color.** Warm neutrals only. Terminal background `#f5f0e6`,
  foreground `#1f1d1a`. No syntax-highlighting gradients. Accent color
  for cursor and caption rules: `#8a3a2c` (dried-ink red), used sparingly.
- **Pacing.** No transitions other than hard cuts. Let each caption
  breathe for 2s minimum before the next shot begins.
- **No music.** If the platform requires an audio track, use a 2 dB
  white-noise floor so the clip isn't flagged as silent. That's it.
- **Thumbnail.** Beat 3 split-screen, frozen. Caption on top. Same
  typography as the clip itself.

---

## Copy for the showcase post

When posting to `#community-projects-showcase`, lead with the problem,
not the solution:

> Tired of your OpenAI key sitting in `MEMORY.md` in plaintext, getting
> shipped to your LLM provider on every single turn? So was I.
>
> **VEIL** is a Hermes skill that intercepts sensitive values before
> they hit memory, encrypts them locally (XChaCha20-Poly1305 +
> Argon2id), and resolves them back only inside child processes the
> agent spawns. Plaintext never crosses the LLM boundary.
>
> Optional: mirror vault integrity to Solana via Memo program for
> tamper-evidence. ~$0.001 per publish.
>
> 34 tests, MIT, no dependencies outside libsodium.
>
> [90s demo] [github] [threat model]

Tone: matter-of-fact, like everyone should have been doing this already.
Do not apologize for it being "just a skill". The whole point is that
it's a skill.
