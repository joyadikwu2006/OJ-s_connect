import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import User, Role, Vendor, VendorStatus, Category, Product, Address, Cart, CartItem, Order, OrderItem, Payment, PaymentStatus, OrderStatus, VendorFulfillment
from app.auth import create_access_token
from app.auth import hash_password

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


def auth_headers(user):
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


def clear_db():
    client.cookies.clear()
    db = TestingSession()
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()
    db.close()


def create_payment_fixture(provider="paystack", reference="MH-TEST", amount=200, status=PaymentStatus.PENDING):
    db = TestingSession()
    customer = User(full_name="Customer", email=f"{provider}-buyer-{reference}@example.com", role=Role.CUSTOMER, hashed_password="x")
    vendor_owner = User(full_name="Vendor", email=f"{provider}-seller-{reference}@example.com", role=Role.VENDOR, hashed_password="x")
    db.add_all([customer, vendor_owner]); db.flush()
    vendor = Vendor(owner_id=vendor_owner.id, business_name="Store", slug=f"{provider}-store-{reference}", status=VendorStatus.APPROVED)
    db.add(vendor); db.flush()
    category = Category(name=f"General-{provider}-{reference}", slug=f"general-{provider}-{reference}")
    db.add(category); db.flush()
    product = Product(vendor_id=vendor.id, category_id=category.id, name="Item", slug=f"item-{provider}-{reference}", price=100, stock_quantity=4)
    db.add(product); db.flush()
    address = Address(user_id=customer.id, recipient_name="Customer", phone="123", line1="Road", city="City", state="State")
    db.add(address); db.flush()
    order = Order(order_number=reference, customer_id=customer.id, address_id=address.id, status=OrderStatus.PENDING, subtotal=amount, total=amount, payment_method=provider)
    db.add(order); db.flush()
    item = OrderItem(order_id=order.id, vendor_id=vendor.id, product_id=product.id, quantity=2, unit_price=100, line_total=200)
    product.stock_quantity -= 2
    payment = Payment(order_id=order.id, provider=provider, provider_reference=reference, amount=amount, status=status)
    fulfillment = VendorFulfillment(order_id=order.id, vendor_id=vendor.id,
                                    status=OrderStatus.CONFIRMED if status == PaymentStatus.VERIFIED else OrderStatus.PENDING)
    db.add_all([item, payment, fulfillment]); db.commit()
    db.refresh(customer); db.refresh(order); db.refresh(payment); db.refresh(product)
    ids = (customer.id, vendor.id, product.id, order.id, payment.id)
    db.close()
    return ids


def create_product_fixture(vendor_status=VendorStatus.APPROVED, suffix="OWN"):
    db = TestingSession()
    owner = User(full_name="Product Vendor", email=f"vendor-{suffix}@example.com", role=Role.VENDOR, hashed_password="x")
    db.add(owner); db.flush()
    vendor = Vendor(owner_id=owner.id, business_name=f"Store {suffix}", slug=f"store-{suffix.lower()}", status=vendor_status)
    db.add(vendor); db.flush()
    category = Category(name=f"Category {suffix}", slug=f"category-{suffix.lower()}")
    db.add(category); db.flush()
    product = Product(vendor_id=vendor.id, category_id=category.id, name=f"Product {suffix}", slug=f"product-{suffix.lower()}", description="Test", price=100, stock_quantity=5, is_active=True)
    db.add(product); db.commit()
    ids=(owner.id, vendor.id, category.id, product.id)
    db.close()
    return ids


def product_payload(category_id):
    return {"category_id":category_id,"name":"Updated Product","description":"Updated","price":"125.00","stock_quantity":3,"is_active":True}


def load_user(user_id):
    db=TestingSession(); user=db.get(User,user_id); db.close(); return user


def load_customer(customer_id):
    db = TestingSession()
    customer = db.get(User, customer_id)
    db.close()
    return customer


class MockProviderResponse:
    def __init__(self, status_code, body=None, json_error=None):
        self.status_code = status_code
        self.body = body
        self.json_error = json_error

    def json(self):
        if self.json_error:
            raise self.json_error
        return self.body


def test_public_registration_cannot_create_admin():
    clear_db()
    response = client.post("/api/auth/register", json={
        "full_name": "Test Customer",
        "email": "customer@example.com",
        "password": "password123",
        "role": "admin",
    })
    assert response.status_code == 201
    db = TestingSession()
    user = db.query(User).filter(User.email == "customer@example.com").first()
    assert user.role == Role.CUSTOMER
    db.close()


def test_pending_vendors_and_products_are_not_public():
    clear_db()
    db = TestingSession()
    owner = User(full_name="Pending Owner", email="owner@example.com", role=Role.VENDOR, hashed_password="x")
    db.add(owner); db.flush()
    vendor = Vendor(owner_id=owner.id, business_name="Pending Store", slug="pending-store", status=VendorStatus.PENDING)
    db.add(vendor); db.flush()
    category = Category(name="Test", slug="test")
    db.add(category); db.flush()
    product = Product(vendor_id=vendor.id, category_id=category.id, name="Hidden Product", slug="hidden-product", price=100, stock_quantity=5)
    db.add(product)
    db.commit(); db.refresh(product)

    assert client.get("/api/vendors").json() == []
    assert client.get("/api/vendors/pending-store").status_code == 404
    assert client.get("/api/products").json() == []
    assert client.get(f"/api/products/{product.id}").status_code == 404
    db.close()


def test_malformed_jwt_subject_returns_401():
    clear_db()
    db = TestingSession()
    user = User(full_name="JWT User", email="jwt@example.com", role=Role.CUSTOMER, hashed_password="x")
    db.add(user); db.commit()
    token = __import__("jose").jwt.encode({"sub": "not-an-integer"}, "local-development-only-change-me", algorithm="HS256")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    db.close()


def test_admin_cannot_deactivate_self():
    clear_db()
    db = TestingSession()
    admin = User(full_name="Admin", email="admin@example.com", role=Role.ADMIN, hashed_password="x")
    db.add(admin); db.commit(); db.refresh(admin)
    response = client.patch(f"/api/admin/users/{admin.id}/active?is_active=false", headers=auth_headers(admin))
    assert response.status_code == 400
    db.close()


def test_failed_payment_restores_stock_and_cancels_order(monkeypatch):
    clear_db()
    db = TestingSession()
    customer = User(full_name="Customer", email="buyer@example.com", role=Role.CUSTOMER, hashed_password="x")
    vendor_owner = User(full_name="Vendor", email="seller@example.com", role=Role.VENDOR, hashed_password="x")
    db.add_all([customer, vendor_owner]); db.flush()
    vendor = Vendor(owner_id=vendor_owner.id, business_name="Store", slug="store", status=VendorStatus.APPROVED)
    db.add(vendor); db.flush()
    category = Category(name="General", slug="general")
    db.add(category); db.flush()
    product = Product(vendor_id=vendor.id, category_id=category.id, name="Item", slug="item", price=100, stock_quantity=4)
    db.add(product); db.flush()
    address = Address(user_id=customer.id, recipient_name="Customer", phone="123", line1="Road", city="City", state="State")
    db.add(address); db.flush()
    order = Order(order_number="MH-TEST", customer_id=customer.id, address_id=address.id, status=OrderStatus.PENDING, subtotal=100, total=100, payment_method="paystack")
    db.add(order); db.flush()
    item = OrderItem(order_id=order.id, vendor_id=vendor.id, product_id=product.id, quantity=2, unit_price=100, line_total=200)
    product.stock_quantity -= 2
    payment = Payment(order_id=order.id, provider="paystack", provider_reference="MH-TEST", amount=200, status=PaymentStatus.PENDING)
    db.add_all([item, payment]); db.commit(); db.refresh(payment)

    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    class Response:
        status_code = 200
        def json(self):
            return {"data": {"status": "failed", "amount": 20000, "currency": "NGN", "reference": "MH-TEST"}}
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: Response())

    response = client.get("/api/payments/verify/paystack/MH-TEST", headers=auth_headers(customer))
    assert response.status_code == 400
    db.expire_all()
    assert db.get(Product, product.id).stock_quantity == 4
    assert db.get(Order, order.id).status == OrderStatus.CANCELLED
    db.close()


def test_successful_paystack_verification(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-SUCCESS")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "currency": "NGN", "reference": "PAYSTACK-SUCCESS"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-SUCCESS", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 200
    assert response.json() == {"verified": True}


def test_provider_return_verifies_payment_without_browser_bearer_token(monkeypatch):
    clear_db()
    create_payment_fixture(reference="PAYSTACK-RETURN")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "currency": "NGN", "reference": "PAYSTACK-RETURN"
    }}))

    response = client.get("/api/payments/return/paystack/PAYSTACK-RETURN", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/account?payment=verified"


def test_paystack_missing_currency_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-NO-CURRENCY")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "reference": "PAYSTACK-NO-CURRENCY"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-NO-CURRENCY", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400
    db = TestingSession()
    assert db.query(Payment).one().status == PaymentStatus.PENDING
    assert db.query(Order).one().status == OrderStatus.PENDING
    db.close()


def test_paystack_incorrect_currency_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-USD")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "currency": "USD", "reference": "PAYSTACK-USD"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-USD", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400


def test_paystack_incorrect_amount_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-AMOUNT")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 10000, "currency": "NGN", "reference": "PAYSTACK-AMOUNT"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-AMOUNT", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400


def test_paystack_incorrect_reference_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-REF")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "currency": "NGN", "reference": "OTHER-REFERENCE"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-REF", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400


def test_successful_flutterwave_verification(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(provider="flutterwave", reference="FW-SUCCESS")
    monkeypatch.setattr("app.routers.payments.settings.flutterwave_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "successful", "amount": 200, "currency": "NGN", "tx_ref": "FW-SUCCESS", "id": 12345
    }}))

    response = client.get("/api/payments/verify/flutterwave/FW-SUCCESS?transaction_id=12345", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 200
    assert response.json() == {"verified": True}


def test_flutterwave_incorrect_transaction_id_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(provider="flutterwave", reference="FW-WRONG-ID")
    monkeypatch.setattr("app.routers.payments.settings.flutterwave_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "successful", "amount": 200, "currency": "NGN", "tx_ref": "FW-WRONG-ID", "id": 99999
    }}))

    response = client.get("/api/payments/verify/flutterwave/FW-WRONG-ID?transaction_id=12345", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400
    db = TestingSession()
    assert db.query(Payment).one().status == PaymentStatus.PENDING
    assert db.query(Order).one().status == OrderStatus.PENDING
    db.close()


def test_public_storefront_pages_render_existing_templates():
    clear_db()
    for path in ("/", "/products", "/shop", "/stores", "/login", "/register", "/cart", "/account"):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)

    response = client.get("/checkout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/cart"


def test_admin_pages_require_an_admin_account():
    clear_db()
    assert client.get("/admin").status_code == 401

    db = TestingSession()
    customer = User(full_name="Customer", email="page-customer@example.com",
                    role=Role.CUSTOMER, hashed_password="x")
    admin = User(full_name="Admin", email="page-admin@example.com",
                 role=Role.ADMIN, hashed_password="x")
    db.add_all([customer, admin])
    db.commit()
    db.refresh(customer)
    db.refresh(admin)
    customer_token = create_access_token(str(customer.id))
    admin_token = create_access_token(str(admin.id))
    db.close()

    assert client.get("/admin", cookies={"oj_token": customer_token}).status_code == 403
    assert client.get("/admin", cookies={"oj_token": admin_token}).status_code == 200
    for path in ("/admin/products", "/admin/stores", "/admin/categories", "/admin/vendors"):
        response = client.get(path, cookies={"oj_token": admin_token}, follow_redirects=False)
        assert response.status_code == 303, (path, response.text)


def test_login_sets_http_only_auth_cookie_and_logout_clears_it():
    clear_db()
    db = TestingSession()
    user = User(full_name="Login User", email="cookie-user@example.com", role=Role.CUSTOMER,
                hashed_password=hash_password("password123"))
    db.add(user)
    db.commit()
    db.close()

    login = client.post("/api/auth/login", json={"email": "cookie-user@example.com", "password": "password123"})
    assert login.status_code == 200
    cookie = login.cookies.get("oj_token")
    assert cookie == login.json()["access_token"]
    assert "httponly" in login.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").status_code == 401

    logout = client.post("/api/auth/logout", cookies={"oj_token": cookie})
    assert logout.status_code == 200
    assert "max-age=0" in logout.headers["set-cookie"].lower()


def test_malformed_provider_json_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-MALFORMED")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, json_error=ValueError("invalid json")))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-MALFORMED", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 502


def test_unexpected_provider_structure_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-STRUCTURE")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, []))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-STRUCTURE", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 502


def test_network_timeout_leaves_pending(monkeypatch):
    clear_db()
    customer_id, _, _, _, _ = create_payment_fixture(reference="PAYSTACK-TIMEOUT")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")
    import httpx

    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("provider timeout")

    monkeypatch.setattr(httpx, "get", timeout)
    response = client.get("/api/payments/verify/paystack/PAYSTACK-TIMEOUT", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 502

    db = TestingSession()
    assert db.query(Payment).one().status == PaymentStatus.PENDING
    assert db.query(Order).one().status == OrderStatus.PENDING
    db.close()


_MISSING_DB_OVERRIDE = object()

@pytest.fixture(autouse=True)
def restore_db_override():
    previous = app.dependency_overrides.get(get_db, _MISSING_DB_OVERRIDE)
    app.dependency_overrides[get_db] = override_db
    yield
    if previous is _MISSING_DB_OVERRIDE:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous


def test_failed_payment_cannot_become_verified(monkeypatch):
    clear_db()
    customer_id, _, product_id, order_id, payment_id = create_payment_fixture(reference="FAILED-LATER-SUCCESS", status=PaymentStatus.FAILED)
    db = TestingSession()
    payment = db.get(Payment, payment_id)
    order = db.get(Order, order_id)
    product = db.get(Product, product_id)
    payment.status = PaymentStatus.FAILED
    order.status = OrderStatus.CANCELLED
    product.stock_quantity = 4
    db.commit(); db.close()

    import httpx
    def unexpected_provider_call(*args, **kwargs):
        raise AssertionError("provider should not be called for a terminal failed payment")
    monkeypatch.setattr(httpx, "get", unexpected_provider_call)

    response = client.get("/api/payments/verify/paystack/FAILED-LATER-SUCCESS", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400
    db = TestingSession()
    assert db.get(Payment, payment_id).status == PaymentStatus.FAILED
    assert db.get(Order, order_id).status == OrderStatus.CANCELLED
    assert db.get(Product, product_id).stock_quantity == 4
    db.close()


def test_repeated_failed_verification_does_not_restore_stock_twice(monkeypatch):
    clear_db()
    customer_id, _, product_id, order_id, payment_id = create_payment_fixture(reference="FAILED-TWICE")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "failed", "amount": 20000, "currency": "NGN", "reference": "FAILED-TWICE"
    }}))

    first = client.get("/api/payments/verify/paystack/FAILED-TWICE", headers=auth_headers(load_customer(customer_id)))
    assert first.status_code == 400

    def unexpected_provider_call(*args, **kwargs):
        raise AssertionError("failed payment must not make another provider request")
    monkeypatch.setattr(httpx, "get", unexpected_provider_call)

    second = client.get("/api/payments/verify/paystack/FAILED-TWICE", headers=auth_headers(load_customer(customer_id)))
    assert second.status_code == 400

    db = TestingSession()
    assert db.get(Payment, payment_id).status == PaymentStatus.FAILED
    assert db.get(Order, order_id).status == OrderStatus.CANCELLED
    assert db.get(Product, product_id).stock_quantity == 4
    db.close()


def test_successful_paystack_changes_statuses(monkeypatch):
    clear_db()
    customer_id, _, product_id, order_id, payment_id = create_payment_fixture(reference="PAYSTACK-CONFIRM")
    monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "success", "amount": 20000, "currency": "NGN", "reference": "PAYSTACK-CONFIRM"
    }}))

    response = client.get("/api/payments/verify/paystack/PAYSTACK-CONFIRM", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 200

    db = TestingSession()
    assert db.get(Payment, payment_id).status == PaymentStatus.VERIFIED
    assert db.get(Order, order_id).status == OrderStatus.CONFIRMED
    assert db.get(Product, product_id).stock_quantity == 2
    db.close()


def test_successful_flutterwave_changes_statuses(monkeypatch):
    clear_db()
    customer_id, _, product_id, order_id, payment_id = create_payment_fixture(provider="flutterwave", reference="FLUTTER-CONFIRM")
    monkeypatch.setattr("app.routers.payments.settings.flutterwave_secret_key", "test-secret")

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "successful", "amount": 200, "currency": "NGN", "tx_ref": "FLUTTER-CONFIRM", "id": 12345
    }}))

    response = client.get("/api/payments/verify/flutterwave/FLUTTER-CONFIRM?transaction_id=12345", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 200

    db = TestingSession()
    assert db.get(Payment, payment_id).status == PaymentStatus.VERIFIED
    assert db.get(Order, order_id).status == OrderStatus.CONFIRMED
    assert db.get(Product, product_id).stock_quantity == 2
    db.close()


def test_incorrect_paystack_currency_amount_and_reference_leave_pending(monkeypatch):
    for suffix, returned in (
        ("CURRENCY", {"status": "success", "amount": 20000, "currency": "USD", "reference": "PAYSTACK-CURRENCY"}),
        ("AMOUNT", {"status": "success", "amount": 10000, "currency": "NGN", "reference": "PAYSTACK-AMOUNT"}),
        ("REFERENCE", {"status": "success", "amount": 20000, "currency": "NGN", "reference": "OTHER"}),
    ):
        clear_db()
        reference = "PAYSTACK-" + suffix
        customer_id, _, product_id, order_id, payment_id = create_payment_fixture(reference=reference)
        monkeypatch.setattr("app.routers.payments.settings.paystack_secret_key", "test-secret")

        import httpx
        monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": returned}))

        response = client.get("/api/payments/verify/paystack/"+reference, headers=auth_headers(load_customer(customer_id)))
        assert response.status_code == 400

        db = TestingSession()
        assert db.get(Payment, payment_id).status == PaymentStatus.PENDING
        assert db.get(Order, order_id).status == OrderStatus.PENDING
        assert db.get(Product, product_id).stock_quantity == 2
        db.close()


def test_flutterwave_definitive_failure_restores_stock(monkeypatch):
    clear_db()
    customer_id, _, product_id, order_id, payment_id = create_payment_fixture(provider="flutterwave", reference="FLUTTER-FAILED")
    monkeypatch.setattr("app.routers.payments.settings.flutterwave_secret_key", "test-secret")

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": {
        "status": "failed", "amount": 200, "currency": "NGN", "tx_ref": "FLUTTER-FAILED", "id": 12345
    }}))

    response = client.get("/api/payments/verify/flutterwave/FLUTTER-FAILED?transaction_id=12345", headers=auth_headers(load_customer(customer_id)))
    assert response.status_code == 400

    db = TestingSession()
    assert db.get(Payment, payment_id).status == PaymentStatus.FAILED
    assert db.get(Order, order_id).status == OrderStatus.CANCELLED
    assert db.get(Product, product_id).stock_quantity == 4
    db.close()


def test_incorrect_flutterwave_currency_and_amount_leave_pending(monkeypatch):
    for suffix, returned in (
        ("CURRENCY", {"status": "successful", "amount": 200, "currency": "USD", "tx_ref": "FLUTTER-CURRENCY", "id": 12345}),
        ("AMOUNT", {"status": "successful", "amount": 100, "currency": "NGN", "tx_ref": "FLUTTER-AMOUNT", "id": 12345}),
    ):
        clear_db()
        reference = "FLUTTER-" + suffix
        customer_id, _, product_id, order_id, payment_id = create_payment_fixture(provider="flutterwave", reference=reference)
        monkeypatch.setattr("app.routers.payments.settings.flutterwave_secret_key", "test-secret")

        import httpx
        monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: MockProviderResponse(200, {"data": returned}))

        response = client.get("/api/payments/verify/flutterwave/"+reference+"?transaction_id=12345", headers=auth_headers(load_customer(customer_id)))
        assert response.status_code == 400

        db = TestingSession()
        assert db.get(Payment, payment_id).status == PaymentStatus.PENDING
        assert db.get(Order, order_id).status == OrderStatus.PENDING
        assert db.get(Product, product_id).stock_quantity == 2
        db.close()


def test_approved_vendor_can_edit_and_deactivate_own_product():
    clear_db()
    owner_id, _, category_id, product_id=create_product_fixture(VendorStatus.APPROVED,"EDIT")
    owner=load_user(owner_id)

    edit=client.put(f"/api/products/{product_id}",headers=auth_headers(owner),json=product_payload(category_id))
    assert edit.status_code==200

    delete=client.delete(f"/api/products/{product_id}",headers=auth_headers(owner))
    assert delete.status_code==200

    db=TestingSession()
    product=db.get(Product,product_id)
    assert product is not None
    assert product.is_active is False
    assert product.name=="Updated Product"
    db.close()
    assert client.get(f"/api/products/{product_id}").status_code==404


def test_pending_and_suspended_vendors_cannot_edit_or_deactivate_products():
    for vendor_status in (VendorStatus.PENDING,VendorStatus.SUSPENDED):
        clear_db()
        suffix="PENDING" if vendor_status==VendorStatus.PENDING else "SUSPENDED"
        owner_id,_,category_id,product_id=create_product_fixture(vendor_status,suffix)
        owner=load_user(owner_id)

        edit=client.put(f"/api/products/{product_id}",headers=auth_headers(owner),json=product_payload(category_id))
        assert edit.status_code==403

        delete=client.delete(f"/api/products/{product_id}",headers=auth_headers(owner))
        assert delete.status_code==403

        db=TestingSession()
        assert db.get(Product,product_id).is_active is True
        db.close()


def test_vendor_cannot_edit_or_deactivate_another_vendor_product():
    clear_db()
    owner_id,_,category_id,product_id=create_product_fixture(VendorStatus.APPROVED,"TARGET")

    db=TestingSession()
    other_owner=User(full_name="Other Vendor",email="other-vendor@example.com",role=Role.VENDOR,hashed_password="x")
    db.add(other_owner);db.commit();db.refresh(other_owner);db.close()

    edit=client.put(f"/api/products/{product_id}",headers=auth_headers(load_user(other_owner.id)),json=product_payload(category_id))
    assert edit.status_code==403

    delete=client.delete(f"/api/products/{product_id}",headers=auth_headers(load_user(other_owner.id)))
    assert delete.status_code==403


def create_order_fixture(order_status=OrderStatus.CONFIRMED,mixed=False,payment_status=PaymentStatus.VERIFIED,vendor_status=VendorStatus.APPROVED,reference="STATUS"):
    db=TestingSession()
    customer=User(full_name="Status Customer",email=f"customer-{reference}@example.com",role=Role.CUSTOMER,hashed_password="x")
    db.add(customer);db.flush()

    first_owner=User(full_name="Status Vendor",email=f"vendor-{reference}@example.com",role=Role.VENDOR,hashed_password="x")
    db.add(first_owner);db.flush()
    first_vendor=Vendor(owner_id=first_owner.id,business_name="Status Store",slug=f"status-store-{reference.lower()}",status=vendor_status)
    db.add(first_vendor);db.flush()

    category=Category(name=f"Status Category {reference}",slug=f"status-category-{reference.lower()}")
    db.add(category);db.flush()

    address=Address(user_id=customer.id,recipient_name="Customer",phone="123",line1="Road",city="City",state="State")
    db.add(address);db.flush()

    product=Product(vendor_id=first_vendor.id,category_id=category.id,name="Status Product",slug=f"status-product-{reference.lower()}",price=100,stock_quantity=5)
    db.add(product);db.flush()

    order=Order(order_number=reference,customer_id=customer.id,address_id=address.id,status=order_status,subtotal=100,total=100,payment_method="paystack")
    db.add(order);db.flush()

    db.add(OrderItem(order_id=order.id,vendor_id=first_vendor.id,product_id=product.id,quantity=1,unit_price=100,line_total=100))

    second_vendor=None
    if mixed:
        second_owner=User(full_name="Second Vendor",email=f"second-{reference}@example.com",role=Role.VENDOR,hashed_password="x")
        db.add(second_owner);db.flush()
        second_vendor=Vendor(owner_id=second_owner.id,business_name="Second Store",slug=f"second-store-{reference.lower()}",status=VendorStatus.APPROVED)
        db.add(second_vendor);db.flush()
        second_product=Product(vendor_id=second_vendor.id,category_id=category.id,name="Second Product",slug=f"second-product-{reference.lower()}",price=100,stock_quantity=5)
        db.add(second_product);db.flush()
        db.add(OrderItem(order_id=order.id,vendor_id=second_vendor.id,product_id=second_product.id,quantity=1,unit_price=100,line_total=100))
        db.add(VendorFulfillment(order_id=order.id,vendor_id=second_vendor.id,status=order_status))

    if not db.query(VendorFulfillment).filter_by(order_id=order.id).first():
        db.add(VendorFulfillment(order_id=order.id,vendor_id=first_vendor.id,status=order_status))

    db.add(Payment(order_id=order.id,provider="paystack",provider_reference=reference,amount=100,status=payment_status))
    db.commit()
    ids=(customer.id,first_owner.id,first_vendor.id,order.id,second_vendor.id if second_vendor else None)
    db.close()
    return ids


def test_vendor_valid_forward_transitions_succeed():
    transitions=((OrderStatus.CONFIRMED,OrderStatus.PROCESSING),(OrderStatus.PROCESSING,OrderStatus.SHIPPED),(OrderStatus.SHIPPED,OrderStatus.DELIVERED))
    for current,target in transitions:
        clear_db()
        reference="VENDOR-"+current.value.upper()
        _,owner_id,_,order_id,_=create_order_fixture(order_status=current,reference=reference)
        response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(owner_id)),json={"status":target.value})
        assert response.status_code==200
        db=TestingSession();assert db.get(Order,order_id).status==target;db.close()


def test_vendor_reverse_and_invalid_transitions_fail():
    for current,target in (
        (OrderStatus.PROCESSING,OrderStatus.CONFIRMED),
        (OrderStatus.SHIPPED,OrderStatus.PROCESSING),
        (OrderStatus.DELIVERED,OrderStatus.SHIPPED),
        (OrderStatus.CONFIRMED,OrderStatus.PENDING),
        (OrderStatus.CONFIRMED,OrderStatus.CANCELLED),
    ):
        clear_db()
        reference="REVERSE-"+current.value.upper()+"-"+target.value.upper()
        _,owner_id,_,order_id,_=create_order_fixture(order_status=current,reference=reference)
        response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(owner_id)),json={"status":target.value})
        assert response.status_code==400


def test_pending_and_unverified_orders_cannot_be_advanced():
    clear_db()
    _,owner_id,_,pending_id,_=create_order_fixture(order_status=OrderStatus.PENDING,payment_status=PaymentStatus.VERIFIED,reference="PENDING-ORDER")
    response=client.patch(f"/api/orders/{pending_id}/status",headers=auth_headers(load_user(owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==400

    clear_db()
    _,owner_id,_,unverified_id,_=create_order_fixture(order_status=OrderStatus.CONFIRMED,payment_status=PaymentStatus.PENDING,reference="UNVERIFIED-ORDER")
    response=client.patch(f"/api/orders/{unverified_id}/status",headers=auth_headers(load_user(owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==400


def test_suspended_vendor_and_other_vendor_cannot_update_order():
    clear_db()
    _,suspended_owner_id,_,order_id,_=create_order_fixture(order_status=OrderStatus.CONFIRMED,vendor_status=VendorStatus.SUSPENDED,reference="SUSPENDED-ORDER")
    response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(suspended_owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==403

    clear_db()
    _,_,_,order_id,_=create_order_fixture(order_status=OrderStatus.CONFIRMED,reference="OTHER-ORDER")
    db=TestingSession()
    other_owner=User(full_name="Other Owner",email="other-owner@example.com",role=Role.VENDOR,hashed_password="x")
    db.add(other_owner);db.commit();db.refresh(other_owner);other_owner_id=other_owner.id;db.close()
    response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(other_owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==403


def test_vendor_can_update_own_fulfillment_on_mixed_vendor_order():
    clear_db()
    _,owner_id,_,order_id,second_vendor_id=create_order_fixture(order_status=OrderStatus.CONFIRMED,mixed=True,reference="MIXED-ORDER")
    response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==200
    db=TestingSession()
    assert db.get(Order,order_id).status == OrderStatus.CONFIRMED
    other_status=db.query(VendorFulfillment).filter_by(order_id=order_id,vendor_id=second_vendor_id).one().status
    assert other_status == OrderStatus.CONFIRMED
    second_owner_id=db.get(Vendor,second_vendor_id).owner_id
    db.close()
    second_response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(second_owner_id)),json={"status":OrderStatus.PROCESSING.value})
    assert second_response.status_code==200
    db=TestingSession();assert db.get(Order,order_id).status == OrderStatus.PROCESSING;db.close()


def test_administrator_cannot_confirm_or_cancel_and_can_use_valid_forward_transitions():
    clear_db()
    db=TestingSession()
    admin=User(full_name="Status Admin",email="status-admin@example.com",role=Role.ADMIN,hashed_password="x")
    db.add(admin);db.commit();db.refresh(admin);admin_id=admin.id;db.close()

    _,_,_,confirm_order_id,_=create_order_fixture(order_status=OrderStatus.PENDING,reference="ADMIN-CONFIRM")
    response=client.patch(f"/api/orders/{confirm_order_id}/status",headers=auth_headers(load_user(admin_id)),json={"status":OrderStatus.CONFIRMED.value})
    assert response.status_code==400

    clear_db()
    db=TestingSession()
    admin=User(full_name="Status Admin",email="status-admin@example.com",role=Role.ADMIN,hashed_password="x")
    db.add(admin);db.commit();db.refresh(admin);admin_id=admin.id;db.close()
    _,_,_,cancel_order_id,_=create_order_fixture(order_status=OrderStatus.PROCESSING,reference="ADMIN-CANCEL")
    response=client.patch(f"/api/orders/{cancel_order_id}/status",headers=auth_headers(load_user(admin_id)),json={"status":OrderStatus.CANCELLED.value})
    assert response.status_code==400


def test_administrator_can_update_mixed_vendor_order_forward():
    clear_db()
    db=TestingSession()
    admin=User(full_name="Mixed Admin",email="mixed-admin@example.com",role=Role.ADMIN,hashed_password="x")
    db.add(admin);db.commit();db.refresh(admin);admin_id=admin.id;db.close()

    _,_,_,order_id,_=create_order_fixture(order_status=OrderStatus.CONFIRMED,mixed=True,reference="ADMIN-MIXED")
    response=client.patch(f"/api/orders/{order_id}/status",headers=auth_headers(load_user(admin_id)),json={"status":OrderStatus.PROCESSING.value})
    assert response.status_code==200


def test_login_accepts_identifier_for_username_and_phone():
    clear_db()
    db = TestingSession()
    user = User(full_name="Id User", email="id-user@example.com", phone="+2348012345678", username="id_user", role=Role.CUSTOMER, hashed_password=hash_password("password123"))
    db.add(user); db.commit(); db.close()

    by_username = client.post("/api/auth/login", json={"identifier": "id_user", "password": "password123"})
    assert by_username.status_code == 200
    by_phone = client.post("/api/auth/login", json={"identifier": "+2348012345678", "password": "password123"})
    assert by_phone.status_code == 200


def test_register_accepts_username_birthday_and_username_availability_endpoint():
    clear_db()
    payload = {
        "full_name": "New Person",
        "email": "newperson@example.com",
        "phone": "+15550001111",
        "username": "new.person_1",
        "birthday": "2000-05-10T00:00:00",
        "password": "password123",
    }
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 201
    body = res.json()
    assert body["username"] == "new.person_1"

    avail = client.get("/api/auth/username-available", params={"username": "new.person_1"})
    assert avail.status_code == 200
    assert avail.json()["available"] is False
    avail2 = client.get("/api/auth/username-available", params={"username": "another_name"})
    assert avail2.status_code == 200
    assert avail2.json()["available"] is True


def test_register_accepts_phone_only_signup_and_can_login_with_phone():
    clear_db()
    payload = {
        "full_name": "Phone User",
        "phone": "+2348099990000",
        "username": "phone_user",
        "birthday": "2001-01-01T00:00:00",
        "password": "password123",
    }
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 201
    body = res.json()
    assert body["phone"] == "+2348099990000"
    assert body["username"] == "phone_user"
    assert body["email"] is None

    login = client.post("/api/auth/login", json={"identifier": "+2348099990000", "password": "password123"})
    assert login.status_code == 200

def test_password_reset_request_and_confirm_allows_new_login():
    clear_db()
    db = TestingSession()
    user = User(full_name="Reset User", email="reset@example.com", username="reset_user", role=Role.CUSTOMER, hashed_password=hash_password("oldpassword123"))
    db.add(user); db.commit(); db.close()

    req = client.post("/api/auth/password-reset/request", json={"identifier": "reset_user"})
    assert req.status_code == 200
    body = req.json()
    assert body["ok"] is True
    assert body["reset_token"]  # non-production preview returns token
    assert body["reset_link"] and "reset_token=" in body["reset_link"]

    bad = client.post("/api/auth/password-reset/confirm", json={"token": "wrong-token-value-123456", "new_password": "newpassword123"})
    assert bad.status_code == 400

    confirm = client.post("/api/auth/password-reset/confirm", json={"token": body["reset_token"], "new_password": "newpassword123"})
    assert confirm.status_code == 200

    old_login = client.post("/api/auth/login", json={"identifier": "reset_user", "password": "oldpassword123"})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"identifier": "reset_user", "password": "newpassword123"})
    assert new_login.status_code == 200

