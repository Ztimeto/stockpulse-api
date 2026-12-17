"""Fill inventory.db with a demo account, four categories, and fifteen products.

Safe to run more than once: existing users, categories, and SKUs are left alone.
"""

from sqlalchemy import select

import auth
from database import Base, SessionLocal, engine
from models import Category, Product, User

DEMO_USER = {
    "username": "admin",
    "email": "admin@stockpulse.id",
    "password": "stockpulse123",
}

CATEGORIES = [
    ("Electronics", "Everyday electronics and accessories."),
    ("Computer Accessories", "Gear for working and playing at your desk."),
    ("Office Supplies", "Stationery, desk gear, and lighting."),
    ("Home Essentials", "Practical items for the kitchen and dining table."),
]

# (sku, name, description, category, price in IDR, stock, low_stock_threshold)
PRODUCTS = [
    (
        "ELK-001",
        "Power Bank 10,000 mAh",
        "Two USB-A ports and one USB-C port, enough for two full charges.",
        "Electronics",
        189000,
        42,
        10,
    ),
    (
        "ELK-002",
        "USB-C Cable 1 m",
        "Braided 60W cable for fast charging and data transfer.",
        "Electronics",
        49000,
        6,
        15,
    ),
    (
        "ELK-003",
        "Over-Ear Bluetooth Headset",
        "40 mm drivers with passthrough mode and a 30-hour battery.",
        "Electronics",
        459000,
        18,
        5,
    ),
    (
        "ELK-004",
        "65W GaN Charger",
        "Three ports, enough for a thin laptop and a phone at once.",
        "Electronics",
        329000,
        3,
        8,
    ),
    (
        "ACC-001",
        "Wireless Silent Mouse",
        "2.4 GHz connection, silent clicks, battery lasts up to 12 months.",
        "Computer Accessories",
        125000,
        37,
        10,
    ),
    (
        "ACC-002",
        "TKL Mechanical Keyboard",
        "Hot-swap switches, tenkeyless layout, detachable USB-C cable.",
        "Computer Accessories",
        689000,
        9,
        5,
    ),
    (
        "ACC-003",
        "Aluminium Laptop Stand",
        "Seven folding angles, silicone pads, fits laptops up to 16 inches.",
        "Computer Accessories",
        215000,
        14,
        6,
    ),
    (
        "ACC-004",
        "Full HD 1080p Webcam",
        "Autofocus, stereo microphone, clip for monitors or tripods.",
        "Computer Accessories",
        349000,
        2,
        5,
    ),
    (
        "KNT-001",
        "A5 Dot Grid Notebook",
        "128 pages of 100 gsm paper, hard cover, ribbon marker.",
        "Office Supplies",
        65000,
        80,
        20,
    ),
    (
        "KNT-002",
        "Gel Pen 0.5 mm (3-pack)",
        "Quick-dry black ink, rubber grip, three spare refills.",
        "Office Supplies",
        24000,
        12,
        15,
    ),
    (
        "KNT-003",
        "Foldable Laptop Desk",
        "Adjustable-height bamboo top that folds flat for storage.",
        "Office Supplies",
        279000,
        7,
        5,
    ),
    (
        "KNT-004",
        "Touch LED Desk Lamp",
        "Three color temperatures, five brightness levels, USB-A charging port.",
        "Office Supplies",
        159000,
        16,
        6,
    ),
    (
        "RMH-001",
        "Insulated Water Bottle 600 ml",
        "Double-wall stainless steel, keeps drinks cold 24 hours, hot 12 hours.",
        "Home Essentials",
        119000,
        4,
        10,
    ),
    (
        "RMH-002",
        "Digital Kitchen Scale",
        "1 gram accuracy up to 5 kg, LCD display, auto-off.",
        "Home Essentials",
        149000,
        21,
        6,
    ),
    (
        "RMH-003",
        "3-Tier Rotating Spice Rack",
        "28 cm diameter, holds 12 bottles, non-slip base.",
        "Home Essentials",
        89000,
        9,
        4,
    ),
]


def seed() -> None:
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == DEMO_USER["username"]))
        if user is None:
            db.add(
                User(
                    username=DEMO_USER["username"],
                    email=DEMO_USER["email"],
                    hashed_password=auth.hash_password(DEMO_USER["password"]),
                )
            )
            print(f"Created demo user: {DEMO_USER['email']}")
        else:
            print("Demo user already exists, skipped")

        categories: dict[str, Category] = {}
        new_categories = 0
        for name, description in CATEGORIES:
            category = db.scalar(select(Category).where(Category.name == name))
            if category is None:
                category = Category(name=name, description=description)
                db.add(category)
                new_categories += 1
            categories[name] = category
        db.flush()
        print(f"Created {new_categories} of {len(CATEGORIES)} categories")

        new_products = 0
        for sku, name, description, category_name, price, stock, threshold in PRODUCTS:
            exists = db.scalar(select(Product.id).where(Product.sku == sku))
            if exists is None:
                db.add(
                    Product(
                        sku=sku,
                        name=name,
                        description=description,
                        category_id=categories[category_name].id,
                        price=price,
                        stock=stock,
                        low_stock_threshold=threshold,
                    )
                )
                new_products += 1

        db.commit()
        print(f"Created {new_products} of {len(PRODUCTS)} products")

        low_stock = sum(1 for p in PRODUCTS if p[5] <= p[6])
        print(f"Done. Demo login: {DEMO_USER['email']} / {DEMO_USER['password']}")
        print(f"Seeded products that are low on stock: {low_stock} of {len(PRODUCTS)}")


if __name__ == "__main__":
    seed()
