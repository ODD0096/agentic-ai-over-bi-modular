# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Connection credentials encrypted at rest (review of 11 Nov 2026, S6; roadmap spec 0.5).

Without Vault, a UI-managed connection is stored as JSON on its ``catalog_database`` row. Its secret fields
(:data:`SECRET_FIELDS`) never sit there readable: they are moved into one ``_secrets`` envelope

    {"_secrets": {"v": 1, "dek": <data key, encrypted with the master key>, "ct": <secrets, encrypted with the data key>}}

- a fresh data key (Fernet: AES-128-CBC + HMAC-SHA256) per write;
- the data key encrypted with the master key from ``CONNECTION_ENCRYPTION_KEY`` (a Fernet key; several,
  comma-separated, rotate: the first encrypts, every one decrypts);
- the rest of the connection (engine, host, database, schema filters) stays readable for listings.

Rows written before this module are migrated in place the first time they are read with a key configured. A value
decrypted here is returned to the caller and never logged. Vault, when configured, is unchanged: it holds the
credentials and the row holds none.
"""

from __future__ import annotations

import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

KEY_ENV = "CONNECTION_ENCRYPTION_KEY"
ENVELOPE = "_secrets"
VERSION = 1

#: The fields of a connection that are credentials.
SECRET_FIELDS = frozenset(
    {
        "password",
        "password_env",
        "private_key",
        "private_key_passphrase",
        "truststore_password",
    }
)


class CredentialKeyMissing(RuntimeError):
    """No usable ``CONNECTION_ENCRYPTION_KEY``: credentials can be neither stored nor read."""


class CredentialDecryptError(RuntimeError):
    """The envelope does not open with the configured key(s)."""


def _master() -> MultiFernet | None:
    raw = [k.strip() for k in (os.environ.get(KEY_ENV) or "").split(",") if k.strip()]
    if not raw:
        return None
    try:
        return MultiFernet([Fernet(k.encode("ascii")) for k in raw])
    except (ValueError, TypeError) as exc:
        raise CredentialKeyMissing(f"{KEY_ENV} is not a valid Fernet key (32 url-safe base64 bytes)") from exc


def key_configured() -> bool:
    try:
        return _master() is not None
    except CredentialKeyMissing:
        return False


def generate_key() -> str:
    """A new master key, for ``CONNECTION_ENCRYPTION_KEY``."""
    return Fernet.generate_key().decode("ascii")


def has_plain_secrets(connection: dict[str, Any]) -> bool:
    return any(str(connection.get(f) or "").strip() for f in SECRET_FIELDS)


def is_encrypted(connection: dict[str, Any]) -> bool:
    return isinstance(connection.get(ENVELOPE), dict)


def encrypt(connection: dict[str, Any]) -> dict[str, Any]:
    """The connection with its secret fields sealed in an envelope. Raises :class:`CredentialKeyMissing` when there
    is a secret to seal and no key."""
    secrets = {f: connection[f] for f in SECRET_FIELDS if str(connection.get(f) or "").strip()}
    rest = {k: v for k, v in connection.items() if k not in SECRET_FIELDS}
    if not secrets:
        return rest
    master = _master()
    if master is None:
        raise CredentialKeyMissing(f"{KEY_ENV} is not set: a password is never stored in plain text")
    dek = Fernet.generate_key()
    rest[ENVELOPE] = {
        "v": VERSION,
        "dek": master.encrypt(dek).decode("ascii"),
        "ct": Fernet(dek).encrypt(json.dumps(secrets).encode("utf-8")).decode("ascii"),
    }
    return rest


def decrypt(connection: dict[str, Any]) -> dict[str, Any]:
    """The connection with its secrets back in place (a row without an envelope is returned unchanged)."""
    envelope = connection.get(ENVELOPE)
    if not isinstance(envelope, dict):
        return connection
    master = _master()
    if master is None:
        raise CredentialKeyMissing(f"{KEY_ENV} is not set: stored credentials cannot be read")
    try:
        dek = master.decrypt(str(envelope["dek"]).encode("ascii"))
        secrets = json.loads(Fernet(dek).decrypt(str(envelope["ct"]).encode("ascii")))
    except (InvalidToken, KeyError, ValueError) as exc:
        raise CredentialDecryptError("stored credentials do not open with the configured key") from exc
    out = {k: v for k, v in connection.items() if k != ENVELOPE}
    out.update(secrets)
    return out


__all__ = [
    "ENVELOPE",
    "KEY_ENV",
    "SECRET_FIELDS",
    "CredentialDecryptError",
    "CredentialKeyMissing",
    "decrypt",
    "encrypt",
    "generate_key",
    "has_plain_secrets",
    "is_encrypted",
    "key_configured",
]
