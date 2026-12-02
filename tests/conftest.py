from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from warm_intros.models import ClientProfile, Position, Profile
from warm_intros.playbooks import Context
from warm_intros.providers import CallMeter, MockPeopleSearch, MockProfileSource
from warm_intros.targeting import Targeting

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample"
TODAY = date(2026, 11, 30)


@pytest.fixture(scope="session", autouse=True)
def sample_data() -> Path:
    if not (DATA / "meta.json").exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_sample_data.py")], check=True)
    return DATA


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture
def ctx() -> Context:
    meter = CallMeter()
    return Context(
        profiles=MockProfileSource(DATA, meter),
        people=MockPeopleSearch(DATA, meter),
        client=ClientProfile.from_dict(load("client_profile.json")),
        targeting=Targeting.load(ROOT / "examples" / "targeting" / "brand_side_client.json"),
        today=date.fromisoformat(load("meta.json")["as_of"]),
        meter=meter,
    )


@pytest.fixture
def contact_url() -> str:
    return load("meta.json")["contact_url"]


@pytest.fixture
def client_profile() -> ClientProfile:
    return ClientProfile(
        name="Example Client",
        target_industries=["Retail"],
        target_title_words=["marketing"],
        anti_icp_company_types=["Agency"],
    )


def person(name: str, *positions: Position, industry: str = "Retail",
           company_type: str = "Retail") -> Profile:
    return Profile(profile_url=f"https://network.example.com/in/{name.lower()}", name=name,
                   industry=industry, company_type=company_type, positions=list(positions))


def role(company: str, cid: str, start: str, end: str = "", title: str = "Marketing Lead",
         page: bool = True, emp: str = "") -> Position:
    return Position(company=company, company_id=cid,
                    company_page=f"https://network.example.com/company/{cid}" if page else "",
                    title=title, start=start, end=end, employment_type=emp)
