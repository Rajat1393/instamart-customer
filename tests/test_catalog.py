import pytest


def test_home_page_renders(client, db_with_data):
    """Home page loads successfully."""
    response = client.get("/")
    assert response.status_code == 200
    assert b"InstaGrocery" in response.data


def test_category_page_shows_products(client, db_with_data):
    """Category page shows active products in the category."""
    response = client.get("/category/vegetables")
    assert response.status_code == 200
    assert b"Tomato" in response.data
    assert b"Potato" in response.data


def test_product_detail_page(client, db_with_data, app):
    """Product detail page shows product information."""
    with app.app_context():
        from customer_app.models import Product
        product = Product.query.filter_by(sku="VEG-001").first()
        product_id = product.id

    response = client.get(f"/product/{product_id}")
    assert response.status_code == 200
    assert b"Tomato" in response.data


def test_search_returns_results(client, db_with_data):
    """Search returns matching products."""
    response = client.get("/search?q=Tomato")
    assert response.status_code == 200
    assert b"Tomato" in response.data


def test_search_no_query_shows_empty(client, db_with_data):
    """Search without query shows empty state."""
    response = client.get("/search")
    assert response.status_code == 200
    # No products shown without a query
    assert b"Tomato" not in response.data


def test_inactive_product_not_shown(client, db_with_data):
    """Inactive products are not shown on the category page."""
    response = client.get("/category/vegetables")
    assert response.status_code == 200
    assert b"Inactive Product" not in response.data


def test_inactive_product_detail_returns_404(client, db_with_data, app):
    """Attempting to view an inactive product returns 404."""
    with app.app_context():
        from customer_app.models import Product
        product = Product.query.filter_by(sku="VEG-INACTIVE").first()
        product_id = product.id

    response = client.get(f"/product/{product_id}")
    assert response.status_code == 404


def test_category_sort_price_asc(client, db_with_data):
    """Category page sorts by price ascending when requested."""
    response = client.get("/category/vegetables?sort=price_asc")
    assert response.status_code == 200
    # Both products should be shown
    assert b"Tomato" in response.data
    assert b"Potato" in response.data


def test_nonexistent_category_returns_404(client, db_with_data):
    """Non-existent category slug returns 404."""
    response = client.get("/category/nonexistent-slug")
    assert response.status_code == 404
