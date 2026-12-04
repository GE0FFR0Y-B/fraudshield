from app.core.errors import AppError
from app.services import importer
import pytest
from tests.conftest import make_csv


def parse(db, rows):
    return importer.parse_csv(make_csv(rows).decode(), db)


def test_valid_and_invalid_rows(db):
    res = parse(db, [
        "OK-1,ACC-1,2026-10-01T10:00:00Z,100.50,XOF,web,retail,BJ,D1,",
        "BAD-NEG,ACC-1,2026-10-01T10:00:00Z,-5,XOF,web,,,,",           # RG-02
        "BAD-DATE,ACC-1,not-a-date,10,XOF,web,,,,",
        "BAD-CH,ACC-1,2026-10-01T10:00:00Z,10,XOF,,,,,",
        "BAD-CUR,ACC-1,2026-10-01T10:00:00Z,10,XO,web,,,,",
        "OK-1,ACC-1,2026-10-01T10:00:00Z,10,XOF,web,,,,",              # RG-01 doublon dans le fichier
    ])
    assert len(res.valid) == 1 and res.rejected_rows == 5
    codes = {e["code"] for e in res.errors}
    assert {"amount_not_positive", "invalid_date", "required", "invalid_currency", "duplicate_in_file"} <= codes
    assert all(e["row"] >= 2 for e in res.errors)


def test_missing_columns_and_binary_rejected(db):
    with pytest.raises(AppError) as e:
        importer.parse_csv("a,b\n1,2\n", db)
    assert e.value.code == "missing_columns"
    with pytest.raises(AppError) as e:
        importer.check_file(b"PK\x03\x04 fake zip")
    assert e.value.code == "file_not_csv"
    with pytest.raises(AppError):
        importer.check_file(b"")


def test_future_date_and_semicolon_delimiter(db):
    txt = "transaction_id;transaction_timestamp;amount;currency;channel\nF1;2999-01-01T00:00:00Z;10;XOF;web\nS1;2026-10-01 10:00:00;1 250,50;XOF;mobile\n"
    res = importer.parse_csv(txt, db)
    assert [e["code"] for e in res.errors] == ["future_date"]
    assert float(res.valid[0]["amount"]) == 1250.50
