"""Titik masuk aplikasi: Personal Finance & Investment Portfolio Manager.

Jalankan dengan::

    python main.py

PIN contoh: portofolio P001 = 1234, portofolio P002 = 4321.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from exceptions.custom_exceptions import (
    InvestmentError,
    InvalidPinError,
    PersistenceError,
)
from models.domain import (
    BlueChipStockAsset,
    BondAsset,
    InvestmentPortfolio,
    StockAsset,
    TransactionRecord,
    User,
)
from models.services import PortfolioService
from storage.persistence import (
    PortfolioRepository,
    read_csv_rows,
    write_csv_rows,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "app_data.json"
CSV_FILE = BASE_DIR / "data" / "transactions_export.csv"


@dataclass
class Session:
    """Portofolio dan pemilik yang sedang aktif."""

    user_id: str
    portfolio_id: str


def format_idr(value: float) -> str:
    """Format angka sebagai Rupiah, contoh: Rp 1.250.000."""
    return "Rp " + f"{value:,.0f}".replace(",", ".")


# ---------------------------------------------------------------------------
# Data awal
# ---------------------------------------------------------------------------
def build_seed_service() -> PortfolioService:
    """Buat data contoh bila berkas data belum ada."""
    service = PortfolioService()
    service.register_user(User("U001", "Budi Santoso", "budi@example.com"))
    service.register_user(User("U002", "Siti Rahma", "siti@example.com"))

    service.register_asset(
        BlueChipStockAsset(
            "BBCA", "Bank Central Asia", 9800, 270, 14, 10
        )
    )
    service.register_asset(
        StockAsset("TLKM", "Telkom Indonesia", 3200, 150, 22)
    )
    service.register_asset(
        StockAsset("GOTO", "GoTo Gojek Tokopedia", 70, 0, 55)
    )
    service.register_asset(
        BondAsset(
            "ORI023", "ORI023 Negara", 1_020_000, 1_000_000, 6.1, 3, "AAA"
        )
    )
    service.register_asset(
        BondAsset(
            "CORP01", "Obligasi Korporasi 01",
            980_000, 1_000_000, 8.5, 5, "BBB",
        )
    )

    service.register_portfolio(
        InvestmentPortfolio(
            "P001", "Portofolio Jangka Panjang", "U001", "1234", 50_000_000
        )
    )
    service.register_portfolio(
        InvestmentPortfolio(
            "P002", "Dana Darurat Plus", "U002", "4321", 10_000_000
        )
    )
    service.buy_asset("U001", "P001", "BBCA", 100, "1234")
    service.buy_asset("U001", "P001", "ORI023", 5, "1234")
    return service


def load_or_seed(repository: PortfolioRepository) -> PortfolioService:
    """Muat data JSON; bila belum ada, buat data contoh lalu simpan."""
    try:
        if not repository.storage.exists():
            service = build_seed_service()
            repository.save(service)
            print("Data contoh dibuat di", DATA_FILE)
            return service
        service = repository.load()
    except PersistenceError as exc:
        print(f"[PERINGATAN] {exc.message}")
        print("Memakai data contoh sementara (berkas lama tidak ditimpa).")
        return build_seed_service()
    else:
        print("Data berhasil dimuat dari", DATA_FILE)
        return service


# ---------------------------------------------------------------------------
# Aksi menu
# ---------------------------------------------------------------------------
def show_summary(service: PortfolioService, session: Session) -> None:
    info = service.portfolio_summary(session.portfolio_id)
    print(f"\n=== {info['portfolio']} | Pemilik: {info['owner']} ===")
    print(f"Kas             : {format_idr(info['cash'])}")
    print(f"Nilai investasi : {format_idr(info['invested'])}")
    print(f"Nilai total     : {format_idr(info['total'])}")
    print(f"Yield tertimbang: {info['weighted_yield']:.2f}%")
    if not info["positions"]:
        print("(belum ada posisi aset)")
        return
    print("\nSimbol  Unit   Harga rata2   Harga pasar   Nilai pasar"
          "      G/L        Bobot  Yield  Risiko")
    for pos in info["positions"]:
        print(
            f"{pos['symbol']:<7} {pos['quantity']:<6g} "
            f"{format_idr(pos['average_cost']):>13} "
            f"{format_idr(pos['price']):>13} "
            f"{format_idr(pos['market_value']):>15} "
            f"{format_idr(pos['gain']):>12} "
            f"{pos['weight']:>6.2f}% {pos['yield']:>5.2f}% {pos['risk']}"
        )


def list_assets(service: PortfolioService, session: Session) -> None:
    print("\n=== Aset tersedia (urut yield tertinggi) ===")
    for asset in service.rank_assets_by_yield():
        print(
            f"{asset.symbol:<7} {asset.name:<26} "
            f"{format_idr(asset.current_price):>14}  "
            f"yield {asset.calculate_current_yield():>5.2f}%  "
            f"risiko {asset.get_risk_rating()}  [{type(asset).__name__}]"
        )


def _trade(service: PortfolioService, session: Session, kind: str) -> None:
    symbol = input("Simbol aset: ").strip()
    quantity = float(input("Jumlah unit: ").strip())
    pin = input("PIN portofolio: ").strip()
    result = service.process_transaction(
        kind, session.user_id, session.portfolio_id, symbol, quantity, pin
    )
    print(result.message)


def buy(service: PortfolioService, session: Session) -> None:
    _trade(service, session, "BUY")


def sell(service: PortfolioService, session: Session) -> None:
    _trade(service, session, "SELL")


def deposit(service: PortfolioService, session: Session) -> None:
    amount = float(input("Jumlah setoran (Rp): ").strip())
    pin = input("PIN portofolio: ").strip()
    balance = service.deposit_funds(
        session.user_id, session.portfolio_id, amount, pin
    )
    print(f"Setoran berhasil. Kas sekarang {format_idr(balance)}.")


def update_price(service: PortfolioService, session: Session) -> None:
    symbol = input("Simbol aset: ").strip()
    price = float(input("Harga pasar baru (Rp): ").strip())
    new_price = service.update_asset_price(symbol, price)
    print(f"Harga {symbol.upper()} kini {format_idr(new_price)}.")


def show_history(service: PortfolioService, session: Session) -> None:
    records = service.transactions_of(session.portfolio_id)
    print(f"\n=== Riwayat transaksi ({len(records)}) ===")
    for rec in records:
        print(f"{rec.timestamp}  {rec}  = {format_idr(rec.total_amount)}")


def project_growth(service: PortfolioService, session: Session) -> None:
    portfolio = service.get_portfolio(session.portfolio_id)
    years = float(input("Durasi proyeksi (tahun): ").strip())
    rate = float(input("Asumsi imbal hasil per tahun (%): ").strip())
    future = portfolio.project_value(years, rate)
    print(
        f"Nilai sekarang {format_idr(portfolio.total_value)} -> "
        f"{format_idr(future)} setelah {years:g} tahun @ {rate:g}% "
        "(majemuk bulanan)."
    )


def save_data(service: PortfolioService, session: Session) -> None:
    PortfolioRepository(DATA_FILE).save(service)
    print("Data tersimpan ke", DATA_FILE)


def export_csv(service: PortfolioService, session: Session) -> None:
    rows = [rec.to_csv_row() for rec in service.transactions]
    written = write_csv_rows(CSV_FILE, TransactionRecord.CSV_FIELDS, rows)
    restored = [
        TransactionRecord.from_csv_row(
            row, service.users, service.portfolios, service.assets
        )
        for row in read_csv_rows(CSV_FILE)
    ]
    print(
        f"{written} transaksi diekspor ke {CSV_FILE.name}; "
        f"{len(restored)} baris berhasil dibaca kembali via from_csv_row()."
    )


def run_exception_demo(service: PortfolioService, session: Session) -> None:
    """Simulasi penanganan eksepsi secara langsung (untuk presentasi)."""
    pin = input("Masukkan PIN portofolio aktif untuk demo: ").strip()
    other_user = next(
        (uid for uid in service.users if uid != session.user_id), "U999"
    )
    cases = [
        ("PIN salah", "BUY", session.user_id, "BBCA", 1, "000000"),
        ("Saldo tidak cukup", "BUY", session.user_id, "BBCA", 10**7, pin),
        ("Aset tidak ada", "BUY", session.user_id, "XXXX", 1, pin),
        ("Jumlah negatif", "BUY", session.user_id, "BBCA", -5, pin),
        ("Jual melebihi kepemilikan", "SELL", session.user_id, "BBCA",
         10**6, pin),
        ("Jual aset tak dimiliki", "SELL", session.user_id, "GOTO", 1, pin),
        ("Bukan pemilik portofolio", "BUY", other_user, "BBCA", 1, pin),
        ("Tipe transaksi salah", "HOLD", session.user_id, "BBCA", 1, pin),
    ]
    print("\n=== Demo penanganan eksepsi ===")
    for label, kind, uid, symbol, qty, pin_value in cases:
        result = service.process_transaction(
            kind, uid, session.portfolio_id, symbol, qty, pin_value
        )
        print(f"- {label:<28} -> {result.message}")

    portfolio = service.get_portfolio(session.portfolio_id)
    try:
        portfolio.change_pin(pin, "12")
    except InvestmentError as exc:
        print(f"- {'Format PIN baru salah':<28} -> {type(exc).__name__}: "
              f"{exc.message}")
    print("Aplikasi tetap berjalan: tidak ada crash.")
    print(f"Jumlah entri audit: {len(service.audit_log)}")


# ---------------------------------------------------------------------------
# Loop utama
# ---------------------------------------------------------------------------
MENU: dict[str, tuple[str, Callable[[PortfolioService, Session], None]]] = {
    "1": ("Ringkasan portofolio", show_summary),
    "2": ("Daftar aset & yield", list_assets),
    "3": ("Beli aset", buy),
    "4": ("Jual aset", sell),
    "5": ("Setor dana", deposit),
    "6": ("Perbarui harga aset", update_price),
    "7": ("Riwayat transaksi", show_history),
    "8": ("Proyeksi bunga majemuk", project_growth),
    "9": ("Simpan data (JSON)", save_data),
    "10": ("Ekspor transaksi (CSV)", export_csv),
    "11": ("Demo penanganan eksepsi", run_exception_demo),
}


def choose_session(service: PortfolioService) -> Session:
    print("\nPortofolio tersedia:")
    for portfolio in service.portfolios.values():
        owner = service.get_user(portfolio.owner_id)
        print(
            f"  {portfolio.portfolio_id} - {portfolio.name} "
            f"({owner.full_name})"
        )
    first_id = next(iter(service.portfolios))
    try:
        chosen = input(f"Pilih ID portofolio [{first_id}]: ").strip()
    except EOFError:
        chosen = ""
    portfolio = service.portfolios.get(chosen or first_id)
    if portfolio is None:
        print("ID tidak ditemukan, memakai portofolio pertama.")
        portfolio = service.get_portfolio(first_id)
    return Session(portfolio.owner_id, portfolio.portfolio_id)


def print_menu() -> None:
    print("\n--- MENU ---")
    for key, (label, _) in MENU.items():
        print(f"{key:>2}. {label}")
    print(" 0. Keluar")


def run() -> None:
    repository = PortfolioRepository(DATA_FILE)
    service = load_or_seed(repository)
    session = choose_session(service)
    try:
        while True:
            print_menu()
            try:
                choice = input("Pilih menu: ").strip()
            except EOFError:
                break
            if choice == "0":
                break
            entry = MENU.get(choice)
            if entry is None:
                print("Menu tidak dikenal.")
                continue
            try:
                entry[1](service, session)
            except InvalidPinError as exc:
                print(f"PIN tidak valid: {exc.message}")
            except InvestmentError as exc:
                print(f"Gagal: {exc.message}")
            except ValueError:
                print("Masukan angka tidak valid. Coba lagi.")
    finally:
        try:
            answer = input("\nSimpan perubahan sebelum keluar? (y/n): ")
        except EOFError:
            answer = "n"
        if answer.strip().lower() == "y":
            try:
                repository.save(service)
            except PersistenceError as exc:
                print(f"Gagal menyimpan: {exc.message}")
            else:
                print("Data tersimpan.")
        print("Terima kasih.")


if __name__ == "__main__":
    run()
