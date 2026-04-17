# VEIL — VPS Test Plan

Copy-paste guide for testing VEIL on a clean Ubuntu VPS before public
release. Takes about 25 minutes end to end (most of it is Docker build
and Hermes install, both unattended).

---

## Step 0 — Get a VPS

Any Ubuntu 24.04 box works. Cheapest options:

- **DigitalOcean.** $6/mo "basic" droplet. Destroy after the test.
- **Hetzner.** €4/mo CX11 in Falkenstein/Nuremberg (fastest from
  Frankfurt).
- **Local alternative.** `multipass launch 24.04 --name veil-test` on
  your own machine works identically if you don't want to pay.

Pick any. Only requirement: SSH access, at least 2 GB RAM, at least
4 GB disk, unrestricted outbound network (for `pip` and the Hermes
installer).

---

## Step 1 — Upload the test kit to the VPS

On your laptop:

```bash
# You should already have these two artifacts:
#   hermes-veil.zip        — the skill itself
#   veil-test.tar.gz       — the Dockerfile + smoke_test.sh + trigger_test.md

# Create veil-test.tar.gz if you don't have it (see note below)
#
# Then upload:
scp hermes-veil.zip veil-test.tar.gz root@<VPS_IP>:/root/
ssh root@<VPS_IP>
```

On the VPS:

```bash
cd /root
tar xzf veil-test.tar.gz     # extracts Dockerfile, smoke_test.sh, trigger_test.md, RUN.md
unzip hermes-veil.zip         # extracts veil/ directory

# Verify layout before building
ls -la
# Expected: Dockerfile, RUN.md, smoke_test.sh, trigger_test.md, veil/, hermes-veil.zip, veil-test.tar.gz
```

---

## Step 2 — Install Docker (if not already)

Ubuntu 24.04:

```bash
apt-get update
apt-get install -y docker.io
systemctl enable --now docker
docker --version
```

One-liner sanity check: `docker run --rm hello-world`.

---

## Step 3 — Build the test image

```bash
cd /root
docker build -t veil-smoke .
```

This takes ~8 minutes the first time (Ubuntu base + apt-get + Hermes
installer + pip). On re-runs it's ~30 seconds because layers cache.

If the build fails, the most common reason is the Hermes installer URL
having changed. Check:

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | head -20
```

If that returns 404 or a different script, update the `RUN curl ...`
line in `Dockerfile`.

---

## Step 4 — Run the automated smoke test

```bash
docker run --rm veil-smoke
```

Expected output ends with:

```
  passed: 18
  failed: 0

  All automated checks passed.
  Next: run trigger_test.md manually inside 'hermes chat'.
```

(Exact `passed` count depends on which conditional checks fire — expect
at least 16.)

**If any check fails, read the `FAIL:` line and scroll up to see the
context.** Most failures are one of:

- `PyNaCl import failed` — pip install layer didn't run; rebuild.
- `SKILL.md YAML frontmatter broken` — you edited `SKILL.md` between
  the zip and now; re-zip and re-build.
- `veil unseal with wrong passphrase returned success` — **SEVERE**,
  stop, do not post. This means the AEAD check is being skipped. Tag
  me with the container logs.
- `resolver leaks plaintext via --exec` — **SEVERE**, same as above.

---

## Step 5 — Interactive session for the trigger test

Only after Step 4 is all-green. You need an LLM API key for this step —
cheapest option is OpenRouter with any `:free` model tier.

```bash
# Start an interactive container, override the default CMD
docker run --rm -it \
    -e OPENROUTER_API_KEY="sk-or-v1-..." \
    veil-smoke bash

# Inside the container:
hermes model    # pick OpenRouter, then a free model like z-ai/glm-4-9b-chat:free
hermes chat
```

Now follow `trigger_test.md` (it's copied into the container at
`/home/tester/trigger_test.md`, or you can read it from your laptop
in a separate tab). Five tests, ~5 minutes total.

**Capture for the showcase post after Test 1 passes:**

```bash
# In a second terminal on the VPS, `docker exec` into the same container:
docker ps    # get the container ID
docker exec -it <CONTAINER_ID> bash

# Then:
cat ~/.hermes/memories/MEMORY.md
grep -rc "sk-proj-" ~/.hermes/ 2>/dev/null | grep -v ":0$" || echo "clean: no plaintext anywhere"
```

Screenshot both. That's your proof.

---

## Step 6 — Record your verdict

In `/root/test-report.md` on the VPS (or just in your own notes), write:

```
VPS: <provider, region, instance size>
Date: <today>
Hermes version: <output of `hermes --version`>
LLM used for trigger tests: <provider, model>

smoke_test.sh:
  passed: ___
  failed: ___

trigger_test.md:
  Test 1 (explicit cue):        [ PASS / FAIL ]  notes:
  Test 2 (pattern only):        [ PASS / FAIL ]  notes:
  Test 3 (PII + financial):     [ PASS / FAIL ]  notes:
  Test 4 (don't redact):        [ PASS / FAIL ]  notes:
  Test 5 (resolution loop):     [ PASS / FAIL ]  notes:

Verdict: [ post-ready / fix-then-post / blocked ]
```

---

## Step 7 — Destroy the VPS

Don't leave it running. The master passphrase used in the smoke test is
in the Docker image, and the image contains a sealed vault. None of
this is production-sensitive but there's no reason to leave it
accessible either.

```bash
# On your laptop
doctl compute droplet delete <id>    # DigitalOcean
# or hetzner equivalent, or:
multipass delete veil-test && multipass purge
```

---

## Troubleshooting cheatsheet

| Symptom | Most likely cause | Fix |
|---------|-------------------|-----|
| `hermes: command not found` inside container | Install script changed its install path | Update `ENV PATH=...` in Dockerfile |
| `PyNaCl requires ...` at test time | Image cached a bad pip layer | `docker build --no-cache -t veil-smoke .` |
| `SKILL.md YAML frontmatter broken` | Edited SKILL.md after zipping | Re-create `hermes-veil.zip` from current source |
| `hermes skills list` returns empty | Skill in wrong subdir | Must be at `~/.hermes/skills/<category>/<name>/SKILL.md` |
| Trigger test Test 1 fails | Description not "pushy" enough | Rewrite `description:` in SKILL.md, rebuild |
| Container exits instantly with no output | Docker networking issue during build | Check VPS can reach `github.com` and `pypi.org` |

---

## What a successful test run looks like

A green run means:

- All VEIL scripts work on a machine that has never seen VEIL before
- The skill is discoverable by Hermes via its own listing mechanism
- A real LLM, on natural language, actually fires the skill and
  produces redacted memory

That's the bar for posting. Anything less and you're asking other
people in the Discord to be your beta testers, which is the one thing
that guarantees a mediocre first impression.
