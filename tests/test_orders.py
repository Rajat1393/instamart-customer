import json
import pytest
from werkzeug.security import generate_password_hash

from customer_app import db
from customer_app.models import Customer, Address, Cart, CartItem, Order


def _create_customer_with_address(app, email="order_test@example.com"):
    """Helper: create customer, address, and log them in."""
    with app.app_context():
        customer = Customer(
            email=email,
            full_name="Order Test",
            password_hash=generate_password_hash("password123"),
            _is_active=True,
        )
        db.session.add(customer)
        db.session.flush()

        address = Address(
            customer_id=customer.id,
            label="Home",
            line1="123 Test Street",
            city="Mumbai",
            state="Maharashtra",
            postal_code="400001",
            country="India",
            is_default=True,
        )
        db.session.add(address)
        db.session.commit()
        return customer.id, address.id


def _add_product_to_customer_cart(app, customer_id, product_sku, quantity=1):
    """Helper: add a product to a customer's cart."""
    with app.app_context():
        from customer_app.models import Product, Cart, CartItem

        product = Product.query.filter_by(sku=product_sku).first()
        cart = Cart.query.filter_by(customer_id=customer_id).first()
        if not cart:
            cart = Cart(customer_id=customer_id)
            db.session.add(cart)
            db.session.flush()

        item = CartItem(
            cart_id=cart.id,
            product_id=product.id,
            quantity=quantity,
            unit_price=product.price,
        )
        db.session.add(item)
        db.session.commit()
        return product.id


def _login(client, email, password):
    return client.post(
        "/auth/login/email",
        data={"email-email": email, "email-password": password},
        follow_redirects=True,
    )


def test_checkout_requires_login(client, db_with_data):
    """Unauthenticated access to checkout redirects to login."""
    response = client.get("/checkout", follow_redirects=False)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]


def test_checkout_fails_empty_cart(client, app, db_with_data):
    """Checkout redirects to cart if cart is empty."""
    customer_id, _ = _create_customer_with_address(app, "empty_cart@example.com")

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    response = client.get("/checkout", follow_redirects=True)
    assert response.status_code == 200
    assert b"empty" in response.data.lower() or b"cart" in response.data.lower()


def test_checkout_fails_no_address(client, app, db_with_data):
    """Checkout redirects to addresses if no address exists."""
    with app.app_context():
        customer = Customer(
            email="no_addr@example.com",
            full_name="No Addr",
            password_hash=generate_password_hash("password123"),
            _is_active=True,
        )
        db.session.add(customer)
        db.session.commit()
        customer_id = customer.id

    # Add product to cart
    _add_product_to_customer_cart(app, customer_id, "VEG-001", 1)

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    response = client.get("/checkout", follow_redirects=True)
    assert response.status_code == 200
    # Should be redirected to addresses
    assert b"address" in response.data.lower()


def test_place_order_creates_order_clears_cart(client, app, db_with_data):
    """Placing an order creates an Order and clears the cart."""
    customer_id, address_id = _create_customer_with_address(app, "place_order@example.com")
    _add_product_to_customer_cart(app, customer_id, "VEG-001", 2)

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    response = client.post(
        "/checkout/place-order",
        data={"address_id": address_id, "notes": ""},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"ORD-" in response.data

    with app.app_context():
        order = Order.query.filter_by(customer_id=customer_id).first()
        assert order is not None
        assert order.status == "placed"
        assert order.items.count() == 1

        cart = Cart.query.filter_by(customer_id=customer_id).first()
        assert cart is None or cart.items.count() == 0


def test_place_order_decrements_stock(client, app, db_with_data):
    """Placing an order decrements the product stock_qty."""
    customer_id, address_id = _create_customer_with_address(app, "stock_test@example.com")

    with app.app_context():
        from customer_app.models import Product
        product = Product.query.filter_by(sku="VEG-001").first()
        initial_stock = product.stock_qty

    _add_product_to_customer_cart(app, customer_id, "VEG-001", 3)

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    client.post(
        "/checkout/place-order",
        data={"address_id": address_id, "notes": ""},
        follow_redirects=True,
    )

    with app.app_context():
        from customer_app.models import Product
        product = Product.query.filter_by(sku="VEG-001").first()
        assert product.stock_qty == initial_stock - 3


def test_customer_cannot_view_other_customer_order(app, db_with_data):
    """A customer cannot view another customer's order."""
    # Create two customers
    customer1_id, addr1_id = _create_customer_with_address(app, "cust1_iso@example.com")
    customer2_id, addr2_id = _create_customer_with_address(app, "cust2_iso@example.com")

    assert customer1_id != customer2_id, "Test setup: customers must have different IDs"

    _add_product_to_customer_cart(app, customer1_id, "VEG-001", 1)

    # Use a fresh client for customer 1 to place an order
    with app.test_client() as client1:
        with client1.session_transaction() as sess:
            sess["_user_id"] = str(customer1_id)
            sess["_fresh"] = True

        response = client1.post(
            "/checkout/place-order",
            data={"address_id": addr1_id, "notes": ""},
            follow_redirects=True,
        )
        assert b"ORD-" in response.data

    # Get the order number
    with app.app_context():
        order = Order.query.filter_by(customer_id=customer1_id).first()
        assert order is not None
        order_number = order.order_number

    # Use a separate fresh client for customer 2
    with app.test_client() as client2:
        with client2.session_transaction() as sess:
            sess["_user_id"] = str(customer2_id)
            sess["_fresh"] = True

        # Try to view customer 1's order - should be denied
        response = client2.get(f"/orders/{order_number}", follow_redirects=False)
        # Should get 403 or redirect (our 403 handler redirects to login with a flash)
        assert response.status_code in (403, 302), (
            f"Expected 403 or 302 but got {response.status_code}. "
            f"customer1_id={customer1_id}, customer2_id={customer2_id}, "
            f"order.customer_id is in the DB."
        )


def test_cancel_placed_order(client, app, db_with_data):
    """A customer can cancel an order in 'placed' status."""
    customer_id, address_id = _create_customer_with_address(app, "cancel_test@example.com")
    _add_product_to_customer_cart(app, customer_id, "VEG-001", 2)

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    # Place order
    client.post(
        "/checkout/place-order",
        data={"address_id": address_id, "notes": ""},
        follow_redirects=True,
    )

    with app.app_context():
        order = Order.query.filter_by(customer_id=customer_id).first()
        order_number = order.order_number
        assert order.status == "placed"

    # Cancel
    response = client.post(
        f"/orders/{order_number}/cancel",
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        order = Order.query.filter_by(order_number=order_number).first()
        assert order.status == "cancelled"


def test_cancel_delivered_order_rejected(client, app, db_with_data):
    """Cancelling a delivered order is rejected."""
    customer_id, address_id = _create_customer_with_address(app, "cancel_delivered@example.com")
    _add_product_to_customer_cart(app, customer_id, "VEG-001", 1)

    with client.session_transaction() as sess:
        sess["_user_id"] = str(customer_id)
        sess["_fresh"] = True

    # Place order
    client.post(
        "/checkout/place-order",
        data={"address_id": address_id, "notes": ""},
        follow_redirects=True,
    )

    # Manually set to delivered
    with app.app_context():
        order = Order.query.filter_by(customer_id=customer_id).first()
        order.status = "delivered"
        db.session.commit()
        order_number = order.order_number

    # Try to cancel
    response = client.post(
        f"/orders/{order_number}/cancel",
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        order = Order.query.filter_by(order_number=order_number).first()
        assert order.status == "delivered"  # Not changed
