"""Environment-configured login for hosted and private pilot deployments.

Passwords are stored as PBKDF2-SHA256 hashes, never as plaintext. Authentication
state is scoped to the Streamlit session and is cleared by logout/session reset.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from typing import Any


ALGORITHM = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 310_000


def _secret(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is not None:
        return value.strip()
    try:
        import streamlit as st
        value = st.secrets.get(name, default)
        return str(value).strip() if value is not None else default
    except Exception:
        return default


def auth_enabled() -> bool:
    raw = _secret("ISIC_AUTH_ENABLED", "false").lower()
    return raw in {"1", "true", "yes", "on"}


def password_hash(password: str, *, salt: str | None = None, iterations: int = DEFAULT_ITERATIONS) -> str:
    if not password:
        raise ValueError("Password must not be empty.")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    import base64
    return f"{ALGORITHM}${iterations}${salt}${base64.b64encode(digest).decode('ascii')}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$", 3)
        if algorithm != ALGORITHM:
            return False
        actual = password_hash(password, salt=salt, iterations=int(iterations)).split("$", 3)[3]
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def credentials() -> tuple[str, str]:
    return _secret("ISIC_AUTH_USERNAME"), _secret("ISIC_AUTH_PASSWORD_HASH")


def require_login() -> bool:
    """Render login gate; return True only after a valid authenticated session."""
    import streamlit as st
    if not auth_enabled():
        return True

    username, encoded_hash = credentials()
    if not username or not encoded_hash:
        st.error("Authentication is enabled but credentials are not configured.")
        st.markdown(
            "Set `ISIC_AUTH_USERNAME` and `ISIC_AUTH_PASSWORD_HASH` in the hosting "
            "environment (or Streamlit secrets), then restart the service. See "
            "`DEPLOYMENT_GITHUB_RENDER_FR.md`."
        )
        st.stop()

    if st.session_state.get("isic_authenticated") is True:
        with st.sidebar:
            st.caption(f"Connecté : {st.session_state.get('isic_username', username)}")
            if st.button("Se déconnecter", key="isic_logout", width="stretch"):
                st.session_state.pop("isic_authenticated", None)
                st.session_state.pop("isic_username", None)
                st.rerun()
        return True

    st.markdown(
        "<div style='max-width:520px;margin:8vh auto 1rem;text-align:center'>"
        "<div style='font-size:2.4rem'>🧭</div><h1>ISIC Intelligence Engine</h1>"
        "<p>Accès sécurisé · Secure access</p></div>",
        unsafe_allow_html=True,
    )
    with st.form("isic_login_form", clear_on_submit=False):
        login = st.text_input("Identifiant / Username")
        password = st.text_input("Mot de passe / Password", type="password")
        submitted = st.form_submit_button("Se connecter / Sign in", width="stretch")
    if submitted:
        valid_user = hmac.compare_digest(login.strip(), username)
        valid_password = verify_password(password, encoded_hash)
        if valid_user and valid_password:
            st.session_state["isic_authenticated"] = True
            st.session_state["isic_username"] = username
            st.rerun()
        st.error("Identifiant ou mot de passe incorrect.")
    st.caption("L'accès est réservé aux utilisateurs autorisés.")
    return False
