# SmartEd account authentication configuration

## Implemented account flows

- Email/password registration with Argon2id password hashing.
- One-time email verification tokens stored as SHA-256 digests and expiring after one hour.
- Opaque 256-bit browser sessions stored as SHA-256 digests, with a 14-day expiry.
- Password login, logout and logout-all.
- Forgot-password and single-use password reset tokens; password reset revokes all existing sessions.
- Google Identity Services ID-token verification against the configured OAuth client ID.
- Existing anonymous learner records can be linked during registration or first Google sign-in. Guest mode remains available; a linked learner cannot be re-entered through its old guest cookie.
- Student learning records remain attached to the same learner ID when a guest registers.

## Required environment configuration

Set these on the server, never in browser JavaScript or committed files:

| Variable | Purpose |
|---|---|
| `GOOGLE_CLIENT_ID` | Google OAuth web client ID from Google Cloud Console |
| `SMARTED_PUBLIC_URL` | Public HTTPS origin used in verification and reset links |
| `SMARTED_SMTP_HOST` | SMTP server hostname |
| `SMARTED_SMTP_PORT` | SMTP TLS port, normally 587 |
| `SMARTED_SMTP_USERNAME` | SMTP account username |
| `SMARTED_SMTP_PASSWORD` | SMTP credential or app password |
| `SMARTED_EMAIL_FROM` | Verified sender address |
| `SMARTED_SECURE_COOKIE` | Set to `1` behind HTTPS to mark cookies Secure |

Configure Google OAuth with the exact SmartEd origin in Authorized JavaScript origins. Use the Web application client type. Google sign-in remains unavailable until `GOOGLE_CLIENT_ID` is configured.

Email registration and verification require working SMTP. Without it, account creation may have been persisted before the server reports that delivery is unavailable; configure SMTP before testing registration. Password reset responses deliberately do not reveal whether an email exists.

## Local development

For local-only development without SMTP, set `SMARTED_DEV_AUTH_LINKS=1` and `SMARTED_ENV=development`, then use `SMARTED_PUBLIC_URL=http://127.0.0.1:8765`. Registration will display a one-time verification link in the local browser instead of sending email. This option must never be enabled in production. Without SMTP or this explicit local-only flag, registration is rolled back and returns a clear configuration error. Do not use real student data in local auth tests.

## Security and deployment status

This is the first account-authentication implementation, not a production security certification. Before public deployment, complete:
- Login, registration, Google and password-reset rate limiting.
- CSRF/origin protections and security review.
- Email resend and delivery retry workflows.
- Account/session management UI.
- Database backup/restore and migration recovery.
- End-to-end tests against configured SMTP and Google OAuth credentials.
- HTTPS, secret management and monitoring.

Guest mode is intentionally retained for the public offline demo. Existing guest progress is linked to the account on registration or first Google sign-in when the browser's guest cookie is present. Existing registered-account progress is never automatically overwritten by a separate guest session.
