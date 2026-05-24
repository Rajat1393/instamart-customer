from types import SimpleNamespace
from flask import render_template, request

from customer_app.catalog import bp


# ---------------------------------------------------------------------------
# Hardcoded demo data (no DB required)
# ---------------------------------------------------------------------------

_CATEGORIES = [
    SimpleNamespace(id=1, name="Vegetables", slug="vegetables"),
    SimpleNamespace(id=2, name="Grocery",    slug="grocery"),
    SimpleNamespace(id=3, name="Dairy Products", slug="dairy-products"),
]

def _make_product(id, name, sku, category_id, price, quantity, unit, stock_qty, description):
    cat = next(c for c in _CATEGORIES if c.id == category_id)
    return SimpleNamespace(
        id=id, name=name, sku=sku, category_id=category_id, category=cat,
        price=price, quantity=quantity, unit=unit, stock_qty=stock_qty,
        image_path=None, is_active=True, description=description,
    )

_PRODUCTS = [
    _make_product(1,  "Banana",        "BAN001", 1, 20,  1,   "kg",  50,  "Fresh ripe bananas"),
    _make_product(2,  "Apple Red",     "APL001", 1, 120, 500, "g",   30,  "Crisp red apples"),
    _make_product(3,  "Tomato",        "TOM001", 1, 30,  500, "g",   100, "Farm-fresh tomatoes"),
    _make_product(4,  "Potato",        "POT001", 1, 25,  1,   "kg",  80,  "Washed potatoes"),
    _make_product(5,  "Onion",         "ONI001", 1, 22,  1,   "kg",  60,  "Fresh onions"),
    _make_product(6,  "Cucumber",      "CUC001", 1, 15,  1,   "pcs", 40,  "Crisp cucumbers"),
    _make_product(7,  "Carrot",        "CAR001", 1, 35,  500, "g",   55,  "Organic carrots"),
    _make_product(8,  "Spinach",       "SPN001", 1, 18,  250, "g",   25,  "Fresh spinach leaves"),
    _make_product(9,  "Amul Milk",     "MLK001", 3, 28,  500, "ml",  100, "Full cream milk"),
    _make_product(10, "Amul Butter",   "BUT001", 3, 56,  100, "g",   40,  "Pasteurised butter"),
    _make_product(11, "Paneer",        "PAN001", 3, 89,  200, "g",   30,  "Fresh cottage cheese"),
    _make_product(12, "Dahi",          "DAH001", 3, 45,  400, "g",   50,  "Thick curd"),
    _make_product(13, "Basmati Rice",  "RIC001", 2, 120, 1,   "kg",  70,  "Premium long-grain rice"),
    _make_product(14, "Toor Dal",      "DAL001", 2, 95,  500, "g",   60,  "Arhar dal"),
    _make_product(15, "Atta",          "ATT001", 2, 55,  1,   "kg",  80,  "Whole wheat flour"),
    _make_product(16, "Sunflower Oil", "OIL001", 2, 140, 1,   "L",   45,  "Refined sunflower oil"),
]


def _get_category(slug):
    return next((c for c in _CATEGORIES if c.slug == slug), None)


class _FakePagination:
    def __init__(self, items, page, per_page, total):
        self.items = items
        self.page = page
        self.per_page = per_page
        self.total = total
        self.pages = max(1, -(-total // per_page))  # ceiling division
        self.has_prev = page > 1
        self.has_next = page < self.pages
        self.prev_num = page - 1
        self.next_num = page + 1

    def iter_pages(self, left_edge=1, right_edge=1, left_current=1, right_current=1):
        return range(1, self.pages + 1)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route("/")
def home():
    return render_template(
        "catalog/home.html",
        categories=_CATEGORIES,
        featured_products=_PRODUCTS[:8],
    )


@bp.route("/category/<slug>")
def category(slug):
    cat = _get_category(slug)
    if cat is None:
        from flask import abort
        abort(404)

    sort = request.args.get("sort", "name")
    page = request.args.get("page", 1, type=int)
    per_page = 20

    products = [p for p in _PRODUCTS if p.category_id == cat.id and p.is_active]

    if sort == "price_asc":
        products.sort(key=lambda p: float(p.price))
    elif sort == "price_desc":
        products.sort(key=lambda p: float(p.price), reverse=True)
    else:
        products.sort(key=lambda p: p.name)

    total = len(products)
    start = (page - 1) * per_page
    page_items = products[start:start + per_page]
    pagination = _FakePagination(page_items, page, per_page, total)

    return render_template(
        "catalog/category.html",
        category=cat,
        products=pagination.items,
        pagination=pagination,
        sort=sort,
    )


@bp.route("/product/<int:id>")
def product_detail(id):
    product = next((p for p in _PRODUCTS if p.id == id and p.is_active), None)
    if product is None:
        from flask import abort
        abort(404)
    return render_template("catalog/product.html", product=product)


@bp.route("/search")
def search():
    q = request.args.get("q", "").strip().lower()
    products = []
    if q:
        products = [
            p for p in _PRODUCTS
            if p.is_active and (q in p.name.lower() or q in p.sku.lower())
        ]
    return render_template("catalog/search.html", products=products, q=q)
