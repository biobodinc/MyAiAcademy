<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright 2026 Biobodinc. Part of MyAI Academy. -->

# Turning accounts on

The website already has every account page — sign in, sign up, confirm an address, reset a
forgotten password, manage devices. They are all dark, and they say so rather than pretending:
with no account server configured, each one renders a note explaining there is nothing to sign
in to and that no form on the page would send your details anywhere.

Switching them on is a provisioning job, not an engineering one. There are three things to
obtain and one variable to set.

## What you need

| Thing                                   | Why                                                                                             | Rough cost             |
| --------------------------------------- | ----------------------------------------------------------------------------------------------- | ---------------------- |
| Somewhere to run a container            | The account server is a FastAPI app; any host that runs a container and gives it a port will do | free tier upwards      |
| A managed Postgres                      | It keeps accounts, devices and sessions. Nothing else uses it                                   | free tier upwards      |
| A Resend account with a verified domain | It sends the two emails: confirm-your-address and reset-your-password                           | free up to 3,000/month |

Nothing here needs a credit card to start, and the free tiers are generously above what a
project at this stage will use.

## Environment variables

Set these on the container. None of them has a safe default, which is deliberate — a default
that happens to work locally is how a development credential reaches production.

| Variable                   | Required  | What it is                                                                                                                                              |
| -------------------------- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`             | yes       | The whole Postgres URL. Most hosts inject this for you when you attach a database; if yours writes the scheme as `postgres://`, that is handled         |
| `MYAI_SERVER_BASE_URL`     | yes       | The **website's** address, e.g. `https://myaiacademy.app`. Every emailed link is built against it, so a wrong value mails out links nobody can follow   |
| `MYAI_SERVER_CORS_ORIGINS` | yes       | Comma-separated origins allowed to call the API — the website's address, again. Defaults to `http://localhost:3000`, which is right only in development |
| `RESEND_API_KEY`           | for email | From the Resend dashboard                                                                                                                               |
| `MYAI_SERVER_EMAIL_FROM`   | for email | The from-address, on a domain verified with Resend, e.g. `MyAI Academy <no-reply@biobod.net>`                                                           |
| `PORT`                     | no        | Defaults to 8000. Most hosts set it themselves                                                                                                          |
| `FORWARDED_ALLOW_IPS`      | no        | The proxy whose `X-Forwarded-For` to trust. Defaults to trusting the immediate peer, which is right when only the platform's proxy can reach the port   |

If you set the Postgres pieces separately instead (`POSTGRES_HOST`, `POSTGRES_PORT`,
`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`), they are used only when `DATABASE_URL`
is unset.

`RESEND_API_KEY` and `MYAI_SERVER_EMAIL_FROM` are needed **together**. With one of them set and
not the other, the server logs that email is half configured and behaves exactly as though it
were not configured at all, rather than failing later at the moment someone signs up.

## Signing in without email configured

The server runs fine with no Resend account. Sign-up works, and the confirmation link is
written to the server log instead of being sent — the response says so in as many words rather
than claiming to have sent mail. That is a usable state for testing and an unacceptable one in
production, because password reset depends on the mail actually arriving: without it, anyone
who forgets their password is locked out until you fish their link out of a log.

## Then one variable on the website

```
NEXT_PUBLIC_ACCOUNT_API=https://accounts.example.com
```

It is read at **build time**, not at run time, so the site has to be rebuilt after setting it —
on Vercel, add it to the project's environment variables and redeploy. Until it is set,
`accountsAvailable()` is false and every account page shows the "no account server" note.

## Running it

```sh
docker build -f packages/myai-server/Dockerfile -t myai-server .   # from the repo root
docker run --rm -p 8000:8000 \
  -e DATABASE_URL="postgresql://..." \
  -e MYAI_SERVER_BASE_URL="http://localhost:3000" \
  -e MYAI_SERVER_CORS_ORIGINS="http://localhost:3000" \
  myai-server
```

`GET /healthz` answers `{"status":"ok","service":"myai-server"}` once it is up, which is what to
point a platform health check at.

For local development without Docker or Postgres, `DATABASE_URL` takes any SQLAlchemy URL, so
SQLite works:

```sh
DATABASE_URL="sqlite:///$PWD/accounts.db" \
MYAI_SERVER_BASE_URL="http://localhost:3000" \
  uv run uvicorn --factory myai_server.app:create_app --port 8000
```

That is for development only. Nothing in the schema is SQLite-specific, but nothing is tested
against it in production either, and Postgres is what the deployment is written for.

## Schema changes

Tables are created on start-up by `init_db`, which only ever adds what is missing. That is
enough for a schema that grows. The first time a column has to change type or a backfill has
to run, this needs Alembic — the same way `myai_core` already manages the local database.

## What is deliberately not here

- **No account deletion endpoint.** Deletion is handled by writing to the address in the
  privacy policy, which is lawful but manual, and the policy says so rather than implying
  self-service. The relationships cascade, so deleting the account row does remove the
  devices, sessions, pairing codes, reset links and audit log with it.
- **Nothing is ever deleted on a timer.** Spent pairing codes, confirmation links, reset links
  and revoked sessions stop working at their expiry and their rows stay. Each row is a hash and
  a timestamp, so the rows are not worth much to anyone, but the privacy policy states this
  plainly rather than claiming a cleanup that does not happen.
- **No rate limiting beyond the reset throttle.** `POST /accounts/forgot-password` will not mail
  the same account twice inside a minute, which stops it being used to flood an inbox. Sign-in
  itself has no attempt limit; that wants a counter the server does not have yet, and the
  honest summary is that brute-force protection currently rests on the password minimum and on
  Argon2id being slow.
