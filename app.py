import pandas as pd
import streamlit as st
import sqlite3
from contextlib import closing

from storage import FIELDS, REFERENCES, connect, initialize, insert

st.set_page_config(page_title="Miami University | Off-Campus Housing", page_icon="🏠", layout="wide")
st.title("Miami University | Off-Campus Housing Management")
st.caption("ISA 345 • Group 3 • Educational prototype — not an official Miami University service")

try:
    initialize()
    with closing(connect()) as db:
        tables = {name: pd.read_sql_query(f"SELECT * FROM {name}", db) for name in FIELDS}
except (OSError, sqlite3.Error, pd.errors.DatabaseError) as exc:
    st.error(f"Could not load the local housing data: {exc}")
    st.stop()

st.sidebar.caption("Local demo · Changes are saved in housing.db")

RECORD_TYPES = {
    "Student": "STUDENT", "Property": "PROPERTY", "Academic term": "ACADEMICTERM",
    "Staff member": "STAFF", "Unit": "UNIT", "Lease": "LEASE",
    "Lease tenant": "LEASETENANTS", "Maintenance request": "MAINTENANCEREQUEST",
}
REFERENCE_LABELS = {
    "PROPERTY": ("PropertyName",), "UNIT": ("UnitNumber",),
    "ACADEMICTERM": ("StartDate", "EndDate"),
    "STUDENT": ("StudentFirstName", "StudentLastName"),
    "STAFF": ("StaffFirstName", "StaffLastName"), "LEASE": ("LeaseStartDate",),
}
OPTIONAL = {"Email", "PhoneNumber", "DateCompleted", "StaffID"}


def add_record():
    label = st.selectbox("Record type", list(RECORD_TYPES))
    table = RECORD_TYPES[label]
    fields = FIELDS[table]
    references = REFERENCES.get(table, {})
    key = next(iter(fields)) if table != "LEASETENANTS" else None
    with st.form(f"add_{table}", clear_on_submit=False):
        entries = {}
        for field, kind in fields.items():
            if field == key:
                continue
            if field in references:
                target = references[field]
                options = {"Unassigned": None} if field in OPTIONAL else {}
                for row in tables[target].to_dict("records"):
                    identifier = row[field]
                    name = " · ".join(str(row[col]) for col in REFERENCE_LABELS[target])
                    options[f"{name} (ID {identifier})"] = int(identifier)
                selected = st.selectbox(field, list(options), index=None if field not in OPTIONAL else 0)
                entries[field] = options.get(selected)
            elif field == "RequestStatus":
                entries[field] = st.selectbox(field, ["Open", "In Progress", "Completed"])
            elif "Date" in field:
                value = st.date_input(field, value=None, format="YYYY-MM-DD")
                entries[field] = value.isoformat() if value else None
            elif kind in {"int", "real"}:
                entries[field] = st.number_input(
                    field, min_value=0 if kind == "int" else 0.0, value=None
                )
            else:
                entries[field] = st.text_input(field).strip() or None
        submitted = st.form_submit_button("Save record")
    if not submitted:
        return
    missing = [field for field, value in entries.items() if value is None and field not in OPTIONAL]
    if missing:
        st.error("Fill in: " + ", ".join(missing))
        return
    for start, end in [("StartDate", "EndDate"), ("LeaseStartDate", "LeaseEndDate"),
                       ("DateReported", "DateCompleted")]:
        if entries.get(end) and entries.get(start) and entries[end] < entries[start]:
            st.error(f"{end} must be on or after {start}.")
            return
    try:
        with closing(connect()) as db, db:
            insert(db, table, entries)
    except sqlite3.IntegrityError:
        st.error("This assignment already exists or a linked record could not be found.")
    except sqlite3.Error as exc:
        st.error(f"Could not save the record: {exc}")
    else:
        st.session_state["saved_record"] = label
        st.rerun()

# Combine connected tables to make housing information easier to understand.
properties = tables["PROPERTY"]
units = tables["UNIT"].merge(properties, on="PropertyID", how="left")
students = tables["STUDENT"]
leases = tables["LEASE"].merge(units, on="UnitID", how="left")
lease_tenants = tables["LEASETENANTS"].merge(students, on="StudentID", how="left")
lease_tenants = lease_tenants.merge(leases, on="LeaseID", how="left")
lease_tenants["Student"] = lease_tenants["StudentFirstName"].fillna("") + " " + lease_tenants["StudentLastName"].fillna("")
staff = tables["STAFF"]
staff["StaffName"] = staff["StaffFirstName"].fillna("") + " " + staff["StaffLastName"].fillna("")
requests = tables["MAINTENANCEREQUEST"].merge(units, on="UnitID", how="left")
requests = requests.merge(staff[["StaffID", "StaffName"]], on="StaffID", how="left")
requests["AssignedStaff"] = requests["StaffName"].fillna("Unassigned")

# Show at-a-glance statistics for housing staff.
open_requests = requests[requests["RequestStatus"].astype(str).str.upper().ne("COMPLETED")]
a, b, c, d = st.columns(4)
a.metric("Properties", len(properties))
b.metric("Units", len(units))
c.metric("Leases", len(tables["LEASE"]))
d.metric("Unresolved repairs", len(open_requests))

page = st.sidebar.radio("Go to", ["Properties & Units", "Students", "Leases & Roommates", "Maintenance", "Staff", "Add Record"])

if saved := st.session_state.pop("saved_record", None):
    st.success(f"{saved} saved locally.")

if page == "Properties & Units":
    st.subheader("Browse off-campus properties")
    choice = st.selectbox("Property", ["All properties"] + sorted(properties["PropertyName"].dropna().tolist()))
    shown = units if choice == "All properties" else units[units["PropertyName"] == choice]
    st.dataframe(shown[["PropertyName", "StreetAddress", "UnitNumber", "BedroomCount", "BathroomCount", "MaxOccupancy"]], hide_index=True, use_container_width=True)

elif page == "Students":
    st.subheader("Student directory")
    search = st.text_input("Search student name")
    shown = students.copy()
    full_names = shown["StudentFirstName"].astype(str) + " " + shown["StudentLastName"].astype(str)
    if search:
        shown = shown[full_names.str.contains(search, case=False, regex=False)]
    st.dataframe(shown[["StudentID", "StudentFirstName", "StudentLastName", "GraduationYear"]], hide_index=True, use_container_width=True)

elif page == "Leases & Roommates":
    st.subheader("Lease assignments and roommates")
    choice = st.selectbox("Property", ["All properties"] + sorted(properties["PropertyName"].dropna().tolist()))
    shown = lease_tenants if choice == "All properties" else lease_tenants[lease_tenants["PropertyName"] == choice]
    st.dataframe(shown[["PropertyName", "UnitNumber", "LeaseID", "Student", "MonthlyRent", "LeaseStartDate", "LeaseEndDate"]], hide_index=True, use_container_width=True)
    st.caption("MonthlyRent is recorded for the whole lease, not separately for each roommate.")
    counts = tables["LEASETENANTS"].groupby("LeaseID").size().reset_index(name="StudentsOnLease")
    st.subheader("Student count per lease")
    st.dataframe(counts, hide_index=True, use_container_width=True)

elif page == "Maintenance":
    st.subheader("Maintenance request tracker")
    status = st.selectbox("Status", ["All", "Open", "In Progress", "Completed", "Not Completed"])
    shown = requests.copy()
    if status == "Not Completed":
        shown = shown[shown["RequestStatus"].astype(str).str.upper() != "COMPLETED"]
    elif status != "All":
        shown = shown[shown["RequestStatus"].astype(str).str.upper() == status.upper()]
    property_choice = st.selectbox("Property", ["All properties"] + sorted(properties["PropertyName"].dropna().tolist()))
    if property_choice != "All properties":
        shown = shown[shown["PropertyName"] == property_choice]
    st.dataframe(shown[["RequestID", "PropertyName", "UnitNumber", "IssueDescription", "Priority", "RequestStatus", "AssignedStaff", "DateReported", "DateCompleted"]], hide_index=True, use_container_width=True)

elif page == "Add Record":
    st.subheader("Add a housing record")
    add_record()

else:
    st.subheader("Staff directory")
    st.dataframe(staff[["StaffID", "StaffName", "JobTitle"]], hide_index=True, use_container_width=True)
