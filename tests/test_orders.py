from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Customer, Order


def test_get_order_total_is_163_50_string(client: TestClient) -> None:
    """TC-A2 & TC-A3: fixture order total is '163.50' and serialized as str, not float."""
    resp = client.get("/api/orders/1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == "163.50"
    assert isinstance(data["total"], str)
    assert data["status"] == "paid"
    assert len(data["items"]) == 2


def test_order_with_no_items_returns_zero_string(
    client: TestClient, db_session: Session
) -> None:
    """TC-A4: an order with zero items returns '0.00', not an error."""
    customer = db_session.query(Customer).first()
    assert customer is not None
    empty_order = Order(customer_id=customer.id, status="pending")
    db_session.add(empty_order)
    db_session.commit()
    db_session.refresh(empty_order)

    resp = client.get(f"/api/orders/{empty_order.id}")
    assert resp.status_code == 200
    assert resp.json()["total"] == "0.00"


def test_unknown_order_returns_404(client: TestClient) -> None:
    """TC-A5: unknown order id returns 404 with a detail field."""
    resp = client.get("/api/orders/999")
    assert resp.status_code == 404
    assert "detail" in resp.json()


def test_invalid_order_ids_return_422(client: TestClient) -> None:
    """TC-A6 & TC-A7: non-positive or non-integer order_id returns 422."""
    assert client.get("/api/orders/0").status_code == 422
    assert client.get("/api/orders/abc").status_code == 422


def test_list_orders_filter_and_pagination(client: TestClient) -> None:
    """TC-B3 to TC-B6: status filter, limit cap, and pagination metadata."""
    ok = client.get("/api/orders?status=paid&limit=20&offset=0")
    assert ok.status_code == 200
    body = ok.json()
    assert body["count"] == 1
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["items"][0]["total"] == "163.50"

    assert client.get("/api/orders?status=invalid").status_code == 422
    assert client.get("/api/orders?limit=101").status_code == 422
