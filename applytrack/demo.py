"""The sample data behind the "Try the demo" button.

Each visitor gets their own copy in a throwaway account, so nobody can wreck
the demo for the next person. The dates are relative to today, which keeps the
chart and the follow-up list looking alive on a deployment that has been up
for months.
"""

from datetime import datetime, time, timedelta, timezone

from .models import create_application, move_stage
from .security import hash_password, iso, new_token, utcnow

DEMO_LIFETIME_DAYS = 7

# A demo visit costs a password hash and twelve rows, so the button is not
# something to leave unlimited on a public host. A visitor only ever needs one.
DEMO_PER_HOUR = 120

# Each entry: what was applied to, how long ago, and the path it took, as
# (status, days after applying, note).
DEMO_APPLICATIONS: tuple[dict[str, object], ...] = (
    {
        "company": "Neuralia",
        "role": "Junior Machine Learning Engineer",
        "location": "Bologna, IT",
        "days_ago": 46,
        "source": "linkedin",
        "url": "https://example.com/neuralia/junior-ml",
        "notes": "Sent the CV and the GitHub link. Their stack is PyTorch and FastAPI.",
        "path": [("replied", 6, "Recruiter asked for my availability."), ("rejected", 12, "They went with someone who had two years of experience.")],
    },
    {
        "company": "Punto Zero Consulting",
        "role": "Junior Data Analyst",
        "location": "Bologna, IT",
        "days_ago": 26,
        "source": "company",
        "url": "https://example.com/puntozero/analyst",
        "notes": "Small team, SQL and Power BI. The ad asked for a short cover letter.",
        "path": [("replied", 4, "HR screen booked for the following Monday."), ("interview", 9, "45 minutes with the data lead. Live SQL questions, fair."), ("offer", 16, "Offer arrived by email. Waiting on the contract details.")],
    },
    {
        "company": "Studio Kinetica",
        "role": "Python Backend Developer",
        "location": "Remote (Italy)",
        "days_ago": 33,
        "source": "company",
        "url": "https://example.com/kinetica/backend",
        "notes": "They build APIs for museums. The take-home was a small Flask service.",
        "path": [("replied", 3, "Sent me a take-home: a REST API with tests."), ("interview", 11, "Take-home reviewed, technical call booked.")],
        "follow_up_in": -4,
    },
    {
        "company": "Alma Digitale",
        "role": "AI Research Assistant",
        "location": "Bologna, IT",
        "days_ago": 28,
        "source": "referral",
        "url": "https://example.com/almadigitale/research-assistant",
        "notes": "Referred by a friend from the faculty. They want someone for dataset work.",
        "path": [("replied", 5, "Professor replied: shortlist in two weeks.")],
    },
    {
        "company": "Treno Labs",
        "role": "Junior Data Engineer",
        "location": "Florence, IT",
        "days_ago": 24,
        "source": "linkedin",
        "url": "https://example.com/trenolabs/data-engineer",
        "notes": "Airflow and dbt. Second interview is with the engineering manager.",
        "path": [("replied", 2, "Asked for my notice period."), ("interview", 8, "First call went well, they mentioned a second round.")],
    },
    {
        "company": "Forma Studio",
        "role": "Frontend Developer",
        "location": "Remote",
        "days_ago": 12,
        "source": "referral",
        "url": "https://example.com/forma/frontend",
        "notes": "Design studio, React and a bit of Flask for the small tools.",
        "path": [("replied", 1, "Portfolio reviewed, they liked the job board."), ("interview", 6, "Pairing session on a component, booked for next week.")],
        "follow_up_in": 3,
    },
    {
        "company": "Officina Dati",
        "role": "Machine Learning Intern",
        "location": "Turin, IT",
        "days_ago": 17,
        "source": "linkedin",
        "url": "https://example.com/officinadati/ml-intern",
        "notes": "Six-month internship, possible conversion. Asked about my thesis topic.",
        "path": [("replied", 4, "They asked for a transcript.")],
        "follow_up_in": -1,
    },
    {
        "company": "Centro Software",
        "role": "Full-stack Developer",
        "location": "Modena, IT",
        "days_ago": 21,
        "source": "company",
        "url": "https://example.com/centrosoftware/fullstack",
        "notes": "PHP and Vue. Less interesting, but close to home.",
        "path": [],
    },
    {
        "company": "Emilia Cloud",
        "role": "DevOps Trainee",
        "location": "Parma, IT",
        "days_ago": 15,
        "source": "indeed",
        "url": "https://example.com/emiliacloud/devops",
        "notes": "Docker, GitHub Actions. They asked for a salary expectation in the form.",
        "path": [],
    },
    {
        "company": "Bottega AI",
        "role": "Junior AI Engineer",
        "location": "Bologna, IT",
        "days_ago": 8,
        "source": "company",
        "url": "https://example.com/bottegaai/junior-ai",
        "notes": "Small startup, three people. Wrote about the tracker I am building.",
        "path": [],
        "follow_up_in": 2,
    },
    {
        "company": "Aperture Analytics",
        "role": "Data Scientist (junior)",
        "location": "Milan, IT",
        "days_ago": 6,
        "source": "agency",
        "url": "https://example.com/aperture/ds-junior",
        "notes": "Recruiter found me on LinkedIn. Asked for my expected start date.",
        "path": [],
    },
    {
        "company": "Vela Robotics",
        "role": "Computer Vision Intern",
        "location": "Genoa, IT",
        "days_ago": 40,
        "source": "linkedin",
        "url": "https://example.com/vela/cv-intern",
        "notes": "Interesting work on warehouse robots, but relocation would be hard.",
        "path": [("rejected", 9, "No reply to my follow-up, then a generic rejection.")],
    },
)


def demo_email():
    """A fresh identity per visitor, so two demos never collide."""
    return f"demo-{new_token()[:10].lower()}@demo.applytrack.local"


def too_many_demos(conn, limit=None):
    """True once this hour has already produced `limit` sandboxes."""
    limit = DEMO_PER_HOUR if limit is None else limit
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM users WHERE is_demo = 1 AND created_at >= ?",
        (iso(utcnow() - timedelta(hours=1)),),
    ).fetchone()
    return int(row["n"]) >= limit


def seed_demo_data(conn, user_id, today=None):
    """Write the sample applications for one demo user."""
    today = today or utcnow().date()
    created = 0
    for spec in DEMO_APPLICATIONS:
        applied = today - timedelta(days=int(spec["days_ago"]))
        applied_at = datetime.combine(applied, time(9, 30), tzinfo=timezone.utc)
        follow_up = None
        if "follow_up_in" in spec:
            follow_up = (today + timedelta(days=int(spec["follow_up_in"]))).isoformat()
        application_id = create_application(
            conn,
            user_id,
            company=str(spec["company"]),
            role=str(spec["role"]),
            location=str(spec["location"]),
            applied_on=applied.isoformat(),
            url=str(spec["url"]),
            source=str(spec["source"]),
            notes=str(spec["notes"]),
            follow_up_on=follow_up,
            note="Application sent.",
            when=applied_at,
        )
        for status, offset, note in spec["path"]:
            moved_at = applied_at + timedelta(days=int(offset))
            move_stage(conn, user_id, application_id, str(status), str(note), when=moved_at)
        created += 1
    return created


def create_demo_user(conn, display_name="Demo visitor"):
    from .models import create_user

    user_id = create_user(
        conn,
        email=demo_email(),
        display_name=display_name,
        # Nobody knows this password, including us: the demo button signs in
        # without one.
        password_hash=hash_password(new_token()),
        is_demo=True,
    )
    seed_demo_data(conn, user_id)
    return user_id
