# Free portfolio deployment plan

## Recommended target

For a no-cost public portfolio demo, the practical target is:

- **Render Free Web Service** for the Dockerized FastAPI app.
- **Neon Free Postgres** (or Supabase Free Postgres) for durable student/account/quiz data after the SQLite stores have been migrated.
- **Resend Free HTTP API** for verification and password-reset email delivery.
- Google OAuth Web Client for Google sign-in.
- GitHub Actions for build/test validation.

This is a portfolio/demo architecture, not a school-production SLA. Free services can sleep, pause or enforce quotas.

## Critical blocker: the current app is SQLite-backed

The current application uses SQLite directly in:
- `src/api/student.py` (learner profiles, lessons and spaced-revision state);
- `src/api/auth.py` (users, auth sessions, verification and reset tokens);
- `src/quiz/session.py` (quiz sessions and answer-key storage).

Render Free web services have an ephemeral filesystem. SQLite data stored in the container can disappear on restart, redeploy or idle spin-down. A free Render service cannot attach a persistent disk. **Do not deploy account-based use on Render Free while the app uses local SQLite.**

Before enabling hosted registration/login, implement and test a PostgreSQL persistence adapter/migration for all three stores. Migrate learner, lesson, review, user, auth-session, verification-token, reset-token and quiz-session data. Preserve the owner relationships and ensure answer keys remain private. Add migration, rollback and backup instructions.

A temporary guest-only demo can be deployed with ephemeral SQLite if all users are clearly told that data may reset, but this is not suitable for the account-based experience requested.

## Free-tier constraints to plan around

### Render Free Web Service

- Spins down after 15 minutes without inbound traffic; first request after idle can take about a minute to wake.
- Local filesystem is ephemeral and is reset on restart/redeploy/spin-down.
- Free services cannot attach persistent disks.
- Free web services cannot send outbound SMTP on ports 25, 465 or 587.
- Use a database service for durable relational data and an email provider HTTP API over HTTPS.

See [Render free services](https://render.com/docs/free), [Render SMTP restrictions](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports) and [persistent disks](https://render.com/docs/disks).

### Neon Free Postgres

Current published Free allowances include 1 GB storage per project, 100 CU-hours/month, 5 GB public transfer per project and scale-to-zero after five minutes idle. This is suitable for a small portfolio demo, not guaranteed production capacity.

See [Neon Free plan](https://neon.com/docs/introduction/plans).

### Resend Free email

Current published Free allowance is 3,000 transactional emails/month with a 100/day limit. Verify a sending domain before production-style delivery. Use its HTTPS API, not SMTP, from Render Free.

See [Resend pricing](https://resend.com/pricing).

## Deployment sequence

### Phase 1 — Make persistence deploy-safe (required before account-based deployment)

1. Add a database abstraction used by StudentStore, AuthStore and QuizSessionManager.
2. Implement PostgreSQL support using a maintained PostgreSQL driver.
3. Add versioned schema migrations.
4. Preserve existing SQLite local mode for offline development and tests.
5. Add a migration command to copy existing learner, lesson, review, user, auth-token and quiz-session rows from SQLite to PostgreSQL.
6. Test account isolation, quiz ownership, password reset revocation, guest linking and concurrent quiz submission against PostgreSQL.
7. Add CI service-container tests against PostgreSQL.
8. Do not put local NCERT data or private research assets into the deployment image.

### Phase 2 — Make email delivery compatible with free hosting

1. Add an email-provider interface.
2. Keep SMTP for local/private environments if desired.
3. Add Resend HTTP API delivery using HTTPS.
4. Store the Resend API key only in Render environment secrets.
5. Verify sender domain and test registration, verification, reset and delivery failure/retry behavior.

### Phase 3 — Prepare Google OAuth

1. Keep OAuth app in Testing while validating.
2. Add the deployed Render origin to Google Authorized JavaScript origins.
3. Add the deployed origin to the SmartEd public URL configuration.
4. Add test users in Google Auth Platform → Audience.
5. Test Google sign-in on the deployed HTTPS origin.
6. Before wider use, complete Google's publishing/verification requirements applicable to the requested scopes and audience.

Google Testing mode is limited to 100 test users, and authorizations expire after seven days for test users. See [Google OAuth audience settings](https://support.google.com/cloud/answer/15549945).

### Phase 4 — Deploy to Render

Once PostgreSQL and email API support are merged and CI passes:

1. Push the approved deployment branch to GitHub.
2. Sign in to Render and choose **New → Web Service**.
3. Connect `Anumishra02/SmartEd`.
4. Select the reviewed deployment branch.
5. Choose Docker as the runtime (the repository has a Dockerfile).
6. Select the Free instance for portfolio testing.
7. Add the required environment variables as secrets:
   - `DATABASE_URL` — Neon/Supabase PostgreSQL connection string;
   - `GOOGLE_CLIENT_ID` — Google Web Client ID;
   - `SMARTED_PUBLIC_URL` — exact Render HTTPS URL;
   - `SMARTED_SECURE_COOKIE=1`;
   - `RESEND_API_KEY` — if Resend HTTP delivery is implemented;
   - `SMARTED_EMAIL_FROM` — verified sender;
   - any required AI-provider keys only if live AI is intentionally enabled.
8. Set the health-check path to `/api/health`.
9. Deploy and inspect Render logs.
10. Test the health endpoint, guest journey, registration, email verification, password login, Google login, logout, reset and account isolation.

Do not set `SMARTED_DEV_AUTH_LINKS=1` in a hosted deployment. Local verification links are a development-only fallback and must never be used for public accounts.

## Public demo release checklist

- [ ] PostgreSQL adapter and migrations merged.
- [ ] PostgreSQL integration tests pass in CI.
- [ ] Resend HTTP API email delivery tested.
- [ ] Google OAuth deployed origin configured and tested.
- [ ] Secure cookies verified over HTTPS.
- [ ] Account isolation and guest-to-account progress continuity tested.
- [ ] No private NCERT files, local corpus, embeddings, annotation datasets or secrets in the Docker image/repository.
- [ ] Free-tier sleep/wake behavior and database persistence documented.
- [ ] Backups/export path documented.
- [ ] Public demo uses synthetic/test learner data only.

## Important

Render Free is useful for a portfolio demonstration but not appropriate for school production or users relying on durable records. Free services can sleep and have no persistent local disk. A production school deployment needs paid compute, durable database backups, monitoring, incident recovery, privacy/legal review and an operational support plan.
