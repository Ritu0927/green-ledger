# Browser sessions

Send JSON to POST /api/v1/auth/login. Local identities use a generated shared development password and separate [Argon2id hashes](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) with argon2-cffi 25.1.0. Failed and inactive logins return the same 401. Unknown accounts still perform a hash verification. Six failures per email and direct peer address within five minutes block further attempts with 429 until reset.

A successful login replaces the presented session. The browser receives an opaque HttpOnly SameSite=Strict cookie scoped to /api/v1. PostgreSQL stores a SHA-256 digest of the random session ID and a separate CSRF token. The absolute lifetime is eight hours. Each authenticated request checks activation and expiration. POST /auth/logout removes the session and expires the cookie.

For the local Vite client use 127.0.0.1 on both ports, credentials included, and the exact GL_ORIGIN. Hold the CSRF value from login or GET /auth/me in memory. Send it as X-CSRF-Token on authenticated writes. Login requires JSON and allowed browser origins. No bearer secret belongs in localStorage. GL_SECURE=0 is for loopback HTTP only. The code defaults to Secure when the setting is absent.

Limitations include local shared demo credentials, direct peer rate buckets, no recovery, MFA, external identity provider, scheduled session cleanup or production secret management. Never expose this server on a public interface.
