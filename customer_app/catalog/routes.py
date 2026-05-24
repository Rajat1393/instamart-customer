from flask import render_template, request, abort
from sqlalchemy import or_

from customer_app.catalog import bp
from customer_app.models import Category, Product


@bp.route("/")
def home():
    categories = Category.query.all()
    featured_products = (
        Product.query.filter_by(is_active=True)
        .order_by(Product.created_at.desc())
        .limit(8)
        .all()
    )
    return render_template(
        "catalog/home.html",
        categories=categories,
        featured_products=featured_products,
    )


@bp.route("/category/<slug>")
def category(slug):
    cat = Category.query.filter_by(slug=slug).first_or_404()
    sort = request.args.get("sort", "name")
    page = request.args.get("page", 1, type=int)
    per_page = 20

    query = Product.query.filter_by(category_id=cat.id, is_active=True)

    if sort == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.name.asc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return render_template(
        "catalog/category.html",
        category=cat,
        products=pagination.items,
        pagination=pagination,
        sort=sort,
    )


@bp.route("/product/<int:id>")
def product_detail(id):
    product = Product.query.filter_by(id=id, is_active=True).first_or_404()
    return render_template("catalog/product.html", product=product)


@bp.route("/search")
def search():
    q = request.args.get("q", "").strip()
    products = []
    if q:
        like = f"%{q}%"
        products = (
            Product.query.filter(
                Product.is_active == True,  # noqa: E712
                or_(
                    Product.name.ilike(like),
                    Product.sku.ilike(like),
                ),
            )
            .order_by(Product.name.asc())
            .all()
        )
    return render_template("catalog/search.html", products=products, q=q)
