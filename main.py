from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, selectinload

import auth
from database import Base, engine, get_db
from models import Category, Product, User
from schemas import (
    AnalyticsSummary,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    LoginRequest,
    Page,
    ProductCreate,
    ProductOut,
    ProductUpdate,
    StockAdjustRequest,
    StockAdjustResponse,
    TokenOut,
    UserOut,
    UserRegister,
)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

TAGS_METADATA = [
    {"name": "Auth", "description": "Register and log in. Protected routes expect `Authorization: Bearer <token>`."},
    {"name": "Categories", "description": "Product groups. Reads are public, writes need a token."},
    {"name": "Products", "description": "Catalog, search, filters, and stock adjustments."},
    {"name": "Analytics", "description": "Inventory KPIs calculated from live product data."},
]

# Landing page copy. Kept next to the routes so the page can not drift far from the API.
ENDPOINT_GROUPS = [
    {
        "name": "Authentication",
        "hint": "Both endpoints are open and need no token.",
        "endpoints": [
            {"method": "POST", "path": "/api/auth/register", "desc": "Create an account. Username and email must be unique.", "auth": False},
            {"method": "POST", "path": "/api/auth/login", "desc": "Exchange a username and password for a JWT.", "auth": False},
        ],
    },
    {
        "name": "Categories",
        "hint": "Public reads, token required for writes.",
        "endpoints": [
            {"method": "GET", "path": "/api/categories", "desc": "List categories with pagination.", "auth": False},
            {"method": "POST", "path": "/api/categories", "desc": "Create a new category.", "auth": True},
            {"method": "GET", "path": "/api/categories/{category_id}", "desc": "Get one category.", "auth": False},
            {"method": "PATCH", "path": "/api/categories/{category_id}", "desc": "Update a category's name or description.", "auth": True},
            {"method": "DELETE", "path": "/api/categories/{category_id}", "desc": "Delete a category that has no products.", "auth": True},
        ],
    },
    {
        "name": "Products",
        "hint": "Search, filters, and stock adjustments.",
        "endpoints": [
            {"method": "GET", "path": "/api/products", "desc": "Search, filter by category or low stock, and paginate.", "auth": False},
            {"method": "POST", "path": "/api/products", "desc": "Create a product with a unique SKU.", "auth": True},
            {"method": "GET", "path": "/api/products/{product_id}", "desc": "Get one product.", "auth": False},
            {"method": "PATCH", "path": "/api/products/{product_id}", "desc": "Update product details.", "auth": True},
            {"method": "DELETE", "path": "/api/products/{product_id}", "desc": "Delete a product.", "auth": True},
            {"method": "PATCH", "path": "/api/products/{product_id}/stock", "desc": "Record stock in or out.", "auth": True},
        ],
    },
    {
        "name": "Analytics",
        "hint": "Summary numbers for the dashboard.",
        "endpoints": [
            {"method": "GET", "path": "/api/analytics/summary", "desc": "Inventory KPIs and product counts per category.", "auth": False},
        ],
    },
]

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="StockPulse API",
    version="1.0.0",
    description=(
        "Inventory management REST API built with FastAPI, SQLAlchemy, and SQLite. "
        "Public routes return catalog data; write routes and stock adjustments require a JWT bearer token."
    ),
    openapi_tags=TAGS_METADATA,
    lifespan=lifespan,
)


# --- Helpers --------------------------------------------------------------


def page_count(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size if total else 0


def get_category_or_404(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return category


def get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def ensure_category_exists(db: Session, category_id: int) -> None:
    if db.get(Category, category_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Category does not exist")


def ensure_unique_sku(db: Session, sku: str, exclude_id: int | None = None) -> None:
    query = select(Product.id).where(Product.sku == sku)
    if exclude_id is not None:
        query = query.where(Product.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "SKU already exists")


def build_analytics(db: Session) -> dict:
    low_stock = Product.stock <= Product.low_stock_threshold
    rows = db.execute(
        select(
            Category.id,
            Category.name,
            func.count(Product.id),
            func.coalesce(func.sum(Product.stock), 0),
            func.coalesce(func.sum(Product.stock * Product.price), 0.0),
            func.coalesce(func.sum(case((low_stock, 1), else_=0)), 0),
        )
        .outerjoin(Product, Product.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.name)
    ).all()

    categories = [
        {
            "category_id": row[0],
            "category": row[1],
            "product_count": row[2],
            "total_units": row[3],
            "low_stock_count": row[5],
            "inventory_value": round(float(row[4]), 2),
        }
        for row in rows
    ]
    return {
        "total_products": sum(c["product_count"] for c in categories),
        "total_units": sum(c["total_units"] for c in categories),
        "total_inventory_value": round(sum(c["inventory_value"] for c in categories), 2),
        "low_stock_count": sum(c["low_stock_count"] for c in categories),
        "products_per_category": categories,
    }


# --- Pages ----------------------------------------------------------------


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def landing(request: Request, db: Session = Depends(get_db)):
    try:
        summary = build_analytics(db)
        server_ok = True
    except SQLAlchemyError:
        summary = None
        server_ok = False

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "summary": summary,
            "server_ok": server_ok,
            "version": app.version,
            "endpoint_groups": ENDPOINT_GROUPS,
        },
    )


# --- Auth -----------------------------------------------------------------


@app.post(
    "/api/auth/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Auth"],
    summary="Create an account",
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = db.scalar(
        select(User).where(or_(User.username == payload.username, User.email == payload.email))
    )
    if existing is not None:
        field = "Username" if existing.username == payload.username else "Email"
        raise HTTPException(status.HTTP_409_CONFLICT, f"{field} is already registered")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=auth.hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post(
    "/api/auth/login",
    response_model=TokenOut,
    tags=["Auth"],
    summary="Log in and receive a JWT",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    identifier = payload.username.lower()
    user = db.scalar(
        select(User).where(or_(User.username == identifier, User.email == identifier))
    )
    if user is None or not auth.verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenOut(
        access_token=auth.create_access_token(user.id),
        expires_in=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


# --- Categories -----------------------------------------------------------


@app.get(
    "/api/categories",
    response_model=Page[CategoryOut],
    tags=["Categories"],
    summary="List categories",
)
def list_categories(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    total = db.scalar(select(func.count()).select_from(Category)) or 0
    items = db.scalars(
        select(Category)
        .options(selectinload(Category.products))
        .order_by(Category.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(items=items, total=total, page=page, page_size=page_size, pages=page_count(total, page_size))


@app.post(
    "/api/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Categories"],
    summary="Create a category",
    dependencies=[Depends(auth.get_current_user)],
)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    duplicate = db.scalar(select(Category.id).where(func.lower(Category.name) == payload.name.lower()))
    if duplicate is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A category with that name already exists")

    category = Category(name=payload.name, description=payload.description)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@app.get(
    "/api/categories/{category_id}",
    response_model=CategoryOut,
    tags=["Categories"],
    summary="Get a category",
)
def get_category(category_id: int, db: Session = Depends(get_db)):
    return get_category_or_404(db, category_id)


@app.patch(
    "/api/categories/{category_id}",
    response_model=CategoryOut,
    tags=["Categories"],
    summary="Update a category",
    dependencies=[Depends(auth.get_current_user)],
)
def update_category(category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)):
    category = get_category_or_404(db, category_id)
    data = payload.model_dump(exclude_unset=True)

    if "name" in data:
        duplicate = db.scalar(
            select(Category.id).where(
                func.lower(Category.name) == data["name"].lower(),
                Category.id != category_id,
            )
        )
        if duplicate is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "A category with that name already exists")

    for field, value in data.items():
        setattr(category, field, value)
    db.commit()
    db.refresh(category)
    return category


@app.delete(
    "/api/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["Categories"],
    summary="Delete an empty category",
    dependencies=[Depends(auth.get_current_user)],
)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    category = get_category_or_404(db, category_id)
    has_products = db.scalar(
        select(Product.id).where(Product.category_id == category_id).limit(1)
    )
    if has_products is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Category still has products. Move or delete them first.",
        )
    db.delete(category)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Products -------------------------------------------------------------


@app.get(
    "/api/products",
    response_model=Page[ProductOut],
    tags=["Products"],
    summary="List, search, and filter products",
)
def list_products(
    search: str | None = Query(None, description="Case-insensitive match on name or SKU"),
    category_id: int | None = Query(None, ge=1, description="Only products in this category"),
    low_stock: bool | None = Query(
        None, description="true: stock at or below threshold, false: stock above threshold"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = []
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        filters.append(
            or_(func.lower(Product.name).like(term), func.lower(Product.sku).like(term))
        )
    if category_id is not None:
        filters.append(Product.category_id == category_id)
    if low_stock is not None:
        filters.append(
            Product.stock <= Product.low_stock_threshold
            if low_stock
            else Product.stock > Product.low_stock_threshold
        )

    total = db.scalar(select(func.count()).select_from(Product).where(*filters)) or 0
    items = db.scalars(
        select(Product)
        .options(joinedload(Product.category))
        .where(*filters)
        .order_by(Product.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(items=items, total=total, page=page, page_size=page_size, pages=page_count(total, page_size))


@app.post(
    "/api/products",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Products"],
    summary="Create a product",
    dependencies=[Depends(auth.get_current_user)],
)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    ensure_category_exists(db, payload.category_id)
    ensure_unique_sku(db, payload.sku)

    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@app.get(
    "/api/products/{product_id}",
    response_model=ProductOut,
    tags=["Products"],
    summary="Get a product",
)
def get_product(product_id: int, db: Session = Depends(get_db)):
    return get_product_or_404(db, product_id)


@app.patch(
    "/api/products/{product_id}",
    response_model=ProductOut,
    tags=["Products"],
    summary="Update a product",
    dependencies=[Depends(auth.get_current_user)],
)
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    product = get_product_or_404(db, product_id)
    data = payload.model_dump(exclude_unset=True)

    if "category_id" in data:
        ensure_category_exists(db, data["category_id"])
    if "sku" in data:
        ensure_unique_sku(db, data["sku"], exclude_id=product_id)

    for field, value in data.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@app.delete(
    "/api/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["Products"],
    summary="Delete a product",
    dependencies=[Depends(auth.get_current_user)],
)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = get_product_or_404(db, product_id)
    db.delete(product)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.patch(
    "/api/products/{product_id}/stock",
    response_model=StockAdjustResponse,
    tags=["Products"],
    summary="Adjust stock in or out",
    dependencies=[Depends(auth.get_current_user)],
)
def adjust_product_stock(
    product_id: int,
    payload: StockAdjustRequest,
    db: Session = Depends(get_db),
):
    product = get_product_or_404(db, product_id)
    previous_stock = product.stock

    if payload.movement == "in":
        new_stock = previous_stock + payload.quantity
    else:
        if payload.quantity > previous_stock:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Insufficient stock: only {previous_stock} unit(s) available",
            )
        new_stock = previous_stock - payload.quantity

    product.stock = new_stock
    db.commit()
    db.refresh(product)
    return StockAdjustResponse(product=product, previous_stock=previous_stock, new_stock=new_stock)


# --- Analytics ------------------------------------------------------------


@app.get(
    "/api/analytics/summary",
    response_model=AnalyticsSummary,
    tags=["Analytics"],
    summary="Inventory KPIs and category breakdown",
)
def analytics_summary(db: Session = Depends(get_db)):
    return build_analytics(db)
