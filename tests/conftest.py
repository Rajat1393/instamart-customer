import pytest
from werkzeug.security import generate_password_hash

from customer_app import create_app, db as _db


@pytest.fixture(scope="session")
def app():
    """Create application for testing with in-memory SQLite."""
    test_config = {
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False,
        "SMS_PROVIDER": "console",
        "OTP_TTL_SECONDS": 300,
        "OTP_MAX_PER_HOUR": 100,  # high limit for tests
        "DELIVERY_FEE": 30,
        "FREE_DELIVERY_OVER": 499,
        "PRODUCT_IMAGE_BASE": "http://localhost/static/uploads/products/",
        "PWA_THEME_COLOR": "#198754",
        "SERVER_NAME": "localhost",
        "RATELIMIT_ENABLED": False,
    }
    flask_app = create_app(test_config)

    with flask_app.app_context():
        _db.create_all()
        yield flask_app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    """Test client."""
    return app.test_client()


@pytest.fixture()
def db(app):
    """Database session, rolls back after each test."""
    with app.app_context():
        yield _db
        _db.session.rollback()


@pytest.fixture()
def db_with_data(app, db):
    """Seed categories and sample products."""
    from customer_app.models import Category, Product

    # Clear any existing data
    db.session.query(Product).delete()
    db.session.query(Category).delete()
    db.session.commit()

    veg = Category(name="Vegetables", slug="vegetables")
    grocery = Category(name="Grocery", slug="grocery")
    dairy = Category(name="Dairy Products", slug="dairy-products")
    db.session.add_all([veg, grocery, dairy])
    db.session.flush()

    products = [
        Product(
            name="Tomato",
            sku="VEG-001",
            category_id=veg.id,
            price=30.00,
            unit="kg",
            stock_qty=50,
            is_active=True,
        ),
        Product(
            name="Potato",
            sku="VEG-002",
            category_id=veg.id,
            price=20.00,
            unit="kg",
            stock_qty=100,
            is_active=True,
        ),
        Product(
            name="Milk",
            sku="DAIRY-001",
            category_id=dairy.id,
            price=60.00,
            unit="L",
            stock_qty=30,
            is_active=True,
        ),
        Product(
            name="Out of Stock Item",
            sku="VEG-OOS",
            category_id=veg.id,
            price=15.00,
            unit="pcs",
            stock_qty=0,
            is_active=True,
        ),
        Product(
            name="Inactive Product",
            sku="VEG-INACTIVE",
            category_id=veg.id,
            price=10.00,
            unit="pcs",
            stock_qty=10,
            is_active=False,
        ),
    ]
    db.session.add_all(products)
    db.session.commit()

    return {
        "categories": {"veg": veg, "grocery": grocery, "dairy": dairy},
        "products": {p.sku: p for p in products},
    }


@pytest.fixture()
def logged_in_client(app, client, db):
    """Create a Customer and log them in."""
    from customer_app.models import Customer

    customer = Customer(
        email="test@example.com",
        full_name="Test User",
        password_hash=generate_password_hash("password123"),
        email_verified=True,
        _is_active=True,
    )
    db.session.add(customer)
    db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer.id)
        sess["_fresh"] = True

    return client, customer
