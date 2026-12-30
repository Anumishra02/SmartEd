# SmartEd Authentication and Premium Experience Upgrade

## Objective

Turn SmartEd into a polished, account-based EdTech application while preserving the existing offline learning workflow, retrieval research and student progress. Work is isolated on `feature/smarted-auth-ui-polish`; do not modify `main` directly.

## Current-state audit

- Current identity is an anonymous browser token stored in an HttpOnly cookie.
- SQLite stores learner profile, chapter activity, review schedule and quiz sessions.
- API routes depend on the anonymous learner ID for ownership checks.
- There is no email/password account, email verification, password reset, logout or account session inventory.
- The UI is a single-page hash-routed workspace with a sidebar, top bar, modal dialog and one stylesheet. It already has a consistent visual base; preserve its visual identity while improving motion, responsiveness, loading and interaction feedback.
- Existing accountless/offline mode is useful for the public demo and must remain available as a guest path.

## Authentication target

Implement email/password accounts with:

1. Registration with normalized email, display name, grade and password validation.
2. Password hashing using a modern memory-hard/password KDF (Argon2id preferred; use a maintained library and secure parameters).
3. Email verification with cryptographically random, single-use, expiring tokens; store only token hashes.
4. Login with generic error messages, rate limiting and secure session creation.
5. HttpOnly, Secure-in-production, SameSite=Lax cookies; opaque random session secrets stored hashed server-side; expiry, rotation and revocation.
6. Logout and logout-all-devices.
7. Forgot-password and reset-password with single-use, expiring hashed tokens and generic responses to prevent account enumeration.
8. CSRF protection for cookie-authenticated state-changing routes, plus origin checks.
9. Account/profile endpoints and learner-data ownership continuity.
10. Guest mode for the no-provider offline demo. Guest progress must not be silently merged into an account without an explicit, tested claim/migration flow.

Email sending is provider-configurable (SMTP initially, or another adapter). Never log passwords, raw verification/reset tokens, session secrets or email-provider credentials. Do not claim verification or password reset works until an email delivery provider is configured and end-to-end tested.

## Data migration

- Add users, auth_sessions, email_verification_tokens and password_reset_tokens tables using safe additive migrations.
- Add a nullable user_id to learners, with a unique relationship between a registered account and its learner record.
- Preserve existing guest learner records and their quiz/progress data.
- Registration/login must not create duplicate learner records for the same user.
- Enforce ownership at every student-data endpoint.
- Add migration and rollback/recovery documentation; do not delete existing local student data.

## Frontend experience

Preserve SmartEd branding and information architecture; use premium commerce/app interaction patterns without copying another brand.

- Dedicated responsive auth screens: sign in, create account, verify-email pending, forgot password, reset password.
- Clear form labels, inline validation, password visibility, strength guidance and disabled/loading states.
- Smooth route transitions using restrained opacity/translate transitions; respect prefers-reduced-motion.
- Skeleton loading only where data is genuinely pending; avoid layout shifts by reserving dimensions.
- Button press/hover/focus feedback, polished dialogs, toasts and optimistic updates only where safe.
- Keep transitions short and consistent; no heavy scroll-jacking, gratuitous parallax or animation that delays navigation.
- Mobile navigation drawer, accessible keyboard operation, visible focus, semantic forms and sufficient contrast.
- Avoid large blocking JS, repeated full-page renders, unhandled promise rejections and duplicate event listeners.
- Add browser-level smoke coverage for authentication and student journeys.

## Reliability and security

- Add server-side validation and request size limits.
- Add rate limiting for login, registration, verification resend and reset requests.
- Add security headers and production cookie configuration.
- Add structured, privacy-safe auth audit events.
- Test expired/replayed tokens, session rotation, CSRF, brute-force throttling, duplicate email, account isolation and guest behavior.
- Use PostgreSQL for multi-user hosted deployment if required; SQLite can remain the local single-instance demo store with correct concurrency settings.
- Document backup/restore and secret configuration.

## Delivery order

### P0 — Auth backend
Implement schema/migrations, password hashing, registration, login, sessions, logout, verification and reset workflows. Preserve guest mode and existing progress.

### P0 — Auth frontend
Implement accessible sign-in/register/verification/recovery screens and authenticated/guest route gating.

### P1 — Premium interaction system
Introduce design tokens, transition primitives, loading skeletons, interaction states, mobile navigation and reduced-motion support. Polish home, library, lesson, quiz, tutor, progress and revision in sequence.

### P1 — Reliability
Add backend integration tests, browser journey tests, security tests and CI. Verify clean install and Docker.

### P2 — Deployment
Configure email provider, production secret management, HTTPS, persistent database, backups and operational monitoring. Do not expose the app as production-ready before these are complete.

## Acceptance criteria

- A student can register, verify email, sign in, sign out, request a reset and set a new password.
- Sessions expire, rotate and can be revoked.
- One account cannot read or modify another account's data.
- Existing guest/offline journey continues to work.
- All learning progress survives logout/login and app restarts.
- No auth secrets or private student data are logged or committed.
- Auth pages and student workspace work at desktop and mobile sizes.
- Transitions are smooth, do not block input, and respect reduced-motion settings.
- CI and Docker pass after the changes.
