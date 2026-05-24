from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user

from customer_app import db
from customer_app.profile import bp
from customer_app.forms import ProfileForm, AddressForm
from customer_app.models import Address, Customer


@bp.route("/", methods=["GET", "POST"])
@login_required
def profile():
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        new_email = form.email.data.lower().strip() if form.email.data else None
        new_phone = form.phone.data if form.phone.data else None

        # Check uniqueness for email
        if new_email and new_email != current_user.email:
            existing = Customer.query.filter_by(email=new_email).first()
            if existing and existing.id != current_user.id:
                form.email.errors.append("This email is already in use.")
                return render_template("profile/profile.html", form=form)

        # Check uniqueness for phone
        if new_phone and new_phone != current_user.phone:
            existing = Customer.query.filter_by(phone=new_phone).first()
            if existing and existing.id != current_user.id:
                form.phone.errors.append("This phone number is already in use.")
                return render_template("profile/profile.html", form=form)

        current_user.full_name = form.full_name.data.strip()
        current_user.email = new_email
        current_user.phone = new_phone
        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("profile.profile"))

    return render_template("profile/profile.html", form=form)


@bp.route("/addresses", methods=["GET", "POST"])
@login_required
def addresses():
    form = AddressForm()
    if form.validate_on_submit():
        # If no addresses yet, make this one default
        has_any = Address.query.filter_by(customer_id=current_user.id).first()
        addr = Address(
            customer_id=current_user.id,
            label=form.label.data,
            line1=form.line1.data,
            line2=form.line2.data or None,
            city=form.city.data,
            state=form.state.data,
            postal_code=form.postal_code.data,
            country=form.country.data or "India",
            is_default=True if not has_any else False,
        )
        db.session.add(addr)
        db.session.commit()
        flash("Address added.", "success")
        return redirect(url_for("profile.addresses"))

    addr_list = Address.query.filter_by(customer_id=current_user.id).all()
    return render_template("profile/addresses.html", form=form, addresses=addr_list)


@bp.route("/addresses/<int:id>/edit", methods=["POST"])
@login_required
def edit_address(id):
    addr = Address.query.filter_by(id=id, customer_id=current_user.id).first_or_404()
    form = AddressForm()
    if form.validate_on_submit():
        addr.label = form.label.data
        addr.line1 = form.line1.data
        addr.line2 = form.line2.data or None
        addr.city = form.city.data
        addr.state = form.state.data
        addr.postal_code = form.postal_code.data
        addr.country = form.country.data or "India"
        db.session.commit()
        flash("Address updated.", "success")
    else:
        flash("Invalid address data. Please check the form.", "danger")
    return redirect(url_for("profile.addresses"))


@bp.route("/addresses/<int:id>/delete", methods=["POST"])
@login_required
def delete_address(id):
    addr = Address.query.filter_by(id=id, customer_id=current_user.id).first_or_404()
    was_default = addr.is_default
    db.session.delete(addr)
    db.session.flush()

    if was_default:
        # Promote another address to default
        other = Address.query.filter_by(customer_id=current_user.id).first()
        if other:
            other.is_default = True

    db.session.commit()
    flash("Address deleted.", "success")
    return redirect(url_for("profile.addresses"))


@bp.route("/addresses/<int:id>/default", methods=["POST"])
@login_required
def set_default_address(id):
    addr = Address.query.filter_by(id=id, customer_id=current_user.id).first_or_404()
    # Clear all defaults
    Address.query.filter_by(customer_id=current_user.id).update({"is_default": False})
    addr.is_default = True
    db.session.commit()
    flash("Default address updated.", "success")
    return redirect(url_for("profile.addresses"))
