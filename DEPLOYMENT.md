# Deployment

The repository includes a Docker image for the FastAPI server. Use a persistent
PostgreSQL database and set
these environment variables in the hosting platform:

- `ENVIRONMENT=production`
- `SECRET_KEY` to a unique random value of at least 32 characters
- `DATABASE_URL=postgresql+psycopg://...` (PostgreSQL)
- `BASE_URL` to the public HTTPS app URL
- `CORS_ORIGINS` to the comma-separated public origins that are allowed to call
  the API (never `*` when credentials are enabled)
- `PAYSTACK_SECRET_KEY` or `FLUTTERWAVE_SECRET_KEY`, depending on the provider

Set both payment secrets if you want to offer both providers. The checkout
screen only offers providers whose secret is configured.

The app rejects production configuration that uses the development secret,
SQLite, HTTP, or wildcard CORS. `/health` checks the database connection and is
suitable for a hosting platform health probe. The container listens on `PORT`
(default `8000`).

After the first deployment, create the administrator through a one-off shell in
the same environment as the app:

```sh
python -m scripts.create_admin --email admin@example.com --name "Platform Admin"
```

The command prompts for the password without placing it in shell history. Run
`alembic upgrade head` as the hosting platform's pre-deploy/release command
before starting new app instances. This prevents multiple replicas from
migrating the same database at once. Add a new Alembic revision for each later
schema change; do not edit the initial revision after deployment.

Schedule the pending-order cleanup command in the hosting platform (for
example, once every 15 minutes) so abandoned payment sessions release reserved
stock:

```sh
python -m scripts.expire_pending_orders --older-than-minutes 60
```

Payment provider credentials and merchant account activation are supplied by
the operator. Test each provider in its sandbox before switching to live keys.
