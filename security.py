import os
from functools import lru_cache
from ipaddress import ip_address, ip_network

import google.auth
from google.auth.transport.requests import AuthorizedSession
from google.auth.exceptions import GoogleAuthError
import requests
from flask import abort, g, request
from sqlalchemy.engine import make_url
from werkzeug.middleware.proxy_fix import ProxyFix
import secrets


class TrustedIngress:
    """Trust the last forwarded hop only when the TCP peer is an approved proxy."""
    def __init__(self, app, networks):
        self.direct = app
        self.forwarded = ProxyFix(app, x_for=1, x_proto=1, x_host=0)
        self.networks = [ip_network(net.strip()) for net in networks.split(",") if net.strip()]
        if any(net.prefixlen == 0 for net in self.networks):
            raise RuntimeError("Restrict proxy trust to the ingress network")

    def __call__(self, environ, start_response):
        peer = ip_address(environ.get("REMOTE_ADDR") or "127.0.0.1")
        if any(peer in net for net in self.networks):
            return self.forwarded(environ, start_response)
        return self.direct(environ, start_response)


def configure(app, production, url):
    config = app.config
    hosts = config["TRUSTED_HOSTS"]
    if production:
        options = make_url(url).query
        if not hosts or any("*" in host or host.startswith(".") for host in hosts):
            raise RuntimeError("Set TRUSTED_HOSTS to explicit production hostnames")
        if options.get("sslmode") != "verify-full" or not options.get("sslrootcert"):
            raise RuntimeError("PostgreSQL requires sslmode=verify-full and sslrootcert")
        if not all(config.get("FIREBASE_WEB", {}).values()) or not os.getenv("MFA_KEY"):
            raise RuntimeError("Configure Firebase web credentials and MFA_KEY")
        config["SESSION_COOKIE_NAME"] = "__Host-retech"
    app.wsgi_app = TrustedIngress(app.wsgi_app, os.getenv("TRUSTED_PROXY_CIDRS", ""))
    config.update(CHECK_FIREBASE=production or os.getenv("CHECK_FIREBASE") == "1",
                  MAX_FORM_PARTS=32, MAX_FORM_MEMORY_SIZE=65536,
                  SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "hide_parameters": True})

    @app.before_request
    def secure_request():
        g.csp_nonce = secrets.token_urlsafe(24)
        if production and not request.is_secure and request.path not in {"/healthz", "/readyz"}:
            abort(400, "HTTPS required")

    @app.after_request
    def secure_response(response):
        nonce = getattr(g, "csp_nonce", "")
        auth = request.endpoint in {"login", "signup"}
        scripts = " https://www.gstatic.com/firebasejs/ https://apis.google.com" if auth else ""
        connections = " https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com" if auth else ""
        frames = "https://*.firebaseapp.com https://accounts.google.com" if auth else "'none'"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
            "form-action 'self'; script-src 'self' " + (f"'nonce-{nonce}'" if nonce else "") + scripts +
            "; script-src-attr 'none'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' data: https://fonts.gstatic.com; img-src 'self' data: blob: https://www.gstatic.com https://*.googleusercontent.com; "
            "media-src 'self'; connect-src 'self'" + connections + "; frame-src " + frames)
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups" if auth else "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if response.status_code in {401, 403, 413, 429}:
            app.logger.warning("security status=%s endpoint=%s", response.status_code, request.endpoint)
        return response


def firebase_request(method, api_key, **fields):
    """Call Firebase Auth without exposing passwords or ID tokens in logs or cookies."""
    if not api_key:
        abort(503, "Firebase is not configured.")
    try:
        response = requests.post(
            "https://identitytoolkit.googleapis.com/v1/accounts:" + method,
            params={"key": api_key}, json=fields, timeout=8, allow_redirects=False)
        data = response.json()
    except (requests.RequestException, ValueError):
        abort(503, "Firebase is temporarily unavailable. Please try again.")
    if response.status_code == 200:
        return data
    reason = data.get("error", {}).get("message", "").split(" : ")[0]
    if reason in {"TOO_MANY_ATTEMPTS_TRY_LATER", "QUOTA_EXCEEDED"} or response.status_code == 429:
        abort(429)
    if reason in {"INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND",
                  "USER_DISABLED", "INVALID_EMAIL", "EMAIL_EXISTS", "WEAK_PASSWORD",
                  "PASSWORD_DOES_NOT_MEET_REQUIREMENTS"}:
        return None
    abort(503, "Firebase could not complete this request. Please try again later.")


@lru_cache(maxsize=1)
def google_credentials():
    return google.auth.default(scopes=["https://www.googleapis.com/auth/identitytoolkit"])[0]


def firebase_active(project, uid, email, auth_time):
    try:
        with AuthorizedSession(google_credentials()) as client:
            result = client.post(
                f"https://identitytoolkit.googleapis.com/v1/projects/{project}/accounts:lookup",
                json={"localId": [uid]}, timeout=6)
            result.raise_for_status()
            users = result.json().get("users", [])
            if len(users) != 1:
                return False
            record = users[0]
            return (record["localId"] == uid and not record.get("disabled") and
                    record.get("emailVerified") is True and record["email"].lower() == email and
                    int(record["validSince"]) <= auth_time)
    except (GoogleAuthError, requests.RequestException, ValueError, KeyError, TypeError):
        abort(503, "Account verification unavailable")
