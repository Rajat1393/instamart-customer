from flask import Blueprint

bp = Blueprint("auth", __name__, url_prefix="/auth")

from customer_app.auth import routes  # noqa: F401, E402
