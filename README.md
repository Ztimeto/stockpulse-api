# StockPulse API

A REST API for inventory management. It tracks products, categories, stock movements, and the numbers a dashboard needs: inventory value, low stock alerts, and product counts per category.

FastAPI handles routing, SQLAlchemy talks to SQLite, and one seed script fills the database with 15 demo products, 4 categories, and an admin account. Reads are public. Writes and stock adjustments use JWT bearer tokens. The root URL serves a dark landing page that pulls live numbers from the database and links to the interactive docs at `/docs`.

## Stack

| Layer | Choice |
| --- | --- |
| Web framework | FastAPI |
| ORM and database | SQLAlchemy 2, SQLite (`inventory.db`) |
| Validation | Pydantic v2 |
| Auth | PyJWT (HS256) and passlib with bcrypt |
| Landing page | Jinja2 template with Tailwind CSS from the CDN |

## Features

- Register and log in with a username or email. Protected routes accept `Authorization: Bearer <token>`.
- Full CRUD for categories and products.
- Search products by name or SKU, filter by category, filter by low stock, and paginate every list endpoint.
- `PATCH /api/products/{id}/stock` records stock in or out. Requests that would push stock below zero are rejected.
- `GET /api/analytics/summary` returns total products, total units, inventory value, low stock count, and a per-category breakdown.
- Swagger UI at `/docs`, ReDoc at `/redoc`, OpenAPI schema at `/openapi.json`.
- Landing page at `/` that shows server status, the endpoint list, real analytics output, and a copyable quick start.

## Project structure

```text
inventory-api/
├── main.py               # app setup, routes, landing page render, analytics query
├── database.py           # engine, session factory, get_db dependency
├── models.py             # User, Category, Product
├── schemas.py            # Pydantic request and response models
├── auth.py               # bcrypt hashing, JWT creation, current-user dependency
├── seed.py               # demo data, safe to re-run
├── requirements.txt
├── templates/
│   └── index.html        # dark landing page
└── README.md
```

## Getting started

You need Python 3.10 or newer (developed on 3.11).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python seed.py
uvicorn main:app --reload
```

Then open:

- http://127.0.0.1:8000 for the landing page
- http://127.0.0.1:8000/docs for Swagger UI

`python seed.py` is idempotent. It skips users, categories, and SKUs that already exist, so running it twice leaves you with one demo account and 15 products. Five of those products start at or below their low stock threshold.

If PowerShell blocks the activation script, skip activation and call the interpreter directly:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe seed.py
.venv\Scripts\python.exe -m uvicorn main:app --reload
```

### Demo account

| Field | Value |
| --- | --- |
| Username | `admin` |
| Email | `admin@stockpulse.id` |
| Password | `stockpulse123` |

The seeded catalog has four categories: Electronics, Computer Accessories, Office Supplies, and Home Essentials. Prices are in Indonesian rupiah, stored as plain numbers with no currency conversion.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `STOCKPULSE_SECRET_KEY` | `stockpulse-dev-secret-change-me-32bytes` | HMAC key for signing JWTs. Use a random value of at least 32 bytes outside local development. |
| `STOCKPULSE_TOKEN_EXPIRE_MINUTES` | `120` | Access token lifetime in minutes. |

```bash
export STOCKPULSE_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export STOCKPULSE_TOKEN_EXPIRE_MINUTES=60
```

## Authentication

Public routes: `GET` on categories, products, and analytics, plus the two auth routes. Everything else needs a token.

1. Log in with `POST /api/auth/login`. The `username` field accepts either the username or the email address.

   ```bash
   curl -X POST http://localhost:8000/api/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username": "admin", "password": "stockpulse123"}'
   ```

   ```json
   {
     "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
     "token_type": "bearer",
     "expires_in": 7200
   }
   ```

2. Send the token on each protected request, for example a stock adjustment:

   ```bash
   curl -X PATCH http://localhost:8000/api/products/2/stock \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"movement": "in", "quantity": 10}'
   ```

In Swagger UI, click **Authorize**, paste the raw token (without the `Bearer ` prefix), and endpoints marked with a lock icon will work from the browser. A missing, malformed, or expired token returns `401` with a `WWW-Authenticate: Bearer` header.

## Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/` | No | Landing page (HTML) |
| POST | `/api/auth/register` | No | Create an account. Body: `username`, `email`, `password` (8 to 72 characters). |
| POST | `/api/auth/login` | No | Get a JWT. Body: `username` (username or email), `password`. |
| GET | `/api/categories` | No | List categories. Query: `page`, `page_size`. |
| POST | `/api/categories` | Bearer | Create a category. |
| GET | `/api/categories/{category_id}` | No | Get one category. |
| PATCH | `/api/categories/{category_id}` | Bearer | Update the name or description. |
| DELETE | `/api/categories/{category_id}` | Bearer | Delete a category that has no products. Returns `204`. |
| GET | `/api/products` | No | List products. Query: `search`, `category_id`, `low_stock`, `page`, `page_size`. |
| POST | `/api/products` | Bearer | Create a product. |
| GET | `/api/products/{product_id}` | No | Get one product. |
| PATCH | `/api/products/{product_id}` | Bearer | Update any product field. |
| DELETE | `/api/products/{product_id}` | Bearer | Delete a product. Returns `204`. |
| PATCH | `/api/products/{product_id}/stock` | Bearer | Record stock in or out. Body: `movement`, `quantity`. |
| GET | `/api/analytics/summary` | No | Totals, low stock count, and the per-category breakdown. |

### Product filters

| Parameter | Type | Notes |
| --- | --- | --- |
| `search` | string | Case-insensitive match on product name or SKU. `?search=cable` and `?search=elk` both work. |
| `category_id` | integer | Exact category match. |
| `low_stock` | boolean | `true` returns products where `stock <= low_stock_threshold`. `false` returns the rest. |
| `page` | integer | Starts at 1. Default `1`. |
| `page_size` | integer | 1 to 100. Default `10`. |

List responses share the same shape:

```json
{
  "items": [],
  "total": 15,
  "page": 1,
  "page_size": 10,
  "pages": 2
}
```

`pages` is `0` when a query returns nothing. Each product includes two derived fields: `category_name` and `is_low_stock`.

### Create a product

```bash
curl -X POST http://localhost:8000/api/products \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "sku": "ELK-005",
    "name": "Mini Portable Speaker",
    "category_id": 1,
    "price": 275000,
    "stock": 24,
    "low_stock_threshold": 8
  }'
```

Response (`201`):

```json
{
  "sku": "ELK-005",
  "name": "Mini Portable Speaker",
  "description": null,
  "category_id": 1,
  "price": 275000.0,
  "stock": 24,
  "low_stock_threshold": 8,
  "id": 16,
  "category_name": "Electronics",
  "is_low_stock": false,
  "created_at": "2026-12-17T12:45:39.746385",
  "updated_at": "2026-12-17T12:45:39.746385"
}
```

`description` is optional. SKUs are trimmed and uppercased, so `elk-005` and `ELK-005` count as the same SKU.

### Adjust stock

`movement` is `"in"` or `"out"`. `quantity` must be a positive integer.

```bash
curl -X PATCH http://localhost:8000/api/products/16/stock \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"movement": "out", "quantity": 4}'
```

Response (`200`), shortened:

```json
{
  "product": {
    "sku": "ELK-005",
    "name": "Mini Portable Speaker",
    "stock": 20,
    "is_low_stock": false,
    "id": 16
  },
  "previous_stock": 24,
  "new_stock": 20
}
```

The `product` object in a real response carries every field shown in the create example. Asking to take out more than the current stock returns `400` and leaves the product untouched.

### Analytics summary

`GET /api/analytics/summary` runs one grouped query and returns the seeded totals:

```json
{
  "total_products": 15,
  "total_units": 280,
  "total_inventory_value": 46406000.0,
  "low_stock_count": 5,
  "products_per_category": [
    { "category_id": 2, "category": "Computer Accessories", "product_count": 4, "total_units": 62, "low_stock_count": 1, "inventory_value": 14534000.0 },
    { "category_id": 1, "category": "Electronics", "product_count": 4, "total_units": 69, "low_stock_count": 2, "inventory_value": 17481000.0 },
    { "category_id": 4, "category": "Home Essentials", "product_count": 3, "total_units": 34, "low_stock_count": 1, "inventory_value": 4406000.0 },
    { "category_id": 3, "category": "Office Supplies", "product_count": 4, "total_units": 115, "low_stock_count": 1, "inventory_value": 9985000.0 }
  ]
}
```

`total_inventory_value` is the sum of `stock * price` across all products. Categories with no products still appear, with zeroes.

## Rules and error codes

- Category names are unique, case-insensitively. Renaming a category to an existing name returns `409`.
- A category can only be deleted once it has no products. Otherwise the API returns `409`.
- SKUs are unique. A duplicate returns `409`.
- A `category_id` in a request body must point to an existing category, or the API returns `400`.
- Unknown IDs in the URL path return `404`.
- `price` must be zero or greater and is rounded to two decimals. `stock` and `low_stock_threshold` must be zero or greater.
- A product is low on stock when `stock <= low_stock_threshold`.
- Timestamps are UTC in ISO 8601 format without a timezone suffix, because SQLite stores them as naive datetimes.

| Status | When |
| --- | --- |
| `200` | Successful read or update |
| `201` | Account, category, or product created |
| `204` | Category or product deleted |
| `400` | Stock out exceeds current stock, or body references a missing category |
| `401` | Missing, invalid, or expired token; wrong login credentials |
| `404` | Category or product ID not found |
| `409` | Duplicate username, email, category name, or SKU; deleting a non-empty category |
| `422` | Schema validation failed (for example `page_size` above 100, password under 8 characters, negative stock) |

Error bodies use FastAPI's format. Application errors look like `{"detail": "SKU already exists"}`. Validation errors return a `detail` array with the field and reason.

## Limitations

This is a portfolio project, so a few things are intentionally simple.

- SQLite and a single process. Swap the engine in `database.py` for PostgreSQL before real concurrent traffic.
- Any registered user can write. There are no roles, so every account can create, edit, and delete.
- Access tokens only. There is no refresh token, logout, or revocation list; a token works until it expires.
- The landing page loads Tailwind from a CDN. Compile a static stylesheet if you deploy it to production.
- `requirements.txt` pins `bcrypt==4.0.1` to match what passlib expects.
