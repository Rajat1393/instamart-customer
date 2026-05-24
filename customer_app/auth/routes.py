import uuid
from datetime import datetime, timezone

from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    session,
    request,
    current_app,
)
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash

from customer_app import db, limiter
from customer_app.auth import bp
from customer_app.forms import (
    EmailSignupForm,
    PhoneSignupForm,
    OTPVerifyForm,
    EmailLoginForm,
    PhoneLoginForm,
)
from customer_app.models import Customer, Cart, CartItem


def _merge_guest_cart(guest_token: str, customer: Customer):
    """Merge a guest cart into the customer's cart after login/signup."""
    if not guest_token:
        return

    guest_cart = Cart.query.filter_by(guest_token=guest_token).first()
    if not guest_cart:
        return

    customer_cart = Cart.query.filter_by(customer_id=customer.id).first()
    if customer_cart is None:
        # Simply claim the guest cart
        guest_cart.guest_token = None
        guest_cart.customer_id = customer.id
        db.session.commit()
        session.pop("guest_cart_token", None)
        return

    # Merge guest items into customer cart
    for guest_item in list(guest_cart.items):
        existing = CartItem.query.filter_by(
            cart_id=customer_cart.id, product_id=guest_item.product_id
        ).first()
        if existing:
            new_qty = min(existing.quantity + guest_item.quantity, 99)
            existing.quantity = new_qty
        else:
            new_item = CartItem(
                cart_id=customer_cart.id,
                product_id=guest_item.product_id,
                quantity=min(guest_item.quantity, 99),
                unit_price=guest_item.unit_price,
            )
            db.session.add(new_item)

    db.session.delete(guest_cart)
    db.session.commit()
    session.pop("guest_cart_token", None)


@bp.route("/signup")
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("catalog.home"))
    email_form = EmailSignupForm(prefix="email")
    phone_form = PhoneSignupForm(prefix="phone")
    return render_template(
        "auth/signup.html",
        email_form=email_form,
        phone_form=phone_form,
        active_tab=request.args.get("tab", "email"),
    )


@bp.route("/signup/email", methods=["POST"])
@limiter.limit("10 per minute")
def signup_email():
    email_form = EmailSignupForm(prefix="email")
    phone_form = PhoneSignupForm(prefix="phone")
    if not email_form.validate_on_submit():
        return render_template(
            "auth/signup.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="email",
        )

    email = email_form.email.data.lower().strip()
    existing = Customer.query.filter_by(email=email).first()
    if existing:
        email_form.email.errors.append("An account with this email already exists.")
        return render_template(
            "auth/signup.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="email",
        )

    customer = Customer(
        email=email,
        full_name=email_form.full_name.data.strip(),
        password_hash=generate_password_hash(email_form.password.data),
        email_verified=False,
        phone_verified=False,
    )
    db.session.add(customer)
    db.session.commit()

    login_user(customer)
    customer.last_login_at = datetime.now(timezone.utc)
    db.session.commit()

    guest_token = session.pop("guest_cart_token", None)
    if guest_token:
        _merge_guest_cart(guest_token, customer)

    flash(f"Welcome, {customer.full_name}! Your account has been created.", "success")
    return redirect(url_for("catalog.home"))


@bp.route("/signup/phone", methods=["POST"])
@limiter.limit("10 per minute")
def signup_phone():
    email_form = EmailSignupForm(prefix="email")
    phone_form = PhoneSignupForm(prefix="phone")
    if not phone_form.validate_on_submit():
        return render_template(
            "auth/signup.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="phone",
        )

    phone = phone_form.phone.data
    existing = Customer.query.filter_by(phone=phone).first()
    if existing:
        phone_form.phone.errors.append("An account with this phone number already exists.")
        return render_template(
            "auth/signup.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="phone",
        )

    from customer_app.services.sms import can_send_otp, send_otp

    allowed, reason = can_send_otp(phone)
    if not allowed:
        flash(reason, "danger")
        return render_template(
            "auth/signup.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="phone",
        )

    send_otp(phone)

    session["otp_phone"] = phone
    session["otp_full_name"] = phone_form.full_name.data.strip()
    session["otp_action"] = "signup"

    return redirect(url_for("auth.verify_otp"))


@bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    phone = session.get("otp_phone")
    if not phone:
        flash("Session expired. Please try again.", "warning")
        return redirect(url_for("auth.signup"))

    form = OTPVerifyForm()
    form.phone.data = phone

    if form.validate_on_submit():
        from customer_app.services.sms import verify_otp as svc_verify_otp

        ok, reason = svc_verify_otp(phone, form.code.data)
        if not ok:
            flash(reason, "danger")
            return render_template("auth/verify_otp.html", form=form, phone=phone)

        action = session.get("otp_action", "login")
        full_name = session.get("otp_full_name", "")

        customer = Customer.query.filter_by(phone=phone).first()
        if customer is None:
            # New customer via phone signup
            customer = Customer(
                phone=phone,
                full_name=full_name,
                phone_verified=True,
            )
            db.session.add(customer)
        else:
            customer.phone_verified = True

        customer.last_login_at = datetime.now(timezone.utc)
        db.session.commit()

        if not customer._is_active:
            flash("Your account is inactive. Please contact support.", "danger")
            return redirect(url_for("auth.login"))

        login_user(customer)

        guest_token = session.pop("guest_cart_token", None)
        session.pop("otp_phone", None)
        session.pop("otp_full_name", None)
        session.pop("otp_action", None)

        if guest_token:
            _merge_guest_cart(guest_token, customer)

        flash("Phone verified. Welcome!", "success")
        return redirect(url_for("catalog.home"))

    return render_template("auth/verify_otp.html", form=form, phone=phone)


@bp.route("/login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("catalog.home"))
    email_form = EmailLoginForm(prefix="email")
    phone_form = PhoneLoginForm(prefix="phone")
    return render_template(
        "auth/login.html",
        email_form=email_form,
        phone_form=phone_form,
        active_tab=request.args.get("tab", "email"),
    )


@bp.route("/login/email", methods=["POST"])
@limiter.limit("5 per minute")
def login_email():
    email_form = EmailLoginForm(prefix="email")
    phone_form = PhoneLoginForm(prefix="phone")
    if not email_form.validate_on_submit():
        return render_template(
            "auth/login.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="email",
        )

    email = email_form.email.data.lower().strip()
    customer = Customer.query.filter_by(email=email).first()

    if not customer or not customer.check_password(email_form.password.data):
        flash("Invalid credentials. Please check your email and password.", "danger")
        return render_template(
            "auth/login.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="email",
        )

    if not customer._is_active:
        flash("Invalid credentials. Please check your email and password.", "danger")
        return render_template(
            "auth/login.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="email",
        )

    login_user(customer)
    customer.last_login_at = datetime.now(timezone.utc)
    db.session.commit()

    guest_token = session.pop("guest_cart_token", None)
    if guest_token:
        _merge_guest_cart(guest_token, customer)

    flash(f"Welcome back, {customer.full_name or customer.email}!", "success")
    next_page = request.args.get("next")
    return redirect(next_page or url_for("catalog.home"))


@bp.route("/login/phone", methods=["POST"])
@limiter.limit("5 per minute")
def login_phone():
    email_form = EmailLoginForm(prefix="email")
    phone_form = PhoneLoginForm(prefix="phone")
    if not phone_form.validate_on_submit():
        return render_template(
            "auth/login.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="phone",
        )

    phone = phone_form.phone.data
    from customer_app.services.sms import can_send_otp, send_otp

    allowed, reason = can_send_otp(phone)
    if not allowed:
        flash(reason, "danger")
        return render_template(
            "auth/login.html",
            email_form=email_form,
            phone_form=phone_form,
            active_tab="phone",
        )

    send_otp(phone)
    session["otp_phone"] = phone
    session["otp_action"] = "login"

    return redirect(url_for("auth.verify_otp"))


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
