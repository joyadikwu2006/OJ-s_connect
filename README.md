# OJ's Connect

OJ's Connect is a multi-vendor marketplace web application for connecting businesses to customers. It supports customer shopping, vendor storefront management, and admin moderation from a single FastAPI app.

## Features

- **Storefront**: browse products, categories, and approved vendor stores.
- **Customer accounts**: register, sign in, manage addresses, cart, checkout, and order history.
- **Vendor accounts**: create/manage a store profile, add/deactivate products, and manage fulfillment status for vendor orders.
- **Admin dashboard**: view platform stats, manage users/vendors/products/categories, and review orders.
- **Payments**: Paystack and/or Flutterwave payment initialization and server-side verification.
- **Security-minded defaults**: role-based access control, production config validation, payment verification checks, and pending-order stock cleanup script.

## Tech Stack

- **Backend**: FastAPI, SQLAlchemy, Pydantic
- **Frontend**: Jinja2 templates, vanilla CSS, vanilla JavaScript
- **Auth**: JWT (python-jose) + bcrypt password hashing
- **Database**: SQLite for local development, PostgreSQL for production
- **Migrations**: Alembic
- **Payments**: Paystack, Flutterwave
- **Tests**: pytest + FastAPI TestClient

## Project Structure

```text
app/
  main.py            # App entrypoint, page routes, health check
  config.py          # Environment settings and production validation
  models.py          # Database models
  schemas.py         # Request/response schemas
  auth.py            # Auth/password/JWT helpers
  routers/           # API routes (auth, marketplace, payments, admin)
  templates/         # Jinja2 pages
  static/            # CSS, JS, images
migrations/          # Alembic migrations
scripts/             # Admin/bootstrap/maintenance scripts
tests/               # Automated tests
```

## Local Development

### 1. Requirements

- Python 3.11+ (project has been run with Python 3.11)

### 2. Install dependencies

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure environment (optional for local dev)

The app runs with local defaults if no `.env` is provided.

Example `.env`:

```env
ENVIRONMENT=development
SECRET_KEY=change-me-for-local-dev
DATABASE_URL=sqlite:///./marketplace.db
BASE_URL=http://localhost:8000
CORS_ORIGINS=http://localhost:8000
PAYSTACK_SECRET_KEY=
FLUTTERWAVE_SECRET_KEY=
```

### 4. Run migrations (recommended)

```bash
alembic upgrade head
```

For local non-production runs, the app can also create tables automatically on startup.

### 5. Start the app

```bash
uvicorn app.main:app --reload
```

Open: [http://localhost:8000](http://localhost:8000)

## Main Pages

- `/` - Home
- `/shop` - Product listing
- `/stores` - Store listing
- `/auth` - Sign in / Create account
- `/cart` - Cart
- `/account` - Customer account
- `/vendor` - Vendor dashboard (vendor role)
- `/admin` - Admin dashboard (admin role)
- `/health` - Health check

## Admin Setup

Create an admin user with the interactive script (password is prompted securely):

```bash
python -m scripts.create_admin --email admin@example.com --name "Platform Admin"
```

There is also a bootstrap script (`scripts/bootstrap_admin.py`) for controlled initial deployment setups using environment variables.

## Payments

Configure one or both provider secrets:

- `PAYSTACK_SECRET_KEY`
- `FLUTTERWAVE_SECRET_KEY`

The checkout UI only offers providers that are configured. Use provider sandbox/test credentials before going live.

## Production / Render Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for deployment details.

Important production settings:

- `ENVIRONMENT=production`
- strong `SECRET_KEY` (32+ chars)
- PostgreSQL `DATABASE_URL` (`postgresql+psycopg://...`)
- HTTPS `BASE_URL`
- explicit HTTPS `CORS_ORIGINS` (no wildcard, no localhost)
- at least one payment provider secret

Recommended release command:

```bash
alembic upgrade head
```

Recommended scheduled maintenance (e.g. every 15 minutes):

```bash
python -m scripts.expire_pending_orders --older-than-minutes 60
```

## Tests

Run tests (after installing dependencies):

```bash
python -m pytest -q
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
