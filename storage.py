"""Local SQLite storage for the housing demo."""
import csv
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "housing.db"

# The first field is the primary key, except that lease tenants use a pair.
SCHEMA = {
    "STUDENT": "StudentID:int StudentFirstName StudentLastName Email PhoneNumber GraduationYear:int",
    "PROPERTY": "PropertyID:int PropertyName StreetAddress City State ZipCode",
    "ACADEMICTERM": "TermID:int StartDate EndDate",
    "STAFF": "StaffID:int StaffFirstName StaffLastName JobTitle Email PhoneNumber",
    "UNIT": "UnitID:int UnitNumber BedroomCount:int BathroomCount:real MaxOccupancy:int PropertyID:int",
    "LEASE": "LeaseID:int LeaseStartDate LeaseEndDate MonthlyRent:real SecurityDeposit:real UnitID:int TermID:int",
    "LEASETENANTS": "LeaseID:int StudentID:int DateSigned OccupancySigned:int MaxTenants:int",
    "MAINTENANCEREQUEST": "RequestID:int IssueDescription DateReported Priority RequestStatus DateCompleted UnitID:int StaffID:int",
}
FIELDS = {
    table: dict(field.split(":") if ":" in field else (field, "text") for field in fields.split())
    for table, fields in SCHEMA.items()
}
REFERENCES = {
    "UNIT": {"PropertyID": "PROPERTY"},
    "LEASE": {"UnitID": "UNIT", "TermID": "ACADEMICTERM"},
    "LEASETENANTS": {"LeaseID": "LEASE", "StudentID": "STUDENT"},
    "MAINTENANCEREQUEST": {"UnitID": "UNIT", "StaffID": "STAFF"},
}


def connect():
    db = sqlite3.connect(DB)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def insert(db, table, values):
    fields = FIELDS[table]
    placeholders = ", ".join("?" for _ in fields)
    db.execute(
        f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({placeholders})",
        [values.get(field) for field in fields],
    )


def initialize():
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0]:
            return
        for table, fields in FIELDS.items():
            primary = ("LeaseID", "StudentID") if table == "LEASETENANTS" else (next(iter(fields)),)
            columns = [f"{field} {kind.upper()}" for field, kind in fields.items()]
            if len(primary) == 1:
                columns[0] = f"{primary[0]} INTEGER PRIMARY KEY"
            else:
                columns.append(f"PRIMARY KEY ({', '.join(primary)})")
            for field, target in REFERENCES.get(table, {}).items():
                columns.append(f"FOREIGN KEY ({field}) REFERENCES {target} ({field})")
            db.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
            with (ROOT / "data" / f"{table}.csv").open(encoding="utf-8-sig", newline="") as source:
                for row in csv.DictReader(source):
                    insert(db, table, {
                        field: None if row[field].strip().upper() in {"", "NULL"} else row[field]
                        for field in fields
                    })
        db.execute("PRAGMA user_version = 1")
