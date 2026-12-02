"""Warm-intro discovery: three provenance-tagged playbooks plus referral discovery."""

from __future__ import annotations

from .judging import judge
from .playbooks import (
    EX_COLLEAGUE,
    POST_ENGAGEMENT,
    RECOMMENDATION,
    Context,
    RunReport,
    run_playbook,
)
from .referrals import Referral, detect, is_logistics_only
from .slots import fill_slots
from .store import Store

__all__ = [
    "EX_COLLEAGUE",
    "POST_ENGAGEMENT",
    "RECOMMENDATION",
    "Context",
    "Referral",
    "RunReport",
    "Store",
    "detect",
    "fill_slots",
    "is_logistics_only",
    "judge",
    "run_playbook",
]
