"""Product model for storing product catalog."""

from decimal import Decimal
from sqlalchemy import DECIMAL, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Product(Base, TimestampMixin):
    """
    Product catalog table.

    Stores product information for transaction items.
    """

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    price: Mapped[Decimal] = mapped_column(
        DECIMAL(10, 2), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Relationships
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="product", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Product(sku={self.sku}, name={self.name})>"
