from flask import Blueprint

bp = Blueprint("catalog", __name__)

from customer_app.catalog import routes  # noqa: F401, E402
