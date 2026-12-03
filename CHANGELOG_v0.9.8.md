# v0.9.8 — GitHub & Render deployment readiness

- Added a login gate for hosted deployments, configured through environment variables or Streamlit secrets.
- Passwords are verified using PBKDF2-HMAC-SHA256; only a salted hash is stored in deployment configuration.
- Added logout and session-scoped authentication state.
- Added a password-hash generation helper; no default credentials are shipped.
- Added Render Blueprint, persistent-disk configuration and startup script.
- Added first-deploy seeding of bundled reference files into the persistent data directory without overwriting existing files.
- Excluded SQLite databases, uploads, secrets, local models and runtime artifacts from Git by default.
- Replaced hosted UI claims of fully local/offline operation with a hosted-pilot indicator.
- Added French deployment guide and authentication/runtime tests.

Limitations: single shared pilot account; no MFA, roles, per-user audit identity, advanced rate limiting or enterprise SSO. The application has not been browser-tested on a live Render service in this build environment.
