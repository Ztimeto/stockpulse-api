from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]+$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
SKU_PATTERN = r"^[A-Za-z0-9_.-]+$"

T = TypeVar("T")


class APIModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


# --- Auth -----------------------------------------------------------------


class UserRegister(APIModel):
    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN, examples=["admin"])
    email: str = Field(max_length=255, pattern=EMAIL_PATTERN, examples=["admin@stockpulse.id"])
    password: str = Field(min_length=8, max_length=72, examples=["stockpulse123"])

    @field_validator("username", "email")
    @classmethod
    def lowercase(cls, value: str) -> str:
        return value.lower()


class LoginRequest(APIModel):
    username: str = Field(description="Username or email", examples=["admin"])
    password: str = Field(examples=["stockpulse123"])


class UserOut(APIModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    created_at: datetime


class TokenOut(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Token lifetime in seconds")


# --- Categories -----------------------------------------------------------


class CategoryBase(APIModel):
    name: str = Field(min_length=1, max_length=100, examples=["Electronics"])
    description: str | None = Field(default=None, max_length=500, examples=["Everyday electronic devices."])


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CategoryOut(APIModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    product_count: int = 0
    created_at: datetime


# --- Products -------------------------------------------------------------


class ProductBase(APIModel):
    sku: str = Field(min_length=2, max_length=40, pattern=SKU_PATTERN, examples=["ELK-001"])
    name: str = Field(min_length=1, max_length=150, examples=["Power Bank 10,000 mAh"])
    description: str | None = Field(default=None, max_length=1000, examples=["Portable 10,000 mAh charger."])
    category_id: int = Field(gt=0, examples=[1])
    price: float = Field(ge=0, le=1_000_000_000, description="Price in IDR", examples=[189000])
    stock: int = Field(ge=0, le=10_000_000, examples=[42])
    low_stock_threshold: int = Field(default=10, ge=0, le=10_000_000, examples=[10])

    @field_validator("sku")
    @classmethod
    def uppercase_sku(cls, value: str) -> str:
        return value.upper()

    @field_validator("price")
    @classmethod
    def round_price(cls, value: float) -> float:
        return round(value, 2)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(APIModel):
    sku: str | None = Field(default=None, min_length=2, max_length=40, pattern=SKU_PATTERN)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    category_id: int | None = Field(default=None, gt=0)
    price: float | None = Field(default=None, ge=0, le=1_000_000_000)
    stock: int | None = Field(default=None, ge=0, le=10_000_000)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=10_000_000)

    @field_validator("sku")
    @classmethod
    def uppercase_sku(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @field_validator("price")
    @classmethod
    def round_price(cls, value: float | None) -> float | None:
        return round(value, 2) if value is not None else None


class ProductOut(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_name: str
    is_low_stock: bool
    created_at: datetime
    updated_at: datetime


class StockAdjustRequest(APIModel):
    movement: Literal["in", "out"] = Field(description='"in" adds stock, "out" removes it', examples=["in"])
    quantity: int = Field(gt=0, le=10_000_000, examples=[10])


class StockAdjustResponse(APIModel):
    product: ProductOut
    previous_stock: int
    new_stock: int


# --- Shared ---------------------------------------------------------------


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


# --- Analytics ------------------------------------------------------------


class CategorySummary(APIModel):
    category_id: int
    category: str
    product_count: int
    total_units: int
    low_stock_count: int
    inventory_value: float


class AnalyticsSummary(APIModel):
    total_products: int
    total_units: int
    total_inventory_value: float
    low_stock_count: int
    products_per_category: list[CategorySummary]
