import json
import pytest


def _get_product_id(app, sku):
    with app.app_context():
        from customer_app.models import Product
        p = Product.query.filter_by(sku=sku).first()
        return p.id


def test_guest_can_add_to_cart(client, db_with_data, app):
    """A guest user can add a product to the cart."""
    product_id = _get_product_id(app, "VEG-001")

    response = client.post(
        "/cart/add",
        data=json.dumps({"product_id": product_id, "quantity": 2}),
        content_type="application/json",
    )
    data = json.loads(response.data)
    assert response.status_code == 200
    assert data["success"] is True
    assert data["cart_count"] == 2


def test_cart_persists_across_requests_via_cookie(client, db_with_data, app):
    """Guest cart is accessible after adding an item (session-based)."""
    product_id = _get_product_id(app, "VEG-001")

    # Add to cart
    client.post(
        "/cart/add",
        data=json.dumps({"product_id": product_id, "quantity": 1}),
        content_type="application/json",
    )

    # View cart
    response = client.get("/cart/")
    assert response.status_code == 200
    assert b"Tomato" in response.data


def test_add_out_of_stock_fails(client, db_with_data, app):
    """Adding an out-of-stock product returns an error."""
    product_id = _get_product_id(app, "VEG-OOS")

    response = client.post(
        "/cart/add",
        data=json.dumps({"product_id": product_id, "quantity": 1}),
        content_type="application/json",
    )
    data = json.loads(response.data)
    assert response.status_code == 400
    assert data["success"] is False
    assert "stock" in data["error"].lower()


def test_update_quantity(client, db_with_data, app):
    """Updating the cart quantity works correctly."""
    product_id = _get_product_id(app, "VEG-001")

    # Add item
    client.post(
        "/cart/add",
        data=json.dumps({"product_id": product_id, "quantity": 1}),
        content_type="application/json",
    )

    # Update to 3
    response = client.post(
        "/cart/update",
        data=json.dumps({"product_id": product_id, "quantity": 3}),
        content_type="application/json",
    )
    data = json.loads(response.data)
    assert response.status_code == 200
    assert data["success"] is True
    assert data["cart_count"] == 3


def test_remove_item(client, db_with_data, app):
    """Removing an item from the cart reduces cart count."""
    product_id = _get_product_id(app, "VEG-001")

    # Add item
    client.post(
        "/cart/add",
        data=json.dumps({"product_id": product_id, "quantity": 2}),
        content_type="application/json",
    )

    # Remove item
    response = client.post(
        "/cart/remove",
        data=json.dumps({"product_id": product_id}),
        content_type="application/json",
    )
    data = json.loads(response.data)
    assert response.status_code == 200
    assert data["success"] is True
    assert data["cart_count"] == 0


def test_guest_cart_merges_on_login(app, db_with_data):
    """Guest cart items merge into customer cart on login."""
    from werkzeug.security import generate_password_hash

    with app.app_context():
        from customer_app.models import Customer
        from customer_app import db
        customer = Customer(
            email="merge_test_unique@example.com",
            full_name="Merge Test",
            password_hash=generate_password_hash("password123"),
            _is_active=True,
        )
        db.session.add(customer)
        db.session.commit()

    product_id = _get_product_id(app, "VEG-002")  # Potato - distinct product

    # Use a fresh client so there is no prior session
    with app.test_client() as fresh_client:
        # Add item as guest
        resp = fresh_client.post(
            "/cart/add",
            data=json.dumps({"product_id": product_id, "quantity": 2}),
            content_type="application/json",
        )
        data = json.loads(resp.data)
        assert data["success"] is True

        # Log in (should merge guest cart)
        response = fresh_client.post(
            "/auth/login/email",
            data={
                "email-email": "merge_test_unique@example.com",
                "email-password": "password123",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        # Check cart shows the item that was added as guest
        cart_response = fresh_client.get("/cart/")
        assert b"Potato" in cart_response.data
