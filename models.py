"""Database models for the Smart Placement Cell Portal.

Schema overview (the same schema is used by every later phase):

  users ──┬── student_profiles ──┬── student_skills ── skills
          │                      ├── certifications, internships
          │                      ├── projects
          │                      ├── resumes
          │                      └── applications ──┬── interviews
          ├── recruiter_profiles ── companies        └── placement_results
          ├── notifications                 │
          └── activity_logs                 └── jobs ──┬── job_eligibility ── departments
                                                       ├── job_skills ── skills
  departments, academic_years, placement_drives,       └── placement_drives
  announcements, site_settings

Phase 6 (AI) tables: ai_usage_logs, resume_analyses, skill_gap_analyses, job_recommendations,
ai_conversations ── ai_conversation_messages, practice_question_sets ── practice_answers,
mock_interview_sessions ── mock_interview_questions ── mock_interview_feedback,
placement_readiness_assessments
"""
from datetime import datetime, timezone

from flask import session
from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow():
    """Naive UTC timestamp (SQLite does not store time zones)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
class Role:
    STUDENT = "student"
    PLACEMENT_OFFICER = "placement_officer"
    ADMIN = "admin"
    RECRUITER = "recruiter"
    ALL = (STUDENT, PLACEMENT_OFFICER, ADMIN, RECRUITER)


class ApplicationStatus:
    APPLIED = "applied"
    UNDER_REVIEW = "under_review"
    SHORTLISTED = "shortlisted"
    ASSESSMENT_SCHEDULED = "assessment_scheduled"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    SELECTED = "selected"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    ALL = (APPLIED, UNDER_REVIEW, SHORTLISTED, ASSESSMENT_SCHEDULED, INTERVIEW_SCHEDULED, SELECTED, REJECTED, WITHDRAWN)
    # Steps shown in the progress indicator (rejected / withdrawn are terminal side-branches).
    PIPELINE = (APPLIED, UNDER_REVIEW, SHORTLISTED, ASSESSMENT_SCHEDULED, INTERVIEW_SCHEDULED, SELECTED)
    SHORTLIST_STAGE = (SHORTLISTED, ASSESSMENT_SCHEDULED, INTERVIEW_SCHEDULED)
    LABELS = {
        APPLIED: "Applied", UNDER_REVIEW: "Under review", SHORTLISTED: "Shortlisted",
        ASSESSMENT_SCHEDULED: "Assessment scheduled", INTERVIEW_SCHEDULED: "Interview scheduled",
        SELECTED: "Selected", REJECTED: "Rejected", WITHDRAWN: "Withdrawn",
    }


class JobStatus:
    DRAFT = "draft"
    OPEN = "open"
    CLOSED = "closed"
    ALL = (DRAFT, OPEN, CLOSED)


JOB_CATEGORIES = [
    "Software Development", "Web Development", "Data Science", "Artificial Intelligence", "Machine Learning",
    "Cloud Computing", "Cybersecurity", "Networking", "Core Engineering", "Business and Management",
]
EMPLOYMENT_TYPES = [
    ("full_time", "Full-time"), ("internship", "Internship"),
    ("internship_ppo", "Internship with placement"), ("part_time", "Part-time"),
]
WORK_MODES = [("onsite", "On-site"), ("remote", "Remote"), ("hybrid", "Hybrid")]


class SkillCategory:
    TECHNICAL = "technical"
    SOFT = "soft"
    ALL = (TECHNICAL, SOFT)


# ---------------------------------------------------------------------------
# Association tables
# ---------------------------------------------------------------------------
job_eligibility = db.Table(
    "job_eligibility",
    db.Column("job_id", db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
    db.Column("department_id", db.Integer, db.ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True),
)

job_skills = db.Table(
    "job_skills",
    db.Column("job_id", db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
    db.Column("skill_id", db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True),
)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20))
    role = db.Column(db.String(30), nullable=False, index=True)
    active = db.Column(db.Boolean, nullable=False, default=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    failed_login_count = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    # Phase 5: a "super administrator" is an admin with this flag. Bumping session_epoch
    # signs the user out everywhere; must_change_password forces a new password at next login.
    is_super_admin = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    must_change_password = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    session_epoch = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    last_login_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    student_profile = db.relationship(
        "StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan",
        foreign_keys="StudentProfile.user_id",
    )
    recruiter_profile = db.relationship(
        "RecruiterProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan", order_by="Notification.created_at.desc()"
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('student','placement_officer','admin','recruiter')", name="role_valid"
        ),
    )

    # Flask-Login uses `is_active`; the column is called `active`.
    @property
    def is_active(self):
        return bool(self.active)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def has_role(self, *roles: str) -> bool:
        return self.role in roles

    @property
    def is_admin(self):
        return self.role == Role.ADMIN

    @property
    def is_super(self):
        return self.role == Role.ADMIN and bool(self.is_super_admin)

    @property
    def role_label(self):
        if self.is_super:
            return "Super administrator"
        return {Role.ADMIN: "College administrator", Role.PLACEMENT_OFFICER: "Placement officer",
                Role.RECRUITER: "Recruiter", Role.STUDENT: "Student"}.get(self.role, self.role)

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))
    # A deactivated account is logged out on its very next request.
    if user is None or not user.active:
        return None
    # "Revoke sessions" bumps the epoch; sessions created before that stop working.
    if (session.get("epoch") or 0) != (user.session_epoch or 0):
        return None
    return user


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), nullable=False, unique=True)
    name = db.Column(db.String(150), nullable=False, unique=True)
    active = db.Column(db.Boolean, nullable=False, default=True)
    head_name = db.Column(db.String(150))

    def __repr__(self):
        return f"<Department {self.code}>"


class AcademicYear(db.Model):
    __tablename__ = "academic_years"

    id = db.Column(db.Integer, primary_key=True)
    label = db.Column(db.String(20), nullable=False, unique=True)  # e.g. "2026-27"
    start_year = db.Column(db.Integer, nullable=False)
    end_year = db.Column(db.Integer, nullable=False)
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    archived = db.Column(db.Boolean, nullable=False, default=False, server_default="0")

    # The database itself guarantees at most one current academic year.
    __table_args__ = (
        Index("uq_academic_years_one_current", "is_current", unique=True,
              sqlite_where=db.text("is_current = 1"), postgresql_where=db.text("is_current")),
    )

    def __repr__(self):
        return f"<AcademicYear {self.label}>"


class FacultyMember(db.Model):
    """Staff directory entry (not a login account): department heads, placement coordinators."""

    __tablename__ = "faculty_members"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    designation = db.Column(db.String(120))
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), index=True)
    email = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    is_placement_coordinator = db.Column(db.Boolean, nullable=False, default=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    department = db.relationship("Department")


class Skill(db.Model):
    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    category = db.Column(db.String(20), nullable=False, default=SkillCategory.TECHNICAL)

    __table_args__ = (
        CheckConstraint("category IN ('technical','soft')", name="category_valid"),
    )

    def __repr__(self):
        return f"<Skill {self.name}>"


class SiteSetting(db.Model):
    """Key/value settings editable by the administrator (institution name, etc.)."""

    __tablename__ = "site_settings"

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
class Proficiency:
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    ALL = (BEGINNER, INTERMEDIATE, ADVANCED)


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # Administrator-controlled: students cannot change these three.
    registration_number = db.Column(db.String(30), nullable=False, unique=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False, index=True)
    academic_year_id = db.Column(db.Integer, db.ForeignKey("academic_years.id"), index=True)

    # Academic details (student-editable, used for job eligibility)
    year_of_study = db.Column(db.Integer)
    graduation_year = db.Column(db.Integer, index=True)
    cgpa = db.Column(db.Numeric(4, 2))
    backlogs = db.Column(db.Integer, nullable=False, default=0)
    college_name = db.Column(db.String(200))
    degree = db.Column(db.String(50))
    current_semester = db.Column(db.Integer)
    tenth_percentage = db.Column(db.Numeric(5, 2))
    twelfth_percentage = db.Column(db.Numeric(5, 2))
    academic_achievements = db.Column(db.Text)

    # Personal details
    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(20))
    address = db.Column(db.String(300))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    photo_stored_name = db.Column(db.String(100))
    photo_type = db.Column(db.String(10))

    # About / links
    career_objective = db.Column(db.Text)
    technical_interests = db.Column(db.Text)
    linkedin_url = db.Column(db.String(300))
    github_url = db.Column(db.String(300))
    portfolio_url = db.Column(db.String(300))
    # Superseded by the `internships` table (Phase 3); kept so no data is lost.
    internship_experience = db.Column(db.Text)

    # Placement-cell check of CGPA / backlogs / graduation year against college records.
    academics_verified = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    academics_verified_at = db.Column(db.DateTime)
    academics_verified_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # Phase 6: when the student agreed that their profile / resume text may be sent to the AI provider.
    ai_consent_at = db.Column(db.DateTime)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="student_profile", foreign_keys=[user_id])
    academics_verified_by = db.relationship("User", foreign_keys=[academics_verified_by_id])
    department = db.relationship("Department")
    academic_year = db.relationship("AcademicYear")
    skills = db.relationship(
        "StudentSkill", back_populates="student", cascade="all, delete-orphan"
    )
    certifications = db.relationship(
        "Certification", back_populates="student", cascade="all, delete-orphan",
        order_by="Certification.issued_date.desc()",
    )
    projects = db.relationship(
        "Project", back_populates="student", cascade="all, delete-orphan",
        order_by="Project.id.desc()",
    )
    internships = db.relationship(
        "Internship", back_populates="student", cascade="all, delete-orphan",
        order_by="Internship.start_date.desc()",
    )
    resumes = db.relationship(
        "Resume", back_populates="student", cascade="all, delete-orphan", order_by="Resume.uploaded_at.desc()"
    )
    applications = db.relationship("Application", back_populates="student", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("cgpa IS NULL OR (cgpa >= 0 AND cgpa <= 10)", name="cgpa_range"),
        CheckConstraint("backlogs >= 0", name="backlogs_non_negative"),
        CheckConstraint("current_semester IS NULL OR (current_semester >= 1 AND current_semester <= 8)", name="semester_range"),
        CheckConstraint("tenth_percentage IS NULL OR (tenth_percentage >= 0 AND tenth_percentage <= 100)", name="tenth_range"),
        CheckConstraint("twelfth_percentage IS NULL OR (twelfth_percentage >= 0 AND twelfth_percentage <= 100)", name="twelfth_range"),
    )

    @property
    def current_resume(self):
        return next((r for r in self.resumes if r.is_current), None)

    def skill_names(self, category=None):
        return [
            s.skill.name
            for s in self.skills
            if category is None or s.skill.category == category
        ]

    def skills_by_category(self, category):
        return sorted(
            (s for s in self.skills if s.skill.category == category), key=lambda s: s.skill.name.lower()
        )

    def completion_breakdown(self):
        """Real profile-completion checks. Weights add up to 100.

        Each item: key, label, weight, done (bool), hint (what to do), endpoint (where to fix it).
        """
        tech = len(self.skill_names(SkillCategory.TECHNICAL))
        soft = len(self.skill_names(SkillCategory.SOFT))
        user = self.user
        items = [
            ("account", "Account details", 5, bool(self.registration_number and self.department_id),
             "Registration number and department are set when you register.", "student.profile_view"),
            ("personal", "Personal details", 15,
             bool(user and user.phone and self.date_of_birth and self.gender and self.city and self.state),
             "Add your date of birth, gender, city and state.", "student.profile_edit"),
            ("photo", "Profile photo", 5, bool(self.photo_stored_name),
             "Upload a clear passport-style photo.", "student.profile_edit"),
            ("academic", "Academic details", 20,
             self.cgpa is not None and self.graduation_year is not None and self.current_semester is not None,
             "Enter your CGPA, current semester and graduation year.", "student.academics"),
            ("objective", "Career objective", 5, bool(self.career_objective and self.career_objective.strip()),
             "Write two or three lines about the role you want.", "student.profile_edit"),
            ("technical", "Technical skills (3 or more)", 15, tech >= 3,
             "Add at least three technical skills.", "student.skills"),
            ("soft", "Soft skills", 5, soft >= 1, "Add at least one soft skill.", "student.skills"),
            ("projects", "Projects", 10, bool(self.projects), "Add your best project.", "student.projects"),
            ("certifications", "Certifications", 5, bool(self.certifications),
             "Add a course or certification you completed.", "student.certifications"),
            ("links", "LinkedIn or GitHub link", 5, bool(self.linkedin_url or self.github_url),
             "Add your LinkedIn or GitHub profile link.", "student.profile_edit"),
            ("resume", "Resume uploaded", 10, self.current_resume is not None,
             "Upload your latest resume (PDF or DOCX).", "student.resume"),
        ]
        return [
            {"key": k, "label": label, "weight": w, "done": bool(done), "hint": hint, "endpoint": ep}
            for k, label, w, done, hint, ep in items
        ]

    @property
    def profile_completion(self) -> int:
        """Percentage (0-100) calculated from the real profile data."""
        return sum(item["weight"] for item in self.completion_breakdown() if item["done"])

    def __repr__(self):
        return f"<StudentProfile {self.registration_number}>"


class StudentSkill(db.Model):
    __tablename__ = "student_skills"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    proficiency = db.Column(db.String(20))  # beginner | intermediate | advanced

    student = db.relationship("StudentProfile", back_populates="skills")
    skill = db.relationship("Skill")

    __table_args__ = (
        UniqueConstraint("student_id", "skill_id", name="uq_student_skills_pair"),
        CheckConstraint(
            "proficiency IS NULL OR proficiency IN ('beginner','intermediate','advanced')",
            name="proficiency_valid",
        ),
    )


class Certification(db.Model):
    __tablename__ = "certifications"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(200), nullable=False)
    issuer = db.Column(db.String(150))
    issued_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    credential_id = db.Column(db.String(100))
    credential_url = db.Column(db.String(500))
    file_stored_name = db.Column(db.String(100))
    file_original_name = db.Column(db.String(255))
    file_type = db.Column(db.String(10))

    student = db.relationship("StudentProfile", back_populates="certifications")


class Project(db.Model):
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    technologies = db.Column(db.String(300))
    url = db.Column(db.String(500))  # live demo link
    github_url = db.Column(db.String(500))
    completion_date = db.Column(db.Date)
    file_stored_name = db.Column(db.String(100))
    file_original_name = db.Column(db.String(255))
    file_type = db.Column(db.String(10))

    student = db.relationship("StudentProfile", back_populates="projects")

    @property
    def has_image(self):
        return self.file_type in ("png", "jpg", "webp")


class Internship(db.Model):
    __tablename__ = "internships"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(150), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    description = db.Column(db.Text)
    technologies = db.Column(db.String(300))
    file_stored_name = db.Column(db.String(100))
    file_original_name = db.Column(db.String(255))
    file_type = db.Column(db.String(10))

    student = db.relationship("StudentProfile", back_populates="internships")


class Resume(db.Model):
    """One row per uploaded resume version. Exactly one version is `is_current`."""

    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(100), nullable=False, unique=True)  # random name on disk
    file_type = db.Column(db.String(10), nullable=False)  # pdf | docx
    file_size = db.Column(db.Integer, nullable=False)
    extracted_text = db.Column(db.Text)
    extraction_status = db.Column(db.String(20))  # ok | no_text | failed
    extraction_note = db.Column(db.String(255))
    version_number = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    is_current = db.Column(db.Boolean, nullable=False, default=True)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    # Filled only after a real AI call succeeds; stays NULL otherwise.
    ai_analysis = db.Column(db.Text)
    ai_provider = db.Column(db.String(30))
    ai_analyzed_at = db.Column(db.DateTime)

    student = db.relationship("StudentProfile", back_populates="resumes")

    __table_args__ = (CheckConstraint("file_type IN ('pdf','docx')", name="file_type_valid"),)


# ---------------------------------------------------------------------------
# Companies, recruiters, drives, jobs
# ---------------------------------------------------------------------------
class Company(db.Model):
    __tablename__ = "companies"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, unique=True)
    website = db.Column(db.String(300))
    industry = db.Column(db.String(120))
    location = db.Column(db.String(200))
    description = db.Column(db.Text)
    logo_filename = db.Column(db.String(255))
    contact_email = db.Column(db.String(255))
    contact_phone = db.Column(db.String(20))
    headquarters = db.Column(db.String(200))
    address = db.Column(db.Text)
    # Institutional verification. `is_approved` is the flag the rest of the app checks;
    # `verification_status` keeps the richer pending / approved / rejected state.
    is_approved = db.Column(db.Boolean, nullable=False, default=False)
    approved_at = db.Column(db.DateTime)
    verification_status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending")
    verification_note = db.Column(db.Text)
    verified_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    verified_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    recruiters = db.relationship("RecruiterProfile", back_populates="company")
    jobs = db.relationship("Job", back_populates="company")
    verified_by = db.relationship("User", foreign_keys=[verified_by_id])

    __table_args__ = (
        CheckConstraint("verification_status IN ('pending','approved','rejected','suspended')", name="verification_status_valid"),
    )

    def set_verification(self, status: str, user=None, note: str = None) -> None:
        """Apply a placement-cell decision (approved / rejected / pending / suspended)."""
        if status not in ("pending", "approved", "rejected", "suspended"):
            raise ValueError("Invalid verification status")
        self.verification_status = status
        self.is_approved = status == "approved"
        self.verification_note = note or None
        self.verified_by_id = user.id if user is not None else None
        self.verified_at = utcnow() if status != "pending" else None
        self.approved_at = utcnow() if status == "approved" else None

    def __repr__(self):
        return f"<Company {self.name}>"


class RecruiterProfile(db.Model):
    __tablename__ = "recruiter_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    designation = db.Column(db.String(120))

    user = db.relationship("User", back_populates="recruiter_profile")
    company = db.relationship("Company", back_populates="recruiters")


drive_departments = db.Table(
    "drive_departments",
    db.Column("drive_id", db.Integer, db.ForeignKey("placement_drives.id", ondelete="CASCADE"), primary_key=True),
    db.Column("department_id", db.Integer, db.ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True),
)


class DriveStatus:
    PLANNED, ONGOING, COMPLETED, CANCELLED = "planned", "ongoing", "completed", "cancelled"
    ALL = (PLANNED, ONGOING, COMPLETED, CANCELLED)


class PlacementDrive(db.Model):
    __tablename__ = "placement_drives"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    academic_year_id = db.Column(db.Integer, db.ForeignKey("academic_years.id"), index=True)
    drive_date = db.Column(db.DateTime)
    venue = db.Column(db.String(200))
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="planned")  # planned | ongoing | completed | cancelled
    # Phase 5
    is_published = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    registration_start = db.Column(db.DateTime)
    registration_end = db.Column(db.DateTime)
    graduation_year = db.Column(db.Integer)
    min_cgpa = db.Column(db.Numeric(4, 2))
    max_backlogs = db.Column(db.Integer)
    online_details = db.Column(db.String(500))
    instructions = db.Column(db.Text)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    company = db.relationship("Company")
    academic_year = db.relationship("AcademicYear")
    jobs = db.relationship("Job", back_populates="drive")
    departments = db.relationship("Department", secondary=drive_departments)
    rounds = db.relationship(
        "DriveRound", back_populates="drive", cascade="all, delete-orphan", order_by="DriveRound.position"
    )
    registrations = db.relationship("DriveRegistration", back_populates="drive", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("status IN ('planned','ongoing','completed','cancelled')", name="status_valid"),
    )

    @property
    def registration_open(self) -> bool:
        now = utcnow()
        if not self.is_published or self.status not in (DriveStatus.PLANNED, DriveStatus.ONGOING):
            return False
        if self.registration_start and self.registration_start > now:
            return False
        return self.registration_end is None or self.registration_end >= now


class DriveRound(db.Model):
    __tablename__ = "drive_rounds"

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(db.Integer, db.ForeignKey("placement_drives.id", ondelete="CASCADE"), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False, default=1)
    name = db.Column(db.String(150), nullable=False)
    round_date = db.Column(db.DateTime)
    status = db.Column(db.String(20), nullable=False, default="pending")  # pending | completed | cancelled

    drive = db.relationship("PlacementDrive", back_populates="rounds")

    __table_args__ = (CheckConstraint("status IN ('pending','completed','cancelled')", name="status_valid"),)


class DriveRegistration(db.Model):
    __tablename__ = "drive_registrations"

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(db.Integer, db.ForeignKey("placement_drives.id", ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    registered_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    drive = db.relationship("PlacementDrive", back_populates="registrations")
    student = db.relationship("StudentProfile")

    __table_args__ = (UniqueConstraint("drive_id", "student_id", name="uq_drive_registrations_pair"),)


class Job(db.Model):
    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False, index=True)
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    drive_id = db.Column(db.Integer, db.ForeignKey("placement_drives.id", ondelete="SET NULL"), index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), index=True)
    location = db.Column(db.String(200))
    work_mode = db.Column(db.String(20))  # onsite | remote | hybrid
    # Employment type: full_time | internship | internship_ppo | part_time
    job_type = db.Column(db.String(30), nullable=False, default="full_time")
    salary_package_lpa = db.Column(db.Numeric(6, 2))  # lakhs per annum
    vacancies = db.Column(db.Integer)
    responsibilities = db.Column(db.Text)
    required_qualifications = db.Column(db.Text)
    experience_requirements = db.Column(db.String(150))
    selection_process = db.Column(db.Text)
    additional_requirements = db.Column(db.Text)

    # Eligibility rules (checked on the backend by eligibility_service)
    min_cgpa = db.Column(db.Numeric(4, 2), nullable=False, default=0)
    max_backlogs = db.Column(db.Integer, nullable=False, default=0)
    graduation_year = db.Column(db.Integer)
    strict_skills = db.Column(db.Boolean, nullable=False, default=False, server_default="0")

    application_open_date = db.Column(db.DateTime)
    application_deadline = db.Column(db.DateTime)
    status = db.Column(db.String(20), nullable=False, default=JobStatus.OPEN, index=True)
    # Placement-cell review. Jobs that existed before approvals were introduced stay approved;
    # jobs published by recruiters are set to "pending" by the routes.
    approval_status = db.Column(db.String(20), nullable=False, default="approved", server_default="approved", index=True)
    approval_note = db.Column(db.Text)
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    company = db.relationship("Company", back_populates="jobs")
    posted_by = db.relationship("User", foreign_keys=[posted_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])
    drive = db.relationship("PlacementDrive", back_populates="jobs")
    eligible_departments = db.relationship("Department", secondary=job_eligibility)
    required_skills = db.relationship("Skill", secondary=job_skills)
    applications = db.relationship("Application", back_populates="job", cascade="all, delete-orphan")
    approval_history = db.relationship(
        "JobApprovalHistory", back_populates="job", cascade="all, delete-orphan", order_by="JobApprovalHistory.id"
    )

    __table_args__ = (
        CheckConstraint("job_type IN ('full_time','internship','internship_ppo','part_time')", name="job_type_valid"),
        CheckConstraint("status IN ('draft','open','closed')", name="status_valid"),
        CheckConstraint("approval_status IN ('pending','approved','rejected','suspended')", name="approval_status_valid"),
        CheckConstraint("work_mode IS NULL OR work_mode IN ('onsite','remote','hybrid')", name="work_mode_valid"),
        CheckConstraint("min_cgpa >= 0 AND min_cgpa <= 10", name="min_cgpa_range"),
        CheckConstraint("max_backlogs >= 0", name="max_backlogs_non_negative"),
    )

    @property
    def is_visible_to_students(self) -> bool:
        """Open, approved by the placement cell, and posted by a verified company."""
        return (
            self.status == JobStatus.OPEN
            and self.approval_status == "approved"
            and bool(self.company and self.company.is_approved)
        )

    @property
    def is_accepting_applications(self) -> bool:
        if not self.is_visible_to_students:
            return False
        now = utcnow()
        if self.application_open_date is not None and self.application_open_date > now:
            return False
        return self.application_deadline is None or self.application_deadline >= now

    @property
    def employment_label(self) -> str:
        return dict(EMPLOYMENT_TYPES).get(self.job_type, self.job_type)

    @property
    def work_mode_label(self) -> str:
        return dict(WORK_MODES).get(self.work_mode, "") if self.work_mode else ""

    def skills_in(self, category):
        return sorted((s for s in self.required_skills if s.category == category), key=lambda s: s.name.lower())

    def check_eligibility(self, profile: "StudentProfile"):
        """Compatibility wrapper: (is_eligible, reasons). The rules live in eligibility_service."""
        from app.services.eligibility_service import evaluate

        result = evaluate(self, profile)
        reasons = result.reasons + [f"Add your {item} to your profile first." for item in result.missing]
        return result.is_eligible, reasons

    def __repr__(self):
        return f"<Job {self.title}>"


class JobApprovalHistory(db.Model):
    """Every submission and placement-cell decision about a job."""

    __tablename__ = "job_approval_history"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    action = db.Column(db.String(20), nullable=False)  # submitted | approved | rejected | suspended | reinstated | closed
    note = db.Column(db.Text)
    by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    job = db.relationship("Job", back_populates="approval_history")
    by_user = db.relationship("User")


class EligibilityOverride(db.Model):
    """A placement-officer exception that lets one student apply despite the job's criteria."""

    __tablename__ = "eligibility_overrides"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    granted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reason = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    job = db.relationship("Job")
    student = db.relationship("StudentProfile")
    granted_by = db.relationship("User")

    __table_args__ = (UniqueConstraint("job_id", "student_id", name="uq_eligibility_overrides_pair"),)


# ---------------------------------------------------------------------------
# Applications, interviews, results
# ---------------------------------------------------------------------------
class Application(db.Model):
    __tablename__ = "applications"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="SET NULL"))
    status = db.Column(db.String(30), nullable=False, default=ApplicationStatus.APPLIED)
    remarks = db.Column(db.Text)
    applied_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    job = db.relationship("Job", back_populates="applications")
    student = db.relationship("StudentProfile", back_populates="applications")
    resume = db.relationship("Resume")
    interviews = db.relationship(
        "Interview", back_populates="application", cascade="all, delete-orphan", order_by="Interview.scheduled_at"
    )
    history = db.relationship(
        "ApplicationStatusHistory", back_populates="application", cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.id",
    )
    result = db.relationship(
        "PlacementResult", back_populates="application", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def company(self):
        return self.job.company if self.job else None

    __table_args__ = (
        # One application per student per job - enforced by the database itself.
        UniqueConstraint("job_id", "student_id", name="uq_applications_job_student"),
        CheckConstraint(
            "status IN ('applied','under_review','shortlisted','assessment_scheduled',"
            "'interview_scheduled','selected','rejected','withdrawn')",
            name="status_valid",
        ),
        Index("ix_applications_job_status", "job_id", "status"),
    )


class ApplicationStatusHistory(db.Model):
    """Every status change of an application, kept for accountability."""

    __tablename__ = "application_status_history"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer, db.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status = db.Column(db.String(30))
    to_status = db.Column(db.String(30), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    application = db.relationship("Application", back_populates="history")
    changed_by = db.relationship("User")


class Interview(db.Model):
    __tablename__ = "interviews"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer, db.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_name = db.Column(db.String(100), nullable=False, default="Interview")
    scheduled_at = db.Column(db.DateTime, nullable=False)
    mode = db.Column(db.String(20), nullable=False, default="online")  # online | offline
    location_or_link = db.Column(db.String(500))
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="scheduled")  # scheduled | completed | cancelled
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    application = db.relationship("Application", back_populates="interviews")

    __table_args__ = (
        CheckConstraint("mode IN ('online','offline')", name="mode_valid"),
        CheckConstraint("status IN ('scheduled','completed','cancelled')", name="status_valid"),
    )


class ResultStatus:
    SELECTED, OFFER_RELEASED, OFFER_ACCEPTED = "selected", "offer_released", "offer_accepted"
    OFFER_DECLINED, JOINED, NOT_SELECTED = "offer_declined", "joined", "not_selected"
    ALL = (SELECTED, OFFER_RELEASED, OFFER_ACCEPTED, OFFER_DECLINED, JOINED, NOT_SELECTED)
    ACTIVE = (SELECTED, OFFER_RELEASED, OFFER_ACCEPTED, JOINED)       # counts as "placed"
    OFFERS = (OFFER_RELEASED, OFFER_ACCEPTED, OFFER_DECLINED, JOINED)  # an offer was made
    LABELS = {
        SELECTED: "Selected", OFFER_RELEASED: "Offer released", OFFER_ACCEPTED: "Offer accepted",
        OFFER_DECLINED: "Offer declined", JOINED: "Joined", NOT_SELECTED: "Not selected",
    }


class PlacementResult(db.Model):
    """A selection. It is provisional until a placement officer or administrator confirms it
    (`is_published`); only confirmed results count in official statistics."""

    __tablename__ = "placement_results"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer, db.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    academic_year_id = db.Column(db.Integer, db.ForeignKey("academic_years.id"), index=True)
    package_lpa = db.Column(db.Numeric(6, 2))
    offer_date = db.Column(db.Date)
    joining_date = db.Column(db.Date)
    is_published = db.Column(db.Boolean, nullable=False, default=False)  # True = officially confirmed
    published_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    # Phase 5
    status = db.Column(db.String(20), nullable=False, default="selected", server_default="selected", index=True)
    drive_id = db.Column(db.Integer, db.ForeignKey("placement_drives.id", ondelete="SET NULL"), index=True)
    selection_date = db.Column(db.Date)
    remarks = db.Column(db.Text)
    confirmed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    application = db.relationship("Application", back_populates="result")
    academic_year = db.relationship("AcademicYear")
    drive = db.relationship("PlacementDrive")
    confirmed_by = db.relationship("User", foreign_keys=[confirmed_by_id])
    history = db.relationship(
        "PlacementResultHistory", back_populates="result", cascade="all, delete-orphan",
        order_by="PlacementResultHistory.id",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('selected','offer_released','offer_accepted','offer_declined','joined','not_selected')",
            name="status_valid",
        ),
    )

    @property
    def is_confirmed(self) -> bool:
        return bool(self.is_published)

    @property
    def counts_as_placed(self) -> bool:
        return self.is_confirmed and self.status in ResultStatus.ACTIVE


class PlacementResultHistory(db.Model):
    __tablename__ = "placement_result_history"

    id = db.Column(db.Integer, primary_key=True)
    result_id = db.Column(db.Integer, db.ForeignKey("placement_results.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status = db.Column(db.String(20))
    to_status = db.Column(db.String(20), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    result = db.relationship("PlacementResult", back_populates="history")
    changed_by = db.relationship("User")


# ---------------------------------------------------------------------------
# Communication and auditing
# ---------------------------------------------------------------------------
class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(30), nullable=False, default="general")
    link = db.Column(db.String(300))
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")

    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)


announcement_departments = db.Table(
    "announcement_departments",
    db.Column("announcement_id", db.Integer, db.ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True),
    db.Column("department_id", db.Integer, db.ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True),
)
announcement_years = db.Table(
    "announcement_years",
    db.Column("announcement_id", db.Integer, db.ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True),
    db.Column("academic_year_id", db.Integer, db.ForeignKey("academic_years.id", ondelete="CASCADE"), primary_key=True),
)


class Announcement(db.Model):
    __tablename__ = "announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    audience = db.Column(db.String(20), nullable=False, default="all")  # all | students | recruiters
    is_published = db.Column(db.Boolean, nullable=False, default=False)
    published_at = db.Column(db.DateTime)
    expires_at = db.Column(db.DateTime)
    # Phase 5: scheduling, one-time notification delivery and targeting
    publish_at = db.Column(db.DateTime)
    notified_at = db.Column(db.DateTime)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    created_by = db.relationship("User")
    target_departments = db.relationship("Department", secondary=announcement_departments)
    target_years = db.relationship("AcademicYear", secondary=announcement_years)

    __table_args__ = (
        CheckConstraint("audience IN ('all','students','recruiters')", name="audience_valid"),
    )


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    entity_type = db.Column(db.String(50))
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    user = db.relationship("User")


# ---------------------------------------------------------------------------
# Phase 6: AI features. No API keys, prompts or resume text are stored in these
# tables except where a student's own saved result needs it (reports, chat history).
# ---------------------------------------------------------------------------
class AIUsageLog(db.Model):
    """One row per AI request that was attempted. Never holds prompts, answers or resume text."""

    __tablename__ = "ai_usage_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    feature = db.Column(db.String(40), nullable=False, index=True)
    provider = db.Column(db.String(20))
    model = db.Column(db.String(100))
    status = db.Column(db.String(20), nullable=False, index=True)  # success | error | blocked | cached
    error_code = db.Column(db.String(40))
    error_message = db.Column(db.String(255))  # our own safe wording, never the raw provider text
    input_tokens = db.Column(db.Integer)       # NULL unless the provider reported it
    output_tokens = db.Column(db.Integer)
    latency_ms = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    user = db.relationship("User")

    __table_args__ = (Index("ix_ai_usage_user_time", "user_id", "created_at"),)


class ResumeAnalysis(db.Model):
    __tablename__ = "resume_analyses"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    resume_label = db.Column(db.String(120))      # "v2 - cv.pdf", kept after the resume is deleted
    target_role = db.Column(db.String(120))
    content_hash = db.Column(db.String(64), nullable=False)
    provider = db.Column(db.String(20), nullable=False)
    model = db.Column(db.String(100))
    overall_score = db.Column(db.Integer, nullable=False)
    result_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    student = db.relationship("StudentProfile")
    resume = db.relationship("Resume")

    __table_args__ = (
        UniqueConstraint("student_id", "content_hash", name="uq_resume_analyses_student_hash"),
        Index("ix_resume_analyses_student_time", "student_id", "created_at"),
    )


class SkillGapAnalysis(db.Model):
    __tablename__ = "skill_gap_analyses"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="SET NULL"))
    target_role = db.Column(db.String(200), nullable=False)
    source = db.Column(db.String(20), nullable=False)  # job | postings | ai_typical
    content_hash = db.Column(db.String(64), nullable=False)
    match_percent = db.Column(db.Integer)              # NULL when no required skills are known
    provider = db.Column(db.String(20), nullable=False)
    model = db.Column(db.String(100))
    result_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    student = db.relationship("StudentProfile")
    job = db.relationship("Job")

    __table_args__ = (
        UniqueConstraint("student_id", "content_hash", name="uq_skill_gap_student_hash"),
        Index("ix_skill_gap_student_time", "student_id", "created_at"),
    )


class JobRecommendation(db.Model):
    """The latest recommendation for one student and one job (refreshed in place)."""

    __tablename__ = "job_recommendations"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    input_hash = db.Column(db.String(64), nullable=False)
    eligibility_status = db.Column(db.String(20), nullable=False)
    skill_match_percent = db.Column(db.Integer)
    matching_skills = db.Column(db.Text)   # JSON list
    missing_skills = db.Column(db.Text)    # JSON list
    explanation = db.Column(db.Text)       # AI-written; NULL when the AI call did not succeed
    preparation_steps = db.Column(db.Text)  # JSON list
    provider = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    student = db.relationship("StudentProfile")
    job = db.relationship("Job")

    __table_args__ = (UniqueConstraint("student_id", "job_id", name="uq_job_recommendations_pair"),)


class AIConversation(db.Model):
    __tablename__ = "ai_conversations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False, default="New conversation")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User")
    messages = db.relationship(
        "AIConversationMessage", back_populates="conversation", cascade="all, delete-orphan",
        order_by="AIConversationMessage.id",
    )

    __table_args__ = (Index("ix_ai_conversations_user_updated", "user_id", "updated_at"),)


class AIConversationMessage(db.Model):
    __tablename__ = "ai_conversation_messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(10), nullable=False)  # user | assistant
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    conversation = db.relationship("AIConversation", back_populates="messages")

    __table_args__ = (CheckConstraint("role IN ('user','assistant')", name="role_valid"),)


class PracticeQuestionSet(db.Model):
    """AI-generated practice questions (interview preparation or technical practice)."""

    __tablename__ = "practice_question_sets"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)  # interview | technical
    title = db.Column(db.String(200), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="SET NULL"))
    category = db.Column(db.String(50))
    difficulty = db.Column(db.String(20))
    questions_json = db.Column(db.Text, nullable=False)
    provider = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    student = db.relationship("StudentProfile")
    job = db.relationship("Job")
    answers = db.relationship("PracticeAnswer", back_populates="question_set", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("kind IN ('interview','technical')", name="kind_valid"),
        Index("ix_practice_sets_student_kind", "student_id", "kind", "created_at"),
    )


class PracticeAnswer(db.Model):
    __tablename__ = "practice_answers"

    id = db.Column(db.Integer, primary_key=True)
    set_id = db.Column(db.Integer, db.ForeignKey("practice_question_sets.id", ondelete="CASCADE"), nullable=False)
    question_index = db.Column(db.Integer, nullable=False)
    answer_text = db.Column(db.Text, nullable=False)
    score = db.Column(db.Integer)  # 0-10, NULL until evaluated
    evaluation_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    question_set = db.relationship("PracticeQuestionSet", back_populates="answers")

    __table_args__ = (UniqueConstraint("set_id", "question_index", name="uq_practice_answers_pair"),)


class MockInterviewSession(db.Model):
    __tablename__ = "mock_interview_sessions"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="SET NULL"))
    role_title = db.Column(db.String(200), nullable=False)
    interview_type = db.Column(db.String(30), nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="in_progress")  # in_progress | completed
    overall_score = db.Column(db.Integer)  # 0-100, set with the report
    report_json = db.Column(db.Text)
    provider = db.Column(db.String(20))
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    completed_at = db.Column(db.DateTime)

    student = db.relationship("StudentProfile")
    job = db.relationship("Job")
    questions = db.relationship(
        "MockInterviewQuestion", back_populates="session", cascade="all, delete-orphan",
        order_by="MockInterviewQuestion.position",
    )

    __table_args__ = (
        CheckConstraint("status IN ('in_progress','completed')", name="status_valid"),
        Index("ix_mock_sessions_student_started", "student_id", "started_at"),
    )


class MockInterviewQuestion(db.Model):
    __tablename__ = "mock_interview_questions"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("mock_interview_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    topic = db.Column(db.String(120))
    expected_points = db.Column(db.Text)  # JSON list
    answer_text = db.Column(db.Text)
    answered_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    session = db.relationship("MockInterviewSession", back_populates="questions")
    feedback = db.relationship(
        "MockInterviewFeedback", back_populates="question", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint("session_id", "position", name="uq_mock_questions_position"),)


class MockInterviewFeedback(db.Model):
    __tablename__ = "mock_interview_feedback"

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("mock_interview_questions.id", ondelete="CASCADE"), nullable=False, unique=True)
    score = db.Column(db.Integer, nullable=False)  # 0-10
    feedback_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    question = db.relationship("MockInterviewQuestion", back_populates="feedback")


class PlacementReadinessAssessment(db.Model):
    __tablename__ = "placement_readiness_assessments"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="SET NULL"))
    overall_score = db.Column(db.Integer)  # NULL when no component had data
    input_hash = db.Column(db.String(64), nullable=False)
    components_json = db.Column(db.Text, nullable=False)  # how the score was calculated
    result_json = db.Column(db.Text, nullable=False)      # AI-written guidance and plan
    provider = db.Column(db.String(20), nullable=False)
    model = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    student = db.relationship("StudentProfile")
    job = db.relationship("Job")

    __table_args__ = (
        UniqueConstraint("student_id", "input_hash", name="uq_readiness_student_hash"),
        Index("ix_readiness_student_time", "student_id", "created_at"),
    )
