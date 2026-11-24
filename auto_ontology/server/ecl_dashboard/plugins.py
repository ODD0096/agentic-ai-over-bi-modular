"""Plugins: the tools ECL Narrator can work across — databases, SharePoint, Outlook and Gmail.

Databases are the app's own connections (read live, credential-free). SharePoint, Outlook and Gmail
are connected per person through OAuth 2.0 (authorization code with PKCE, read-only scopes):

- an administrator stores the organisation's app registration once (``plugin_app``); its secret is
  encrypted and never leaves the server;
- each person connects their own account (``plugin_connection``); tokens are encrypted and never
  leave the server;
- ``connect`` hands back the provider's sign-in URL with a one-time state (10 minutes) bound to the
  person; ``callback`` checks that state, exchanges the code and reads the account's address.

Identity comes from the private Next.js gateway: ``x-auto-ontology-user-id`` names the person,
``x-ecl-admin`` says the gateway found an administrator, ``x-ecl-redirect-uri`` is the callback URL
as the browser reaches it. FastAPI must not be publicly reachable, as for the rest of the API.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from . import store

logger = logging.getLogger(__name__)
router = APIRouter()

USER_HEADER = "x-auto-ontology-user-id"
ADMIN_HEADER = "x-ecl-admin"
REDIRECT_HEADER = "x-ecl-redirect-uri"
STATE_TTL = timedelta(minutes=10)
HTTP_TIMEOUT = 15

PROVIDERS: dict[str, dict[str, Any]] = {
    "microsoft": {
        "name": "Microsoft 365",
        "fields": ["tenant_id", "client_id", "client_secret"],
        "authorize": "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
        "token": "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        "account": "https://graph.microsoft.com/v1.0/me",
        "console": "Microsoft Entra admin center → App registrations",
    },
    "google": {
        "name": "Google Workspace",
        "fields": ["client_id", "client_secret"],
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "account": "https://openidconnect.googleapis.com/v1/userinfo",
        "revoke": "https://oauth2.googleapis.com/revoke",
        "console": "Google Cloud console → APIs & Services → Credentials",
    },
}

PLUGINS: dict[str, dict[str, Any]] = {
    "databases": {
        "name": "Databases",
        "group": "Data",
        "description": "Query your organisation's databases: every connected source",
        "provider": None,
        "scopes": [],
        "reads": ["Tables and columns of connected databases", "Query results, read only"],
    },
    "sharepoint": {
        "name": "SharePoint",
        "group": "Microsoft 365",
        "description": "Search and read documents in your SharePoint sites",
        "provider": "microsoft",
        "scopes": ["offline_access", "openid", "email", "User.Read", "Sites.Read.All", "Files.Read.All"],
        "reads": ["Sites and document libraries you can open", "File contents, read only"],
    },
    "outlook": {
        "name": "Outlook",
        "group": "Microsoft 365",
        "description": "Read and search your Outlook mail",
        "provider": "microsoft",
        "scopes": ["offline_access", "openid", "email", "User.Read", "Mail.Read"],
        "reads": ["Messages in your mailbox, read only"],
    },
    "gmail": {
        "name": "Gmail",
        "group": "Google Workspace",
        "description": "Read and search your Gmail",
        "provider": "google",
        "scopes": ["openid", "email", "https://www.googleapis.com/auth/gmail.readonly"],
        "reads": ["Messages and labels, read only"],
    },
}

_ready = False


def _ensure() -> None:
    global _ready
    if _ready:
        return
    store._ensure()
    store._q("""
        CREATE TABLE IF NOT EXISTS plugin_app (
            provider text PRIMARY KEY,
            tenant_id text,
            client_id text NOT NULL,
            client_secret text NOT NULL,
            updated_by text,
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS plugin_connection (
            user_id text NOT NULL,
            plugin text NOT NULL,
            account text,
            scopes text,
            access_token text,
            refresh_token text,
            expires_at timestamptz,
            connected_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, plugin)
        );
        CREATE TABLE IF NOT EXISTS plugin_oauth_state (
            state text PRIMARY KEY,
            user_id text NOT NULL,
            plugin text NOT NULL,
            verifier text NOT NULL,
            redirect_uri text NOT NULL,
            expires_at timestamptz NOT NULL
        );
    """)
    _ready = True


# ---------------------------------------------------------------- secrets at rest


def _fernet():
    from cryptography.fernet import Fernet

    secret = os.environ.get("AUTH_SECRET") or os.environ.get("PLUGIN_SECRET_KEY")
    if not secret:
        raise HTTPException(500, "AUTH_SECRET is not set, so plugin secrets cannot be stored safely")
    key = base64.urlsafe_b64encode(hashlib.sha256(f"ecl-narrator-plugins:{secret}".encode()).digest())
    return Fernet(key)


def seal(value: str | None) -> str | None:
    return _fernet().encrypt(value.encode()).decode() if value else None


def unseal(value: str | None) -> str | None:
    return _fernet().decrypt(value.encode()).decode() if value else None


# ---------------------------------------------------------------- OAuth pieces (pure)


def pkce_pair() -> tuple[str, str]:
    """A PKCE verifier and its S256 challenge (RFC 7636)."""
    verifier = secrets.token_urlsafe(64)[:128]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize_url(plugin: str, app: dict[str, Any], redirect_uri: str, state: str, challenge: str) -> str:
    """The provider's sign-in URL for one plugin's read-only scopes."""
    spec = PLUGINS[plugin]
    prov = PROVIDERS[spec["provider"]]
    params = {
        "client_id": app["client_id"],
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(spec["scopes"]),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if spec["provider"] == "microsoft":
        params["response_mode"] = "query"
        params["prompt"] = "select_account"
        base = prov["authorize"].format(tenant=urllib.parse.quote(app.get("tenant_id") or "organizations", safe=""))
    else:
        params["access_type"] = "offline"
        params["prompt"] = "consent"
        params["include_granted_scopes"] = "true"
        base = prov["authorize"]
    return base + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def _post_form(url: str, form: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read())
            msg = body.get("error_description") or body.get("error") or str(exc)
        except Exception:  # noqa: BLE001
            msg = str(exc)
        raise HTTPException(400, f"The provider refused the sign-in: {str(msg).splitlines()[0][:300]}") from exc


def _get_json(url: str, token: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        return json.loads(resp.read())


def _token_url(provider: str, app: dict[str, Any]) -> str:
    return PROVIDERS[provider]["token"].format(tenant=urllib.parse.quote(app.get("tenant_id") or "organizations", safe=""))


# ---------------------------------------------------------------- stored rows


def _app(provider: str) -> dict[str, Any] | None:
    _ensure()
    row = store._q("SELECT provider, tenant_id, client_id, client_secret, updated_at FROM plugin_app WHERE provider=%s",
                   (provider,), one=True)
    if not row:
        return None
    return {**row, "client_secret": unseal(row["client_secret"])}


def _user(request: Request) -> str:
    user = (request.headers.get(USER_HEADER) or "").strip()
    if not user:
        raise HTTPException(401, "Sign in first")
    return user


def _admin(request: Request) -> None:
    if request.headers.get(ADMIN_HEADER) != "1":
        raise HTTPException(403, "Only an administrator can set up an app registration")


def _redirect(request: Request) -> str:
    uri = (request.headers.get(REDIRECT_HEADER) or "").strip()
    if not uri.startswith(("http://", "https://")) or not uri.endswith("/api/plugins/callback"):
        raise HTTPException(400, "The callback address is missing")
    return uri


def _databases() -> list[dict[str, Any]]:
    """The app's database connections, credential-free, with a live reachability check where possible."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        from auto_ontology.dal.connections import list_connections

        for conn in list_connections():
            name = str(conn.get("database") or "")
            if not name or name in seen:
                continue
            seen.add(name)
            out.append({"name": name, "engine": str(conn.get("engine") or conn.get("type") or conn.get("db_type") or "database"),
                        "host": str(conn.get("host") or ""), "source": "app", "status": "configured"})
    except Exception:  # noqa: BLE001
        logger.debug("No stored connections", exc_info=True)
    try:
        from auto_ontology.connectors.registry import parse_connection_strings

        for cs in parse_connection_strings(os.environ.get("CONNECTION_STRINGS", "")):
            u = urllib.parse.urlparse(cs)
            name = (u.path or "/").lstrip("/").split("/")[0] or (u.hostname or "")
            if not name or name in seen:
                continue
            seen.add(name)
            engine = u.scheme.split("+")[0] or "database"
            status = "configured"
            if engine in ("postgresql", "postgres"):
                try:
                    import psycopg

                    with psycopg.connect(cs.replace("postgresql+psycopg://", "postgresql://"), connect_timeout=3) as c:
                        c.execute("SELECT 1")
                    status = "connected"
                except Exception:  # noqa: BLE001
                    status = "unreachable"
            out.append({"name": name, "engine": "postgres" if engine == "postgresql" else engine,
                        "host": u.hostname or "", "source": "env", "status": status})
    except Exception:  # noqa: BLE001
        logger.debug("No environment connections", exc_info=True)
    try:
        from auto_ontology.server.datasources.router import list_databases

        catalog = {d.get("name"): d for d in (list_databases() or {}).get("data", [])}
        for d in out:
            hit = catalog.get(d["name"])
            d["catalogued"] = bool(hit)
            d["schemas"] = (hit or {}).get("num_of_schemas") or 0
    except Exception:  # noqa: BLE001
        logger.debug("Catalog not available", exc_info=True)
    return out


def _listing(user: str, admin: bool, redirect_uri: str | None) -> dict[str, Any]:
    _ensure()
    apps = {p: store._q("SELECT tenant_id, client_id, updated_at FROM plugin_app WHERE provider=%s", (p,), one=True)
            for p in PROVIDERS}
    conns = {r["plugin"]: r for r in store._q(
        "SELECT plugin, account, scopes, expires_at, connected_at FROM plugin_connection WHERE user_id=%s", (user,))}
    # only the reader's organisation's databases (roadmap spec 0.4): the listing names hosts
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(user)
    mine = {d.casefold() for d in tenant.databases()} if tenant else set()
    dbs = [d for d in _databases() if d["name"].casefold() in mine]
    plugins = []
    for pid, spec in PLUGINS.items():
        item = {"id": pid, "name": spec["name"], "group": spec["group"], "description": spec["description"],
                "provider": spec["provider"], "scopes": spec["scopes"], "reads": spec["reads"]}
        if pid == "databases":
            item.update(status="connected" if any(d["status"] in ("connected", "configured") for d in dbs) else "available",
                        databases=dbs)
        else:
            conn = conns.get(pid)
            if conn:
                item.update(status="connected", account=conn["account"], connected_at=conn["connected_at"])
            elif apps.get(spec["provider"]):
                item.update(status="available")
            else:
                item.update(status="needs_setup")
        plugins.append(item)
    providers = {}
    for p, prov in PROVIDERS.items():
        app = apps.get(p)
        providers[p] = {
            "name": prov["name"], "fields": prov["fields"], "console": prov["console"],
            "configured": bool(app),
            # who registered it is visible to admins; the client id is not a secret, the secret never leaves
            "tenant_id": (app or {}).get("tenant_id") if admin else None,
            "client_id": (app or {}).get("client_id") if admin else None,
            "updated_at": (app or {}).get("updated_at"),
        }
    return {"plugins": plugins, "providers": providers, "is_admin": admin, "redirect_uri": redirect_uri}


# ---------------------------------------------------------------- routes


class AppRegistration(BaseModel):
    tenant_id: str | None = None
    client_id: str
    client_secret: str | None = None


class Callback(BaseModel):
    code: str | None = None
    state: str
    error: str | None = None
    error_description: str | None = None


def _jsonable(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str))


@router.get("/plugins")
async def list_plugins(request: Request) -> dict:
    user = _user(request)
    admin = request.headers.get(ADMIN_HEADER) == "1"
    redirect_uri = request.headers.get(REDIRECT_HEADER)
    return _jsonable(await run_in_threadpool(_listing, user, admin, redirect_uri))


@router.put("/plugins/apps/{provider}")
async def save_app(provider: str, body: AppRegistration, request: Request) -> dict:
    user = _user(request)
    _admin(request)
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    client_id = body.client_id.strip()
    tenant = (body.tenant_id or "").strip() or None
    if not client_id:
        raise HTTPException(400, "The client ID is required")
    if provider == "microsoft" and not tenant:
        raise HTTPException(400, "The tenant ID is required (or 'organizations' for any work account)")

    def go():
        prior = _app(provider)
        secret = (body.client_secret or "").strip() or (prior or {}).get("client_secret")
        if not secret:
            raise HTTPException(400, "The client secret is required")
        store._q("""INSERT INTO plugin_app (provider, tenant_id, client_id, client_secret, updated_by, updated_at)
                    VALUES (%s, %s, %s, %s, %s, now())
                    ON CONFLICT (provider) DO UPDATE SET tenant_id=EXCLUDED.tenant_id, client_id=EXCLUDED.client_id,
                      client_secret=EXCLUDED.client_secret, updated_by=EXCLUDED.updated_by, updated_at=now()""",
                 (provider, tenant if provider == "microsoft" else None, client_id, seal(secret), user))
        # a different app (or tenant) cannot refresh tokens issued to the old one
        if prior and (prior["client_id"] != client_id or prior.get("tenant_id") != (tenant if provider == "microsoft" else None)):
            ids = [k for k, v in PLUGINS.items() if v["provider"] == provider]
            store._q("DELETE FROM plugin_connection WHERE plugin = ANY(%s)", (ids,))
        return {"provider": provider, "configured": True}

    return await run_in_threadpool(go)


@router.delete("/plugins/apps/{provider}")
async def delete_app(provider: str, request: Request) -> dict:
    _user(request)
    _admin(request)
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")

    def go():
        _ensure()
        ids = [k for k, v in PLUGINS.items() if v["provider"] == provider]
        store._q("DELETE FROM plugin_connection WHERE plugin = ANY(%s)", (ids,))
        store._q("DELETE FROM plugin_app WHERE provider=%s", (provider,))
        return {"provider": provider, "configured": False}

    return await run_in_threadpool(go)


@router.get("/plugins/{plugin}/connect")
async def connect(plugin: str, request: Request) -> dict:
    """The sign-in URL for this person, with a one-time state bound to them."""
    user = _user(request)
    redirect_uri = _redirect(request)
    spec = PLUGINS.get(plugin)
    if not spec or not spec["provider"]:
        raise HTTPException(404, "This plugin is not connected through a sign-in")

    def go():
        app = _app(spec["provider"])
        if not app:
            raise HTTPException(409, "Needs an app registration by an admin")
        verifier, challenge = pkce_pair()
        state = secrets.token_urlsafe(32)
        store._q("DELETE FROM plugin_oauth_state WHERE expires_at < now()")
        store._q("INSERT INTO plugin_oauth_state (state, user_id, plugin, verifier, redirect_uri, expires_at) VALUES (%s,%s,%s,%s,%s,%s)",
                 (state, user, plugin, verifier, redirect_uri, datetime.now(timezone.utc) + STATE_TTL))
        return {"url": authorize_url(plugin, app, redirect_uri, state, challenge)}

    return await run_in_threadpool(go)


def _finish(user: str, body: Callback) -> dict[str, Any]:
    _ensure()
    row = store._q("DELETE FROM plugin_oauth_state WHERE state=%s RETURNING user_id, plugin, verifier, redirect_uri, expires_at",
                   (body.state,), one=True)
    if not row:
        raise HTTPException(400, "This sign-in link has already been used or is unknown. Start again from Plugins.")
    if row["user_id"] != user:
        raise HTTPException(403, "This sign-in was started by someone else")
    if row["expires_at"] < datetime.now(timezone.utc):
        raise HTTPException(400, "The sign-in took longer than 10 minutes. Start again from Plugins.")
    plugin = row["plugin"]
    if body.error:
        raise HTTPException(400, f"Sign-in was not completed: {(body.error_description or body.error)[:200]}")
    if not body.code:
        raise HTTPException(400, "The provider sent no code")
    spec = PLUGINS[plugin]
    provider = spec["provider"]
    app = _app(provider)
    if not app:
        raise HTTPException(409, "Needs an app registration by an admin")
    form = {
        "client_id": app["client_id"],
        "client_secret": app["client_secret"],
        "code": body.code,
        "redirect_uri": row["redirect_uri"],
        "grant_type": "authorization_code",
        "code_verifier": row["verifier"],
    }
    if provider == "microsoft":
        form["scope"] = " ".join(spec["scopes"])
    tok = _post_form(_token_url(provider, app), form)
    access = tok.get("access_token")
    if not access:
        raise HTTPException(400, "The provider returned no access token")
    try:
        me = _get_json(PROVIDERS[provider]["account"], access)
    except Exception:  # noqa: BLE001
        me = {}
    account = me.get("mail") or me.get("userPrincipalName") or me.get("email") or None
    expires = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in") or 3600))
    store._q("""INSERT INTO plugin_connection (user_id, plugin, account, scopes, access_token, refresh_token, expires_at, connected_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s, now())
                ON CONFLICT (user_id, plugin) DO UPDATE SET account=EXCLUDED.account, scopes=EXCLUDED.scopes,
                  access_token=EXCLUDED.access_token,
                  refresh_token=COALESCE(EXCLUDED.refresh_token, plugin_connection.refresh_token),
                  expires_at=EXCLUDED.expires_at, connected_at=now()""",
             (user, plugin, account, tok.get("scope") or " ".join(spec["scopes"]), seal(access), seal(tok.get("refresh_token")), expires))
    return {"plugin": plugin, "account": account}


@router.post("/plugins/callback")
async def callback(body: Callback, request: Request) -> dict:
    user = _user(request)
    return await run_in_threadpool(_finish, user, body)


@router.delete("/plugins/{plugin}/connection")
async def disconnect(plugin: str, request: Request) -> dict:
    user = _user(request)
    if plugin not in PLUGINS or not PLUGINS[plugin]["provider"]:
        raise HTTPException(404, "Unknown plugin")

    def go():
        _ensure()
        row = store._q("DELETE FROM plugin_connection WHERE user_id=%s AND plugin=%s RETURNING refresh_token, access_token",
                       (user, plugin), one=True)
        revoke = PROVIDERS[PLUGINS[plugin]["provider"]].get("revoke")
        if row and revoke:
            try:  # best effort: Google lets the app give the grant back
                token = unseal(row["refresh_token"]) or unseal(row["access_token"])
                if token:
                    _post_form(revoke, {"token": token})
            except Exception:  # noqa: BLE001
                logger.info("Revoking the %s grant failed; the stored tokens are deleted anyway", plugin)
        return {"plugin": plugin, "connected": False}

    return await run_in_threadpool(go)


def access_token(user: str, plugin: str) -> str | None:
    """A valid access token for this person and plugin, refreshed when it has expired (for later use)."""
    _ensure()
    row = store._q("SELECT * FROM plugin_connection WHERE user_id=%s AND plugin=%s", (user, plugin), one=True)
    if not row:
        return None
    if row["expires_at"] and row["expires_at"] > datetime.now(timezone.utc) + timedelta(minutes=2):
        return unseal(row["access_token"])
    refresh = unseal(row["refresh_token"])
    provider = PLUGINS[plugin]["provider"]
    app = _app(provider)
    if not refresh or not app:
        return None
    form = {"client_id": app["client_id"], "client_secret": app["client_secret"],
            "grant_type": "refresh_token", "refresh_token": refresh}
    if provider == "microsoft":
        form["scope"] = " ".join(PLUGINS[plugin]["scopes"])
    tok = _post_form(_token_url(provider, app), form)
    expires = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in") or 3600))
    store._q("UPDATE plugin_connection SET access_token=%s, refresh_token=COALESCE(%s, refresh_token), expires_at=%s "
             "WHERE user_id=%s AND plugin=%s",
             (seal(tok["access_token"]), seal(tok.get("refresh_token")), expires, user, plugin))
    return tok["access_token"]
