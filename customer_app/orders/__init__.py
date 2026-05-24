from flask import Blueprint

bp = Blueprint("orders", __name__)

from customer_app.orders import routes  # noqa: F401, E402
