"""Unit tests for server/author_accounts.py: pairing community hole authors with accounts."""

import pytest

from server import audit
from server.author_accounts import (
    PairingError,
    author_for_user,
    pair_author,
    pairings,
    unpair_author,
)
from server.db import Database
from server.users import sign_in


@pytest.fixture
def db():
    database = Database(":memory:")
    database.migrate()
    return database


def account(db, name: str) -> int:
    return sign_in(db, f"id_{name}", name, None, None).id


def test_a_pairing_survives_a_rename_on_discord(db):
    alice, admin = account(db, "alice"), account(db, "admin")
    pair_author(db, "pinesfan", alice, admin, now="2026-12-05T12:00:00Z")
    sign_in(db, "id_alice", "alice", "A New Name", None)
    pairing = pairings(db)["pinesfan"]
    assert (pairing.user.id, pairing.user.display_name) == (alice, "A New Name")
    assert pairing.paired_at == "2026-12-05T12:00:00Z"
    assert author_for_user(db, alice) == "pinesfan"


def test_one_author_per_account_and_one_account_per_author(db):
    alice, bob, admin = account(db, "alice"), account(db, "bob"), account(db, "admin")
    pair_author(db, "pinesfan", alice, admin)
    with pytest.raises(PairingError):
        pair_author(db, "pinesfan", bob, admin)
    with pytest.raises(PairingError):
        pair_author(db, "other", alice, admin)
    with pytest.raises(KeyError):
        pair_author(db, "other", 9999, admin)


def test_pairing_and_unpairing_are_logged(db):
    alice, admin = account(db, "alice"), account(db, "admin")
    pair_author(db, "pinesfan", alice, admin)
    unpair_author(db, "pinesfan", admin)
    assert pairings(db) == {}
    assert author_for_user(db, alice) is None
    with pytest.raises(KeyError):
        unpair_author(db, "pinesfan", admin)
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT action, target_type, target_id FROM admin_actions ORDER BY id"
        ).fetchall()
    assert [tuple(row) for row in rows] == [
        (audit.PAIR, audit.AUTHOR, "pinesfan"),
        (audit.UNPAIR, audit.AUTHOR, "pinesfan"),
    ]
