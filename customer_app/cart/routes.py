import uuid
from flask import (
    render_template,
    request,
    session,
    jsonify,
    redirect,
    url_for,
    flash,
    current_app,
)
from flask_login import current_user

from customer_app import db
from customer_app.cart import bp
from customer_app.models import Cart, CartItem, Product


def _get_or_create_cart() -> Cart:
    """Return the cart for the current user or guest session."""
    if current_user.is_authenticated:
        cart = Cart.query.filter_by(customer_id=current_user.id).first()
        if cart is None:
            cart = Cart(customer_id=current_user.id)
            db.session.add(cart)
            db.session.commit()
        return cart

    # Guest cart
    token = session.get("guest_cart_token")
    if token:
        cart = Cart.query.filter_by(guest_token=token).first()
        if cart:
            return cart

    # Create a new guest cart
    token = str(uuid.uuid4())
    session["guest_cart_token"] = token
    cart = Cart(guest_token=token)
    db.session.add(cart)
    db.session.commit()
    return cart


def _cart_count(cart: Cart) -> int:
    """Return total number of items in the cart."""
    return sum(item.quantity for item in cart.items)


@bp.route("/")
def cart_view():
    cart = _get_or_create_cart()
    items = list(cart.items.join(Product).filter(Product.is_active == True).all())  # noqa: E712
    subtotal = sum(item.unit_price * item.quantity for item in items)
    delivery_fee_threshold = float(current_app.config.get("FREE_DELIVERY_OVER", 499))
    delivery_fee = float(current_app.config.get("DELIVERY_FEE", 30))
    if float(subtotal) >= delivery_fee_threshold:
        delivery_fee = 0.0
    total = float(subtotal) + delivery_fee
    return render_template(
        "cart/cart.html",
        cart=cart,
        items=items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
    )


@bp.route("/add", methods=["POST"])
def add():
    data = request.get_json(silent=True) or request.form
    product_id = data.get("product_id")
    try:
        product_id = int(product_id)
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid product or quantity."}), 400

    if quantity < 1:
        return jsonify({"success": False, "error": "Quantity must be at least 1."}), 400

    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if product is None:
        return jsonify({"success": False, "error": "Product not found."}), 404

    if product.stock_qty < quantity:
        return jsonify({"success": False, "error": f"Only {product.stock_qty} in stock."}), 400

    cart = _get_or_create_cart()
    existing = CartItem.query.filter_by(cart_id=cart.id, product_id=product_id).first()
    if existing:
        new_qty = min(existing.quantity + quantity, 99)
        if new_qty > product.stock_qty:
            return jsonify({"success": False, "error": f"Only {product.stock_qty} in stock."}), 400
        existing.quantity = new_qty
    else:
        item = CartItem(
            cart_id=cart.id,
            product_id=product_id,
            quantity=quantity,
            unit_price=product.price,
        )
        db.session.add(item)

    db.session.commit()
    count = _cart_count(cart)
    session["cart_count"] = count
    return jsonify({"success": True, "cart_count": count})


@bp.route("/update", methods=["POST"])
def update():
    data = request.get_json(silent=True) or request.form
    product_id = data.get("product_id")
    try:
        product_id = int(product_id)
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid product or quantity."}), 400

    cart = _get_or_create_cart()
    item = CartItem.query.filter_by(cart_id=cart.id, product_id=product_id).first()
    if item is None:
        return jsonify({"success": False, "error": "Item not in cart."}), 404

    if quantity <= 0:
        db.session.delete(item)
    else:
        from customer_app import db as _db
        product = _db.session.get(Product, product_id)
        if product and quantity > product.stock_qty:
            return jsonify({"success": False, "error": f"Only {product.stock_qty} in stock."}), 400
        item.quantity = min(quantity, 99)

    db.session.commit()
    count = _cart_count(cart)
    session["cart_count"] = count
    return jsonify({"success": True, "cart_count": count})


@bp.route("/remove", methods=["POST"])
def remove():
    data = request.get_json(silent=True) or request.form
    product_id = data.get("product_id")
    try:
        product_id = int(product_id)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid product."}), 400

    cart = _get_or_create_cart()
    item = CartItem.query.filter_by(cart_id=cart.id, product_id=product_id).first()
    if item:
        db.session.delete(item)
        db.session.commit()

    count = _cart_count(cart)
    session["cart_count"] = count
    return jsonify({"success": True, "cart_count": count})
