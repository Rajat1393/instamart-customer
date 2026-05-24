import re
import phonenumbers
from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    PasswordField,
    EmailField,
    SelectField,
    TextAreaField,
    IntegerField,
    HiddenField,
    BooleanField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    EqualTo,
    Optional,
    ValidationError,
    NumberRange,
    Regexp,
)


def validate_e164_phone(form, field):
    """Validate that phone number is in E.164 format or can be parsed as one."""
    value = field.data
    if not value:
        return
    try:
        parsed = phonenumbers.parse(value, None)
        if not phonenumbers.is_valid_number(parsed):
            raise ValidationError("Enter a valid phone number in international format (e.g. +919876543210).")
        # Normalise to E.164
        field.data = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.phonenumberutil.NumberParseException:
        raise ValidationError("Enter a valid phone number in international format (e.g. +919876543210).")


class EmailSignupForm(FlaskForm):
    email = EmailField(
        "Email",
        validators=[DataRequired(), Email(), Length(max=120)],
        render_kw={"placeholder": "you@example.com", "autocomplete": "email"},
    )
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
        render_kw={"placeholder": "Your name"},
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=8, max=128)],
        render_kw={"placeholder": "At least 8 characters"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
        render_kw={"placeholder": "Repeat password"},
    )


class PhoneSignupForm(FlaskForm):
    phone = StringField(
        "Phone Number",
        validators=[DataRequired(), validate_e164_phone],
        render_kw={"placeholder": "+919876543210", "type": "tel"},
    )
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
        render_kw={"placeholder": "Your name"},
    )


class OTPVerifyForm(FlaskForm):
    phone = HiddenField("Phone")
    code = StringField(
        "OTP Code",
        validators=[
            DataRequired(),
            Length(min=6, max=6, message="OTP must be exactly 6 digits."),
            Regexp(r"^\d{6}$", message="OTP must be 6 digits."),
        ],
        render_kw={
            "placeholder": "------",
            "maxlength": "6",
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
            "pattern": "[0-9]{6}",
        },
    )


class EmailLoginForm(FlaskForm):
    email = EmailField(
        "Email",
        validators=[DataRequired(), Email(), Length(max=120)],
        render_kw={"placeholder": "you@example.com", "autocomplete": "email"},
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired()],
        render_kw={"placeholder": "Password"},
    )


class PhoneLoginForm(FlaskForm):
    phone = StringField(
        "Phone Number",
        validators=[DataRequired(), validate_e164_phone],
        render_kw={"placeholder": "+919876543210", "type": "tel"},
    )


class ProfileForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
        render_kw={"placeholder": "Your name"},
    )
    email = EmailField(
        "Email",
        validators=[Optional(), Email(), Length(max=120)],
        render_kw={"placeholder": "you@example.com"},
    )
    phone = StringField(
        "Phone Number",
        validators=[Optional(), validate_e164_phone],
        render_kw={"placeholder": "+919876543210", "type": "tel"},
    )


class AddressForm(FlaskForm):
    label = StringField(
        "Label",
        validators=[DataRequired(), Length(max=50)],
        render_kw={"placeholder": "Home, Work, etc."},
    )
    line1 = StringField(
        "Address Line 1",
        validators=[DataRequired(), Length(max=200)],
        render_kw={"placeholder": "Flat / Building / Street"},
    )
    line2 = StringField(
        "Address Line 2",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "Area / Landmark (optional)"},
    )
    city = StringField(
        "City",
        validators=[DataRequired(), Length(max=100)],
        render_kw={"placeholder": "City"},
    )
    state = StringField(
        "State",
        validators=[DataRequired(), Length(max=100)],
        render_kw={"placeholder": "State"},
    )
    postal_code = StringField(
        "Postal Code",
        validators=[DataRequired(), Length(max=20)],
        render_kw={"placeholder": "Pincode"},
    )
    country = StringField(
        "Country",
        validators=[DataRequired(), Length(max=60)],
        default="India",
    )


class CheckoutForm(FlaskForm):
    address_id = SelectField(
        "Delivery Address",
        coerce=int,
        validators=[DataRequired()],
    )
    notes = TextAreaField(
        "Delivery Notes",
        validators=[Optional(), Length(max=500)],
        render_kw={"placeholder": "Any special instructions for delivery (optional)", "rows": 3},
    )
