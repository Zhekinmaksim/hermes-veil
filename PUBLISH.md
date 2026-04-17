# Publishing runbook

Step-by-step to get VEIL from your laptop into
`github.com/Zhekinmaksim/hermes-veil` and then into
`#community-projects-showcase`.

All commands run on **your laptop**, not the VPS.

---

## 1. Prep the local working copy

Unpack the release zip into a fresh directory:

```bash
cd ~/code                                 # or wherever you keep repos
mkdir hermes-veil
cd hermes-veil
unzip ~/Downloads/hermes-veil.zip -d .    # wait, this creates veil/ inside
mv veil/* veil/.[!.]* .                   # flatten: move everything up one level
rmdir veil
```

Structure check — you should see:

```
SKILL.md
README.md
CHANGELOG.md
LICENSE
.gitignore
.github/workflows/test.yml
SHOWCASE_POST.md
scripts/
references/
tests/
demo/
veil-test/
templates/
```

If you see an extra `veil/` subdirectory, repeat the flatten step.

---

## 2. Create the GitHub repo

1. Open https://github.com/new
2. Owner: `Zhekinmaksim`
3. Repository name: `hermes-veil`
4. Description: `Privacy layer for Hermes Agent — encrypt secrets before they hit MEMORY.md`
5. Visibility: **Public**
6. **Do NOT** initialize with a README, .gitignore, or license — we
   already have all three and don't want merge conflicts on the first
   push.
7. Click **Create repository**.

Copy the SSH URL shown on the empty-repo page —
`git@github.com:Zhekinmaksim/hermes-veil.git`.

---

## 3. Initialize and push

Back in the `~/code/hermes-veil` directory:

```bash
git init
git add .
git status                                # sanity check — see what's staged

# Commit as v0.1.0
git commit -m "Initial release: VEIL v0.1.0

Hermes Agent skill that intercepts sensitive values before they reach
memory, encrypts them locally (XChaCha20-Poly1305 + Argon2id), and
resolves them back to plaintext only inside child processes.

- 34 pytest unit tests, all green
- 18 smoke tests on a clean Ubuntu VPS, all green
- 4 trigger tests against claude-sonnet-4.6 on Hermes 0.10.0, all green
- Optional: Solana Memo-program merkle audit log for tamper-evidence

MIT licensed. See CHANGELOG.md for details."

git branch -M main
git remote add origin git@github.com:Zhekinmaksim/hermes-veil.git
git push -u origin main
```

First push triggers the GitHub Actions CI workflow — watch it on the
Actions tab. It should pass on all three Python versions (3.10, 3.11,
3.12). If one fails, it's likely a library version difference; fix
in a follow-up commit before posting.

---

## 4. Tag v0.1.0

After CI is green:

```bash
git tag -a v0.1.0 -m "v0.1.0 — first public release"
git push origin v0.1.0
```

This creates a versioned reference that `hermes skills install
github:Zhekinmaksim/hermes-veil@v0.1.0` can pin against, which some users
prefer over tracking `main`.

---

## 5. Attach screenshots to the repo

Create a `docs/screenshots/` directory and put the five key screenshots
there, so they can be referenced from README and from the Discord post:

```bash
mkdir -p docs/screenshots
cp ~/Desktop/veil-test-1-openai-key.png    docs/screenshots/01-trigger.png
cp ~/Desktop/veil-test-2-github-pat.png    docs/screenshots/02-pattern.png
cp ~/Desktop/veil-test-3-pii-financial.png docs/screenshots/03-pii.png
cp ~/Desktop/veil-test-4-benign-no-seal.png docs/screenshots/04-negative.png
cp ~/Desktop/veil-final-vaultlist.png      docs/screenshots/05-vault.png

git add docs/screenshots/
git commit -m "Add test screenshots for README and showcase post"
git push
```

---

## 6. Post to Discord

1. Open the Nous Research Discord, channel
   `#community-projects-showcase`.
2. Click **Новая публикация** (or **New post** in English).
3. Title: `VEIL — stop leaking secrets through Hermes memory`
4. Body: copy from `SHOWCASE_POST.md` (the "Discord post" section).
5. Attach the five screenshots in this order:
   - `veil-test-1-openai-key.png`
   - `veil-test-2-github-pat.png`
   - `veil-test-3-pii-financial.png`
   - `veil-test-4-benign-no-seal.png`
   - `veil-final-vaultlist.png`
6. Post.

---

## 7. Watch for the first reactions

Things to look out for:

- **`hermes-announcements` pings you.** Sometimes the Nous team links
  interesting community posts. Be ready to answer technical questions
  from Teknium or the core team — they're active in the Discord.
- **"How does this compare to X?"** — look at `SHOWCASE_POST.md`
  section "After posting — follow-ups to prepare for" for the
  prepared answers.
- **False positives or negatives** reported from the detector. If
  someone posts "my X key wasn't caught" or "my Y got falsely sealed",
  open a GitHub issue, add a failing test, fix, ship as v0.1.1.

Don't defend the project too hard in the thread — let it stand on its
own. The best response to "would this work for use case Z?" is usually
"good question, try it and open an issue if it doesn't, I'll prioritize
it."

---

## 8. Tweet / X post (optional, same day)

If you want to cross-post: use the Twitter thread in
`SHOWCASE_POST.md`. Five tweets, two screenshots. Post around 9 AM
Pacific for best visibility in the ML/AI Twitter window. Tag
`@NousResearch` (they often retweet community builds).

---

## What "done" looks like

By end of day:

- [ ] `github.com/Zhekinmaksim/hermes-veil` is public
- [ ] CI workflow passed on all three Python versions
- [ ] `v0.1.0` tag pushed
- [ ] Screenshots uploaded to `docs/screenshots/`
- [ ] Post in `#community-projects-showcase` with five screenshots
- [ ] (optional) Twitter thread posted

That's shipping. Everything after is v0.1.1.
