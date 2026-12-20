"""Service layer: mengoordinasikan interaksi antar-objek domain."""

from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any

from exceptions.custom_exceptions import (
    AssetNotFoundError,
    AuthenticationError,
    InvestmentError,
    PortfolioNotFoundError,
    UnauthorizedAccessError,
    UserNotFoundError,
    ValidationError,
)
from models.base import InvestmentAsset, ensure_positive
from models.domain import InvestmentPortfolio, TransactionRecord, User


@dataclass(frozen=True)
class OperationResult:
    """Hasil terbungkus dari sebuah operasi agar aplikasi tidak crash."""

    success: bool
    message: str
    record: TransactionRecord | None = None


class PortfolioService:
    """Menyimpan registri entitas dan menjalankan alur transaksi."""

    def __init__(self) -> None:
        self.__users: dict[str, User] = {}
        self.__assets: dict[str, InvestmentAsset] = {}
        self.__portfolios: dict[str, InvestmentPortfolio] = {}
        self.__transactions: list[TransactionRecord] = []
        self.__audit_log: list[str] = []

    # --- Akses baca (tampilan read-only) ---------------------------------
    @property
    def users(self) -> MappingProxyType[str, User]:
        return MappingProxyType(self.__users)

    @property
    def assets(self) -> MappingProxyType[str, InvestmentAsset]:
        return MappingProxyType(self.__assets)

    @property
    def portfolios(self) -> MappingProxyType[str, InvestmentPortfolio]:
        return MappingProxyType(self.__portfolios)

    @property
    def transactions(self) -> tuple[TransactionRecord, ...]:
        return tuple(self.__transactions)

    @property
    def audit_log(self) -> tuple[str, ...]:
        return tuple(self.__audit_log)

    # --- Registrasi entitas ----------------------------------------------
    def register_user(self, user: User) -> User:
        if user.user_id in self.__users:
            raise ValidationError(f"ID pengguna {user.user_id} sudah ada.")
        self.__users[user.user_id] = user
        return user

    def register_asset(self, asset: InvestmentAsset) -> InvestmentAsset:
        if asset.symbol in self.__assets:
            raise ValidationError(f"Aset {asset.symbol} sudah terdaftar.")
        self.__assets[asset.symbol] = asset
        return asset

    def register_portfolio(
        self, portfolio: InvestmentPortfolio
    ) -> InvestmentPortfolio:
        if portfolio.portfolio_id in self.__portfolios:
            raise ValidationError(
                f"ID portofolio {portfolio.portfolio_id} sudah ada."
            )
        self.get_user(portfolio.owner_id)
        self.__portfolios[portfolio.portfolio_id] = portfolio
        return portfolio

    def add_transaction_record(self, record: TransactionRecord) -> None:
        """Tambahkan catatan yang sudah jadi (dipakai saat memuat data)."""
        self.__transactions.append(record)

    # --- Pencarian --------------------------------------------------------
    def get_user(self, user_id: str) -> User:
        user = self.__users.get(user_id)
        if user is None:
            raise UserNotFoundError(f"Pengguna {user_id!r} tidak ditemukan.")
        return user

    def get_asset(self, symbol: str) -> InvestmentAsset:
        asset = self.__assets.get(str(symbol).strip().upper())
        if asset is None:
            raise AssetNotFoundError(f"Aset {symbol!r} tidak ditemukan.")
        return asset

    def get_portfolio(self, portfolio_id: str) -> InvestmentPortfolio:
        portfolio = self.__portfolios.get(portfolio_id)
        if portfolio is None:
            raise PortfolioNotFoundError(
                f"Portofolio {portfolio_id!r} tidak ditemukan."
            )
        return portfolio

    # --- Alur bisnis inti -------------------------------------------------
    def _authorize(
        self, user_id: str, portfolio_id: str, pin: str
    ) -> tuple[User, InvestmentPortfolio]:
        user = self.get_user(user_id)
        portfolio = self.get_portfolio(portfolio_id)
        if portfolio.owner_id != user.user_id:
            raise UnauthorizedAccessError(
                f"{user.full_name} bukan pemilik portofolio "
                f"{portfolio.portfolio_id}."
            )
        if not portfolio.verify_pin(pin):
            raise AuthenticationError("PIN verifikasi salah.")
        return user, portfolio

    def _next_transaction_id(self) -> str:
        return f"TX-{len(self.__transactions) + 1:04d}"

    def buy_asset(
        self,
        user_id: str,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        pin: str,
    ) -> TransactionRecord:
        """Beli aset: kurangi kas, tambah posisi, catat transaksi."""
        user, portfolio = self._authorize(user_id, portfolio_id, pin)
        asset = self.get_asset(symbol)
        units = ensure_positive(quantity, "Jumlah unit")
        record = TransactionRecord(
            self._next_transaction_id(),
            user,
            portfolio,
            asset,
            "BUY",
            units,
            asset.current_price,
        )
        portfolio.withdraw(record.total_amount)
        portfolio.add_position(asset, units, asset.current_price)
        self.__transactions.append(record)
        return record

    def sell_asset(
        self,
        user_id: str,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        pin: str,
    ) -> TransactionRecord:
        """Jual aset: kurangi posisi, tambah kas, catat transaksi."""
        user, portfolio = self._authorize(user_id, portfolio_id, pin)
        asset = self.get_asset(symbol)
        units = ensure_positive(quantity, "Jumlah unit")
        portfolio.get_allocation(asset.symbol)
        record = TransactionRecord(
            self._next_transaction_id(),
            user,
            portfolio,
            asset,
            "SELL",
            units,
            asset.current_price,
        )
        portfolio.reduce_position(asset.symbol, units)
        portfolio.deposit(record.total_amount)
        self.__transactions.append(record)
        return record

    def deposit_funds(
        self, user_id: str, portfolio_id: str, amount: float, pin: str
    ) -> float:
        """Setor dana tunai ke portofolio. Kembalikan saldo kas baru."""
        _, portfolio = self._authorize(user_id, portfolio_id, pin)
        return portfolio.deposit(amount)

    def update_asset_price(self, symbol: str, new_price: float) -> float:
        """Perbarui harga pasar dan segarkan nilai semua portofolio."""
        asset = self.get_asset(symbol)
        asset.current_price = new_price
        for portfolio in self.__portfolios.values():
            portfolio.refresh_total_value()
        return asset.current_price

    # --- Eksekusi terbungkus (try-except-else-finally) --------------------
    def process_transaction(
        self,
        transaction_type: str,
        user_id: str,
        portfolio_id: str,
        symbol: str,
        quantity: float,
        pin: str,
    ) -> OperationResult:
        """Jalankan transaksi tanpa pernah membuat aplikasi berhenti."""
        kind = str(transaction_type).strip().upper()
        timestamp = datetime.now().isoformat(timespec="seconds")
        succeeded = False
        try:
            if kind == "BUY":
                record = self.buy_asset(
                    user_id, portfolio_id, symbol, quantity, pin
                )
            elif kind == "SELL":
                record = self.sell_asset(
                    user_id, portfolio_id, symbol, quantity, pin
                )
            else:
                raise ValidationError(
                    f"Tipe transaksi {transaction_type!r} tidak dikenal."
                )
        except InvestmentError as exc:
            result = OperationResult(False, f"Ditolak: {exc.message}")
        except Exception as exc:  # jaring pengaman terakhir
            result = OperationResult(False, f"Kesalahan tak terduga: {exc}")
        else:
            succeeded = True
            result = OperationResult(True, f"Berhasil: {record}", record)
        finally:
            status = "OK" if succeeded else "GAGAL"
            self.__audit_log.append(
                f"{timestamp} {kind} {symbol} x{quantity} "
                f"oleh {user_id} pada {portfolio_id}: {status}"
            )
            portfolio_ref = self.__portfolios.get(portfolio_id)
            if portfolio_ref is not None:
                portfolio_ref.refresh_total_value()
        return result

    # --- Laporan ----------------------------------------------------------
    def portfolio_summary(self, portfolio_id: str) -> dict[str, Any]:
        portfolio = self.get_portfolio(portfolio_id)
        weights = portfolio.weights()
        positions = [
            {
                "symbol": alloc.asset.symbol,
                "name": alloc.asset.name,
                "quantity": alloc.quantity,
                "average_cost": round(alloc.average_cost, 2),
                "price": alloc.asset.current_price,
                "market_value": alloc.market_value,
                "gain": alloc.unrealized_gain,
                "weight": weights.get(alloc.asset.symbol, 0.0),
                "yield": alloc.asset.calculate_current_yield(),
                "risk": alloc.asset.get_risk_rating(),
            }
            for alloc in portfolio.allocations
        ]
        return {
            "portfolio": str(portfolio),
            "owner": str(self.get_user(portfolio.owner_id)),
            "cash": portfolio.cash_balance,
            "invested": portfolio.invested_value,
            "total": portfolio.total_value,
            "weighted_yield": portfolio.weighted_yield(),
            "positions": positions,
        }

    def rank_assets_by_yield(self) -> list[InvestmentAsset]:
        """Urutkan aset dari imbal hasil tertinggi (polimorfisme)."""
        return sorted(
            self.__assets.values(),
            key=lambda asset: asset.calculate_current_yield(),
            reverse=True,
        )

    def transactions_of(self, portfolio_id: str) -> list[TransactionRecord]:
        return [
            rec
            for rec in self.__transactions
            if rec.portfolio.portfolio_id == portfolio_id
        ]
