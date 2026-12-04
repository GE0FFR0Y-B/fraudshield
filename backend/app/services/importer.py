"""Import CSV : contrôle du fichier, validation ligne par ligne, détection des doublons, persistance."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, utcnow
from app.core.errors import AppError
from app.models import ImportBatch, Transaction, User
from app.services import audit, scoring
from app.services import settings_service as cfg_svc

REQUIRED_COLUMNS = ["transaction_id", "transaction_timestamp", "amount", "currency", "channel"]
KNOWN_COLUMNS = REQUIRED_COLUMNS + ["account_ref", "merchant_category", "country_code", "device_ref", "label_fraud"]
CHANNELS = {"web", "mobile", "pos", "atm", "transfer", "api"}
CHANNEL_ALIASES = {"point_of_sale": "pos", "tpe": "pos", "app": "mobile", "virement": "transfer"}
CURRENCIES = set("""XOF XAF EUR USD GBP CHF CAD NGN GHS MAD DZD TND EGP ZAR KES UGX TZS RWF GNF CDF MRU XPF JPY CNY INR AED SAR
BRL MXN AUD NZD SEK NOK DKK PLN CZK TRY RUB LRD SLL GMD CVE ETB MGA MUR""".split())
ID_RE = re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")
MAGIC_BINARY = (b"PK\x03\x04", b"%PDF", b"\x89PNG", b"\xff\xd8\xff", b"MZ", b"\x7fELF", b"GIF8", b"\xd0\xcf\x11\xe0")
MAX_STORED_ERRORS = 1000


@dataclass
class ParseResult:
    headers: list[str]
    total_rows: int = 0
    valid: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    rejected_rows: int = 0
    preview: list[dict] = field(default_factory=list)


def check_file(raw: bytes) -> str:
    """Contrôle la taille et le type RÉEL du fichier (jamais exécuté), retourne le texte décodé."""
    s = get_settings()
    if len(raw) == 0:
        raise AppError(422, "file_empty")
    if len(raw) > s.max_upload_mb * 1024 * 1024:
        raise AppError(413, "file_too_large", max_mb=s.max_upload_mb)
    if raw.startswith(MAGIC_BINARY) or b"\x00" in raw[:4096]:
        raise AppError(422, "file_not_csv")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError(422, "file_encoding")


def _parse_ts(v: str) -> datetime:
    v = v.strip()
    if v.endswith(("Z", "z")):
        v = v[:-1] + "+00:00"
    dt = datetime.fromisoformat(v.replace(" ", "T", 1) if " " in v and "T" not in v else v)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _parse_amount(v: str) -> Decimal:
    v = v.strip().replace(" ", "").replace("\u202f", "")
    if "," in v and "." not in v:
        v = v.replace(",", ".")
    d = Decimal(v)
    if not d.is_finite() or abs(d) >= Decimal("1e13"):
        raise InvalidOperation
    return d.quantize(Decimal("0.01"))


def _parse_bool(v: str):
    v = v.strip().lower()
    if v == "":
        return None
    if v in ("1", "true", "yes", "oui", "y", "o"):
        return True
    if v in ("0", "false", "no", "non", "n"):
        return False
    raise ValueError


def validate_row(row: dict, allow_negative: bool, now: datetime) -> tuple[dict | None, list[dict]]:
    errs: list[dict] = []

    def err(field_: str, code: str):
        errs.append({"field": field_, "code": code, "value": str(row.get(field_, ""))[:60]})

    g = lambda k: (row.get(k) or "").strip()  # noqa: E731
    out: dict = {}
    # transaction_id
    tid = g("transaction_id")
    if not tid:
        err("transaction_id", "required")
    elif not ID_RE.match(tid):
        err("transaction_id", "invalid_id")
    out["external_id"] = tid
    # timestamp
    try:
        ts = _parse_ts(g("transaction_timestamp")) if g("transaction_timestamp") else None
        if ts is None:
            err("transaction_timestamp", "required")
        elif ts > now + timedelta(days=1):
            err("transaction_timestamp", "future_date")
        elif ts.year < 2000:
            err("transaction_timestamp", "invalid_date")
        out["occurred_at"] = ts
    except ValueError:
        err("transaction_timestamp", "invalid_date")
    # amount (RG-02)
    try:
        if not g("amount"):
            err("amount", "required")
        else:
            amt = _parse_amount(g("amount"))
            if amt <= 0 and not (allow_negative and amt != 0):
                err("amount", "amount_not_positive")
            out["amount"] = amt
    except (InvalidOperation, ValueError):
        err("amount", "invalid_amount")
    # currency
    cur = g("currency").upper()
    if not cur:
        err("currency", "required")
    elif not re.fullmatch(r"[A-Z]{3}", cur):
        err("currency", "invalid_currency")
    elif cur not in CURRENCIES:
        err("currency", "unknown_currency")
    out["currency"] = cur
    # channel
    ch = g("channel").lower().replace(" ", "_")
    ch = CHANNEL_ALIASES.get(ch, ch)
    if not ch:
        err("channel", "required")
    elif ch not in CHANNELS:
        err("channel", "invalid_channel")
    out["channel"] = ch
    # optionnels
    acc = g("account_ref")
    if acc and not ID_RE.match(acc):
        err("account_ref", "invalid_id")
    out["account_ref"] = acc or None
    dev = g("device_ref")
    if dev and not ID_RE.match(dev):
        err("device_ref", "invalid_id")
    out["device_ref"] = dev or None
    out["merchant_category"] = (g("merchant_category").lower()[:64] or None)
    cc = g("country_code").upper()
    if cc and not re.fullmatch(r"[A-Z]{2}", cc):
        err("country_code", "invalid_country")
    out["country_code"] = cc or None
    try:
        out["label_fraud"] = _parse_bool(g("label_fraud"))
    except ValueError:
        err("label_fraud", "invalid_label")
    extra = {k: v for k, v in row.items() if k and k not in KNOWN_COLUMNS and v}
    out["data_json"] = {k: str(v)[:200] for k, v in list(extra.items())[:20]}
    return (None, errs) if errs else (out, [])


def parse_csv(text: str, db: Session, max_errors: int = MAX_STORED_ERRORS) -> ParseResult:
    s = get_settings()
    sample = text[:4096]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delim = ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    reader.fieldnames = headers
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise AppError(422, "missing_columns", columns=missing)
    cfg = cfg_svc.get_all(db)
    now = utcnow()
    res = ParseResult(headers=headers)
    seen: set[str] = set()
    pending: list[tuple[int, dict]] = []
    for line_no, row in enumerate(reader, start=2):
        res.total_rows += 1
        if res.total_rows > s.max_import_rows:
            raise AppError(422, "too_many_rows", max_rows=s.max_import_rows)
        if len(res.preview) < 10:
            res.preview.append({k: (v or "")[:80] for k, v in row.items() if k})
        clean, errs = validate_row(row, cfg["allow_negative_amounts"], now)
        if not errs and clean["external_id"] in seen:  # doublon dans le fichier
            errs = [{"field": "transaction_id", "code": "duplicate_in_file", "value": clean["external_id"][:60]}]
        if errs:
            res.rejected_rows += 1
            if len(res.errors) < max_errors:
                res.errors += [{"row": line_no, **e} for e in errs]
            continue
        seen.add(clean["external_id"])
        pending.append((line_no, clean))
    # doublons vis-à-vis de la base (RG-01)
    ids = [c["external_id"] for _, c in pending]
    existing: set[str] = set()
    for i in range(0, len(ids), 500):
        existing.update(db.execute(select(Transaction.external_id).where(Transaction.external_id.in_(ids[i:i + 500]))).scalars())
    for line_no, clean in pending:
        if clean["external_id"] in existing:
            res.rejected_rows += 1
            if len(res.errors) < max_errors:
                res.errors.append({"row": line_no, "field": "transaction_id", "code": "duplicate_in_db", "value": clean["external_id"][:60]})
        else:
            res.valid.append(clean)
    res.errors.sort(key=lambda e: e["row"])
    return res


def preview(db: Session, raw: bytes) -> dict:
    text = check_file(raw)
    res = parse_csv(text, db)
    return {"headers": res.headers, "total_rows": res.total_rows, "valid_rows": len(res.valid),
            "rejected_rows": res.rejected_rows, "preview": res.preview, "errors": res.errors[:100]}


def create_import(db: Session, user: User, filename: str, raw: bytes, ip: str | None = None) -> tuple[ImportBatch, bool]:
    """Valide + enregistre le lot. Retourne (lot, scoring_différé)."""
    text = check_file(raw)
    res = parse_csv(text, db)
    safe_name = re.sub(r"[^A-Za-z0-9._\- ]", "_", filename or "import.csv")[:200]
    batch = ImportBatch(filename=safe_name, file_sha256=hashlib.sha256(raw).hexdigest(), imported_by=user.id,
                        status="processing", total_rows=res.total_rows, accepted_rows=len(res.valid),
                        rejected_rows=res.rejected_rows, errors_json=res.errors)
    db.add(batch)
    db.flush()
    txs = [Transaction(import_id=batch.id, **row) for row in res.valid]
    db.add_all(txs)
    db.flush()
    audit.record(db, user, "import.create", "import", batch.id,
                 {"filename": safe_name, "total": res.total_rows, "accepted": len(txs), "rejected": res.rejected_rows,
                  "sha256": batch.file_sha256[:16]}, ip)
    deferred = len(txs) > get_settings().async_import_threshold
    if not deferred:
        score_batch(db, batch)
    return batch, deferred


def score_batch(db: Session, batch: ImportBatch) -> None:
    txs = db.execute(select(Transaction).where(Transaction.import_id == batch.id).order_by(Transaction.occurred_at, Transaction.id)).scalars().all()
    try:
        summary = scoring.score_transactions(db, list(txs))
        batch.scored_rows, batch.alerts_created = summary.scored, summary.alerts_created
        batch.status = "completed_with_errors" if batch.rejected_rows else "completed"
    except Exception:
        batch.status = "failed"
        raise
    finally:
        batch.completed_at = utcnow()
        db.flush()


def score_batch_background(batch_id: int) -> None:
    """Exécuté après la réponse HTTP pour les gros lots (session dédiée)."""
    db = SessionLocal()
    try:
        batch = db.get(ImportBatch, batch_id)
        if batch is not None:
            try:
                score_batch(db, batch)
            except Exception:
                db.rollback()
                batch = db.get(ImportBatch, batch_id)
                batch.status = "failed"
            audit.record(db, None, "import.scored", "import", batch_id, {"status": batch.status, "alerts": batch.alerts_created})
            db.commit()
    finally:
        db.close()
