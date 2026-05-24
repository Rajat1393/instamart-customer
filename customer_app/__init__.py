import os
from flask import Flask, redirect, url_for, send_from_directory, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from sqlalchemy import event, text

load_dotenv()

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=[])


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    if test_config is None:
        app.config["SECRET_KEY"] = os.environ.get(
            "SECRET_KEY", "dev-secret-key-change-in-production"
        )
        # Railway sets DATABASE_URL for Postgres; DATABASE_URI takes precedence if set
        db_url = (
            os.environ.get("DATABASE_URI")
            or os.environ.get("DATABASE_URL")
            or "sqlite:///instance/customer_app.db"
        )
        # SQLAlchemy 2.x requires postgresql:// not postgres://
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        app.config["SQLALCHEMY_DATABASE_URI"] = db_url
        app.config["SMS_PROVIDER"] = os.environ.get("SMS_PROVIDER", "console")
        app.config["OTP_TTL_SECONDS"] = int(os.environ.get("OTP_TTL_SECONDS", 300))
        app.config["OTP_MAX_PER_HOUR"] = int(os.environ.get("OTP_MAX_PER_HOUR", 5))
        app.config["DELIVERY_FEE"] = float(os.environ.get("DELIVERY_FEE", 30))
        app.config["FREE_DELIVERY_OVER"] = float(os.environ.get("FREE_DELIVERY_OVER", 499))
        app.config["PRODUCT_IMAGE_BASE"] = os.environ.get(
            "PRODUCT_IMAGE_BASE", "http://localhost:5000/static/uploads/products/"
        )
        app.config["PWA_THEME_COLOR"] = os.environ.get("PWA_THEME_COLOR", "#198754")
        app.config["SESSION_COOKIE_SECURE"] = (
            os.environ.get("SESSION_COOKIE_SECURE", "False").lower() == "true"
        )
    else:
        app.config.update(test_config)

    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    os.makedirs(app.instance_path, exist_ok=True)

    # ------------------------------------------------------------------
    # Extensions
    # ------------------------------------------------------------------
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"

    # ------------------------------------------------------------------
    # WAL mode and busy timeout — SQLite only
    # ------------------------------------------------------------------
    if "sqlite" in app.config["SQLALCHEMY_DATABASE_URI"]:
        with app.app_context():
            engine = db.engine

            @event.listens_for(engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=5000")
                cursor.close()

    # ------------------------------------------------------------------
    # Blueprints
    # ------------------------------------------------------------------
    from customer_app.auth import bp as auth_bp
    from customer_app.catalog import bp as catalog_bp
    from customer_app.cart import bp as cart_bp
    from customer_app.profile import bp as profile_bp
    from customer_app.orders import bp as orders_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(orders_bp)

    # Import models (side effect: register with SQLAlchemy)
    from customer_app import models  # noqa: F401

    # Create tables on startup (idempotent — safe to run every deploy)
    with app.app_context():
        db.create_all()

    # ------------------------------------------------------------------
    # Jinja2 globals
    # ------------------------------------------------------------------
    app.jinja_env.globals["DELIVERY_FEE"] = app.config["DELIVERY_FEE"]
    app.jinja_env.globals["FREE_DELIVERY_OVER"] = app.config["FREE_DELIVERY_OVER"]
    app.jinja_env.globals["PRODUCT_IMAGE_BASE"] = app.config["PRODUCT_IMAGE_BASE"]
    app.jinja_env.globals["PWA_THEME_COLOR"] = app.config["PWA_THEME_COLOR"]

    # ------------------------------------------------------------------
    # Cart count injection
    # ------------------------------------------------------------------
    @app.before_request
    def inject_cart_count():
        from flask import session, g
        from flask_login import current_user
        from customer_app.models import Cart
        if current_user.is_authenticated:
            cart = Cart.query.filter_by(customer_id=current_user.id).first()
            if cart:
                count = sum(item.quantity for item in cart.items)
            else:
                count = 0
            session["cart_count"] = count
            g.cart_count = count
        else:
            token = session.get("guest_cart_token")
            if token:
                cart = Cart.query.filter_by(guest_token=token).first()
                count = sum(item.quantity for item in cart.items) if cart else 0
            else:
                count = 0
            session["cart_count"] = count
            g.cart_count = count

    @app.context_processor
    def inject_globals():
        from flask import g, session
        return {
            "cart_count": getattr(g, "cart_count", session.get("cart_count", 0))
        }

    # ------------------------------------------------------------------
    # Routes
    # ------------------------------------------------------------------
    @app.route("/health")
    def health():
        from flask import jsonify
        return jsonify({"status": "ok"}), 200

    @app.route("/manifest.webmanifest")
    def webmanifest():
        response = make_response(
            send_from_directory(
                os.path.join(app.root_path, "static"), "manifest.webmanifest"
            )
        )
        response.headers["Content-Type"] = "application/manifest+json"
        return response

    @app.route("/sw.js")
    def service_worker():
        response = make_response(
            send_from_directory(os.path.join(app.root_path, "static"), "sw.js")
        )
        response.headers["Content-Type"] = "application/javascript"
        response.headers["Service-Worker-Allowed"] = "/"
        return response

    @app.route("/offline")
    def offline():
        return app.send_static_file("offline.html") if os.path.exists(
            os.path.join(app.root_path, "static", "offline.html")
        ) else "You are offline.", 200

    # ------------------------------------------------------------------
    # CLI Commands
    # ------------------------------------------------------------------
    register_cli(app)

    # ------------------------------------------------------------------
    # Error Handlers
    # ------------------------------------------------------------------
    register_error_handlers(app)

    return app


def register_cli(app):
    import click

    @app.cli.command("seed")
    def seed():
        """Seed categories (idempotent)."""
        from customer_app.models import Category

        categories = [
            {"name": "Vegetables", "slug": "vegetables"},
            {"name": "Grocery", "slug": "grocery"},
            {"name": "Dairy Products", "slug": "dairy-products"},
        ]
        for cat in categories:
            if not Category.query.filter_by(slug=cat["slug"]).first():
                db.session.add(Category(**cat))
        db.session.commit()
        click.echo("Categories seeded.")

    @app.cli.command("create-tables")
    def create_tables():
        """Create customer-app tables (non-destructive, adds missing tables only)."""
        db.create_all()
        click.echo("Customer tables created.")

    @app.cli.command("create-customer")
    @click.argument("identifier")
    def create_customer(identifier):
        """Create a new customer (email or phone)."""
        from customer_app.models import Customer
        from werkzeug.security import generate_password_hash

        full_name = click.prompt("Full Name")
        is_email = "@" in identifier

        if is_email:
            if Customer.query.filter_by(email=identifier.lower()).first():
                click.echo(f"Customer with email '{identifier}' already exists.")
                return
            password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
            customer = Customer(
                email=identifier.lower(),
                full_name=full_name,
                password_hash=generate_password_hash(password),
                email_verified=True,
            )
        else:
            if Customer.query.filter_by(phone=identifier).first():
                click.echo(f"Customer with phone '{identifier}' already exists.")
                return
            customer = Customer(
                phone=identifier,
                full_name=full_name,
                phone_verified=True,
            )

        db.session.add(customer)
        db.session.commit()
        click.echo(f"Customer '{full_name}' created successfully.")


def register_error_handlers(app):
    from flask import render_template, redirect, url_for, flash

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(e):
        flash("Access denied.", "warning")
        return redirect(url_for("auth.login"))

    @app.errorhandler(401)
    def unauthorized(e):
        flash("Please log in to continue.", "warning")
        return redirect(url_for("auth.login"))
