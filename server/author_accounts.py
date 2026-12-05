"""Community hole authors paired with site accounts: the only code that writes
`author_accounts`.

An author is the slug a community hole's catalog entry credits, which the registry
(`data/catalog/authors.json`, `golf.randomizer.authors`) names. An admin pairs it with the
account of the person behind it, by hand, since a Discord display name can change at any
time and the two need not match. The pairing holds the account's `users.id`, which never
changes, so a rename on Discord leaves it as it was. One author per account and one
account per author. Pairing and unpairing are admin actions, logged through
`server/audit.py` in the same transaction. See ADR 0041.
"""

import sqlite3
from dataclasses import dataclass

from . import audit
from .db import Database
from .seeds import utc_now
from .users import COLUMNS, User


class PairingError(ValueError):
    """A pairing that would give an author or an account a second partner."""


@dataclass(frozen=True)
class Pairing:
    author: str
    user: User
    paired_at: str


_USER_NAMES = [name.strip() for name in COLUMNS.split(",")]
_USER_COLUMNS = ", ".join(f"users.{name}" for name in _USER_NAMES)


def _pairing(row: sqlite3.Row) -> Pairing:
    user = User(**{name: row[name] for name in _USER_NAMES})
    return Pairing(row["author"], user, row["paired_at"])


def pairings(db: Database) -> dict[str, Pairing]:
    """Every pairing, by author."""
    with db.transaction() as conn:
        rows = conn.execute(
            f"""
            SELECT author_accounts.author, author_accounts.paired_at, {_USER_COLUMNS}
            FROM author_accounts JOIN users ON users.id = author_accounts.user_id
            ORDER BY author_accounts.author
            """
        ).fetchall()
    return {row["author"]: _pairing(row) for row in rows}


def author_for_user(db: Database, user_id: int) -> str | None:
    """The author an account is paired with, if any."""
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT author FROM author_accounts WHERE user_id = ?", (user_id,)
        ).fetchone()
    return None if row is None else row["author"]


def pair_author(
    db: Database, author: str, user_id: int, admin_id: int, now: str | None = None
) -> None:
    """Pair `author` with an account and log it. Raises KeyError for a missing account,
    PairingError when either is already paired. The caller checks the author is
    registered."""
    paired_at = now or utc_now()
    with db.transaction() as conn:
        user = conn.execute(
            f"SELECT {COLUMNS} FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise KeyError(user_id)
        taken = conn.execute(
            "SELECT author, user_id FROM author_accounts WHERE author = ? OR user_id = ?",
            (author, user_id),
        ).fetchone()
        if taken is not None:
            raise PairingError(
                f"{taken['author']} is already paired with account {taken['user_id']}"
            )
        conn.execute(
            "INSERT INTO author_accounts (author, user_id, paired_at) VALUES (?, ?, ?)",
            (author, user_id, paired_at),
        )
        audit.record(
            conn,
            admin_id,
            audit.PAIR,
            audit.AUTHOR,
            author,
            paired_at,
            detail={"user_id": user_id, "discord_id": user["discord_id"]},
        )


def unpair_author(
    db: Database, author: str, admin_id: int, now: str | None = None
) -> None:
    """Drop an author's pairing and log it. Raises KeyError when it has none."""
    unpaired_at = now or utc_now()
    with db.transaction() as conn:
        row = conn.execute(
            "DELETE FROM author_accounts WHERE author = ? RETURNING user_id", (author,)
        ).fetchone()
        if row is None:
            raise KeyError(author)
        audit.record(
            conn,
            admin_id,
            audit.UNPAIR,
            audit.AUTHOR,
            author,
            unpaired_at,
            detail={"user_id": row["user_id"]},
        )
