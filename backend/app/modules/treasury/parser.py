"""Treasury parser — OFX and CSV bank statement import.

Supports:
  - OFX 1.x (SGML format used by major Canadian banks: Desjardins, TD, RBC, BMO, CIBC)
  - CSV with flexible column detection
  - Returns normalized ParsedTransaction records + dedup hash
"""
import csv
import hashlib
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Iterator

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ParsedTransaction:
    """Normalized transaction from bank file import.

    Attributes:
        transaction_date: Date the transaction occurred.
        value_date: Settlement date (may differ from transaction date).
        amount: Positive amount (always positive, direction in transaction_type).
        transaction_type: "debit" or "credit".
        description: Bank-provided transaction description.
        reference: Bank reference ID (FITID in OFX, or row reference).
        bank_memo: Additional memo text.
        import_hash: SHA-256 dedup key for idempotent imports.
        raw_data: Original row/entry data for auditability.
    """
    transaction_date: date
    value_date: date | None
    amount: Decimal
    transaction_type: str  # "debit" | "credit"
    description: str
    reference: str | None
    bank_memo: str | None
    import_hash: str
    raw_data: dict = field(default_factory=dict)


# ── OFX Parser ────────────────────────────────────────────────────────────────

_OFX_DATE_RE = re.compile(r"(\d{8})")


def _parse_ofx_date(raw: str) -> date | None:
    """Parse OFX date format YYYYMMDD[HHMMSS[.xxx][TZD]].

    Args:
        raw: Raw OFX date string.

    Returns:
        Parsed date or None if unparseable.
    """
    m = _OFX_DATE_RE.match(raw.strip())
    if not m:
        return None
    s = m.group(1)
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def _extract_ofx_tag(block: str, tag: str) -> str | None:
    """Extract a single-line OFX SGML tag value.

    Args:
        block: Text block containing OFX tags.
        tag: Tag name without angle brackets.

    Returns:
        Tag value or None.
    """
    pattern = re.compile(rf"<{tag}>([^\n<]+)", re.IGNORECASE)
    m = pattern.search(block)
    return m.group(1).strip() if m else None


def parse_ofx(content: str) -> list[ParsedTransaction]:
    """Parse OFX 1.x SGML bank statement.

    Handles the common BANKTRANLIST/STMTTRN structure used by Canadian banks.

    Args:
        content: Full OFX file content as string.

    Returns:
        List of ParsedTransaction records.

    Raises:
        ValueError: If no STMTTRN blocks found (not a valid OFX file).
    """
    # Split into STMTTRN blocks
    blocks = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", content, re.DOTALL | re.IGNORECASE)
    if not blocks:
        raise ValueError("No STMTTRN blocks found — is this a valid OFX file?")

    transactions: list[ParsedTransaction] = []
    for block in blocks:
        trntype = _extract_ofx_tag(block, "TRNTYPE") or "DEBIT"
        dtposted = _extract_ofx_tag(block, "DTPOSTED") or ""
        dtavail = _extract_ofx_tag(block, "DTAVAIL")
        trnamt = _extract_ofx_tag(block, "TRNAMT") or "0"
        fitid = _extract_ofx_tag(block, "FITID")
        name = _extract_ofx_tag(block, "NAME") or ""
        memo = _extract_ofx_tag(block, "MEMO")

        txn_date = _parse_ofx_date(dtposted)
        if txn_date is None:
            logger.warning("Skipping OFX transaction: unparseable date %r", dtposted)
            continue

        value_date = _parse_ofx_date(dtavail) if dtavail else None

        try:
            raw_amount = Decimal(trnamt.replace(",", ""))
        except InvalidOperation:
            logger.warning("Skipping OFX transaction: unparseable amount %r", trnamt)
            continue

        # Normalize: amount always positive, direction in transaction_type
        if raw_amount < 0:
            amount = abs(raw_amount)
            txn_type = "debit"
        else:
            amount = raw_amount
            # OFX type codes: CREDIT, DEP, INT, DIV = credit; DEBIT, CHECK, ATM, POS = debit
            credit_types = {"CREDIT", "DEP", "INT", "DIV", "DIRECTDEP"}
            txn_type = "credit" if trntype.upper() in credit_types else "debit"

        raw_data = {
            "trntype": trntype,
            "dtposted": dtposted,
            "trnamt": trnamt,
            "fitid": fitid,
            "name": name,
            "memo": memo,
        }

        import_hash = _compute_hash(txn_date, amount, txn_type, fitid or name, name)

        transactions.append(ParsedTransaction(
            transaction_date=txn_date,
            value_date=value_date,
            amount=amount,
            transaction_type=txn_type,
            description=name,
            reference=fitid,
            bank_memo=memo,
            import_hash=import_hash,
            raw_data=raw_data,
        ))

    return transactions


# ── CSV Parser ────────────────────────────────────────────────────────────────

# Column name candidates for flexible detection
_DATE_COLS = {"date", "transaction date", "trans date", "date transaction", "posting date"}
_DESC_COLS = {"description", "memo", "narrative", "transaction", "details", "libellé"}
_AMOUNT_COLS = {"amount", "montant", "debit", "credit", "withdrawal", "deposit"}
_DEBIT_COLS = {"debit", "withdrawal", "retrait", "débit"}
_CREDIT_COLS = {"credit", "deposit", "dépôt", "crédit"}
_REF_COLS = {"reference", "ref", "transaction id", "fitid", "check number"}


def _detect_columns(header: list[str]) -> dict[str, int]:
    """Detect which CSV columns correspond to date, description, amount, etc.

    Args:
        header: List of header column names (lowercased).

    Returns:
        Mapping of field name to column index.

    Raises:
        ValueError: If required columns (date, description) cannot be detected.
    """
    mapping: dict[str, int] = {}
    lowered = [h.strip().lower() for h in header]

    for i, col in enumerate(lowered):
        if col in _DATE_COLS and "date" not in mapping:
            mapping["date"] = i
        if col in _DESC_COLS and "description" not in mapping:
            mapping["description"] = i
        if col in _AMOUNT_COLS and "amount" not in mapping:
            mapping["amount"] = i
        if col in _DEBIT_COLS and "debit" not in mapping:
            mapping["debit"] = i
        if col in _CREDIT_COLS and "credit" not in mapping:
            mapping["credit"] = i
        if col in _REF_COLS and "reference" not in mapping:
            mapping["reference"] = i

    missing = [f for f in ("date", "description") if f not in mapping]
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}. Headers found: {header}")

    return mapping


def _parse_csv_date(raw: str) -> date | None:
    """Parse common Canadian date formats from CSV.

    Tries: YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY, YYYYMMDD.

    Args:
        raw: Raw date string from CSV.

    Returns:
        Parsed date or None.
    """
    raw = raw.strip()
    formats = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y%m%d", "%d-%m-%Y", "%m-%d-%Y"]
    for fmt in formats:
        try:
            from datetime import datetime
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_csv(content: str) -> list[ParsedTransaction]:
    """Parse CSV bank statement with flexible column detection.

    Handles both single-amount-column and separate debit/credit column formats.

    Args:
        content: Full CSV file content as string.

    Returns:
        List of ParsedTransaction records.

    Raises:
        ValueError: If required columns cannot be detected.
    """
    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    if len(rows) < 2:
        raise ValueError("CSV has no data rows")

    header = rows[0]
    mapping = _detect_columns(header)

    transactions: list[ParsedTransaction] = []
    errors: list[str] = []

    for row_num, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue  # Skip blank rows

        try:
            txn_date = _parse_csv_date(row[mapping["date"]])
            if txn_date is None:
                errors.append(f"Row {row_num}: unparseable date '{row[mapping['date']]}'")
                continue

            description = row[mapping["description"]].strip()
            reference = row[mapping["reference"]].strip() if "reference" in mapping else None

            # Determine amount and direction
            if "debit" in mapping and "credit" in mapping:
                debit_raw = row[mapping["debit"]].strip().replace(",", "").replace("$", "")
                credit_raw = row[mapping["credit"]].strip().replace(",", "").replace("$", "")
                debit_val = Decimal(debit_raw) if debit_raw else Decimal("0")
                credit_val = Decimal(credit_raw) if credit_raw else Decimal("0")
                if debit_val > 0:
                    amount, txn_type = debit_val, "debit"
                elif credit_val > 0:
                    amount, txn_type = credit_val, "credit"
                else:
                    errors.append(f"Row {row_num}: both debit and credit are zero")
                    continue
            elif "amount" in mapping:
                raw_amount_str = row[mapping["amount"]].strip().replace(",", "").replace("$", "")
                raw_amount = Decimal(raw_amount_str)
                if raw_amount < 0:
                    amount, txn_type = abs(raw_amount), "debit"
                else:
                    amount, txn_type = raw_amount, "credit"
            else:
                errors.append(f"Row {row_num}: no amount column found")
                continue

            raw_data = dict(zip(header, row))
            import_hash = _compute_hash(txn_date, amount, txn_type, reference or description, description)

            transactions.append(ParsedTransaction(
                transaction_date=txn_date,
                value_date=None,
                amount=amount,
                transaction_type=txn_type,
                description=description,
                reference=reference or None,
                bank_memo=None,
                import_hash=import_hash,
                raw_data=raw_data,
            ))

        except (InvalidOperation, IndexError, KeyError) as exc:
            errors.append(f"Row {row_num}: {exc}")

    if errors:
        logger.warning("CSV parse completed with %d errors: %s", len(errors), errors)

    return transactions


# ── Shared ────────────────────────────────────────────────────────────────────

def _compute_hash(txn_date: date, amount: Decimal, txn_type: str, reference: str, description: str) -> str:
    """Compute a dedup hash for a transaction.

    Uses date + amount + type + reference/description to detect duplicates.

    Args:
        txn_date: Transaction date.
        amount: Transaction amount.
        txn_type: "debit" or "credit".
        reference: Primary identifier (FITID or reference).
        description: Fallback for hash uniqueness.

    Returns:
        Hex SHA-256 string.
    """
    raw = f"{txn_date.isoformat()}|{amount}|{txn_type}|{reference}|{description}"
    return hashlib.sha256(raw.encode()).hexdigest()


def detect_format(content: str) -> str:
    """Detect bank file format from content.

    Args:
        content: Raw file content.

    Returns:
        "ofx" or "csv".
    """
    stripped = content.strip()
    if re.search(r"<OFX>|OFXHEADER:|<STMTTRN>", stripped, re.IGNORECASE):
        return "ofx"
    return "csv"


def parse_bank_file(content: str) -> list[ParsedTransaction]:
    """Parse a bank file in OFX or CSV format.

    Args:
        content: Raw file content as string.

    Returns:
        List of normalized ParsedTransaction records.
    """
    fmt = detect_format(content)
    if fmt == "ofx":
        return parse_ofx(content)
    return parse_csv(content)
