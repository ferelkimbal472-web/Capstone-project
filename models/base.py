"""Kelas induk abstrak (kontrak) dan validator bersama.

Berkas ini hanya berisi deklarasi abstraksi: ``InvestmentAsset`` sebagai
kontrak yang wajib di-override oleh aset konkret, ditambah fungsi validasi
angka yang dipakai bersama oleh modul domain agar tidak ada duplikasi kode.
"""

import math
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from exceptions.custom_exceptions import InvalidAmountError, ValidationError


def ensure_number(value: object, label: str) -> float:
    """Pastikan ``value`` angka berhingga (bukan bool/NaN/inf)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidAmountError(f"{label} harus berupa angka.")
    if not math.isfinite(value):
        raise InvalidAmountError(f"{label} harus berupa angka berhingga.")
    return float(value)


def ensure_positive(value: object, label: str) -> float:
    """Pastikan ``value`` angka lebih besar dari nol."""
    number = ensure_number(value, label)
    if number <= 0:
        raise InvalidAmountError(f"{label} harus lebih besar dari 0.")
    return number


def ensure_non_negative(value: object, label: str) -> float:
    """Pastikan ``value`` angka tidak negatif."""
    number = ensure_number(value, label)
    if number < 0:
        raise InvalidAmountError(f"{label} tidak boleh negatif.")
    return number


class InvestmentAsset(ABC):
    """Kontrak abstrak untuk seluruh aset investasi.

    Kelas anak konkret WAJIB meng-override ``calculate_current_yield`` dan
    ``get_risk_rating``. Setiap kelas anak yang mendeklarasikan
    ``ASSET_TYPE`` otomatis terdaftar sehingga ``from_dict`` dapat
    merekonstruksi objek yang tepat dari data JSON.
    """

    ASSET_TYPE: ClassVar[str] = "ABSTRACT"
    _registry: ClassVar[dict[str, type["InvestmentAsset"]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "ASSET_TYPE" in cls.__dict__:
            InvestmentAsset._registry[cls.ASSET_TYPE] = cls

    def __init__(self, symbol: str, name: str, current_price: float) -> None:
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValidationError("Simbol aset tidak boleh kosong.")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Nama aset tidak boleh kosong.")
        self.__symbol = symbol.strip().upper()
        self.__name = name.strip()
        self.__current_price = 0.0
        self.current_price = current_price

    # --- Getter & Setter ter-validasi ------------------------------------
    @property
    def symbol(self) -> str:
        return self.__symbol

    @property
    def name(self) -> str:
        return self.__name

    @property
    def current_price(self) -> float:
        return self.__current_price

    @current_price.setter
    def current_price(self, value: float) -> None:
        self.__current_price = ensure_positive(value, "Harga aset")

    # --- Kontrak abstrak --------------------------------------------------
    @abstractmethod
    def calculate_current_yield(self) -> float:
        """Hitung imbal hasil tahunan saat ini dalam persen."""

    @abstractmethod
    def get_risk_rating(self) -> str:
        """Kembalikan tingkat risiko: Rendah, Menengah, atau Tinggi."""

    # --- Serialisasi ------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Ubah objek menjadi dict. Kunci = parameter konstruktor."""
        return {
            "type": self.ASSET_TYPE,
            "symbol": self.symbol,
            "name": self.name,
            "current_price": self.current_price,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InvestmentAsset":
        """Factory: bangun aset konkret yang sesuai dari dict."""
        asset_class = InvestmentAsset._registry.get(str(data.get("type")))
        if asset_class is None:
            raise ValidationError(
                f"Tipe aset tidak dikenal: {data.get('type')!r}."
            )
        params = {key: val for key, val in data.items() if key != "type"}
        try:
            return asset_class(**params)
        except TypeError as exc:
            raise ValidationError(f"Data aset tidak lengkap: {exc}") from exc

    def __str__(self) -> str:
        return f"{self.symbol} - {self.name}"
