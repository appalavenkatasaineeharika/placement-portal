"""Reference data needed before the portal can be used.

Nothing here is fake activity: no students, jobs, companies or statistics are
created. Departments and the academic year are editable starting points; the
administrator can rename, add or deactivate them from the dashboard.
"""
from datetime import date

from app.extensions import db
from app.models import AcademicYear, Department, SiteSetting
from app.utils.settings import DEFAULT_SETTINGS

DEFAULT_DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("IT", "Information Technology"),
    ("ECE", "Electronics and Communication Engineering"),
    ("EEE", "Electrical and Electronics Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("CIVIL", "Civil Engineering"),
]


def current_academic_year_bounds(today=None):
    today = today or date.today()
    start = today.year if today.month >= 6 else today.year - 1
    return start, start + 1


def seed_reference_data() -> dict:
    """Insert missing reference rows only; existing rows are never overwritten."""
    added = {"departments": 0, "academic_years": 0, "settings": 0}

    if Department.query.count() == 0:
        for code, name in DEFAULT_DEPARTMENTS:
            db.session.add(Department(code=code, name=name))
            added["departments"] += 1

    if AcademicYear.query.count() == 0:
        start, end = current_academic_year_bounds()
        db.session.add(
            AcademicYear(label=f"{start}-{str(end)[-2:]}", start_year=start, end_year=end, is_current=True)
        )
        added["academic_years"] += 1

    for key, value in DEFAULT_SETTINGS.items():
        if db.session.get(SiteSetting, key) is None:
            db.session.add(SiteSetting(key=key, value=value))
            added["settings"] += 1

    # Phase 1 stored "Nellore, Andhra Pradesh" in the city field; keep only the city there now.
    city = db.session.get(SiteSetting, "institution_city")
    state = db.session.get(SiteSetting, "institution_state")
    if city and state and city.value and state.value and city.value.endswith(", " + state.value):
        city.value = city.value[: -(len(state.value) + 2)].strip()

    db.session.commit()
    return added
