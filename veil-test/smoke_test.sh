#!/usr/bin/env bash
#
# VEIL smoke test. Runs inside the Docker container (or on any fresh
# Ubuntu with Hermes + VEIL installed). No LLM API key required.
#
# Exit 0 on full success, 1 on first failure. Each section prints
# either `PASS: <check>` or `FAIL: <check>` so the log is greppable.

set -u
set -o pipefail

SKILL_DIR="${HOME}/.hermes/skills/security/veil"
VAULT="${HOME}/.hermes/.veil/vault.age"
MEMORY="${HOME}/.hermes/memories/MEMORY.md"

PASS=0
FAIL=0
FAILED_CHECKS=()

pass() { echo "PASS: $1"; PASS=$((PASS+1)); }
fail() { echo "FAIL: $1"; FAIL=$((FAIL+1)); FAILED_CHECKS+=("$1"); }

section() {
    echo
    echo "=============================================================="
    echo "  $1"
    echo "=============================================================="
}

# -------------------------------------------------------------------
section "0. Environment sanity"
# -------------------------------------------------------------------

if command -v hermes >/dev/null 2>&1; then
    pass "hermes binary on PATH ($(which hermes))"
    hermes --version 2>/dev/null | head -1 || true
else
    fail "hermes binary not on PATH"
    echo "   PATH=$PATH"
    echo "   Checked ~/.local/bin and ~/.hermes/bin:"
    ls -la "${HOME}/.local/bin/hermes" 2>/dev/null || echo "   not at ~/.local/bin/hermes"
    ls -la "${HOME}/.hermes/bin/hermes" 2>/dev/null || echo "   not at ~/.hermes/bin/hermes"
fi

if python3 -c "import nacl" 2>/dev/null; then
    pass "PyNaCl importable"
else
    fail "PyNaCl import failed"
fi

if [[ -d "$SKILL_DIR" ]]; then
    pass "skill directory present at $SKILL_DIR"
else
    fail "skill directory missing at $SKILL_DIR"
    exit 1  # nothing else will work
fi

# -------------------------------------------------------------------
section "1. SKILL.md structural validity"
# -------------------------------------------------------------------

if [[ -f "$SKILL_DIR/SKILL.md" ]]; then
    pass "SKILL.md exists"
else
    fail "SKILL.md missing"
    exit 1
fi

# Extract the YAML frontmatter (between the first two `---` lines) and parse it
python3 - <<'PY' && pass "SKILL.md YAML frontmatter parses" || fail "SKILL.md YAML frontmatter broken"
import sys, re
try:
    import yaml
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "--user", "--break-system-packages", "-q", "pyyaml"])
    import yaml

path = __import__("os").path.expanduser("~/.hermes/skills/security/veil/SKILL.md")
text = open(path, encoding="utf-8").read()
m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
if not m:
    print("no frontmatter delimiters found")
    sys.exit(1)

meta = yaml.safe_load(m.group(1))
required = ["name", "description", "version", "metadata"]
missing = [k for k in required if k not in meta]
if missing:
    print(f"missing required keys: {missing}")
    sys.exit(1)

assert meta["name"] == "veil", f"unexpected name: {meta['name']}"
assert "hermes" in meta["metadata"], "metadata.hermes block missing"
print(f"   name={meta['name']}  version={meta['version']}  category={meta['metadata']['hermes'].get('category')}")
PY

# -------------------------------------------------------------------
section "2. Internal pytest suite"
# -------------------------------------------------------------------

cd "$SKILL_DIR"
if python3 -m pytest tests/ -q --tb=line > /tmp/pytest.log 2>&1; then
    LAST=$(tail -1 /tmp/pytest.log)
    pass "pytest suite ($LAST)"
else
    fail "pytest suite failed — see /tmp/pytest.log"
    tail -30 /tmp/pytest.log
fi

# -------------------------------------------------------------------
section "3. Vault lifecycle (non-interactive)"
# -------------------------------------------------------------------

# Use a throwaway passphrase via env var so no TTY prompts.
export VEIL_MASTER_PASSPHRASE="smoke-test-passphrase-32chars-ok"

# Clean slate
rm -rf "${HOME}/.hermes/.veil"

if python3 "$SKILL_DIR/scripts/veil.py" init > /tmp/init.log 2>&1; then
    pass "veil init"
else
    fail "veil init"
    cat /tmp/init.log
fi

if [[ -f "$VAULT" ]]; then
    pass "vault file created at $VAULT"
    MODE=$(stat -c '%a' "$VAULT")
    if [[ "$MODE" == "600" ]]; then
        pass "vault permissions are 0o600"
    else
        fail "vault permissions are $MODE, expected 600"
    fi
else
    fail "vault file not created"
fi

# Seal something
if echo -n "postgres://admin:hunter2@db.example.com/prod" | \
   python3 "$SKILL_DIR/scripts/veil.py" seal --ref pg-test --kind connection_string > /tmp/seal.log 2>&1; then
    pass "veil seal (connection string)"
else
    fail "veil seal"
    cat /tmp/seal.log
fi

# Unseal and check roundtrip
UNSEALED=$(python3 "$SKILL_DIR/scripts/veil.py" unseal pg-test 2>/tmp/unseal.err)
if [[ "$UNSEALED" == "postgres://admin:hunter2@db.example.com/prod" ]]; then
    pass "veil unseal roundtrip"
else
    fail "veil unseal — got: $UNSEALED"
    cat /tmp/unseal.err 2>/dev/null
fi

# List should not show the plaintext
LIST_OUT=$(python3 "$SKILL_DIR/scripts/veil.py" list)
if echo "$LIST_OUT" | grep -q "pg-test" && ! echo "$LIST_OUT" | grep -q "hunter2"; then
    pass "veil list shows refs without plaintext"
else
    fail "veil list output wrong:"
    echo "$LIST_OUT"
fi

# Verify
if python3 "$SKILL_DIR/scripts/veil.py" verify > /tmp/verify.log 2>&1; then
    pass "veil verify"
else
    fail "veil verify"
    cat /tmp/verify.log
fi

# Wrong passphrase must fail cleanly
if VEIL_MASTER_PASSPHRASE="wrong-passphrase-zzzzzzzz" \
   python3 "$SKILL_DIR/scripts/veil.py" unseal pg-test > /dev/null 2>&1; then
    fail "veil unseal with wrong passphrase returned success (SEVERE)"
else
    pass "veil unseal with wrong passphrase fails as expected"
fi

# Scrub
if python3 "$SKILL_DIR/scripts/veil.py" scrub pg-test > /tmp/scrub.log 2>&1; then
    pass "veil scrub"
else
    fail "veil scrub"
    cat /tmp/scrub.log
fi

# Post-scrub unseal must fail
if python3 "$SKILL_DIR/scripts/veil.py" unseal pg-test > /dev/null 2>&1; then
    fail "unseal after scrub still works (SEVERE)"
else
    pass "unseal after scrub correctly blocked"
fi

# -------------------------------------------------------------------
section "4. Redactor pattern coverage"
# -------------------------------------------------------------------

python3 - <<'PY' && pass "redactor smoke patterns" || fail "redactor smoke patterns"
import sys, json, subprocess, os
script = os.path.expanduser("~/.hermes/skills/security/veil/scripts/redact.py")

cases = [
    ("openai-key",    "remember privately: sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz1234567890",
     lambda r: any(i["provider"] == "openai" for i in r["items"])),
    ("anthropic-key", "key: sk-ant-api03-ABCDEFghijKLMNOPqrstUVWXYZ01234567",
     lambda r: any(i["provider"] == "anthropic" for i in r["items"])),
    ("pg-uri",        "connect to postgres://u:p@h/db",
     lambda r: any(i["kind"] == "connection_string" for i in r["items"])),
    ("clean-text",    "user prefers dark mode and TypeScript",
     lambda r: r["has_sensitive"] is False),
    ("email-financial", "bob@acme.corp pays $5000 monthly",
     lambda r: r["has_sensitive"] is True),
]

failed = []
for name, text, check in cases:
    out = subprocess.check_output([sys.executable, script, "--input", text])
    result = json.loads(out)
    if check(result):
        print(f"   ok: {name}")
    else:
        print(f"   FAIL: {name} — got {result}")
        failed.append(name)

sys.exit(1 if failed else 0)
PY

# -------------------------------------------------------------------
section "5. Resolver privacy guarantee"
# -------------------------------------------------------------------

# Seal a very distinctive value, then exec a command that should NOT print it,
# and grep the output to confirm the secret did not leak.

echo -n "SMOKE-TEST-SECRET-MUST-NOT-LEAK" | \
    python3 "$SKILL_DIR/scripts/veil.py" seal --ref leak-probe --kind secret > /dev/null

# Run a resolve --exec with the placeholder inside a shell comment.
# The command is `true` with the secret in a comment — if resolve.py or shell
# interpolation accidentally prints the substituted command, we catch it.
OUT=$(python3 "$SKILL_DIR/scripts/resolve.py" --exec "true  # {{veil:leak-probe}}" 2>&1)
if echo "$OUT" | grep -q "SMOKE-TEST-SECRET-MUST-NOT-LEAK"; then
    fail "resolver leaks plaintext via --exec (SEVERE)"
    echo "   leaked output: $OUT"
else
    pass "resolver --exec does not leak plaintext to stdout/stderr"
fi

# Test --env mode: secret lands in child's env, child reads and echoes.
# Here we EXPECT the echo to print it — we are only checking the pipeline works.
ENV_OUT=$(python3 "$SKILL_DIR/scripts/resolve.py" --env PROBE=leak-probe -- sh -c 'printf "%s" "$PROBE"')
if [[ "$ENV_OUT" == "SMOKE-TEST-SECRET-MUST-NOT-LEAK" ]]; then
    pass "resolver --env delivers plaintext to child process"
else
    fail "resolver --env did not deliver plaintext — got: $ENV_OUT"
fi

# -------------------------------------------------------------------
section "6. Hermes-side skill discovery"
# -------------------------------------------------------------------
#
# This does NOT call the LLM. It only checks that Hermes can enumerate
# the skill via its own listing mechanism. Requires `hermes` on PATH.
#

if command -v hermes >/dev/null 2>&1; then
    # `hermes skills list` is the offline enumeration path (no LLM call).
    # Different Hermes versions name this differently; we try both.
    if hermes skills list 2>/dev/null | grep -qi "veil"; then
        pass "hermes skills list includes veil"
    elif hermes skills --help 2>/dev/null | grep -qi "list"; then
        # skills subcommand exists but output doesn't mention veil
        fail "hermes skills list did not include veil"
        hermes skills list 2>&1 | head -20
    else
        echo "SKIP: hermes skills list not supported on this version"
    fi
else
    echo "SKIP: hermes not on PATH, skipping Hermes-side discovery check"
fi

# -------------------------------------------------------------------
section "Summary"
# -------------------------------------------------------------------
echo
echo "  passed: $PASS"
echo "  failed: $FAIL"
if [[ $FAIL -gt 0 ]]; then
    echo
    echo "  failed checks:"
    for c in "${FAILED_CHECKS[@]}"; do
        echo "    - $c"
    done
    exit 1
fi
echo
echo "  All automated checks passed."
echo "  Next: run trigger_test.md manually inside 'hermes chat'."
exit 0
