from flask import Blueprint

bp = Blueprint("cart", __name__, url_prefix="/cart")

from customer_app.cart import routes  # noqa: F401, E402
