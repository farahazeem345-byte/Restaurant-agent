"""CSV storage shared by all services."""
import csv
import secrets
import threading
from pathlib import Path

SCHEMAS = {
    "orders": ["order_id", "name", "email", "address", "items", "quantity",
               "total", "status", "created_at"],
    "reservations": ["reservation_id", "name", "email", "date", "start_time",
                     "party_size", "table_no", "status"],
    "complaints": ["complaint_id", "order_id", "description", "status", "created_at"],
}


class StorageError(RuntimeError):
    pass


def _safe_cell(value) -> str:
    """Stop spreadsheet programs from running customer text as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


class CsvStore:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)
        # Guards "check then write" sequences within one app process.
        self.lock = threading.RLock()
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            for table, fields in SCHEMAS.items():
                path = self._path(table)
                if not path.exists() or path.stat().st_size == 0:
                    with path.open("w", newline="", encoding="utf-8") as handle:
                        csv.writer(handle).writerow(fields)
        except OSError as error:
            raise StorageError("The record files could not be created.") from error

    def _path(self, table: str) -> Path:
        return self.directory / f"{table}.csv"

    def read(self, table: str) -> list[dict[str, str]]:
        try:
            with self._path(table).open(newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        except OSError as error:
            raise StorageError("Records are unavailable. Please try again.") from error

    def append(self, table: str, row: dict) -> None:
        try:
            with self.lock, self._path(table).open("a", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=SCHEMAS[table])
                writer.writerow({key: _safe_cell(value) for key, value in row.items()})
        except OSError as error:
            raise StorageError(
                "Your request could not be saved. Close the CSV file if it is open "
                "in Excel and try again."
            ) from error

    def new_id(self, table: str, prefix: str) -> str:
        """Random (not guessable) ID that is unique within the table."""
        used = {row[SCHEMAS[table][0]] for row in self.read(table)}
        while (candidate := f"{prefix}-{secrets.token_hex(4).upper()}") in used:
            pass
        return candidate
