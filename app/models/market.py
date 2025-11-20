"""Market model for storing market configurations."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Market(Base, TimestampMixin):
    """
    Market configuration table.

    Stores information about different markets (US, Mexico, etc.)
    where transactions occur.
    """

    __tablename__ = "markets"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Relationships
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="market", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Market(code={self.code}, name={self.name})>"
