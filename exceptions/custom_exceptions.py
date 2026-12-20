"""Hierarki Custom Exception untuk sistem manajemen portofolio investasi.

Semua eksepsi mewarisi ``InvestmentError`` sehingga lapisan atas cukup
menangkap satu kelas induk untuk kesalahan domain, sementara kelas turunan
tetap bisa ditangkap secara spesifik.

Hierarki::

    Exception
    └── InvestmentError
        ├── ValidationError
        │   ├── InvalidAmountError
        │   └── InvalidPinError
        ├── AuthenticationError
        ├── UnauthorizedAccessError
        ├── TransactionError
        │   ├── InsufficientFundsError
        │   └── InsufficientHoldingsError
        ├── NotFoundError
        │   ├── AssetNotFoundError
        │   ├── PortfolioNotFoundError
        │   └── UserNotFoundError
        └── PersistenceError
"""


class InvestmentError(Exception):
    """Kelas induk seluruh kesalahan pada sistem investasi."""

    def __init__(
        self, message: str = "Terjadi kesalahan pada sistem investasi."
    ) -> None:
        super().__init__(message)
        self.message = message


# --- Kesalahan validasi masukan -------------------------------------------
class ValidationError(InvestmentError):
    """Data masukan tidak memenuhi aturan validasi."""


class InvalidAmountError(ValidationError):
    """Nilai angka tidak valid (negatif, nol, bukan angka, dll.)."""


class InvalidPinError(ValidationError):
    """Format PIN keamanan tidak valid (harus 4-6 digit angka)."""


# --- Kesalahan keamanan ---------------------------------------------------
class AuthenticationError(InvestmentError):
    """PIN verifikasi yang diberikan salah."""


class UnauthorizedAccessError(InvestmentError):
    """Pengguna mencoba mengakses portofolio milik orang lain."""


# --- Kesalahan transaksi --------------------------------------------------
class TransactionError(InvestmentError):
    """Kelas induk kegagalan proses transaksi."""


class InsufficientFundsError(TransactionError):
    """Saldo kas portofolio tidak mencukupi."""

    def __init__(self, required: float, available: float) -> None:
        self.required = required
        self.available = available
        super().__init__(
            f"Saldo kas tidak cukup. Dibutuhkan {required:,.2f}, "
            f"tersedia {available:,.2f}."
        )


class InsufficientHoldingsError(TransactionError):
    """Jumlah aset yang dimiliki kurang dari jumlah yang dijual."""

    def __init__(self, symbol: str, requested: float, owned: float) -> None:
        self.symbol = symbol
        self.requested = requested
        self.owned = owned
        super().__init__(
            f"Kepemilikan {symbol} tidak cukup. Diminta {requested:g}, "
            f"dimiliki {owned:g}."
        )


# --- Kesalahan data tidak ditemukan ---------------------------------------
class NotFoundError(InvestmentError):
    """Kelas induk untuk entitas yang tidak ditemukan."""


class AssetNotFoundError(NotFoundError):
    """Aset dengan simbol tertentu tidak ditemukan."""


class PortfolioNotFoundError(NotFoundError):
    """Portofolio dengan ID tertentu tidak ditemukan."""


class UserNotFoundError(NotFoundError):
    """Pengguna dengan ID tertentu tidak ditemukan."""


# --- Kesalahan penyimpanan data -------------------------------------------
class PersistenceError(InvestmentError):
    """Gagal membaca atau menulis berkas JSON/CSV."""
