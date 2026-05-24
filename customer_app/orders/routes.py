import json
from datetime import datetime, timezone

from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
    current_app,
)
from flask_login import login_required, current_user
from sqlalchemy import text

from customer_app import db
from customer_app.orders import bp
from customer_app.forms import CheckoutForm
from customer_app.models import (
    Address,
    Cart,
    CartItem,
    Order,
    OrderItem,
    Product,
)


def _generate_order_number() -> str:
    """Generate an order number in the format ORD-YYYYMMDD-NNNN."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    prefix = f"ORD-{today}-"
    # Count orders placed today
    count = (
        Order.query.filter(Order.order_number.like(f"{prefix}%")).count()
    )
    return f"{prefix}{count + 1:04d}"


def _get_customer_cart() -> Cart | None:
    """Return the logged-in customer's cart or None."""
    return Cart.query.filter_by(customer_id=current_user.id).first()


@bp.route("/checkout")
@login_required
def checkout():
    cart = _get_customer_cart()
    if not cart:
        flash("Your cart is empty. Add items before checking out.", "warning")
        return redirect(url_for("cart.cart_view"))

    items = list(cart.items.join(Product).filter(Product.is_active == True).all())  # noqa: E712
    if not items:
        flash("Your cart is empty. Add items before checking out.", "warning")
        return redirect(url_for("cart.cart_view"))

    addresses = Address.query.filter_by(customer_id=current_user.id).all()
    if not addresses:
        flash("Please add a delivery address before checking out.", "warning")
        return redirect(url_for("profile.addresses"))

    form = CheckoutForm()
    form.address_id.choices = [
        (addr.id, f"{addr.label}: {addr.line1}, {addr.city} - {addr.postal_code}")
        for addr in addresses
    ]

    # Pre-select default address
    default_addr = next((a for a in addresses if a.is_default), addresses[0])
    form.address_id.data = default_addr.id

    subtotal = sum(item.unit_price * item.quantity for item in items)
    delivery_fee_threshold = float(current_app.config.get("FREE_DELIVERY_OVER", 499))
    delivery_fee = float(current_app.config.get("DELIVERY_FEE", 30))
    if float(subtotal) >= delivery_fee_threshold:
        delivery_fee = 0.0
    total = float(subtotal) + delivery_fee

    return render_template(
        "orders/checkout.html",
        form=form,
        items=items,
        addresses=addresses,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
    )


@bp.route("/checkout/place-order", methods=["POST"])
@login_required
def place_order():
    cart = _get_customer_cart()
    if not cart:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("cart.cart_view"))

    items = list(cart.items.join(Product).filter(Product.is_active == True).all())  # noqa: E712
    if not items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("cart.cart_view"))

    addresses = Address.query.filter_by(customer_id=current_user.id).all()
    form = CheckoutForm()
    form.address_id.choices = [
        (addr.id, f"{addr.label}: {addr.line1}, {addr.city} - {addr.postal_code}")
        for addr in addresses
    ]

    if not form.validate_on_submit():
        flash("Please check the form and try again.", "danger")
        return redirect(url_for("orders.checkout"))

    address = Address.query.filter_by(
        id=form.address_id.data, customer_id=current_user.id
    ).first()
    if not address:
        flash("Invalid delivery address.", "danger")
        return redirect(url_for("orders.checkout"))

    # Build snapshot of the delivery address
    ship_to_snapshot = json.dumps(
        {
            "label": address.label,
            "line1": address.line1,
            "line2": address.line2 or "",
            "city": address.city,
            "state": address.state,
            "postal_code": address.postal_code,
            "country": address.country,
        }
    )

    subtotal = sum(float(item.unit_price) * item.quantity for item in items)
    delivery_fee_threshold = float(current_app.config.get("FREE_DELIVERY_OVER", 499))
    delivery_fee_cfg = float(current_app.config.get("DELIVERY_FEE", 30))
    delivery_fee = 0.0 if subtotal >= delivery_fee_threshold else delivery_fee_cfg
    total = subtotal + delivery_fee

    order_number = _generate_order_number()

    order = Order(
        order_number=order_number,
        customer_id=current_user.id,
        address_id=address.id,
        ship_to_snapshot=ship_to_snapshot,
        subtotal=round(subtotal, 2),
        delivery_fee=round(delivery_fee, 2),
        total=round(total, 2),
        payment_method="cod",
        status="placed",
        notes=form.notes.data or None,
    )
    db.session.add(order)
    db.session.flush()  # Get order.id before adding items

    for cart_item in items:
        # Optimistic stock decrement
        result = db.session.execute(
            text(
                "UPDATE products SET stock_qty = stock_qty - :q "
                "WHERE id = :id AND stock_qty >= :q"
            ),
            {"q": cart_item.quantity, "id": cart_item.product_id},
        )
        if result.rowcount == 0:
            db.session.rollback()
            product = Product.query.get(cart_item.product_id)
            name = product.name if product else f"Product #{cart_item.product_id}"
            flash(f"'{name}' is out of stock. Please update your cart.", "danger")
            return redirect(url_for("orders.checkout"))

        order_item = OrderItem(
            order_id=order.id,
            product_id=cart_item.product_id,
            name_snapshot=cart_item.product.name,
            unit_snapshot=cart_item.product.unit,
            unit_price=cart_item.unit_price,
            quantity=cart_item.quantity,
            line_total=round(float(cart_item.unit_price) * cart_item.quantity, 2),
        )
        db.session.add(order_item)

    # Clear the cart
    for cart_item in list(cart.items):
        db.session.delete(cart_item)

    db.session.commit()

    # Update cart count in session
    from flask import session
    session["cart_count"] = 0

    flash(
        f"Order {order_number} placed successfully! We will deliver your items soon.",
        "success",
    )
    return redirect(url_for("orders.order_detail", order_number=order_number))


@bp.route("/orders")
@login_required
def order_list():
    orders = (
        Order.query.filter_by(customer_id=current_user.id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    return render_template("orders/order_list.html", orders=orders)


@bp.route("/orders/<order_number>")
@login_required
def order_detail(order_number):
    order = Order.query.filter_by(order_number=order_number).first_or_404()
    if int(order.customer_id) != int(current_user.id):
        abort(403)
    items = list(order.items)
    ship_to = json.loads(order.ship_to_snapshot) if order.ship_to_snapshot else {}
    return render_template(
        "orders/order_detail.html",
        order=order,
        items=items,
        ship_to=ship_to,
    )


@bp.route("/orders/<order_number>/cancel", methods=["POST"])
@login_required
def cancel_order(order_number):
    order = Order.query.filter_by(order_number=order_number).first_or_404()
    if int(order.customer_id) != int(current_user.id):
        abort(403)

    if order.status != "placed":
        flash("Only orders with status 'placed' can be cancelled.", "warning")
        return redirect(url_for("orders.order_detail", order_number=order_number))

    # Restore stock
    for item in order.items:
        db.session.execute(
            text("UPDATE products SET stock_qty = stock_qty + :q WHERE id = :id"),
            {"q": item.quantity, "id": item.product_id},
        )

    order.status = "cancelled"
    db.session.commit()
    flash(f"Order {order_number} has been cancelled.", "info")
    return redirect(url_for("orders.order_detail", order_number=order_number))
