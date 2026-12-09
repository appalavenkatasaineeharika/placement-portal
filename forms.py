"""WTForms definitions (validation + CSRF) for every form."""
from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import (
    BooleanField, DateField, DecimalField, IntegerField, PasswordField, RadioField, SelectField,
    SelectMultipleField, StringField, TextAreaField, TimeField,
)
from wtforms.validators import (
    DataRequired, Email, EqualTo, InputRequired, Length, NumberRange, Optional, Regexp, ValidationError,
)

from app.models import (
    EMPLOYMENT_TYPES, JOB_CATEGORIES, WORK_MODES, ApplicationStatus, Company, Proficiency, SkillCategory,
    StudentProfile, User,
)
from app.utils.validators import validate_password_strength


def _clean(value):
    return value.strip() if isinstance(value, str) else value


def _clean_email(value):
    return value.strip().lower() if isinstance(value, str) else value


def _clean_phone(value):
    return "".join(value.split()).replace("-", "") if isinstance(value, str) else value


def _clean_upper(value):
    return value.strip().upper() if isinstance(value, str) else value


def password_policy(form, field):
    problems = validate_password_strength(field.data)
    if problems:
        raise ValidationError(" ".join(problems))


PHONE_VALIDATORS = [
    DataRequired(),
    Regexp(r"^(\+91)?[6-9]\d{9}$", message="Enter a valid 10-digit Indian mobile number."),
]


class LoginForm(FlaskForm):
    email = StringField("Email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in on this device")


class StudentRegistrationForm(FlaskForm):
    full_name = StringField("Full name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    registration_number = StringField(
        "Registration / roll number",
        filters=[_clean_upper],
        validators=[
            DataRequired(),
            Regexp(r"^[A-Z0-9\-/]{4,30}$", message="Use 4-30 letters, numbers, '-' or '/'."),
        ],
    )
    email = StringField("Email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)
    department_id = SelectField(
        "Department", coerce=int, validators=[NumberRange(min=1, message="Please select your department.")]
    )
    password = PasswordField("Password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")]
    )

    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("An account with this email already exists.")

    def validate_registration_number(self, field):
        if StudentProfile.query.filter_by(registration_number=field.data).first():
            raise ValidationError("This registration number is already registered.")


class RecruiterRegistrationForm(FlaskForm):
    full_name = StringField("Your full name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    designation = StringField("Designation", filters=[_clean], validators=[DataRequired(), Length(max=120)])
    company_name = StringField("Company name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=200)])
    website = StringField(
        "Company website (optional)",
        filters=[_clean],
        validators=[Optional(), Length(max=300), Regexp(r"^https?://", message="Start with http:// or https://")],
    )
    email = StringField("Work email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)
    password = PasswordField("Password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")]
    )

    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("An account with this email already exists.")

    def validate_company_name(self, field):
        existing = Company.query.filter(Company.name.ilike(field.data)).first()
        if existing:
            raise ValidationError(
                "A company with this name is already registered. Ask the placement cell to add you to it."
            )


class EmailOnlyForm(FlaskForm):
    """Used by 'forgot password' and 'resend verification'."""

    email = StringField("Email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField(
        "Confirm new password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")]
    )


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    password = PasswordField("New password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField(
        "Confirm new password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")]
    )


# ===========================================================================
# Student area (Phase 3)
# ===========================================================================
GENDER_CHOICES = [
    ("", "-- Select --"), ("Male", "Male"), ("Female", "Female"),
    ("Other", "Other"), ("Prefer not to say", "Prefer not to say"),
]
DEGREE_CHOICES = [("B.Tech", "B.Tech"), ("M.Tech", "M.Tech"), ("MCA", "MCA"), ("Diploma", "Diploma")]
SKILL_CATEGORY_CHOICES = [(SkillCategory.TECHNICAL, "Technical"), (SkillCategory.SOFT, "Soft skill")]
PROFICIENCY_CHOICES = [
    (Proficiency.BEGINNER, "Beginner"), (Proficiency.INTERMEDIATE, "Intermediate"), (Proficiency.ADVANCED, "Advanced"),
]
DOCUMENT_EXTENSIONS = ["pdf", "png", "jpg", "jpeg", "webp"]


def _blank_to_none(value):
    value = _clean(value)
    return value or None


def _url_validator(domain=None):
    if domain:
        pattern = rf"^https?://([A-Za-z0-9\-]+\.)*{domain.replace('.', r'\.')}/.+"
        return Regexp(pattern, message=f"Enter a full {domain} link starting with https://")
    return Regexp(r"^https?://\S+$", message="Enter a full link starting with http:// or https://")


def _not_in_future(form, field):
    if field.data and field.data > date.today():
        raise ValidationError("This date cannot be in the future.")


class PersonalInfoForm(FlaskForm):
    full_name = StringField("Full name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    phone = StringField("Mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)
    date_of_birth = DateField("Date of birth", validators=[Optional()])
    gender = SelectField("Gender", choices=GENDER_CHOICES, validators=[Optional()])
    address = StringField("Address", filters=[_blank_to_none], validators=[Optional(), Length(max=300)])
    city = StringField("City", filters=[_blank_to_none], validators=[Optional(), Length(max=100)])
    state = StringField("State", filters=[_blank_to_none], validators=[Optional(), Length(max=100)])
    career_objective = TextAreaField("Career objective", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])
    technical_interests = TextAreaField("Technical interests", filters=[_blank_to_none], validators=[Optional(), Length(max=500)])
    linkedin_url = StringField("LinkedIn profile", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator("linkedin.com")])
    github_url = StringField("GitHub profile", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator("github.com")])
    portfolio_url = StringField("Portfolio website", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator()])
    photo = FileField("Profile photograph", validators=[FileAllowed(["png", "jpg", "jpeg", "webp"], "Photos must be PNG, JPG or WEBP.")])
    remove_photo = BooleanField("Remove my current photo")

    def validate_date_of_birth(self, field):
        if field.data:
            age = (date.today() - field.data).days / 365.25
            if not 15 <= age <= 50:
                raise ValidationError("Please enter a valid date of birth.")

    def validate_gender(self, field):
        if field.data not in {value for value, _ in GENDER_CHOICES}:
            raise ValidationError("Choose one of the listed options.")


class AcademicForm(FlaskForm):
    college_name = StringField("College name", filters=[_clean], validators=[DataRequired(), Length(max=200)])
    degree = SelectField("Degree", choices=DEGREE_CHOICES, validators=[DataRequired()])
    current_semester = IntegerField("Current semester", validators=[InputRequired(), NumberRange(1, 8, "Semester must be 1 to 8.")])
    graduation_year = IntegerField("Graduation year", validators=[InputRequired()])
    cgpa = DecimalField("CGPA (out of 10)", places=2, validators=[InputRequired(), NumberRange(0, 10, "CGPA must be between 0 and 10.")])
    backlogs = IntegerField("Current backlogs", validators=[InputRequired(), NumberRange(0, 40, "Enter 0 to 40.")])
    tenth_percentage = DecimalField("10th / SSC percentage", places=2, validators=[Optional(), NumberRange(0, 100, "Enter 0 to 100.")])
    twelfth_percentage = DecimalField("12th / Intermediate / Diploma percentage", places=2, validators=[Optional(), NumberRange(0, 100, "Enter 0 to 100.")])
    academic_achievements = TextAreaField("Academic achievements", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])

    def validate_graduation_year(self, field):
        this_year = date.today().year
        if field.data is not None and not (this_year - 1 <= field.data <= this_year + 6):
            raise ValidationError(f"Enter a year between {this_year - 1} and {this_year + 6}.")


class SkillForm(FlaskForm):
    name = StringField("Skill", filters=[_clean], validators=[DataRequired(), Length(min=1, max=80)])
    category = SelectField("Category", choices=SKILL_CATEGORY_CHOICES, validators=[DataRequired()])
    proficiency = SelectField("Proficiency", choices=PROFICIENCY_CHOICES, validators=[DataRequired()])


class ProjectForm(FlaskForm):
    title = StringField("Project title", filters=[_clean], validators=[DataRequired(), Length(min=2, max=200)])
    description = TextAreaField("Description", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    technologies = StringField("Technologies used", filters=[_blank_to_none], validators=[Optional(), Length(max=300)])
    github_url = StringField("GitHub repository link", filters=[_blank_to_none], validators=[Optional(), Length(max=500), _url_validator("github.com")])
    url = StringField("Live demo link", filters=[_blank_to_none], validators=[Optional(), Length(max=500), _url_validator()])
    completion_date = DateField("Completion date", validators=[Optional(), _not_in_future])
    attachment = FileField("Project image or document (PDF, PNG, JPG, WEBP)", validators=[FileAllowed(DOCUMENT_EXTENSIONS, "Use PDF, PNG, JPG or WEBP.")])
    remove_attachment = BooleanField("Remove current file")


class CertificationForm(FlaskForm):
    name = StringField("Certification name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=200)])
    issuer = StringField("Issuing organization", filters=[_blank_to_none], validators=[Optional(), Length(max=150)])
    issued_date = DateField("Issue date", validators=[Optional(), _not_in_future])
    expiry_date = DateField("Expiry date (if any)", validators=[Optional()])
    credential_id = StringField("Credential ID", filters=[_blank_to_none], validators=[Optional(), Length(max=100)])
    credential_url = StringField("Credential URL", filters=[_blank_to_none], validators=[Optional(), Length(max=500), _url_validator()])
    certificate = FileField("Certificate file (PDF, PNG, JPG, WEBP)", validators=[FileAllowed(DOCUMENT_EXTENSIONS, "Use PDF, PNG, JPG or WEBP.")])
    remove_file = BooleanField("Remove current file")

    def validate_expiry_date(self, field):
        if field.data and self.issued_date.data and field.data < self.issued_date.data:
            raise ValidationError("Expiry date cannot be before the issue date.")


class InternshipForm(FlaskForm):
    organization = StringField("Organization", filters=[_clean], validators=[DataRequired(), Length(min=2, max=200)])
    role = StringField("Internship role", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    start_date = DateField("Start date", validators=[DataRequired(), _not_in_future])
    end_date = DateField("End date (leave empty if ongoing)", validators=[Optional()])
    description = TextAreaField("Description", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    technologies = StringField("Technologies used", filters=[_blank_to_none], validators=[Optional(), Length(max=300)])
    certificate = FileField("Internship certificate (PDF, PNG, JPG, WEBP)", validators=[FileAllowed(DOCUMENT_EXTENSIONS, "Use PDF, PNG, JPG or WEBP.")])
    remove_file = BooleanField("Remove current file")

    def validate_end_date(self, field):
        if field.data and self.start_date.data and field.data < self.start_date.data:
            raise ValidationError("End date cannot be before the start date.")


class ResumeUploadForm(FlaskForm):
    resume = FileField("Resume (PDF or DOCX)", validators=[FileRequired("Please choose a file."), FileAllowed(["pdf", "docx"], "Only PDF and DOCX files are allowed.")])


class ExtractedReviewForm(FlaskForm):
    """Reviewed, student-corrected values from a resume. Skills are read from the request."""

    phone = StringField("Mobile number", filters=[_clean_phone], validators=[Optional(), Regexp(r"^(\+91)?[6-9]\d{9}$", message="Enter a valid 10-digit mobile number.")])
    career_objective = TextAreaField("Career objective", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])
    linkedin_url = StringField("LinkedIn profile", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator("linkedin.com")])
    github_url = StringField("GitHub profile", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator("github.com")])
    proficiency = SelectField("Proficiency to use for the skills you import", choices=PROFICIENCY_CHOICES, default=Proficiency.BEGINNER)
    projects = TextAreaField("Project titles (one per line)", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    certifications = TextAreaField("Certifications (one per line)", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])


class CsrfOnlyForm(FlaskForm):
    """Used for POST actions with no fields (delete, mark as read)."""


# ===========================================================================
# Recruitment (Phase 4)
# ===========================================================================
class CompanyForm(FlaskForm):
    name = StringField("Company name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=200)])
    industry = StringField("Industry", filters=[_blank_to_none], validators=[Optional(), Length(max=120)])
    description = TextAreaField("Company description", filters=[_blank_to_none], validators=[Optional(), Length(max=3000)])
    website = StringField("Official website", filters=[_blank_to_none], validators=[Optional(), Length(max=300), _url_validator()])
    contact_email = StringField("Company email", filters=[_blank_to_none], validators=[Optional(), Email(), Length(max=255)])
    contact_phone = StringField("Company contact number", filters=[_clean_phone, _blank_to_none],
                                validators=[Optional(), Regexp(r"^\+?[0-9]{8,15}$", message="Enter 8 to 15 digits.")])
    headquarters = StringField("Headquarters", filters=[_blank_to_none], validators=[Optional(), Length(max=200)])
    address = TextAreaField("Company address", filters=[_blank_to_none], validators=[Optional(), Length(max=500)])
    logo = FileField("Company logo (PNG, JPG or WEBP)", validators=[FileAllowed(["png", "jpg", "jpeg", "webp"], "Logos must be PNG, JPG or WEBP.")])
    remove_logo = BooleanField("Remove current logo")
    contact_name = StringField("Recruiter contact person", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    designation = StringField("Recruiter designation", filters=[_blank_to_none], validators=[Optional(), Length(max=120)])
    recruiter_phone = StringField("Recruiter mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)


class JobForm(FlaskForm):
    title = StringField("Job title", filters=[_clean], validators=[DataRequired(), Length(min=3, max=200)])
    category = SelectField("Job category", choices=[("", "-- Select --")] + [(c, c) for c in JOB_CATEGORIES], validators=[DataRequired()])
    job_type = SelectField("Employment type", choices=EMPLOYMENT_TYPES, validators=[DataRequired()])
    description = TextAreaField("Job description", filters=[_clean], validators=[DataRequired(), Length(min=20, max=5000)])
    responsibilities = TextAreaField("Job responsibilities", filters=[_blank_to_none], validators=[Optional(), Length(max=3000)])
    required_qualifications = TextAreaField("Required qualifications", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    experience_requirements = StringField("Experience requirements", filters=[_blank_to_none], validators=[Optional(), Length(max=150)])
    additional_requirements = TextAreaField("Additional requirements", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    selection_process = TextAreaField("Selection process", filters=[_blank_to_none], validators=[Optional(), Length(max=2000)])
    location = StringField("Job location", filters=[_clean], validators=[DataRequired(), Length(max=200)])
    work_mode = SelectField("Work mode", choices=WORK_MODES, validators=[DataRequired()])
    salary_package_lpa = DecimalField("Salary package (LPA)", places=2, validators=[Optional(), NumberRange(0, 1000, "Enter a package between 0 and 1000 LPA.")])
    vacancies = IntegerField("Number of vacancies", validators=[Optional(), NumberRange(1, 10000, "Enter at least 1.")])
    eligible_departments = SelectMultipleField("Eligible departments", coerce=int, validators=[Optional()])
    min_cgpa = DecimalField("Minimum CGPA", places=2, default=0, validators=[InputRequired(), NumberRange(0, 10, "CGPA must be between 0 and 10.")])
    max_backlogs = IntegerField("Maximum backlogs allowed", default=0, validators=[InputRequired(), NumberRange(0, 40, "Enter 0 to 40.")])
    graduation_year = IntegerField("Graduation year (batch)", validators=[Optional()])
    technical_skills = StringField("Required technical skills (comma separated)", filters=[_clean], validators=[Optional(), Length(max=500)])
    soft_skills = StringField("Required soft skills (comma separated)", filters=[_clean], validators=[Optional(), Length(max=500)])
    strict_skills = BooleanField("Applicants must have ALL the listed skills (otherwise skills are guidance only)")
    application_open_date = DateField("Applications open on", validators=[Optional()])
    application_deadline = DateField("Application deadline", validators=[Optional()])

    def validate_graduation_year(self, field):
        this_year = date.today().year
        if field.data is not None and not (this_year - 1 <= field.data <= this_year + 6):
            raise ValidationError(f"Enter a year between {this_year - 1} and {this_year + 6}.")

    def validate_application_deadline(self, field):
        if field.data and self.application_open_date.data and field.data < self.application_open_date.data:
            raise ValidationError("The deadline cannot be before the opening date.")


class StatusUpdateForm(FlaskForm):
    status = SelectField("New status", validators=[DataRequired()])
    remarks = TextAreaField("Remarks (shared with the student)", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])


class InterviewForm(FlaskForm):
    round_name = StringField("Interview round", filters=[_clean], default="Technical interview", validators=[DataRequired(), Length(max=100)])
    interview_date = DateField("Date", validators=[DataRequired()])
    interview_time = TimeField("Time", validators=[DataRequired()])
    mode = SelectField("Mode", choices=[("online", "Online"), ("offline", "Offline")], validators=[DataRequired()])
    location_or_link = StringField("Meeting link or venue", filters=[_clean], validators=[DataRequired(), Length(max=500)])
    notes = TextAreaField("Instructions for the student", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])


class CompanyReviewForm(FlaskForm):
    decision = SelectField("Decision", choices=[("approved", "Approve / activate"), ("rejected", "Reject"), ("suspended", "Suspend"), ("pending", "Set back to pending")], validators=[DataRequired()])
    # No Optional() here: it would skip the "reason required" check below when the box is empty.
    note = TextAreaField("Note to the company", filters=[_blank_to_none], validators=[Length(max=1000)])

    def validate_note(self, field):
        if self.decision.data in ("rejected", "suspended") and not field.data:
            raise ValidationError("Please give a reason when rejecting or suspending a company.")


class JobReviewForm(FlaskForm):
    decision = SelectField("Decision", choices=[("approved", "Approve / reinstate"), ("rejected", "Reject"), ("suspended", "Suspend")], validators=[DataRequired()])
    note = TextAreaField("Note to the recruiter", filters=[_blank_to_none], validators=[Length(max=1000)])

    def validate_note(self, field):
        if self.decision.data in ("rejected", "suspended") and not field.data:
            raise ValidationError("Please give a reason when rejecting or suspending a job.")


class EligibilityRulesForm(FlaskForm):
    eligible_departments = SelectMultipleField("Eligible departments (none selected = all)", coerce=int, validators=[Optional()])
    min_cgpa = DecimalField("Minimum CGPA", places=2, validators=[InputRequired(), NumberRange(0, 10, "CGPA must be between 0 and 10.")])
    max_backlogs = IntegerField("Maximum backlogs", validators=[InputRequired(), NumberRange(0, 40, "Enter 0 to 40.")])
    graduation_year = IntegerField("Graduation year (blank = any)", validators=[Optional()])
    reason = TextAreaField("Reason for the change (recorded in the activity log)", filters=[_clean], validators=[DataRequired(), Length(min=5, max=500)])


class OverrideForm(FlaskForm):
    registration_number = StringField("Student registration number", filters=[_clean_upper], validators=[DataRequired(), Length(max=30)])
    reason = TextAreaField("Reason for the exception (recorded in the activity log)", filters=[_clean], validators=[DataRequired(), Length(min=5, max=500)])


class AnnouncementForm(FlaskForm):
    title = StringField("Title", filters=[_clean], validators=[DataRequired(), Length(min=3, max=200)])
    body = TextAreaField("Announcement", filters=[_clean], validators=[DataRequired(), Length(min=5, max=3000)])
    audience = SelectField("Visible to", choices=[("all", "Students and recruiters"), ("students", "Students"), ("recruiters", "Recruiters")], validators=[DataRequired()])
    target_departments = SelectMultipleField("Only these departments (none = all)", coerce=int, validators=[Optional()])
    target_years = SelectMultipleField("Only these academic years (none = all)", coerce=int, validators=[Optional()])
    publish_on = DateField("Publish on (leave empty to publish now)", validators=[Optional()])
    expires_on = DateField("Hide after (optional)", validators=[Optional()])
    send_email = BooleanField("Also email recipients (if email is configured)")

    def validate_expires_on(self, field):
        start = self.publish_on.data or date.today()
        if field.data and field.data < start:
            raise ValidationError("The hide date cannot be before the publish date.")


class ApplyForm(FlaskForm):
    resume_id = RadioField("Resume to submit", coerce=int, validators=[InputRequired(message="Select a resume.")])
    confirm = BooleanField("I confirm that my profile details are correct and I want to apply.", validators=[DataRequired(message="Please confirm before applying.")])


# ===========================================================================
# Administration (Phase 5)
# ===========================================================================
class InstitutionForm(FlaskForm):
    institution_name = StringField("College name", filters=[_clean], validators=[DataRequired(), Length(max=200)])
    institution_city = StringField("City", filters=[_clean], validators=[DataRequired(), Length(max=100)])
    institution_state = StringField("State", filters=[_clean], validators=[DataRequired(), Length(max=100)])
    institution_pin = StringField("PIN code", filters=[_clean], validators=[Optional(), Regexp(r"^\d{6}$", message="Enter a 6-digit PIN code.")])
    institution_address = TextAreaField("College address", filters=[_clean], validators=[Optional(), Length(max=500)])
    contact_email = StringField("Official email", filters=[_clean], validators=[Optional(), Email(), Length(max=255)])
    contact_phone = StringField("Contact number", filters=[_clean], validators=[Optional(), Length(max=30)])
    website = StringField("College website", filters=[_clean], validators=[Optional(), Length(max=300), _url_validator()])
    description = TextAreaField("Institution description", filters=[_clean], validators=[Optional(), Length(max=2000)])
    affiliation = StringField("Affiliation (enter only what is officially true)", filters=[_clean], validators=[Optional(), Length(max=300)])
    affiliation_verified = BooleanField("I have verified the affiliation details")
    accreditation = StringField("Accreditation (enter only what is officially true)", filters=[_clean], validators=[Optional(), Length(max=300)])
    accreditation_verified = BooleanField("I have verified the accreditation details")
    placement_cell_name = StringField("Placement cell name", filters=[_clean], validators=[DataRequired(), Length(max=150)])
    placement_cell_email = StringField("Placement cell email", filters=[_clean], validators=[Optional(), Email(), Length(max=255)])
    placement_cell_phone = StringField("Placement cell phone", filters=[_clean], validators=[Optional(), Length(max=30)])
    logo = FileField("College logo (PNG, JPG or WEBP)", validators=[FileAllowed(["png", "jpg", "jpeg", "webp"], "Logos must be PNG, JPG or WEBP.")])
    remove_logo = BooleanField("Remove the current logo")


class DepartmentForm(FlaskForm):
    code = StringField("Department code", filters=[_clean_upper], validators=[DataRequired(), Regexp(r"^[A-Z0-9]{2,12}$", message="Use 2-12 letters or digits.")])
    name = StringField("Department name", filters=[_clean], validators=[DataRequired(), Length(min=3, max=150)])
    head_name = StringField("Head of department", filters=[_blank_to_none], validators=[Optional(), Length(max=150)])
    active = BooleanField("Active (students can choose it)", default=True)


class AcademicYearForm(FlaskForm):
    start_year = IntegerField("Starting year (for example 2027 gives 2027-28)", validators=[InputRequired(), NumberRange(2000, 2100)])
    make_current = BooleanField("Make this the current academic year")


class FacultyForm(FlaskForm):
    name = StringField("Name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    designation = StringField("Designation", filters=[_blank_to_none], validators=[Optional(), Length(max=120)])
    department_id = SelectField("Department", coerce=int, validators=[Optional()])
    email = StringField("Email", filters=[_blank_to_none], validators=[Optional(), Email(), Length(max=255)])
    phone = StringField("Phone", filters=[_blank_to_none], validators=[Optional(), Length(max=30)])
    is_placement_coordinator = BooleanField("Placement coordinator")
    active = BooleanField("Active", default=True)


class StaffCreateForm(FlaskForm):
    full_name = StringField("Full name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    email = StringField("Email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)
    role = SelectField("Role", choices=[("placement_officer", "Placement officer"), ("admin", "College administrator")], validators=[DataRequired()])
    make_super = BooleanField("Super administrator (administrators only)")
    password = PasswordField("Temporary password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField("Repeat temporary password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")])


class RoleChangeForm(FlaskForm):
    role = SelectField("Role", choices=[("placement_officer", "Placement officer"), ("admin", "College administrator")], validators=[DataRequired()])
    make_super = BooleanField("Super administrator")


class TempPasswordForm(FlaskForm):
    password = PasswordField("Temporary password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField("Repeat temporary password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")])


class RecruiterCreateForm(FlaskForm):
    company_id = SelectField("Company", coerce=int, validators=[NumberRange(min=1, message="Choose a company.")])
    full_name = StringField("Full name", filters=[_clean], validators=[DataRequired(), Length(min=2, max=150)])
    email = StringField("Work email", filters=[_clean_email], validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Mobile number", filters=[_clean_phone], validators=PHONE_VALIDATORS)
    designation = StringField("Designation", filters=[_blank_to_none], validators=[Optional(), Length(max=120)])
    password = PasswordField("Temporary password", validators=[DataRequired(), password_policy])
    confirm_password = PasswordField("Repeat temporary password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")])

    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("An account with this email already exists.")


class StaffStudentForm(FlaskForm):
    department_id = SelectField("Department", coerce=int, validators=[NumberRange(min=1, message="Choose a department.")])
    academic_year_id = SelectField("Academic year", coerce=int, validators=[Optional()])
    graduation_year = IntegerField("Graduation year", validators=[InputRequired(), NumberRange(2000, 2100)])
    current_semester = IntegerField("Current semester", validators=[InputRequired(), NumberRange(1, 8, "Semester must be 1 to 8.")])
    cgpa = DecimalField("CGPA", places=2, validators=[InputRequired(), NumberRange(0, 10, "CGPA must be between 0 and 10.")])
    backlogs = IntegerField("Backlogs", validators=[InputRequired(), NumberRange(0, 40, "Enter 0 to 40.")])
    verified = BooleanField("These academic values match college records (mark as verified)")


class DriveForm(FlaskForm):
    title = StringField("Drive name", filters=[_clean], validators=[DataRequired(), Length(min=3, max=200)])
    company_id = SelectField("Company", coerce=int, validators=[NumberRange(min=1, message="Choose a company.")])
    job_id = SelectField("Job posting (optional)", coerce=int, validators=[Optional()])
    academic_year_id = SelectField("Academic year", coerce=int, validators=[Optional()])
    drive_date = DateField("Drive date", validators=[DataRequired()])
    drive_time = TimeField("Start time", validators=[Optional()])
    registration_start = DateField("Registration opens", validators=[Optional()])
    registration_end = DateField("Registration closes", validators=[Optional()])
    departments = SelectMultipleField("Eligible departments (none = all)", coerce=int, validators=[Optional()])
    graduation_year = IntegerField("Graduation year", validators=[Optional(), NumberRange(2000, 2100)])
    min_cgpa = DecimalField("Minimum CGPA", places=2, default=0, validators=[InputRequired(), NumberRange(0, 10, "CGPA must be between 0 and 10.")])
    max_backlogs = IntegerField("Maximum backlogs", default=0, validators=[InputRequired(), NumberRange(0, 40, "Enter 0 to 40.")])
    venue = StringField("Venue", filters=[_blank_to_none], validators=[Optional(), Length(max=200)])
    online_details = StringField("Online meeting details", filters=[_blank_to_none], validators=[Optional(), Length(max=500)])
    description = TextAreaField("Description", filters=[_blank_to_none], validators=[Optional(), Length(max=3000)])
    instructions = TextAreaField("Instructions for students", filters=[_blank_to_none], validators=[Optional(), Length(max=3000)])
    rounds = TextAreaField("Recruitment rounds (one per line)", filters=[_blank_to_none], validators=[Optional(), Length(max=1500)])

    def validate_registration_end(self, field):
        if field.data and self.registration_start.data and field.data < self.registration_start.data:
            raise ValidationError("Registration cannot close before it opens.")
        if field.data and self.drive_date.data and field.data > self.drive_date.data:
            raise ValidationError("Registration must close on or before the drive date.")


class RoundForm(FlaskForm):
    name = StringField("Round name", filters=[_clean], validators=[DataRequired(), Length(max=150)])
    round_date = DateField("Date (optional)", validators=[Optional()])


class ResultForm(FlaskForm):
    status = SelectField("Placement status", validators=[DataRequired()])
    package_lpa = DecimalField("Package (LPA)", places=2, validators=[Optional(), NumberRange(0, 1000)])
    offer_date = DateField("Offer date", validators=[Optional()])
    joining_date = DateField("Joining date", validators=[Optional()])
    drive_id = SelectField("Recruitment drive", coerce=int, validators=[Optional()])
    remarks = TextAreaField("Remarks", filters=[_blank_to_none], validators=[Optional(), Length(max=1000)])


class SettingsForm(FlaskForm):
    allow_multiple_offers = BooleanField("Allow a student to hold more than one active placement")
    announcement_email_default = BooleanField("Tick 'email recipients' by default when publishing announcements")


class RestoreForm(FlaskForm):
    backup_name = StringField("Backup", validators=[DataRequired(), Length(max=80)])
    confirm_text = StringField("Type RESTORE to confirm", validators=[DataRequired()])
    password = PasswordField("Your password", validators=[DataRequired()])

    def validate_confirm_text(self, field):
        if field.data != "RESTORE":
            raise ValidationError("Type the word RESTORE exactly.")
