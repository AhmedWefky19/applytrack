"""The five stages, and the labels and colours that go with them."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Stage:
    key: str
    label: str
    hint: str
    order: int
    terminal: bool
    active: bool

    @property
    def css(self):
        return f"stage-{self.key}"


STAGES = (
    Stage("sent", "Sent", "The application is in. Waiting for a first reply.", 0, False, True),
    Stage("replied", "Replied", "Someone wrote back: a screen, a form, a question.", 1, False, True),
    Stage("interview", "Interview", "A call, a task or a panel is booked.", 2, False, True),
    Stage("offer", "Offer", "An offer is on the table.", 3, True, False),
    Stage("rejected", "Rejected", "Closed. Keep it for the numbers, not the hope.", 4, True, False),
)

STAGE_KEYS = tuple(stage.key for stage in STAGES)
STAGE_BY_KEY = {stage.key: stage for stage in STAGES}


def order_sql():
    """A CASE that sorts rows by stage in pipeline order, not by name."""
    branches = " ".join(f"WHEN '{stage.key}' THEN {stage.order}" for stage in STAGES)
    return f"CASE status {branches} ELSE {len(STAGES)} END"

SOURCES = (
    ("linkedin", "LinkedIn"),
    ("indeed", "Indeed"),
    ("company", "Company website"),
    ("referral", "Referral"),
    ("email", "Email"),
    ("agency", "Recruiter / agency"),
    ("other", "Other"),
)
SOURCE_LABELS = dict(SOURCES)


def label(key):
    stage = STAGE_BY_KEY.get(key)
    return stage.label if stage else key.title()


def is_terminal(key):
    stage = STAGE_BY_KEY.get(key)
    return bool(stage and stage.terminal)


def source_label(key):
    return SOURCE_LABELS.get(key, "Other")


def valid_stage(key):
    return key in STAGE_BY_KEY


def valid_source(key):
    return key in SOURCE_LABELS
