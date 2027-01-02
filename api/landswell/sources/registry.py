"""One place to look up the connector for an ATS or a job site."""

from landswell.sources.ashby import AshbySource
from landswell.sources.base import Ats, JobSite, JobSource, Site
from landswell.sources.greenhouse import GreenhouseSource
from landswell.sources.himalayas import Himalayas
from landswell.sources.lever import LeverSource
from landswell.sources.personio import PersonioSource
from landswell.sources.platsbanken import Platsbanken
from landswell.sources.public_sector import PublicSector
from landswell.sources.recruitee import RecruiteeSource
from landswell.sources.smartrecruiters import SmartRecruitersSource
from landswell.sources.teamtailor import TeamtailorSource
from landswell.sources.workable import WorkableSource

SOURCES: dict[Ats, JobSource] = {
    "greenhouse": GreenhouseSource(),
    "lever": LeverSource(),
    "ashby": AshbySource(),
    "recruitee": RecruiteeSource(),
    "teamtailor": TeamtailorSource(),
    "workable": WorkableSource(),
    "smartrecruiters": SmartRecruitersSource(),
    "personio": PersonioSource(),
}
READERS: dict[Site, JobSite] = {
    "platsbanken": Platsbanken(),
    "himalayas": Himalayas(),
    "valtiolle": PublicSector("valtiolle", "valtiolle.fi"),
    "kuntarekry": PublicSector("kuntarekry", "kuntarekry.fi"),
}


def reader_of(site: Site) -> JobSite:
    return READERS[site]


def source_for(ats: Ats) -> JobSource:
    return SOURCES[ats]
