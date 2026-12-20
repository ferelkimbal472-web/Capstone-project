"""Persistensi data ke berkas JSON dan CSV memakai ``pathlib.Path``."""

import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from exceptions.custom_exceptions import InvestmentError, PersistenceError
from models.base import InvestmentAsset
from models.domain import InvestmentPortfolio, TransactionRecord, User
from models.services import PortfolioService


class JsonStorage:
    """Pembaca/penulis JSON dengan penulisan atomik."""

    def __init__(self, file_path: Path) -> None:
        self.__file_path = Path(file_path)

    @property
    def file_path(self) -> Path:
        return self.__file_path

    def exists(self) -> bool:
        return self.__file_path.is_file()

    def read(self) -> dict[str, Any]:
        try:
            with self.__file_path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            raise PersistenceError(
                f"Berkas {self.__file_path} tidak ditemukan."
            ) from exc
        except json.JSONDecodeError as exc:
            raise PersistenceError(
                f"Isi JSON {self.__file_path.name} rusak: {exc}."
            ) from exc
        except OSError as exc:
            raise PersistenceError(f"Gagal membaca berkas: {exc}.") from exc
        if not isinstance(data, dict):
            raise PersistenceError("Struktur JSON harus berupa objek.")
        return data

    def write(self, data: Mapping[str, Any]) -> None:
        temp_path = self.__file_path.with_suffix(".tmp")
        try:
            self.__file_path.parent.mkdir(parents=True, exist_ok=True)
            with temp_path.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
            temp_path.replace(self.__file_path)
        except (OSError, TypeError) as exc:
            raise PersistenceError(f"Gagal menulis berkas: {exc}.") from exc


def write_csv_rows(
    path: Path, fieldnames: Iterable[str], rows: Iterable[Mapping[str, str]]
) -> int:
    """Tulis baris ke CSV; kembalikan jumlah baris yang ditulis."""
    target = Path(path)
    count = 0
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
                count += 1
    except OSError as exc:
        raise PersistenceError(f"Gagal menulis CSV: {exc}.") from exc
    return count


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Baca seluruh baris CSV sebagai list of dict."""
    try:
        with Path(path).open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except FileNotFoundError as exc:
        raise PersistenceError(f"Berkas CSV {path} tidak ada.") from exc
    except (OSError, csv.Error) as exc:
        raise PersistenceError(f"Gagal membaca CSV: {exc}.") from exc


class PortfolioRepository:
    """Menyimpan dan memuat seluruh status ``PortfolioService``."""

    def __init__(self, json_path: Path) -> None:
        self.__storage = JsonStorage(json_path)

    @property
    def storage(self) -> JsonStorage:
        return self.__storage

    def save(self, service: PortfolioService) -> None:
        state = {
            "users": [u.to_dict() for u in service.users.values()],
            "assets": [a.to_dict() for a in service.assets.values()],
            "portfolios": [p.to_dict() for p in service.portfolios.values()],
            "transactions": [t.to_dict() for t in service.transactions],
        }
        self.__storage.write(state)

    def load(self) -> PortfolioService:
        """Muat status. Urutan: user -> aset -> portofolio -> transaksi."""
        state = self.__storage.read()
        service = PortfolioService()
        try:
            for item in state.get("users", []):
                service.register_user(User.from_dict(item))
            for item in state.get("assets", []):
                service.register_asset(InvestmentAsset.from_dict(item))
            for item in state.get("portfolios", []):
                service.register_portfolio(
                    InvestmentPortfolio.from_dict(item, service.assets)
                )
            for item in state.get("transactions", []):
                service.add_transaction_record(
                    TransactionRecord.from_dict(
                        item,
                        service.users,
                        service.portfolios,
                        service.assets,
                    )
                )
        except PersistenceError:
            raise
        except InvestmentError as exc:
            raise PersistenceError(
                f"Data tersimpan tidak konsisten: {exc.message}"
            ) from exc
        except (TypeError, AttributeError) as exc:
            raise PersistenceError(
                f"Format data tidak sesuai: {exc}."
            ) from exc
        return service
