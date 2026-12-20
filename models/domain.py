"""Kelas konkret domain: aset, pengguna, portofolio, dan transaksi.

Relasi yang diterapkan:
    * Inheritance  : StockAsset, BondAsset -> InvestmentAsset;
                     BlueChipStockAsset -> StockAsset (multilevel).
    * Composition  : InvestmentPortfolio MEMBUAT AssetAllocation sendiri.
    * Aggregation  : TransactionRecord MENERIMA User, InvestmentPortfolio,
                     dan InvestmentAsset yang dibuat di luar.
"""

import hashlib
import hmac
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from exceptions.custom_exceptions import (
    AssetNotFoundError,
    AuthenticationError,
    InsufficientFundsError,
    InsufficientHoldingsError,
    InvalidAmountError,
    InvalidPinError,
    ValidationError,
)
from models.base import (
    InvestmentAsset,
    ensure_non_negative,
    ensure_number,
    ensure_positive,
)

_EPSILON = 1e-9


# ===========================================================================
# PEWARISAN: kelas anak dari InvestmentAsset
# ===========================================================================
class StockAsset(InvestmentAsset):
    """Saham: yield = dividen tahunan / harga; risiko dari volatilitas."""

    ASSET_TYPE = "STOCK"

    def __init__(
        self,
        symbol: str,
        name: str,
        current_price: float,
        annual_dividend: float = 0.0,
        volatility: float = 20.0,
    ) -> None:
        super().__init__(symbol, name, current_price)
        self.__annual_dividend = 0.0
        self.__volatility = 0.0
        self.annual_dividend = annual_dividend
        self.volatility = volatility

    @property
    def annual_dividend(self) -> float:
        return self.__annual_dividend

    @annual_dividend.setter
    def annual_dividend(self, value: float) -> None:
        self.__annual_dividend = ensure_non_negative(value, "Dividen")

    @property
    def volatility(self) -> float:
        return self.__volatility

    @volatility.setter
    def volatility(self, value: float) -> None:
        number = ensure_non_negative(value, "Volatilitas")
        if number > 100:
            raise InvalidAmountError("Volatilitas maksimal 100 persen.")
        self.__volatility = number

    def calculate_current_yield(self) -> float:
        return round(self.annual_dividend / self.current_price * 100, 2)

    def get_risk_rating(self) -> str:
        if self.volatility >= 30:
            return "Tinggi"
        if self.volatility >= 15:
            return "Menengah"
        return "Rendah"

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update(
            annual_dividend=self.annual_dividend, volatility=self.volatility
        )
        return data


class BlueChipStockAsset(StockAsset):
    """Saham unggulan (pewarisan multilevel: Asset -> Stock -> BlueChip)."""

    ASSET_TYPE = "BLUECHIP"

    def __init__(
        self,
        symbol: str,
        name: str,
        current_price: float,
        annual_dividend: float = 0.0,
        volatility: float = 15.0,
        consecutive_dividend_years: int = 5,
    ) -> None:
        super().__init__(
            symbol, name, current_price, annual_dividend, volatility
        )
        if (
            isinstance(consecutive_dividend_years, bool)
            or not isinstance(consecutive_dividend_years, int)
            or consecutive_dividend_years < 0
        ):
            raise ValidationError("Tahun dividen harus bilangan bulat >= 0.")
        self.__dividend_years = consecutive_dividend_years

    @property
    def consecutive_dividend_years(self) -> int:
        return self.__dividend_years

    def get_risk_rating(self) -> str:
        """Saham unggulan dengan dividen konsisten dinilai satu tingkat
        lebih aman dibanding saham biasa."""
        base_rating = super().get_risk_rating()
        if self.consecutive_dividend_years >= 5:
            return {"Tinggi": "Menengah", "Menengah": "Rendah"}.get(
                base_rating, base_rating
            )
        return base_rating

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["consecutive_dividend_years"] = self.consecutive_dividend_years
        return data


class BondAsset(InvestmentAsset):
    """Obligasi: imbal hasil = kupon tahunan / harga; risiko dari peringkat."""

    ASSET_TYPE = "BOND"
    RATING_RISK: dict[str, str] = {
        "AAA": "Rendah",
        "AA": "Rendah",
        "A": "Menengah",
        "BBB": "Menengah",
        "BB": "Tinggi",
        "B": "Tinggi",
    }

    def __init__(
        self,
        symbol: str,
        name: str,
        current_price: float,
        face_value: float,
        coupon_rate: float,
        years_to_maturity: float,
        credit_rating: str = "BBB",
    ) -> None:
        super().__init__(symbol, name, current_price)
        self.__face_value = ensure_positive(face_value, "Nilai nominal")
        self.__coupon_rate = ensure_non_negative(coupon_rate, "Kupon")
        self.__years = ensure_positive(years_to_maturity, "Jatuh tempo")
        rating = str(credit_rating).strip().upper()
        if rating not in self.RATING_RISK:
            raise ValidationError(f"Peringkat kredit tidak dikenal: {rating}.")
        self.__credit_rating = rating

    @property
    def face_value(self) -> float:
        return self.__face_value

    @property
    def coupon_rate(self) -> float:
        return self.__coupon_rate

    @property
    def years_to_maturity(self) -> float:
        return self.__years

    @property
    def credit_rating(self) -> str:
        return self.__credit_rating

    def calculate_current_yield(self) -> float:
        annual_coupon = self.face_value * self.coupon_rate / 100
        return round(annual_coupon / self.current_price * 100, 2)

    def get_risk_rating(self) -> str:
        return self.RATING_RISK[self.credit_rating]

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data.update(
            face_value=self.face_value,
            coupon_rate=self.coupon_rate,
            years_to_maturity=self.years_to_maturity,
            credit_rating=self.credit_rating,
        )
        return data


# ===========================================================================
# User
# ===========================================================================
class User:
    """Pemilik portofolio investasi."""

    _EMAIL_PATTERN = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")

    def __init__(self, user_id: str, full_name: str, email: str) -> None:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValidationError("ID pengguna tidak boleh kosong.")
        self.__user_id = user_id.strip()
        self.__full_name = ""
        self.__email = ""
        self.full_name = full_name
        self.email = email

    @property
    def user_id(self) -> str:
        return self.__user_id

    @property
    def full_name(self) -> str:
        return self.__full_name

    @full_name.setter
    def full_name(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError("Nama lengkap tidak boleh kosong.")
        self.__full_name = value.strip()

    @property
    def email(self) -> str:
        return self.__email

    @email.setter
    def email(self, value: str) -> None:
        if not self.validate_email(value):
            raise ValidationError(f"Format email tidak valid: {value!r}.")
        self.__email = value.strip()

    @staticmethod
    def validate_email(email: str) -> bool:
        """Fungsi utilitas mandiri: cek format email sederhana."""
        return isinstance(email, str) and bool(
            User._EMAIL_PATTERN.match(email.strip())
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "user_id": self.user_id,
            "full_name": self.full_name,
            "email": self.email,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "User":
        try:
            return cls(data["user_id"], data["full_name"], data["email"])
        except KeyError as exc:
            raise ValidationError(f"Data pengguna kurang: {exc}.") from exc

    def __str__(self) -> str:
        return f"{self.full_name} ({self.user_id})"


# ===========================================================================
# KOMPOSISI: AssetAllocation adalah bagian dari InvestmentPortfolio
# ===========================================================================
class AssetAllocation:
    """Posisi kepemilikan satu aset di dalam sebuah portofolio.

    Objek ini dibuat dan dikelola oleh ``InvestmentPortfolio``; di luar
    portofolio ia tidak punya makna (siklus hidup terikat).
    """

    def __init__(
        self, asset: InvestmentAsset, quantity: float, average_cost: float
    ) -> None:
        self.__asset = asset
        self.__quantity = ensure_positive(quantity, "Jumlah unit")
        self.__average_cost = ensure_positive(average_cost, "Harga rata-rata")

    @property
    def asset(self) -> InvestmentAsset:
        return self.__asset

    @property
    def quantity(self) -> float:
        return self.__quantity

    @property
    def average_cost(self) -> float:
        return self.__average_cost

    @property
    def market_value(self) -> float:
        return round(self.quantity * self.asset.current_price, 2)

    @property
    def unrealized_gain(self) -> float:
        cost_basis = self.quantity * self.average_cost
        return round(self.market_value - cost_basis, 2)

    def add_units(self, quantity: float, price: float) -> None:
        """Tambah unit dan hitung ulang harga rata-rata tertimbang."""
        added = ensure_positive(quantity, "Jumlah unit")
        paid = ensure_positive(price, "Harga beli")
        total_units = self.__quantity + added
        total_cost = self.__quantity * self.__average_cost + added * paid
        self.__quantity = total_units
        self.__average_cost = total_cost / total_units

    def remove_units(self, quantity: float) -> float:
        """Kurangi unit; kembalikan sisa unit. Gagal jika tidak cukup."""
        removed = ensure_positive(quantity, "Jumlah unit")
        if removed > self.__quantity + _EPSILON:
            raise InsufficientHoldingsError(
                self.asset.symbol, removed, self.__quantity
            )
        remaining = self.__quantity - removed
        self.__quantity = 0.0 if remaining <= _EPSILON else remaining
        return self.__quantity

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.asset.symbol,
            "quantity": self.quantity,
            "average_cost": self.average_cost,
        }


class InvestmentPortfolio:
    """Portofolio investasi dengan status internal yang terenkapsulasi.

    * ``__total_value``  : nilai total (kas + pasar), setter ter-validasi.
    * ``__security_pin`` : PIN disimpan sebagai hash; getter hanya
      mengembalikan topeng, perubahan wajib lewat setter/``change_pin``.
    """

    _PIN_PATTERN = re.compile(r"^\d{4,6}$")

    def __init__(
        self,
        portfolio_id: str,
        name: str,
        owner_id: str,
        pin: str,
        cash_balance: float = 0.0,
        allocation_data: Iterable[Mapping[str, Any]] | None = None,
        assets: Mapping[str, InvestmentAsset] | None = None,
    ) -> None:
        if not isinstance(portfolio_id, str) or not portfolio_id.strip():
            raise ValidationError("ID portofolio tidak boleh kosong.")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Nama portofolio tidak boleh kosong.")
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValidationError("ID pemilik tidak boleh kosong.")
        self.__portfolio_id = portfolio_id.strip()
        self.__name = name.strip()
        self.__owner_id = owner_id.strip()
        self.__cash_balance = ensure_non_negative(cash_balance, "Saldo kas")
        self.__total_value = 0.0
        self.__security_pin = ""
        self.security_pin = pin
        # KOMPOSISI: objek bagian dibuat di dalam konstruktor.
        self.__allocations: dict[str, AssetAllocation] = {}
        for item in allocation_data or []:
            self._build_allocation(item, assets or {})
        self.refresh_total_value()

    # --- Properti dasar ---------------------------------------------------
    @property
    def portfolio_id(self) -> str:
        return self.__portfolio_id

    @property
    def name(self) -> str:
        return self.__name

    @property
    def owner_id(self) -> str:
        return self.__owner_id

    @property
    def cash_balance(self) -> float:
        return self.__cash_balance

    @property
    def total_value(self) -> float:
        return self.__total_value

    @total_value.setter
    def total_value(self, value: float) -> None:
        self.__total_value = round(
            ensure_non_negative(value, "Nilai total portofolio"), 2
        )

    @property
    def security_pin(self) -> str:
        """Getter terkunci: PIN tidak pernah dibuka, hanya topeng."""
        return "****"

    @security_pin.setter
    def security_pin(self, value: str) -> None:
        if not isinstance(value, str) or not self._PIN_PATTERN.match(value):
            raise InvalidPinError("PIN harus berupa 4 sampai 6 digit angka.")
        self.__security_pin = self._hash_pin(value)

    @property
    def allocations(self) -> tuple[AssetAllocation, ...]:
        return tuple(self.__allocations.values())

    # --- Keamanan PIN -----------------------------------------------------
    @staticmethod
    def _hash_pin(pin: str) -> str:
        return hashlib.sha256(pin.encode("utf-8")).hexdigest()

    def verify_pin(self, pin: str) -> bool:
        if not isinstance(pin, str):
            return False
        return hmac.compare_digest(self.__security_pin, self._hash_pin(pin))

    def change_pin(self, old_pin: str, new_pin: str) -> None:
        if not self.verify_pin(old_pin):
            raise AuthenticationError("PIN lama salah.")
        self.security_pin = new_pin

    # --- Kas --------------------------------------------------------------
    def deposit(self, amount: float) -> float:
        value = ensure_positive(amount, "Jumlah setoran")
        self.__cash_balance = round(self.__cash_balance + value, 2)
        self.refresh_total_value()
        return self.__cash_balance

    def withdraw(self, amount: float) -> float:
        value = ensure_positive(amount, "Jumlah penarikan")
        if value > self.__cash_balance + _EPSILON:
            raise InsufficientFundsError(value, self.__cash_balance)
        self.__cash_balance = round(self.__cash_balance - value, 2)
        self.refresh_total_value()
        return self.__cash_balance

    # --- Posisi aset (komposisi) -----------------------------------------
    def _build_allocation(
        self, item: Mapping[str, Any], assets: Mapping[str, InvestmentAsset]
    ) -> None:
        try:
            symbol = str(item["symbol"]).upper()
            asset = assets[symbol]
            self.__allocations[symbol] = AssetAllocation(
                asset, item["quantity"], item["average_cost"]
            )
        except KeyError as exc:
            raise AssetNotFoundError(
                f"Data alokasi merujuk aset/kolom yang hilang: {exc}."
            ) from exc

    def get_allocation(self, symbol: str) -> AssetAllocation:
        allocation = self.__allocations.get(str(symbol).upper())
        if allocation is None:
            raise AssetNotFoundError(
                f"Aset {str(symbol).upper()} tidak ada di portofolio ini."
            )
        return allocation

    def add_position(
        self, asset: InvestmentAsset, quantity: float, price: float
    ) -> AssetAllocation:
        """Tambah posisi; buat AssetAllocation baru bila belum ada."""
        existing = self.__allocations.get(asset.symbol)
        if existing is None:
            existing = AssetAllocation(asset, quantity, price)
            self.__allocations[asset.symbol] = existing
        else:
            existing.add_units(quantity, price)
        self.refresh_total_value()
        return existing

    def reduce_position(self, symbol: str, quantity: float) -> float:
        """Kurangi posisi; hapus alokasi bila habis. Kembalikan sisa unit."""
        allocation = self.get_allocation(symbol)
        remaining = allocation.remove_units(quantity)
        if remaining <= 0:
            del self.__allocations[allocation.asset.symbol]
        self.refresh_total_value()
        return remaining

    # --- Perhitungan ------------------------------------------------------
    @property
    def invested_value(self) -> float:
        return round(sum(a.market_value for a in self.allocations), 2)

    def refresh_total_value(self) -> float:
        self.total_value = self.cash_balance + self.invested_value
        return self.total_value

    def weighted_yield(self) -> float:
        """Imbal hasil rata-rata tertimbang nilai pasar (persen)."""
        invested = self.invested_value
        if invested <= 0:
            return 0.0
        weighted = sum(
            a.market_value * a.asset.calculate_current_yield()
            for a in self.allocations
        )
        return round(weighted / invested, 2)

    def weights(self) -> dict[str, float]:
        """Bobot setiap aset terhadap nilai investasi (persen)."""
        invested = self.invested_value
        if invested <= 0:
            return {}
        return {
            a.asset.symbol: round(a.market_value / invested * 100, 2)
            for a in self.allocations
        }

    @staticmethod
    def calculate_compound_interest(
        principal: float,
        annual_rate: float,
        years: float,
        compounds_per_year: int = 12,
    ) -> float:
        """Nilai akhir bunga majemuk: P * (1 + r/n) ** (n * t).

        ``annual_rate`` dalam persen per tahun.
        """
        base = ensure_non_negative(principal, "Pokok")
        rate = ensure_number(annual_rate, "Suku bunga")
        duration = ensure_non_negative(years, "Durasi")
        if (
            isinstance(compounds_per_year, bool)
            or not isinstance(compounds_per_year, int)
            or compounds_per_year < 1
        ):
            raise ValidationError("Frekuensi majemuk harus bilangan >= 1.")
        factor = (1 + rate / 100 / compounds_per_year) ** (
            compounds_per_year * duration
        )
        return round(base * factor, 2)

    def project_value(self, years: float, annual_rate: float) -> float:
        """Proyeksi nilai total portofolio dengan bunga majemuk bulanan."""
        return self.calculate_compound_interest(
            self.total_value, annual_rate, years
        )

    # --- Serialisasi ------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "name": self.name,
            "owner_id": self.owner_id,
            "pin_hash": self.__security_pin,
            "cash_balance": self.cash_balance,
            "total_value": self.total_value,
            "allocations": [a.to_dict() for a in self.allocations],
        }

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        assets: Mapping[str, InvestmentAsset],
    ) -> "InvestmentPortfolio":
        """Factory: pulihkan portofolio dari dict (PIN tetap berupa hash)."""
        try:
            portfolio = cls(
                data["portfolio_id"],
                data["name"],
                data["owner_id"],
                pin="0000",
                cash_balance=data["cash_balance"],
                allocation_data=data.get("allocations", []),
                assets=assets,
            )
            pin_hash = data["pin_hash"]
        except KeyError as exc:
            raise ValidationError(f"Data portofolio kurang: {exc}.") from exc
        if not isinstance(pin_hash, str) or len(pin_hash) != 64:
            raise ValidationError("Hash PIN pada data tidak valid.")
        portfolio.__security_pin = pin_hash
        return portfolio

    def __str__(self) -> str:
        return f"{self.name} [{self.portfolio_id}]"


# ===========================================================================
# AGREGASI: TransactionRecord merujuk objek yang dibuat di luar
# ===========================================================================
class TransactionRecord:
    """Catatan transaksi beli/jual.

    ``user``, ``portfolio``, dan ``asset`` DILEWATKAN sebagai argumen
    (agregasi): objek-objek itu hidup mandiri meski catatan dihapus.
    """

    VALID_TYPES = ("BUY", "SELL")
    CSV_FIELDS = (
        "transaction_id",
        "user_id",
        "portfolio_id",
        "symbol",
        "transaction_type",
        "quantity",
        "price",
        "timestamp",
    )

    def __init__(
        self,
        transaction_id: str,
        user: User,
        portfolio: InvestmentPortfolio,
        asset: InvestmentAsset,
        transaction_type: str,
        quantity: float,
        price: float,
        timestamp: str | None = None,
    ) -> None:
        kind = str(transaction_type).strip().upper()
        if kind not in self.VALID_TYPES:
            raise ValidationError(
                f"Tipe transaksi harus salah satu dari {self.VALID_TYPES}."
            )
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise ValidationError("ID transaksi tidak boleh kosong.")
        self.__transaction_id = transaction_id.strip()
        self.__user = user
        self.__portfolio = portfolio
        self.__asset = asset
        self.__type = kind
        self.__quantity = ensure_positive(quantity, "Jumlah unit")
        self.__price = ensure_positive(price, "Harga transaksi")
        self.__timestamp = timestamp or datetime.now().isoformat(
            timespec="seconds"
        )

    @property
    def transaction_id(self) -> str:
        return self.__transaction_id

    @property
    def user(self) -> User:
        return self.__user

    @property
    def portfolio(self) -> InvestmentPortfolio:
        return self.__portfolio

    @property
    def asset(self) -> InvestmentAsset:
        return self.__asset

    @property
    def transaction_type(self) -> str:
        return self.__type

    @property
    def quantity(self) -> float:
        return self.__quantity

    @property
    def price(self) -> float:
        return self.__price

    @property
    def timestamp(self) -> str:
        return self.__timestamp

    @property
    def total_amount(self) -> float:
        return round(self.quantity * self.price, 2)

    def to_csv_row(self) -> dict[str, str]:
        return {
            "transaction_id": self.transaction_id,
            "user_id": self.user.user_id,
            "portfolio_id": self.portfolio.portfolio_id,
            "symbol": self.asset.symbol,
            "transaction_type": self.transaction_type,
            "quantity": f"{self.quantity:g}",
            "price": f"{self.price:.2f}",
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "transaction_id": self.transaction_id,
            "user_id": self.user.user_id,
            "portfolio_id": self.portfolio.portfolio_id,
            "symbol": self.asset.symbol,
            "transaction_type": self.transaction_type,
            "quantity": self.quantity,
            "price": self.price,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_csv_row(
        cls,
        row: Mapping[str, str],
        users: Mapping[str, User],
        portfolios: Mapping[str, InvestmentPortfolio],
        assets: Mapping[str, InvestmentAsset],
    ) -> "TransactionRecord":
        """Alternative constructor: bangun catatan dari satu baris CSV.

        ID di dalam baris dirujuk ke objek yang sudah ada (agregasi).
        """
        try:
            user = users[row["user_id"]]
            portfolio = portfolios[row["portfolio_id"]]
            asset = assets[row["symbol"].upper()]
            return cls(
                row["transaction_id"],
                user,
                portfolio,
                asset,
                row["transaction_type"],
                float(row["quantity"]),
                float(row["price"]),
                row.get("timestamp") or None,
            )
        except KeyError as exc:
            raise ValidationError(
                f"Baris CSV merujuk kolom/entitas yang hilang: {exc}."
            ) from exc
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Baris CSV tidak valid: {exc}.") from exc

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        users: Mapping[str, User],
        portfolios: Mapping[str, InvestmentPortfolio],
        assets: Mapping[str, InvestmentAsset],
    ) -> "TransactionRecord":
        """Bangun catatan dari dict JSON dengan merujuk objek yang ada."""
        row = {key: str(value) for key, value in data.items()}
        return cls.from_csv_row(row, users, portfolios, assets)

    def __str__(self) -> str:
        return (
            f"{self.transaction_id} {self.transaction_type} "
            f"{self.quantity:g} {self.asset.symbol} @ {self.price:,.2f}"
        )
