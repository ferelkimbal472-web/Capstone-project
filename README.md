# Capstone PBO (CSP2171) - Opsi E: Personal Finance & Investment Portfolio

Python 3.12, tanpa library eksternal.

    python main.py

PIN contoh: P001 = 1234, P002 = 4321.
Data tersimpan di `data/app_data.json` (dibuat otomatis jika belum ada).

| Komponen | Lokasi |
|---|---|
| Abstraksi `InvestmentAsset(ABC)` + `@abstractmethod` | `models/base.py` |
| Pewarisan + `super().__init__()` (multilevel) | `models/domain.py` (StockAsset, BondAsset, BlueChipStockAsset) |
| Composition (`InvestmentPortfolio` membuat `AssetAllocation`) | `models/domain.py` |
| Aggregation (`TransactionRecord` menerima User, Portfolio, Asset) | `models/domain.py` |
| Enkapsulasi `__total_value`, `__security_pin` + getter/setter | `InvestmentPortfolio` |
| `@classmethod` `from_csv_row()` (+ `from_dict()`) | `TransactionRecord`, `InvestmentAsset` |
| `@staticmethod` `calculate_compound_interest()` | `InvestmentPortfolio` |
| Custom exception bertingkat | `exceptions/custom_exceptions.py` |
| try-except-else-finally | `PortfolioService.process_transaction`, `main.py` |
| Persistensi JSON/CSV (`pathlib`, `json`, `csv`) | `storage/persistence.py` |
