from flask import Blueprint

bp = Blueprint("profile", __name__, url_prefix="/profile")

from customer_app.profile import routes  # noqa: F401, E402
