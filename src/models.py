"""Validated data shared by discovery, resume drafting, and MCP tools."""

from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Track = Literal["industry", "research"]
WorkMode = Literal["onsite", "hybrid", "remote"]
SourceType = Literal["auto", "html", "rss", "json", "browser"]


class StrictModel(BaseModel):
    """Fail on unknown fields so configuration typos cannot go unnoticed."""

    model_config = ConfigDict(extra="forbid")


class DateWindow(StrictModel):
    """A preferred range for when an internship may start."""

    earliest: date
    latest: date

    @field_validator("earliest", "latest", mode="before")
    @classmethod
    def parse_date(cls, value: object) -> date:
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, str):
            for format_string in ("%Y-%m-%d", "%d-%m-%Y"):
                try:
                    return datetime.strptime(value, format_string).date()
                except ValueError:
                    pass
        raise ValueError("use YYYY-MM-DD or DD-MM-YYYY")

    @model_validator(mode="after")
    def check_order(self) -> DateWindow:
        if self.earliest > self.latest:
            raise ValueError("earliest date must be on or before latest date")
        return self


class NamedTerm(StrictModel):
    season: Literal["spring", "summer", "fall", "autumn", "winter"]
    year: int

    @field_validator("year")
    @classmethod
    def current_or_future_year(cls, value: int) -> int:
        if value < date.today().year:
            raise ValueError("target term cannot be in a past year")
        return value


class StartPreferences(StrictModel):
    include_immediate: bool = False
    terms: list[NamedTerm] = Field(default_factory=list)
    date_windows: list[DateWindow] = Field(default_factory=list)


class DurationWeeks(StrictModel):
    min: int | None = Field(default=None, ge=1)
    max: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_order(self) -> DurationWeeks:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("minimum duration cannot exceed maximum duration")
        return self


class Eligibility(StrictModel):
    degree_level: NonEmptyText | None = None
    graduation_year: int | None = None
    start_preferences: StartPreferences = Field(default_factory=StartPreferences)
    duration_weeks: DurationWeeks = Field(default_factory=DurationWeeks)


class LocationPreferences(StrictModel):
    home_country: NonEmptyText | None = None
    cities: list[NonEmptyText] = Field(default_factory=list)
    countries: list[NonEmptyText] = Field(default_factory=list)
    include_other_countries: bool = False
    domestic_work_modes: list[WorkMode] = Field(default_factory=list)
    international_work_modes: list[WorkMode] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_international(self) -> LocationPreferences:
        if self.include_other_countries and self.international_work_modes and not self.home_country:
            raise ValueError("home_country is required to distinguish international roles")
        return self


class SeedSource(StrictModel):
    url: AnyHttpUrl
    track: Track
    source_type: SourceType = "auto"


class Schedule(StrictModel):
    enabled: bool = False
    timezone: NonEmptyText = "Asia/Kolkata"
    frequency: Literal["daily", "weekly", "custom"] | None = None
    cron_expression: NonEmptyText | None = None

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("use a valid IANA time zone") from exc
        return value

    @model_validator(mode="after")
    def check_frequency(self) -> Schedule:
        if self.enabled and self.frequency is None:
            raise ValueError("frequency is required when the schedule is enabled")
        if self.frequency == "custom":
            if self.cron_expression is None:
                raise ValueError("cron_expression is required for a custom schedule")
            parts = self.cron_expression.split()
            if len(parts) != 5 or any(re.fullmatch(r"[0-9*/,-]+", part) is None for part in parts):
                raise ValueError("cron_expression must use five standard cron fields")
        elif self.cron_expression is not None:
            raise ValueError("cron_expression is only used with a custom schedule")
        return self


class Profile(StrictModel):
    target_domains: list[NonEmptyText] = Field(default_factory=list)
    tracks: list[Track] = Field(min_length=1)
    opportunity_types: list[Literal["internship"]] = Field(min_length=1)
    skills: list[NonEmptyText] = Field(default_factory=list)
    eligibility: Eligibility = Field(default_factory=Eligibility)
    location_preferences: LocationPreferences = Field(default_factory=LocationPreferences)
    exclude_keywords: list[NonEmptyText] = Field(default_factory=list)
    seed_sources: list[SeedSource] = Field(default_factory=list)
    resume_pdf: str | None = None
    project_facts_file: str | None = None
    schedule: Schedule = Field(default_factory=Schedule)


class SupportedStatement(StrictModel):
    statement: NonEmptyText
    evidence: list[NonEmptyText] = Field(default_factory=list)


class TechnicalDecision(StrictModel):
    decision: NonEmptyText
    reason: NonEmptyText
    tradeoff: NonEmptyText


class Challenge(StrictModel):
    problem: NonEmptyText
    response: NonEmptyText
    outcome: NonEmptyText


class Outcome(SupportedStatement):
    metric: NonEmptyText | None = None


class Project(StrictModel):
    id: NonEmptyText
    title: NonEmptyText
    dates: NonEmptyText
    role: NonEmptyText
    team_size: int | None = Field(default=None, ge=1)
    summary: NonEmptyText
    technologies: list[NonEmptyText] = Field(default_factory=list)
    contributions: list[SupportedStatement] = Field(default_factory=list)
    technical_decisions: list[TechnicalDecision] = Field(default_factory=list)
    challenges: list[Challenge] = Field(default_factory=list)
    outcomes: list[Outcome] = Field(default_factory=list)
    links: list[NonEmptyText] = Field(default_factory=list)
    interview_notes: str = ""


class ProjectFacts(StrictModel):
    version: Literal[1]
    projects: list[Project] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_ids(self) -> ProjectFacts:
        ids = [project.id for project in self.projects]
        if len(ids) != len(set(ids)):
            raise ValueError("project ids must be unique")
        return self


class InternshipMatch(StrictModel):
    title: NonEmptyText
    organization: NonEmptyText
    track: Track
    url: AnyHttpUrl
    deadline: date | None = None
    stipend_or_funding: NonEmptyText | None = None
    location: NonEmptyText | None = None
    matched_skills: list[NonEmptyText] = Field(default_factory=list)
    missing_requirements: list[NonEmptyText] = Field(default_factory=list)
    relevance_score: int = Field(ge=1, le=10)
    why_it_fits: NonEmptyText
    source_url: AnyHttpUrl | None = None
    source_excerpt: NonEmptyText | None = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
