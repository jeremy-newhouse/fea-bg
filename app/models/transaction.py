"""Transaction model for storing transaction data."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from sqlalchemy import (
    DECIMAL,
    ForeignKey,
    Integer,
    String,
    TIMESTAMP,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class TransactionStatus(str, Enum):
    """Transaction status enumeration."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentMethod(str, Enum):
    """Payment method enumeration."""

    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    PAYPAL = "paypal"
    BANK_TRANSFER = "bank_transfer"
    CRYPTO = "crypto"


class Transaction(Base, TimestampMixin):
    """
    Transaction table.

    Core table storing all transaction data for feature engineering.
    """

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_code: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )

    # Foreign keys
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=False
    )
    merchant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("merchants.id"), nullable=False
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id"), nullable=False
    )
    market_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("markets.id"), nullable=False
    )

    # Transaction details
    transaction_date: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(10, 2), nullable=False, default=Decimal("0.00")
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(10, 2), nullable=False, default=Decimal("0.00")
    )

    # Status and payment
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TransactionStatus.PENDING.value
    )
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)

    # Risk indicators
    is_fraudulent: Mapped[bool] = mapped_column(default=False, nullable=False)
    risk_score: Mapped[Decimal | None] = mapped_column(
        DECIMAL(5, 2), nullable=True
    )

    # Relationships
    customer: Mapped["Customer"] = relationship(
        back_populates="transactions", lazy="joined"
    )
    merchant: Mapped["Merchant"] = relationship(
        back_populates="transactions", lazy="joined"
    )
    product: Mapped["Product"] = relationship(
        back_populates="transactions", lazy="joined"
    )
    market: Mapped["Market"] = relationship(
        back_populates="transactions", lazy="joined"
    )

    def __repr__(self) -> str:
        return (
            f"<Transaction(code={self.transaction_code}, "
            f"amount={self.amount}, status={self.status})>"
        )
