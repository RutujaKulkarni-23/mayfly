from collections.abc import Generator
from decimal import Decimal

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base, Customer, Order, OrderItem


def _build_engine(database_url: str) -> Engine | None:
    if not database_url:
        return None
    return create_engine(database_url, pool_pre_ping=True)


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False) if engine else None


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session for the current request."""
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL is not configured")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db() -> bool:
    """Return True if PostgreSQL responds to SELECT 1, False otherwise."""
    if engine is None:
        return False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def seed_fixtures(db: Session) -> None:
    """Idempotently insert the sample records from docs/05 §8 (total = 163.50)."""
    priya = db.scalar(select(Customer).where(Customer.email == "priya@example.test"))
    if priya is None:
        priya = Customer(name="Priya Raman", email="priya@example.test")
        db.add(priya)
    if db.scalar(select(Customer).where(Customer.email == "dev@example.test")) is None:
        db.add(Customer(name="Dev Anand", email="dev@example.test"))
    db.flush()

    if not priya.orders:
        order = Order(customer_id=priya.id, status="paid")
        order.items = [
            OrderItem(description="Mechanical keyboard", quantity=1, unit_price=Decimal("129.00")),
            OrderItem(description="USB-C cable", quantity=3, unit_price=Decimal("11.50")),
        ]
        db.add(order)
    db.commit()


def init_db() -> None:
    """Create tables and seed fixtures on startup.

    Day 1 shortcut (docs/09 §7 cut order #2): replaces M12 Alembic migrations
    until the Helm migrate-job hook is added.
    """
    if engine is None or SessionLocal is None:
        return
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_fixtures(db)
