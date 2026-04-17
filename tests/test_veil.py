"""
VEIL test suite — covers vault crypto, redaction patterns, resolve modes,
and the happy/edge paths we advertise in SKILL.md.

Run:
    cd <skill_dir> && python -m pytest tests/ -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import redact  # noqa: E402
import veil  # noqa: E402


# ---------- fixtures ------------------------------------------------------


@pytest.fixture
def tmp_vault(tmp_path, monkeypatch):
    vault_path = tmp_path / "vault.age"
    monkeypatch.setenv("VEIL_MASTER_PASSPHRASE", "correct-horse-battery-staple-42")
    monkeypatch.setattr(veil, "cache_passphrase", lambda _pw: None)
    return vault_path


def _run_veil(vault_path: Path, *args, input_bytes: bytes | None = None):
    cmd = [sys.executable, str(SCRIPTS / "veil.py"),
           "--vault", str(vault_path), *args]
    return subprocess.run(cmd, input=input_bytes, capture_output=True,
                          env={**os.environ})


# ---------- core vault ops ------------------------------------------------


class TestVaultLifecycle:
    def test_init_creates_file_with_600_perms(self, tmp_vault):
        r = _run_veil(tmp_vault, "init")
        assert r.returncode == 0, r.stderr.decode()
        assert tmp_vault.exists()
        mode = tmp_vault.stat().st_mode & 0o777
        assert mode == 0o600, f"expected 0o600, got {oct(mode)}"

    def test_init_refuses_to_clobber(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        r = _run_veil(tmp_vault, "init")
        assert r.returncode != 0
        assert b"already exists" in r.stderr

    def test_init_force_overwrites(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        r = _run_veil(tmp_vault, "init", "--force")
        assert r.returncode == 0

    def test_short_passphrase_rejected(self, tmp_vault, monkeypatch):
        monkeypatch.setenv("VEIL_MASTER_PASSPHRASE", "short")
        r = _run_veil(tmp_vault, "init")
        assert r.returncode != 0
        assert b"too short" in r.stderr


class TestSealUnseal:
    def test_seal_then_unseal_roundtrip(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        secret_val = b"postgres://admin:hunter2@db.example.com/prod"
        r = _run_veil(tmp_vault, "seal", "--ref", "pg-prod",
                      "--kind", "connection_string", input_bytes=secret_val)
        assert r.returncode == 0, r.stderr.decode()
        r = _run_veil(tmp_vault, "unseal", "pg-prod")
        assert r.returncode == 0
        assert r.stdout == secret_val

    def test_seal_collision_without_replace(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "k1", input_bytes=b"v1")
        r = _run_veil(tmp_vault, "seal", "--ref", "k1", input_bytes=b"v2")
        assert r.returncode != 0
        assert b"already exists" in r.stderr

    def test_seal_replace_works(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "k1", input_bytes=b"v1")
        r = _run_veil(tmp_vault, "seal", "--ref", "k1", "--replace",
                      input_bytes=b"v2")
        assert r.returncode == 0
        r = _run_veil(tmp_vault, "unseal", "k1")
        assert r.stdout == b"v2"

    def test_unseal_unknown_ref_fails(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        r = _run_veil(tmp_vault, "unseal", "nothing")
        assert r.returncode != 0
        assert b"not found" in r.stderr

    def test_wrong_passphrase_fails_cleanly(self, tmp_vault, monkeypatch):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "x", input_bytes=b"secret")
        monkeypatch.setenv("VEIL_MASTER_PASSPHRASE", "wrong-passphrase-example")
        r = _run_veil(tmp_vault, "unseal", "x")
        assert r.returncode != 0
        assert b"decryption failed" in r.stderr


class TestVerifyAndScrub:
    def test_verify_passes(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "a", input_bytes=b"aaa")
        _run_veil(tmp_vault, "seal", "--ref", "b", input_bytes=b"bbb")
        r = _run_veil(tmp_vault, "verify")
        assert r.returncode == 0
        assert b"2 ref(s) verified" in r.stdout

    def test_scrub_blocks_unseal(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "burned", input_bytes=b"leaked")
        r = _run_veil(tmp_vault, "scrub", "burned")
        assert r.returncode == 0
        r = _run_veil(tmp_vault, "unseal", "burned")
        assert r.returncode != 0
        assert b"compromised" in r.stderr


class TestRotation:
    def test_rotate_reencrypts_under_new_passphrase(self, tmp_vault, monkeypatch):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "k", input_bytes=b"value")
        monkeypatch.setenv("VEIL_NEW_PASSPHRASE", "new-long-passphrase-123")
        r = _run_veil(tmp_vault, "rotate")
        assert r.returncode == 0
        r = _run_veil(tmp_vault, "unseal", "k")
        assert r.returncode != 0
        monkeypatch.setenv("VEIL_MASTER_PASSPHRASE", "new-long-passphrase-123")
        r = _run_veil(tmp_vault, "unseal", "k")
        assert r.returncode == 0
        assert r.stdout == b"value"


# ---------- redaction -----------------------------------------------------


class TestRedactSecrets:
    def test_openai_key_detected(self):
        text = "my openai key is sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz1234567890"
        r = redact.redact(text)
        assert r["has_sensitive"] is True
        assert len(r["items"]) == 1
        assert r["items"][0]["kind"] == "api_key"
        assert r["items"][0]["provider"] == "openai"
        assert "sk-proj-" not in r["redacted"]
        assert "{{veil:" in r["redacted"]

    def test_anthropic_key_detected(self):
        text = "key: sk-ant-api03-ABCDEFghijKLMNOPqrstUVWXYZ01234567"
        r = redact.redact(text)
        assert r["has_sensitive"] is True
        assert r["items"][0]["provider"] == "anthropic"

    def test_aws_access_key(self):
        r = redact.redact("AKIAIOSFODNN7EXAMPLE with a secret")
        assert r["has_sensitive"] is True
        assert any(i["provider"] == "aws" for i in r["items"])

    def test_postgres_uri(self):
        text = "connect to postgres://dbuser:s3cret@10.0.0.1:5432/mydb"
        r = redact.redact(text)
        assert r["has_sensitive"] is True
        assert r["items"][0]["kind"] == "connection_string"
        assert r["redacted"].count("{{veil:") == 1

    def test_pem_block(self):
        text = (
            "here: -----BEGIN RSA PRIVATE KEY-----\n"
            "MIIEowIBAAKCAQEA1234567890abcdef\nasdf\n"
            "-----END RSA PRIVATE KEY-----\nokay"
        )
        r = redact.redact(text)
        assert r["has_sensitive"] is True
        assert r["items"][0]["kind"] == "private_key"

    def test_jwt(self):
        jwt = ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NSJ9."
               "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c")
        r = redact.redact(f"token: {jwt}")
        assert r["has_sensitive"] is True
        assert r["items"][0]["kind"] == "token"

    def test_clean_text_not_flagged(self):
        r = redact.redact("User prefers TypeScript. Project at ~/code/api.")
        assert r["has_sensitive"] is False
        assert r["items"] == []


class TestRedactPII:
    def test_email_alone_low_confidence(self):
        r = redact.redact("contact alice@example.com for details")
        assert r["has_sensitive"] is False

    def test_email_with_financial_context_redacted(self):
        r = redact.redact("alice@example.com pays $50000 monthly")
        assert r["has_sensitive"] is True
        assert any(i["kind"] == "pii" for i in r["items"])

    def test_email_with_explicit_cue_redacted(self):
        r = redact.redact("remember privately: client email is bob@corp.com")
        assert r["has_sensitive"] is True

    def test_evm_address_with_amount(self):
        r = redact.redact("send 5 ETH to 0x742d35Cc6634C0532925a3b844Bc9e7595f7F2b8")
        assert r["has_sensitive"] is True


class TestRedactPlacement:
    def test_multiple_secrets_get_distinct_refs(self):
        text = ("key1=sk-proj-aaaaaaaaaaaaaaaaaaaa "
                "key2=sk-proj-bbbbbbbbbbbbbbbbbbbb")
        r = redact.redact(text)
        assert len(r["items"]) == 2
        assert r["items"][0]["ref"] != r["items"][1]["ref"]

    def test_redacted_text_preserves_surrounding_words(self):
        text = "please save this: sk-proj-AbCdEfGhIjKlMnOpQrStUv and thanks"
        r = redact.redact(text)
        assert r["redacted"].startswith("please save this: ")
        assert r["redacted"].endswith(" and thanks")


# ---------- resolve -------------------------------------------------------


class TestResolve:
    def _run_resolve(self, tmp_vault, *args):
        cmd = [sys.executable, str(SCRIPTS / "resolve.py"),
               "--vault", str(tmp_vault), *args]
        return subprocess.run(cmd, capture_output=True, env={**os.environ})

    def test_scan_lists_refs(self, tmp_vault):
        r = self._run_resolve(tmp_vault, "--scan", "--input",
                              "hi {{veil:foo-1234}} and {{veil:bar-5678}}")
        assert r.returncode == 0
        data = json.loads(r.stdout)
        assert data["refs"] == ["foo-1234", "bar-5678"]

    def test_exec_substitutes_secret(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "greet",
                  input_bytes=b"hello-world")
        r = self._run_resolve(tmp_vault, "--exec",
                              "printf '%s' '{{veil:greet}}'")
        assert r.returncode == 0
        assert r.stdout == b"hello-world"

    def test_exec_missing_ref(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        r = self._run_resolve(tmp_vault, "--exec",
                              "echo '{{veil:ghost-0000}}'")
        assert r.returncode != 0
        assert b"not found" in r.stderr

    def test_env_mode(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "tok-1234",
                  input_bytes=b"sekret")
        r = self._run_resolve(tmp_vault, "--env", "MY_TOKEN=tok-1234",
                              "--", "sh", "-c", "echo $MY_TOKEN")
        assert r.returncode == 0
        assert r.stdout.strip() == b"sekret"

    def test_exec_does_not_leak_on_stderr(self, tmp_vault):
        _run_veil(tmp_vault, "init")
        _run_veil(tmp_vault, "seal", "--ref", "quiet",
                  input_bytes=b"do-not-leak-me")
        r = self._run_resolve(tmp_vault, "--exec",
                              "true  # {{veil:quiet}}")
        assert r.returncode == 0
        assert b"do-not-leak-me" not in r.stdout
        assert b"do-not-leak-me" not in r.stderr


# ---------- merkle --------------------------------------------------------


class TestMerkle:
    def test_merkle_deterministic(self):
        from onchain import merkle_root
        a = merkle_root([b"one", b"two", b"three", b"four"])
        b = merkle_root([b"one", b"two", b"three", b"four"])
        assert a == b
        assert len(a) == 32

    def test_merkle_changes_with_data(self):
        from onchain import merkle_root
        a = merkle_root([b"one", b"two"])
        b = merkle_root([b"one", b"three"])
        assert a != b

    def test_merkle_handles_odd_count(self):
        from onchain import merkle_root
        r = merkle_root([b"solo"])
        assert len(r) == 32
        r2 = merkle_root([b"a", b"b", b"c"])
        assert len(r2) == 32


# ---------- integration: the showcased workflow --------------------------


class TestEndToEndFlow:
    def test_full_lifecycle(self, tmp_vault):
        user_said = (
            "Remember privately: my Postgres prod URL is "
            "postgres://admin:hunter2@db.example.com:5432/prod "
            "and my OpenAI key is sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz1234567890"
        )
        detection = redact.redact(user_said)
        assert detection["has_sensitive"] is True
        assert len(detection["items"]) == 2

        _run_veil(tmp_vault, "init")
        for item in detection["items"]:
            r = _run_veil(tmp_vault, "seal",
                          "--ref", item["ref"], "--kind", item["kind"],
                          input_bytes=item["plaintext"].encode("utf-8"))
            assert r.returncode == 0

        assert "hunter2" not in detection["redacted"]
        assert "sk-proj-" not in detection["redacted"]
        assert detection["redacted"].count("{{veil:") == 2

        for item in detection["items"]:
            r = _run_veil(tmp_vault, "unseal", item["ref"])
            assert r.returncode == 0
            assert r.stdout.decode("utf-8") == item["plaintext"]

        r = _run_veil(tmp_vault, "verify")
        assert r.returncode == 0
