"""Regression checks for the data accepted at the discovery boundary."""

from datetime import date
from pathlib import Path
import unittest

from pydantic import ValidationError
import yaml

from src.models import DateWindow, Eligibility, InternshipMatch, NamedTerm, Profile, ProjectFacts, Schedule


ROOT = Path(__file__).resolve().parents[1]


class ModelTests(unittest.TestCase):
    def test_current_configuration_files_validate(self) -> None:
        profile = Profile.model_validate(yaml.safe_load((ROOT / "profile.yaml").read_text()))
        facts = ProjectFacts.model_validate(yaml.safe_load((ROOT / "project_facts.yaml").read_text()))

        self.assertEqual(profile.location_preferences.domestic_work_modes, ["remote"])
        self.assertTrue(profile.eligibility.start_preferences.include_immediate)
        self.assertEqual(profile.eligibility.start_preferences.terms[0].year, 2027)
        self.assertEqual(facts.projects, [])

    def test_date_windows_accept_both_formats_and_reject_reverse_order(self) -> None:
        window = DateWindow(earliest="01-05-2027", latest="2027-08-31")
        self.assertEqual(window.earliest.isoformat(), "2027-05-01")

        with self.assertRaises(ValidationError):
            DateWindow(earliest="2027-08-31", latest="01-05-2027")

    def test_requested_term_cannot_be_in_the_past(self) -> None:
        current_year = date.today().year
        self.assertEqual(NamedTerm(season="summer", year=current_year).year, current_year)
        with self.assertRaises(ValidationError):
            NamedTerm(season="summer", year=current_year - 1)
        self.assertEqual(Eligibility(graduation_year=current_year - 10).graduation_year, current_year - 10)

    def test_internship_match_validates_fields_but_allows_low_score(self) -> None:
        data = {
            "title": "Backend Intern",
            "organization": "Example Lab",
            "track": "research",
            "url": "https://example.org/internship",
            "relevance_score": 5,
            "why_it_fits": "Matches backend experience.",
        }
        self.assertEqual(InternshipMatch.model_validate(data).relevance_score, 5)

        for change in (
            {"relevance_score": 11},
            {"track": "internship"},
            {"url": "ftp://example.org/internship"},
            {"title": "   "},
            {"unknown_field": "ignored?"},
        ):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                InternshipMatch.model_validate(data | change)

    def test_optional_lists_are_independent(self) -> None:
        data = {
            "title": "Backend Intern",
            "organization": "Example",
            "track": "industry",
            "url": "https://example.org/job",
            "relevance_score": 8,
            "why_it_fits": "Matches backend experience.",
        }
        first = InternshipMatch.model_validate(data)
        second = InternshipMatch.model_validate(data)
        first.matched_skills.append("Python")
        self.assertEqual(second.matched_skills, [])

    def test_schedule_requires_frequency_and_custom_cron(self) -> None:
        with self.assertRaises(ValidationError):
            Schedule(enabled=True, timezone="Asia/Kolkata")
        self.assertEqual(Schedule(enabled=True, frequency="daily").frequency, "daily")
        self.assertEqual(
            Schedule(enabled=True, frequency="custom", cron_expression="0 9 * * 1-5").cron_expression,
            "0 9 * * 1-5",
        )
        for data in (
            {"enabled": True, "frequency": "custom"},
            {"enabled": True, "frequency": "custom", "cron_expression": "0 9 * *"},
            {"enabled": True, "frequency": "daily", "cron_expression": "0 9 * * *"},
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                Schedule.model_validate(data)

    def test_project_ids_must_be_unique(self) -> None:
        project = {
            "id": "demo",
            "title": "Demo",
            "dates": "ongoing",
            "role": "developer",
            "summary": "Built a documented prototype.",
        }
        self.assertEqual(len(ProjectFacts.model_validate({"version": 1, "projects": [project]}).projects), 1)
        with self.assertRaises(ValidationError):
            ProjectFacts.model_validate({"version": 1, "projects": [project, project]})


if __name__ == "__main__":
    unittest.main()
