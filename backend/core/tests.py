"""Compatibilité avec la première version (Node.js) : rien ne doit être perdu au passage à Django."""

from unittest import mock

from core.security import ack_signature, check_password, hash_password, make_token, read_token

# Créés par l'ancien code Node.js (api/_lib.js) avec SESSION_SECRET=compat-secret.
NODE_HASH = (
    "scrypt$b33360c1ca88b3655535974a8fff4155$f5de19fa14df8ce678d7d4c19e61dbbcbb698ba2393b998c38fdd922c103d9d6"
    "8ab34206fefd0ae42269e965897b6f49e34884ce08da32ac2a86d9cca5a11074"
)
NODE_TOKEN = "eyJ1IjoidTAxMjM0NTY3ODlhYmNkZWYiLCJlIjoxODAzODM1NzUxODU2fQ.2khYpyBHXZPv-fTdTWaQGJBez3JmzX26Pm-ITS-7OFg"
NODE_TOKEN_ISSUED_AT = 1_798_651_751  # 30/12/2026, quand le jeton a été créé


def test_old_password_still_works():
    assert check_password("MotDePasse-2026", NODE_HASH)
    assert not check_password("mauvais", NODE_HASH)


def test_new_hash_roundtrip():
    h = hash_password("nouveau-mdp")
    assert h.startswith("scrypt$") and check_password("nouveau-mdp", h)
    assert not check_password("autre", h)


def test_old_session_token_still_valid():
    with mock.patch("core.security.time.time", return_value=NODE_TOKEN_ISSUED_AT):
        assert read_token(NODE_TOKEN) == "u0123456789abcdef"


def test_token_expires_after_60_days():
    with mock.patch("core.security.time.time", return_value=NODE_TOKEN_ISSUED_AT + 61 * 86400):
        assert read_token(NODE_TOKEN) is None


def test_tampered_token_rejected():
    tok = make_token("u1")
    data, sig = tok.split(".")
    assert read_token(tok) == "u1"
    assert read_token(data + "." + sig[:-2] + "AA") is None
    assert read_token("n'importe quoi") is None


def test_ack_signature_matches_node():
    assert ack_signature("u1", "r1", "2026-12-30") == "d396b0731f3f60a2382ff1059d15306d"


def test_garbage_password_hash():
    assert not check_password("x", "")
    assert not check_password("x", "bcrypt$a$b")
    assert not check_password("x", "scrypt$abc$zz")
