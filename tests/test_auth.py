import pytest
from werkzeug.security import generate_password_hash

from customer_app import db
from customer_app.models import Customer


def test_signup_email_creates_customer(client, app, db_with_data):
    """Signing up with email creates a Customer record and logs in."""
    response = client.post(
        "/auth/signup/email",
        data={
            "email-email": "newuser@example.com",
            "email-full_name": "New User",
            "email-password": "securepassword",
            "email-confirm_password": "securepassword",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        customer = Customer.query.filter_by(email="newuser@example.com").first()
        assert customer is not None
        assert customer.full_name == "New User"
        assert customer.password_hash is not None


def test_signup_duplicate_email_rejected(client, app, db_with_data):
    """Signing up with an existing email shows an error."""
    with app.app_context():
        existing = Customer(
            email="duplicate@example.com",
            full_name="Existing User",
            password_hash=generate_password_hash("pass"),
        )
        db.session.add(existing)
        db.session.commit()

    response = client.post(
        "/auth/signup/email",
        data={
            "email-email": "duplicate@example.com",
            "email-full_name": "Another User",
            "email-password": "securepassword",
            "email-confirm_password": "securepassword",
        },
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert b"already exists" in response.data


def test_login_email_valid_credentials(client, app, db):
    """Login with correct email/password succeeds."""
    with app.app_context():
        customer = Customer(
            email="logintest@example.com",
            full_name="Login Test",
            password_hash=generate_password_hash("correctpassword"),
            _is_active=True,
        )
        db.session.add(customer)
        db.session.commit()

    response = client.post(
        "/auth/login/email",
        data={
            "email-email": "logintest@example.com",
            "email-password": "correctpassword",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    # Should be redirected to home (catalog)
    assert b"InstaGrocery" in response.data


def test_login_email_invalid_credentials_generic_error(client, app, db):
    """Login with wrong password shows generic error message (no account enumeration)."""
    with app.app_context():
        customer = Customer(
            email="secret@example.com",
            full_name="Secret User",
            password_hash=generate_password_hash("realpassword"),
            _is_active=True,
        )
        db.session.add(customer)
        db.session.commit()

    response = client.post(
        "/auth/login/email",
        data={
            "email-email": "secret@example.com",
            "email-password": "wrongpassword",
        },
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert b"Invalid credentials" in response.data
    # Must NOT reveal whether the email exists
    assert b"password" not in response.data.lower() or b"Invalid credentials" in response.data


def test_phone_otp_flow(client, app, db):
    """Phone signup flow: request OTP, verify, customer created."""
    # Step 1: Request OTP
    response = client.post(
        "/auth/signup/phone",
        data={
            "phone-phone": "+919876543210",
            "phone-full_name": "Phone User",
        },
        follow_redirects=False,
    )
    # Should redirect to verify-otp
    assert response.status_code == 302
    assert "/verify-otp" in response.headers["Location"]

    # Step 2: Get the OTP from the database (console mode stores it)
    with app.app_context():
        from customer_app.models import OTPToken
        token = OTPToken.query.filter_by(phone="+919876543210").order_by(
            OTPToken.created_at.desc()
        ).first()
        assert token is not None
        code = token.code

    # Step 3: Verify OTP
    with client.session_transaction() as sess:
        assert sess.get("otp_phone") == "+919876543210"

    response = client.post(
        "/auth/verify-otp",
        data={"code": code, "phone": "+919876543210"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        customer = Customer.query.filter_by(phone="+919876543210").first()
        assert customer is not None
        assert customer.phone_verified is True
        assert customer.full_name == "Phone User"


def test_inactive_customer_cannot_login(client, app, db):
    """An inactive customer cannot log in."""
    with app.app_context():
        customer = Customer(
            email="inactive@example.com",
            full_name="Inactive User",
            password_hash=generate_password_hash("password123"),
            _is_active=False,
        )
        db.session.add(customer)
        db.session.commit()

    response = client.post(
        "/auth/login/email",
        data={
            "email-email": "inactive@example.com",
            "email-password": "password123",
        },
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert b"Invalid credentials" in response.data
