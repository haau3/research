"""The Library: its check refuses each kind of bad entry and passes a good one, its pages list every
approved entry and never a draft, its entries are a bibliography pandoc reads, and its search and
drafting scripts treat what they read as they say. Nothing here calls the network or a model.

    uv run python -m unittest discover -s tests -p test_library.py
"""

from __future__ import annotations

import contextlib
import copy
import datetime as dt
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import library  # noqa: E402
import library_draft  # noqa: E402
import library_search  # noqa: E402

THEMES = {t["id"] for t in library.themes()}
VALIDATOR = library.csl_validator()
SUMMARY = "The survey found that a quarter of caregivers who use chatbots use them for caregiving."


def approved_entry(**changes) -> dict:
    """One good, approved entry. Each test changes what its case needs."""
    entry = {
        "id": "rivera2026caregivers",
        "type": "article-journal",
        "title": "Caregivers and chatbots: a test record",
        "author": [{"family": "Rivera", "given": "Ana"}, {"literal": "A Study Group"}],
        "issued": {"date-parts": [[2026, 9, 23]]},
        "container-title": "A Journal",
        "DOI": "10.1234/test.1",
        "PMID": "12345678",
        "custom": {
            "summary": SUMMARY,
            "themes": ["caregiving-and-ai"],
            "evidence": "survey",
            "studied": "adults caring for another adult",
            "sample": {"n": 1300, "of": "caregivers"},
            "peer-reviewed": True,
            "read": "abstract",
            "headings": [{"id": "D017028", "name": "Caregivers", "major": True}],
            "checked": "2026-11-27",
            "found": "search 2026-11-27",
            "drafted-by": "claude-opus-5-5",
            "approved": "2026-11-28",
            "approved-summary": library.fingerprint(SUMMARY),
        },
    }
    entry.update({k: v for k, v in changes.items() if k != "custom"})
    entry["custom"].update(changes.get("custom", {}))
    return entry


def draft_entry(**changes) -> dict:
    entry = approved_entry(id="chen2025voice", DOI="10.1234/test.2", PMID="87654321", title="A voice assistant for carers")
    for key in ("approved", "approved-summary"):
        entry["custom"].pop(key)
    entry["custom"]["draft"] = True
    entry["custom"]["review-note"] = "Check the sample."
    entry.update({k: v for k, v in changes.items() if k != "custom"})
    entry["custom"].update(changes.get("custom", {}))
    return entry


def problems(entry: dict) -> list[str]:
    return library.entry_problems(entry, THEMES, VALIDATOR)


def datacite_record(number: str = "2612.00001", **changes) -> dict:
    """A made-up record, shaped as DataCite gives an arXiv paper's (read 2026-12-02): HTML escapes in
    the abstract, two versions' dates, a person and an organisation, and a published version."""
    record = {
        "doi": f"10.48550/arxiv.{number}",
        "identifiers": [{"identifier": number, "identifierType": "arXiv"}],
        "titles": [{"title": "Chatbots and carers: a test record"}],
        "creators": [
            {"name": "Rivera, Ana", "givenName": "Ana", "familyName": "Rivera", "nameType": "Personal"},
            {"name": "A Study Group", "nameType": "Organizational"},
        ],
        "descriptions": [
            {"description": "Carers asked a chatbot &amp; scored\n its answers (&gt;0.9).", "descriptionType": "Abstract"},
            {"description": "12 pages, 3 figures", "descriptionType": "Other"},
        ],
        "dates": [
            {"date": "2026-03-20T14:58:10Z", "dateType": "Submitted", "dateInformation": "v2"},
            {"date": "2025-06-18T01:16:09Z", "dateType": "Submitted", "dateInformation": "v1"},
            {"date": "2025-06-19T00:12:02Z", "dateType": "Updated", "dateInformation": "v1"},
            {"date": "2025-06", "dateType": "Available", "dateInformation": "v1"},
        ],
        "registered": "2025-06-19T01:35:18.000Z",
        "relatedIdentifiers": [{"relationType": "IsVersionOf", "relatedIdentifier": "10.1234/journal.1", "relatedIdentifierType": "DOI"}],
    }
    record.update(changes)
    return record


def answered(payload: dict) -> bytes:
    return json.dumps(payload).encode()


def refused(url: str, code: int = 403, page: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "refused", None, io.BytesIO(page))


def library_in(test: unittest.TestCase, references: list | None = None) -> Path:
    """The Library's files in a folder of the test's own, so nothing touches the real ones."""
    folder = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, folder)
    library.dump(folder / "references.json", references or [])
    for name in ("screened-out.json", "searches.json"):
        library.dump(folder / name, [])
    for name, path in (("REFERENCES", "references.json"), ("SCREENED_OUT", "screened-out.json"), ("SEARCHES", "searches.json"), ("CACHE", "cache")):
        patcher = mock.patch.object(library, name, folder / path)
        patcher.start()
        test.addCleanup(patcher.stop)
    return folder


def arxiv_entry(number: str = "2612.00001") -> dict:
    """An approved entry for an arXiv preprint."""
    entry = approved_entry(
        id="rivera2025chatbots", type="article", publisher="arXiv", number=number,
        DOI=f"10.48550/arXiv.{number}", URL=f"https://arxiv.org/abs/{number}",
    )
    for key in ("PMID", "container-title"):
        entry.pop(key)
    return entry


class TheCheck(unittest.TestCase):
    def test_the_repositorys_own_library_passes(self) -> None:
        self.assertEqual(library.check_all(), [])

    def test_a_good_approved_entry_and_a_good_draft_pass(self) -> None:
        # The controls for every refusal below.
        self.assertEqual(problems(approved_entry()), [])
        self.assertEqual(problems(draft_entry()), [])

    def test_each_missing_required_field_is_named(self) -> None:
        for field in ("id", "type", "title", "author", "issued"):
            with self.subTest(field=field):
                entry = approved_entry()
                entry.pop(field)
                self.assertIn(f"missing {field}", problems(entry))
        entry = approved_entry()
        entry.pop("DOI")
        self.assertIn("missing DOI or URL", problems(entry))
        self.assertEqual(problems(approved_entry(URL="https://example.org/report")), [])
        for field in library.CUSTOM_REQUIRED:
            with self.subTest(field=field):
                entry = approved_entry()
                entry["custom"].pop(field)
                self.assertIn(f"missing custom.{field}", problems(entry))

    def test_an_entry_with_no_approval_is_named(self) -> None:
        entry = approved_entry()
        for key in ("approved", "approved-summary"):
            entry["custom"].pop(key)
        self.assertIn("is neither a draft nor approved", problems(entry))

    def test_a_draft_that_is_also_approved_is_named(self) -> None:
        entry = approved_entry(custom={"draft": True})
        self.assertIn("is both a draft and approved", problems(entry))

    def test_a_summary_changed_after_its_approval_is_named(self) -> None:
        entry = approved_entry(custom={"summary": SUMMARY + " One more sentence."})
        self.assertIn("its summary has changed since it was approved", problems(entry))

    def test_an_abstract_anywhere_is_named(self) -> None:
        self.assertIn("carries an abstract (summaries are in our own words)", problems(approved_entry(abstract="Theirs.")))
        inside = problems(approved_entry(custom={"abstract": "Theirs."}))
        self.assertIn("carries an abstract (summaries are in our own words)", inside)
        self.assertIn("unknown field custom.abstract", inside)

    def test_a_field_csl_does_not_define_is_refused_by_its_schema(self) -> None:
        found = problems(approved_entry(journal="A Journal"))
        self.assertTrue(any(p.startswith("CSL schema") and "journal" in p for p in found), found)

    def test_values_outside_the_librarys_lists_are_named(self) -> None:
        cases = {
            "custom.themes: unknown theme 'gardening'": {"themes": ["gardening"]},
            "custom.evidence: 'anecdote' is not a kind of evidence the Library uses": {"evidence": "anecdote"},
            "custom.read is not 'full' or 'abstract'": {"read": "skimmed"},
            "custom.peer-reviewed is not true or false": {"peer-reviewed": "yes"},
            "custom.checked is not a date (YYYY-MM-DD)": {"checked": "last week"},
            "custom.found is neither 'seed' nor 'search YYYY-MM-DD'": {"found": "a friend"},
            "custom.sample is not {n: a whole number, of: what was counted}": {"sample": {"n": "many", "of": "people"}},
        }
        for expected, change in cases.items():
            with self.subTest(expected=expected):
                self.assertIn(expected, problems(approved_entry(custom=change)))
        bad_heading = problems(approved_entry(custom={"headings": [{"id": "caregivers", "name": "Caregivers", "major": False}]}))
        self.assertTrue(any("is not an NLM heading" in p for p in bad_heading))

    def test_the_same_paper_twice_is_named(self) -> None:
        twice = [approved_entry(), approved_entry(id="rivera2026caregiversb", DOI="10.1234/TEST.1")]
        found = library.check_entries(twice, THEMES)
        self.assertTrue(any("doi:10.1234/test.1 is also" in p for p in found), found)
        self.assertEqual(library.check_entries([approved_entry(), draft_entry()], THEMES), [])

    def test_a_screened_out_paper_needs_a_listed_reason(self) -> None:
        good = {"title": "A paper", "pmid": "1", "reason": library.REASONS[0], "note": "", "search": "2026-11-27"}
        self.assertEqual(library.check_screened_out([good]), [])
        self.assertTrue(library.check_screened_out([dict(good, reason="did not like it")]))
        self.assertTrue(library.check_screened_out([{k: v for k, v in good.items() if k != "pmid"}]))


class TheSearches(unittest.TestCase):
    def test_an_area_is_searched_at_most_once_a_day(self) -> None:
        one = {"area": "caregiving-and-ai", "date": "2026-11-27", "window": {"from": "2026-11-20", "to": "2026-11-27"}}
        # The controls: one search, and two areas the same day.
        self.assertEqual(library.check_searches([one]), [])
        self.assertEqual(library.check_searches([one, dict(one, area="dementia-caregiving")]), [])
        self.assertEqual(library.check_searches([one, dict(one)]), ["searches.json: caregiving-and-ai is searched twice on 2026-11-27"])
        self.assertEqual(library.check_searches([{"area": "x"}]), ["searches.json: every search needs a date"])

    def test_a_second_search_the_same_day_changes_nothing(self) -> None:
        today = library_search.dt.datetime.now(library_search.dt.timezone.utc).date().isoformat()
        searched = [{"area": "caregiving-and-ai", "date": today, "window": {"from": today, "to": today}}]
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        library.dump(folder / "searches.json", searched)
        output = folder / "github-output"
        with mock.patch.object(library, "SEARCHES", folder / "searches.json"), \
                mock.patch.object(library_search, "run_search") as run_search, \
                mock.patch.dict(library_search.os.environ, {"GITHUB_OUTPUT": str(output)}):
            self.assertEqual(library_search.main(["search", "--area", "caregiving-and-ai"]), 0)
        run_search.assert_not_called()
        self.assertFalse(output.exists())
        # The control: last searched yesterday, so today's search runs and says so to the workflow.
        yesterday = (library_search.dt.date.fromisoformat(today) - library_search.dt.timedelta(days=1)).isoformat()
        library.dump(folder / "searches.json", [dict(searched[0], date=yesterday, window={"from": yesterday, "to": yesterday})])
        with mock.patch.object(library, "SEARCHES", folder / "searches.json"), \
                mock.patch.object(library_search, "run_search", return_value={"databases": []}) as run_search, \
                mock.patch.dict(library_search.os.environ, {"GITHUB_OUTPUT": str(output)}):
            self.assertEqual(library_search.main(["search", "--area", "caregiving-and-ai"]), 0)
        run_search.assert_called_once()
        self.assertEqual(output.read_text(), "searched=true\n")


class ThePullRequestText(unittest.TestCase):
    def test_a_text_too_long_for_github_counts_the_set_aside_papers_then_names_the_drafts(self) -> None:
        def body(level: str) -> str:
            return {"full": "x" * 500, "no-screened-list": "y" * 300, "draft-titles": "z" * 100}[level]

        with mock.patch.object(library, "_pr_body", side_effect=body):
            self.assertEqual(library.pr_body(limit=1000), "x" * 500)
            self.assertEqual(library.pr_body(limit=400), "y" * 300)
            self.assertEqual(library.pr_body(limit=150), "z" * 100)
            cut = library.pr_body(limit=60)
        self.assertLessEqual(len(cut), 60 + len("\n\n…cut short to fit: read the drafts in `library/references.json`.\n"))

    def test_the_real_text_fits(self) -> None:
        self.assertLessEqual(len(library.pr_body()), library.PR_BODY_LIMIT)


class ThePages(unittest.TestCase):
    area = {"id": "caregiving-and-ai", "theme": "caregiving-and-ai", "title": "Caregiving and AI"}
    names = {t["id"]: t["name"] for t in library.themes()}

    def test_an_area_lists_its_approved_entries_and_never_a_draft(self) -> None:
        entries = [approved_entry(), draft_entry()]
        listed, drafts = library.area_entries(self.area, entries, drafts=False)
        self.assertEqual([e["id"] for e in listed], ["rivera2026caregivers"])
        self.assertEqual(drafts, [])
        page = library.entries_section(listed, drafts, self.names, self.area)
        self.assertIn('id="entry-rivera2026caregivers"', page)
        self.assertNotIn("chen2025voice", page)

    def test_the_review_view_shows_drafts_first_and_numbered(self) -> None:
        listed, drafts = library.area_entries(self.area, [approved_entry(), draft_entry()], drafts=True)
        page = library.entries_section(listed, drafts, self.names, self.area)
        self.assertLess(page.index("chen2025voice"), page.index("rivera2026caregivers"))
        self.assertIn("Draft 1, for review.", page)

    def test_the_built_pages_list_every_approved_entry_and_no_draft(self) -> None:
        library.build(drafts=False)
        entries = library.load(library.REFERENCES)
        for area in library.areas():
            page = (library.LIBRARY / area["id"] / "_entries.md").read_text()
            for entry in entries:
                if area["theme"] not in entry["custom"]["themes"]:
                    continue
                with self.subTest(entry=entry["id"]):
                    if library.is_approved(entry):
                        self.assertIn(f'id="entry-{entry["id"]}"', page)
                    else:
                        self.assertNotIn(f'id="entry-{entry["id"]}"', page)

    def test_newest_first(self) -> None:
        older = approved_entry(id="a", issued={"date-parts": [[2024]]})
        newer = approved_entry(id="b", issued={"date-parts": [[2026, 1, 2]]})
        self.assertEqual([e["id"] for e in library.newest_first([older, newer])], ["b", "a"])

    def test_others_words_are_escaped(self) -> None:
        entry = approved_entry(title="A <script>x</script> and $T^2$ test")
        html = library.entry_html(entry, self.names)
        self.assertNotIn("<script>x", html)
        self.assertIn("&lt;script&gt;", html)

    def test_each_entry_is_marked_up_as_a_scholarly_article_with_its_identifiers(self) -> None:
        report = approved_entry(id="network2026survey", type="report", URL="https://example.org/r", publisher="A Network")
        report.pop("DOI")
        report.pop("PMID")
        report.pop("container-title")
        block = library.json_ld(self.area, [approved_entry(), report], self.names)
        data = json.loads(re.search(r"<script type=\"application/ld\+json\">\n(.*)\n</script>", block, re.S).group(1))
        self.assertEqual(data["@type"], "CollectionPage")
        items = [i["item"] for i in data["mainEntity"]["itemListElement"]]
        self.assertEqual([i["@type"] for i in items], ["ScholarlyArticle", "Report"])
        self.assertIn({"@type": "PropertyValue", "propertyID": "DOI", "value": "10.1234/test.1"}, items[0]["identifier"])
        self.assertIn("D017028", [t["termCode"] for t in items[0]["about"]])
        # Our summary is never given as the work's own description.
        self.assertNotIn(SUMMARY, block)

    def test_library_pages_never_turn_on_scholar_tags(self) -> None:
        for page in [library.LIBRARY / "index.qmd", *library.LIBRARY.glob("*/index.qmd")]:
            with self.subTest(page=page.name):
                self.assertNotIn("google-scholar", page.read_text())


class ApprovingAndDropping(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.references = self.folder / "references.json"
        self.screened = self.folder / "screened-out.json"
        library.dump(self.references, [approved_entry(), draft_entry()])
        library.dump(self.screened, [])
        for name, path in (("REFERENCES", self.references), ("SCREENED_OUT", self.screened)):
            patcher = mock.patch.object(library, name, path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_approving_a_draft_records_the_day_and_its_summary(self) -> None:
        self.assertEqual(library.approve(["chen2025voice"], "2026-11-29"), [])
        entry = next(e for e in library.load(self.references) if e["id"] == "chen2025voice")
        self.assertEqual(entry["custom"]["approved"], "2026-11-29")
        self.assertEqual(entry["custom"]["approved-summary"], library.fingerprint(SUMMARY))
        self.assertNotIn("draft", entry["custom"])
        self.assertNotIn("review-note", entry["custom"])
        self.assertEqual(problems(entry), [])

    def test_only_a_draft_can_be_approved(self) -> None:
        self.assertEqual(library.approve(["rivera2026caregivers"], "2026-11-29"), ["rivera2026caregivers: not a draft"])
        self.assertEqual(library.approve(["nobody"], "2026-11-29"), ["nobody: no such entry"])

    def test_dropping_a_draft_moves_it_to_the_screened_out_list(self) -> None:
        self.assertEqual(library.drop(["chen2025voice"], "out of scope on reading", "2026-11-29"), [])
        self.assertEqual([e["id"] for e in library.load(self.references)], ["rivera2026caregivers"])
        row = library.load(self.screened)[0]
        self.assertEqual((row["doi"], row["reason"], row["note"]), ("10.1234/test.2", "removed on review", "out of scope on reading"))
        self.assertEqual(library.check_screened_out([row]), [])

    def test_an_approved_entry_found_twice_is_set_aside_with_its_reason(self) -> None:
        reason = "the same work as another entry"
        self.assertEqual(library.drop(["rivera2026caregivers"], "the preprint of chen2025voice", "2026-11-29", reason), [])
        self.assertEqual([e["id"] for e in library.load(self.references)], ["chen2025voice"])
        self.assertEqual(library.load(self.screened)[0]["reason"], reason)
        # The control: a reason the Library does not list changes nothing.
        self.assertEqual(library.drop(["chen2025voice"], "x", "2026-11-29", "did not like it"), ["'did not like it' is not a listed reason"])
        self.assertEqual(len(library.load(self.references)), 1)


class AsABibliography(unittest.TestCase):
    """A note cites from the Library's file, so pandoc must read every entry in it."""

    def cite(self, bibliography: Path, markdown: str) -> str:
        quarto = shutil.which("quarto")
        self.assertIsNotNone(quarto, "quarto is not on PATH (uv run puts it there)")
        result = subprocess.run(
            [quarto, "pandoc", "-f", "markdown", "-t", "plain", "--citeproc", f"--bibliography={bibliography}"],
            input=markdown, capture_output=True, text=True, check=True,
        )
        return result.stdout

    def test_an_entry_is_cited_with_our_fields_beside_it(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        library.dump(folder / "references.json", [approved_entry()])
        out = self.cite(folder / "references.json", "As shown [@rivera2026caregivers].\n")
        self.assertIn("(Rivera and A Study Group 2026)", out)
        self.assertIn("Caregivers and Chatbots", out)

    def test_every_entry_in_the_library_is_read(self) -> None:
        entries = library.load(library.REFERENCES)
        if not entries:
            self.skipTest("the Library holds no entry yet")
        out = self.cite(library.REFERENCES, "---\nnocite: '@*'\n---\n\nAll of them.\n")
        for entry in entries[:50]:
            with self.subTest(entry=entry["id"]):
                self.assertIn(str(library.date_parts(entry)[0]), out)


class TheSearch(unittest.TestCase):
    def test_a_sources_record_is_cut_to_csl_and_loses_its_abstract(self) -> None:
        crossref = {
            "type": "journal-article", "title": "A <i>tagged</i> title", "abstract": "<jats:p>Theirs</jats:p>",
            "author": [{"family": "Rivera", "given": "Ana", "ORCID": "x", "sequence": "first"}],
            "issued": {"date-parts": [[2026, 9]]}, "DOI": "10.1234/x", "volume": 21, "reference": [1, 2], "funder": [],
        }
        csl = library_search.clean_csl(crossref)
        self.assertEqual(csl["type"], "article-journal")
        self.assertEqual(csl["title"], "A tagged title")
        self.assertEqual(csl["author"], [{"family": "Rivera", "given": "Ana"}])
        self.assertEqual(csl["volume"], "21")
        self.assertNotIn("abstract", csl)
        self.assertNotIn("reference", csl)
        self.assertEqual(list(VALIDATOR.iter_errors(dict(csl, id="x"))), [])

    def test_a_citation_key_a_person_can_read(self) -> None:
        csl = {"author": [{"family": "van der Berg"}], "issued": {"date-parts": [[2026]]}, "title": "The caregivers' chatbot"}
        self.assertEqual(library_search.entry_id(csl, set()), "van2026caregivers")
        self.assertEqual(library_search.entry_id(csl, {"van2026caregivers"}), "van2026caregiversa")

    def candidate(self, key: str, source: str, title: str, doi: str | None = None, **extra) -> dict:
        csl = {"title": title, "DOI": doi} if doi else {"title": title}
        if source == "arXiv":
            csl.update({"publisher": "arXiv", "number": key.split(":", 1)[1]})
        if key.startswith("pmid:"):
            csl["PMID"] = key.split(":", 1)[1]
        return {"key": key, "source": source, "csl": csl, **extra}

    def test_a_paper_held_or_set_aside_is_not_offered_again(self) -> None:
        found = [self.candidate("pmid:1", "PubMed", "One"), self.candidate("pmid:2", "PubMed", "Two")]
        kept = library_search.new_only(found, {"pmid:1"})
        self.assertEqual([c["key"] for c in kept], ["pmid:2"])
        self.assertEqual(library_search.new_only(found, set(), {"two"}), [found[0]])

    def test_a_published_paper_is_kept_over_its_preprint(self) -> None:
        journal = self.candidate("pmid:3", "PubMed", "Who Is Asking?", doi="10.1/j")
        by_doi = self.candidate("arxiv:2601.00001", "arXiv", "An older title", journal_doi="10.1/J")
        by_title = self.candidate("arxiv:2601.00002", "arXiv", "Who is asking")
        in_pubmed = self.candidate("pmid:4", "PubMed", "Who is asking?", doi="10.1101/x", pubtypes=["Preprint"])
        # Whatever the order the databases return them in.
        kept = library_search.new_only([in_pubmed, by_title, by_doi, journal], set())
        self.assertEqual([c["key"] for c in kept], ["pmid:3"])

    def test_pubmeds_record_is_read_for_headings_and_retraction(self) -> None:
        xml = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>9</PMID><Article>
          <Journal><Title>A Journal</Title></Journal><ArticleTitle>A <i>title</i></ArticleTitle>
          <Abstract><AbstractText Label="AIM">To test.</AbstractText></Abstract><Language>eng</Language>
          <PublicationTypeList><PublicationType>Journal Article</PublicationType><PublicationType>Retracted Publication</PublicationType></PublicationTypeList>
          </Article><MeshHeadingList>
          <MeshHeading><DescriptorName UI="D017028" MajorTopicYN="N">Caregivers</DescriptorName><QualifierName UI="Q1" MajorTopicYN="Y">psychology</QualifierName></MeshHeading>
          <MeshHeading><DescriptorName UI="D000368" MajorTopicYN="N">Aged</DescriptorName></MeshHeading>
          </MeshHeadingList></MedlineCitation><PubmedData><ArticleIdList>
          <ArticleId IdType="doi">10.1/x</ArticleId><ArticleId IdType="pmc">PMC1</ArticleId></ArticleIdList></PubmedData>
          </PubmedArticle></PubmedArticleSet>"""
        with mock.patch.object(library_search, "ncbi", return_value=xml):
            record = library_search.pubmed_records(["9"])[0]
        self.assertEqual(record["title"], "A title")
        self.assertEqual(record["abstract"], "AIM: To test.")
        self.assertEqual(record["headings"], [
            {"id": "D017028", "name": "Caregivers", "major": True},
            {"id": "D000368", "name": "Aged", "major": False},
        ])
        self.assertTrue(record["retracted"])
        self.assertEqual((record["doi"], record["pmcid"]), ("10.1/x", "PMC1"))

    def test_a_pages_text_leaves_out_code_and_references(self) -> None:
        page = '<html><script>var x</script><p>Kept.</p><section class="ltx_bibliography"><p>Cited.</p></section></html>'
        self.assertEqual(library_search.html_text(page), "Kept.")
        jats = b"<article><front><p>Front.</p></front><body><title>Methods</title><p>Body.</p></body><back><p>Refs.</p></back></article>"
        self.assertEqual(library_search.jats_text(jats), "Methods\nBody.")


class ARefusal(unittest.TestCase):
    """A source that refuses a request is named in the log with its answer, and a host that answers
    403 is not asked again in the run, as arXiv's rules for robots ask."""

    def setUp(self) -> None:
        library_search._refused.clear()
        self.addCleanup(library_search._refused.clear)
        for target, name in ((library_search, "wait_turn"), (library_search.time, "sleep")):
            patcher = mock.patch.object(target, name)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch(self, url: str, urlopen: mock.Mock) -> tuple[bytes | Exception, str]:
        log = io.StringIO()
        with mock.patch.object(library_search.urllib.request, "urlopen", urlopen), contextlib.redirect_stderr(log):
            try:
                result: bytes | Exception = library_search.fetch(url)
            except urllib.error.HTTPError as error:
                error.close()
                result = error
        return result, log.getvalue()

    def test_a_403_is_logged_with_its_status_and_the_start_of_its_answer(self) -> None:
        page = (
            b"<html><head><style>p { color: red }</style><script>track()</script></head><body>"
            b"<h1>Access Denied</h1><p>Accesses from your site have triggered our automatic robot "
            b"detection system. Your address: 192.0.2.10</p></body></html>"
        )
        url = "https://source.example.org/api/query?search=x"
        result, log = self.fetch(url, mock.Mock(side_effect=refused(url, 403, page)))
        self.assertIsInstance(result, urllib.error.HTTPError)
        self.assertIn("source.example.org answered HTTP 403 for /api/query: Access Denied Accesses from your site", log)
        self.assertIn("192.0.2.10", log)
        self.assertNotIn("track()", log)
        self.assertNotIn("color: red", log)

    def test_a_200_logs_nothing(self) -> None:
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b"ok"
        result, log = self.fetch("https://source.example.org/api/query", mock.Mock(return_value=answer))
        self.assertEqual((result, log), (b"ok", ""))

    def test_a_host_that_answered_403_is_not_asked_again(self) -> None:
        urlopen = mock.Mock(side_effect=refused("https://source.example.org/html/1", 403))
        self.fetch("https://source.example.org/html/1", urlopen)
        result, log = self.fetch("https://source.example.org/pdf/1", urlopen)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(result.code, 403)
        self.assertIn("source.example.org: not asked for /pdf/1, because it answered 403 earlier in this run", log)

    def test_the_control_a_404_does_not_stop_the_next_request(self) -> None:
        urlopen = mock.Mock(side_effect=refused("https://source.example.org/html/1", 404))
        self.fetch("https://source.example.org/html/1", urlopen)
        self.fetch("https://source.example.org/pdf/1", urlopen)
        self.assertEqual(urlopen.call_count, 2)

    def test_a_full_text_arxiv_refuses_is_drafted_from_the_abstract_and_says_why(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        candidate = {"key": "arxiv:2612.00001", "csl": {"publisher": "arXiv", "number": "2612.00001"}}
        urlopen = mock.Mock(side_effect=refused("https://arxiv.org/html/2612.00001", 403))
        with mock.patch.object(library_search.urllib.request, "urlopen", urlopen), contextlib.redirect_stderr(io.StringIO()):
            read = library_search.full_text(candidate, folder)
        self.assertEqual(read, ("abstract", None, "arXiv refused the full text (HTTP 403)"))
        # The PDF was not asked for after the 403.
        self.assertEqual(urlopen.call_count, 1)

    def test_the_control_a_full_text_read_gives_no_reason(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = ("<p>" + "words of a paper " * 300 + "</p>").encode()
        candidate = {"key": "arxiv:2612.00001", "csl": {"publisher": "arXiv", "number": "2612.00001"}}
        with mock.patch.object(library_search.urllib.request, "urlopen", mock.Mock(return_value=answer)):
            read, path, why = library_search.full_text(candidate, folder)
        self.assertEqual((read, why), ("full", ""))
        self.assertTrue(path.exists())


class ArXivThroughDataCite(unittest.TestCase):
    """arXiv's papers are found, re-checked and seeded from DataCite's records, and arXiv's API is
    never asked."""

    def test_a_datacite_record_becomes_the_paper_a_candidate_is_made_from(self) -> None:
        paper = library_search.arxiv_paper(datacite_record())
        self.assertEqual(paper, {
            "number": "2612.00001",
            "title": "Chatbots and carers: a test record",
            "abstract": "Carers asked a chatbot & scored its answers (>0.9).",
            # The first version's submission, not the second's.
            "published": "2025-06-18",
            "authors": [{"family": "Rivera", "given": "Ana"}, {"literal": "A Study Group"}],
            "journal_doi": "10.1234/journal.1",
        })
        # The controls: a preprint not yet published, and a record that names its number only in its DOI.
        self.assertIsNone(library_search.arxiv_paper(datacite_record(relatedIdentifiers=[]))["journal_doi"])
        self.assertEqual(library_search.arxiv_paper(datacite_record(identifiers=[]))["number"], "2612.00001")

    def test_the_candidate_has_every_field_an_entry_needs(self) -> None:
        paper = library_search.arxiv_paper(datacite_record())
        # When the DOI's CSL cannot be read, the record's own names are used.
        with mock.patch.object(library_search, "fetch", side_effect=urllib.error.URLError("down")):
            candidate = library_search.arxiv_candidate(paper)
        csl = candidate["csl"]
        self.assertEqual(candidate["key"], "arxiv:2612.00001")
        self.assertEqual(csl["issued"], {"date-parts": [[2025, 6, 18]]})
        self.assertEqual(csl["author"], [{"family": "Rivera", "given": "Ana"}, {"literal": "A Study Group"}])
        self.assertEqual((csl["DOI"], csl["URL"], csl["number"]), ("10.48550/arXiv.2612.00001", "https://arxiv.org/abs/2612.00001", "2612.00001"))
        self.assertEqual(candidate["abstract"], "Carers asked a chatbot & scored its answers (>0.9).")
        self.assertEqual(candidate["journal_doi"], "10.1234/journal.1")
        self.assertEqual(list(VALIDATOR.iter_errors(dict(csl, id="x"))), [])

    def test_the_search_asks_for_arxivs_dois_registered_in_the_window_and_reads_every_page(self) -> None:
        second = "https://api.datacite.org/dois?page%5Bcursor%5D=next-one"
        pages = [
            answered({"data": [{"attributes": datacite_record("2612.00001")}], "links": {"next": second}}),
            answered({"data": [{"attributes": datacite_record("2612.00002")}], "links": {}}),
        ]
        with mock.patch.object(library_search, "fetch", side_effect=pages) as fetch:
            papers = library_search.datacite_search("titles.title:chatbot", dt.date(2026, 11, 20), dt.date(2026, 12, 2))
        self.assertEqual([p["number"] for p in papers], ["2612.00001", "2612.00002"])
        first = urllib.parse.parse_qs(urllib.parse.urlsplit(fetch.call_args_list[0].args[0]).query)
        self.assertEqual(first["prefix"], ["10.48550"])
        self.assertEqual(first["query"], ["(titles.title:chatbot) AND registered:[2026-11-20 TO 2026-12-02]"])
        self.assertEqual(first["page[cursor]"], ["1"])
        self.assertEqual(fetch.call_args_list[1].args[0], second)
        self.assertEqual(fetch.call_args_list[0].kwargs["accept"], "application/vnd.api+json")

    def test_an_empty_page_ends_the_search_even_with_a_next_link(self) -> None:
        empty = answered({"data": [], "links": {"next": "https://api.datacite.org/dois?page%5Bcursor%5D=again"}})
        with mock.patch.object(library_search, "fetch", side_effect=[empty]) as fetch:
            self.assertEqual(library_search.datacite_search("x", dt.date(2026, 11, 20), dt.date(2026, 12, 2)), [])
        self.assertEqual(fetch.call_count, 1)

    def test_a_search_names_arxiv_through_datacite_with_the_areas_query(self) -> None:
        library_in(self)
        area = {"id": "test-area", "search": {"pubmed": "carers[tiab]", "arxiv": "titles.title:carers"}}
        paper = library_search.arxiv_paper(datacite_record())
        with mock.patch.object(library_search, "pubmed_search", return_value=[]), \
                mock.patch.object(library_search, "pubmed_candidates", return_value=[]), \
                mock.patch.object(library_search, "datacite_search", return_value=[paper]) as search, \
                mock.patch.object(library_search, "arxiv_candidate", side_effect=lambda p: {"key": f"arxiv:{p['number']}", "source": "arXiv", "csl": {"title": p["title"], "publisher": "arXiv", "number": p["number"]}}):
            run = library_search.run_search(area, dt.date(2026, 11, 20), dt.date(2026, 12, 2))
        search.assert_called_once_with("titles.title:carers", dt.date(2026, 11, 20), dt.date(2026, 12, 2))
        self.assertEqual(run["databases"][1], {"name": "arXiv, through DataCite", "query": "titles.title:carers", "found": 1, "new": 1})

    def test_seed_reads_an_arxiv_paper_from_datacite_and_never_arxiv(self) -> None:
        library_in(self)
        asked = []

        def fetch(url: str, **_) -> bytes:
            asked.append(urllib.parse.urlsplit(url).netloc)
            if "api.datacite.org" in url:
                return answered({"data": {"attributes": datacite_record()}})
            raise urllib.error.URLError("no CSL in this test")

        with mock.patch.object(library_search, "fetch", side_effect=fetch):
            added = library_search.seed({"id": "test-area"}, ["arxiv:2612.00001"])
        self.assertEqual([c["key"] for c in added], ["arxiv:2612.00001"])
        self.assertEqual(sorted(set(asked)), ["api.datacite.org", "doi.org"])

    def recheck(self, datacite) -> tuple[dict, dict]:
        library_in(self, [arxiv_entry()])

        def fetch(url: str, **_) -> bytes:
            if "api.datacite.org" in url:
                return datacite(url)
            if "doi.org/api/handles" in url:
                return answered({"responseCode": 1})
            raise AssertionError(f"not expected: {url}")

        with mock.patch.object(library_search, "fetch", side_effect=fetch):
            result = library_search.recheck(dt.date(2026, 12, 2))
        return result, library.load(library.REFERENCES)[0]

    def test_a_recheck_datacite_refuses_still_finishes_and_says_so(self) -> None:
        def refuses(url: str) -> bytes:
            raise refused(url, 403)

        result, entry = self.recheck(refuses)
        self.assertEqual(result["entries"], 1)
        self.assertEqual(result["findings"], [{
            "finding": "DataCite could not be asked whether 1 of 1 arXiv preprints have been published (HTTP 403); they are asked again next month",
        }])
        self.assertEqual(entry["custom"]["checked"], "2026-12-02")

    def test_the_control_a_recheck_datacite_answers_finds_the_published_version(self) -> None:
        result, entry = self.recheck(lambda url: answered({"data": {"attributes": datacite_record()}}))
        self.assertEqual(result["findings"], [
            {"id": "rivera2025chatbots", "finding": "the preprint has been published since, as 10.1234/journal.1"},
        ])
        self.assertEqual(entry["custom"]["checked"], "2026-12-02")

    def test_a_recheck_finding_with_no_entry_is_written_without_an_id(self) -> None:
        library_in(self, [approved_entry()])
        library.dump(library.SEARCHES, [{
            "area": "caregiving-and-ai", "date": "2026-12-02", "window": {"from": "2026-11-20", "to": "2026-12-02"},
            "databases": [], "recheck": {"entries": 2, "findings": [
                {"finding": "DataCite could not be asked whether 1 of 1 arXiv preprints have been published (HTTP 403)"},
                {"id": "rivera2026caregivers", "finding": "PubMed marks it retracted"},
            ]},
        }])
        text = library.pr_body()
        self.assertIn("\n- DataCite could not be asked whether 1 of 1 arXiv preprints", text)
        self.assertIn("\n- `rivera2026caregivers`: PubMed marks it retracted", text)

    def test_the_area_page_says_how_arxiv_is_searched(self) -> None:
        area = {"id": "caregiving-and-ai"}
        search = {"area": "caregiving-and-ai", "date": "2026-12-02", "window": {"from": "2026-11-20", "to": "2026-12-02"},
                  "databases": [{"name": "arXiv, through DataCite", "query": "titles.title:carers"}]}
        text = library.search_section(area, [search], [])
        self.assertIn("arXiv's papers are searched in DataCite, where arXiv registers each paper's DOI.", text)
        self.assertIn("- **arXiv, through DataCite:** `titles.title:carers`", text)

    def test_the_runs_date_from_a_person_reaches_the_script_only_through_the_environment(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "library-search.yml").read_text()
        uses = [line.strip() for line in workflow.splitlines() if "${{ inputs." in line]
        self.assertEqual(uses, ["SINCE: ${{ inputs.since }}"])
        self.assertIn('${SINCE:+--since "$SINCE"}', workflow)


class TheDrafting(unittest.TestCase):
    def test_eight_words_from_the_abstract_are_found(self) -> None:
        abstract = "Of the 487 respondents who reported being AI chatbot users, a quarter used it."
        self.assertEqual(
            library_draft.repeated("They said: of the 487 respondents who reported being AI chatbot, so.", abstract),
            "of the 487 respondents who reported being ai",
        )
        # The control: seven words in common are not a copy.
        self.assertEqual(library_draft.repeated("Of the 487 respondents who reported being, in all.", abstract), "")

    def test_an_answer_is_read_only_when_the_model_finished(self) -> None:
        def message(stop: str, text: str = "{}") -> SimpleNamespace:
            return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])

        self.assertEqual(library_draft.answer(message("end_turn", '{"a": 1}')), ({"a": 1}, ""))
        self.assertEqual(library_draft.answer(message("refusal")), (None, "the model declined"))
        self.assertEqual(library_draft.answer(message("max_tokens")), (None, "the answer was cut off"))
        self.assertEqual(library_draft.answer(message("end_turn", "not json")), (None, "the answer was not valid JSON"))

    def test_a_drafted_answer_becomes_a_valid_draft(self) -> None:
        candidate = {
            "key": "pmid:12345678",
            "csl": {k: v for k, v in approved_entry().items() if k not in ("id", "custom")},
            "headings": [{"id": "D017028", "name": "Caregivers", "major": True}],
        }
        fields = {
            "summary": "  A summary\nin our words.  ", "themes": ["dementia-caregiving", "caregiving-and-ai"],
            "evidence": "survey", "studied": "carers", "sample_n": 0, "sample_of": "", "peer_reviewed": True,
            "review_note": "",
        }
        area = {"theme": "caregiving-and-ai"}
        entry = library_draft.entry_from(candidate, fields, "abstract", area, "2026-11-27", set(), ["Borderline: check it."])
        self.assertEqual(problems(entry), [])
        self.assertTrue(library.is_draft(entry))
        self.assertEqual(entry["custom"]["themes"], ["caregiving-and-ai", "dementia-caregiving"])
        self.assertEqual(entry["custom"]["summary"], "A summary in our words.")
        self.assertNotIn("sample", entry["custom"])
        self.assertEqual(entry["custom"]["review-note"], "Borderline: check it.")

    def test_a_pubmed_record_with_no_doi_links_its_pubmed_page(self) -> None:
        csl = {k: v for k, v in approved_entry().items() if k not in ("id", "custom", "DOI")}
        fields = {
            "summary": "A summary.", "themes": ["caregiving-and-ai"], "evidence": "survey", "studied": "carers",
            "sample_n": 0, "sample_of": "", "peer_reviewed": True, "review_note": "",
        }
        entry = library_draft.entry_from({"key": "pmid:12345678", "csl": csl}, fields, "abstract", {"theme": "caregiving-and-ai"}, "2026-11-27", set(), [])
        self.assertEqual(entry["URL"], "https://pubmed.ncbi.nlm.nih.gov/12345678/")
        self.assertEqual(problems(entry), [])

    def test_the_prompt_has_every_blank_filled(self) -> None:
        area = library_search.area_by_id("caregiving-and-ai")
        text = library_draft.system_prompt(area, library.themes(), "2026-11-27")
        self.assertIsNone(re.search(r"\{[a-z_]+\}", text), "a blank is left unfilled")
        self.assertIn("November 27, 2026", text)
        self.assertIn(area["exclude"][0], text)

    def test_the_cost_is_computed_from_the_tokens_at_the_committed_prices(self) -> None:
        usage = library_draft.Usage()
        tokens = SimpleNamespace(input_tokens=1_000_000, cache_creation_input_tokens=0, cache_read_input_tokens=1_000_000, output_tokens=100_000)
        usage.add(tokens, batch=False)
        usage.add(copy.copy(tokens), batch=True)
        # Standard: 4 + 0.2 + 2 = 6.2 dollars; the batch half of that: 3.1.
        self.assertAlmostEqual(usage.cost(), 9.3)

    def test_a_github_run_signs_in_with_federation_and_a_laptop_with_its_key(self) -> None:
        actions = {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://example.org/token?v=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "t"}
        settings = {name: f"{name.lower()}-value" for name in library_draft.FEDERATION}
        self.assertEqual(
            library_draft.federation_settings({**actions, **settings}),
            {
                "federation_rule_id": "anthropic_federation_rule_id-value",
                "organization_id": "anthropic_organization_id-value",
                "service_account_id": "anthropic_service_account_id-value",
                "workspace_id": "anthropic_workspace_id-value",
            },
        )
        # The controls: a laptop (no GitHub token) and a GitHub run with no settings use a key.
        self.assertIsNone(library_draft.federation_settings(settings))
        self.assertIsNone(library_draft.federation_settings(actions))
        # A run with some settings and not others stops, naming what is missing.
        partial = {**actions, "ANTHROPIC_FEDERATION_RULE_ID": "x"}
        with self.assertRaises(SystemExit) as stopped:
            library_draft.federation_settings(partial)
        self.assertIn("ANTHROPIC_WORKSPACE_ID", str(stopped.exception))

    def test_a_run_with_nothing_to_screen_still_proves_it_can_sign_in(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        cache = folder / "cache"
        (cache / "caregiving-and-ai").mkdir(parents=True)
        library.dump(cache / "caregiving-and-ai" / "candidates.json", [])
        library.dump(cache / "caregiving-and-ai" / "run.json", {
            "area": "caregiving-and-ai", "date": "2026-11-28", "window": {"from": "2026-11-21", "to": "2026-11-28"}, "databases": [],
        })
        for name in ("references.json", "screened-out.json", "searches.json"):
            library.dump(folder / name, [])
        client = mock.Mock()
        patches = [
            mock.patch.object(library, "CACHE", cache),
            mock.patch.object(library, "REFERENCES", folder / "references.json"),
            mock.patch.object(library, "SCREENED_OUT", folder / "screened-out.json"),
            mock.patch.object(library, "SEARCHES", folder / "searches.json"),
            mock.patch.object(library_draft, "make_client", return_value=client),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.assertEqual(library_draft.main(["--area", "caregiving-and-ai"]), 0)
        client.models.retrieve.assert_called_once_with(library_draft.MODEL)
        # Nothing to screen, so the model itself was never asked anything.
        client.messages.create.assert_not_called()
        self.assertEqual(library.load(folder / "searches.json")[0]["screened"], 0)

    def test_each_exchange_asks_github_for_a_fresh_token_for_anthropic(self) -> None:
        env = {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://example.org/token?v=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "run-token"}
        asked = []

        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return json.dumps({"value": f"jwt-{len(asked)}"}).encode()

        def urlopen(request, timeout):
            asked.append((request.full_url, request.get_header("Authorization")))
            return Answer()

        with mock.patch.object(library_draft.urllib.request, "urlopen", urlopen):
            first, second = library_draft.github_identity_token(env), library_draft.github_identity_token(env)
        self.assertEqual((first, second), ("jwt-1", "jwt-2"))
        self.assertEqual(asked[0], ("https://example.org/token?v=1&audience=https%3A%2F%2Fapi.anthropic.com", "Bearer run-token"))

    def draft_one(self, read: tuple) -> dict:
        """Runs the drafting script over one arXiv paper, with the model's answers made up and the
        full text read as `read` says."""
        folder = library_in(self)
        cache = folder / "cache" / "caregiving-and-ai"
        cache.mkdir(parents=True)
        csl = {k: v for k, v in arxiv_entry().items() if k not in ("id", "custom")}
        library.dump(cache / "candidates.json", [{
            "key": "arxiv:2612.00001", "source": "arXiv", "csl": csl, "headings": [], "pubtypes": ["Preprint"],
            "language": ["eng"], "retracted": False, "abstract": "Carers asked a chatbot and scored what it said.",
        }])
        library.dump(cache / "run.json", {
            "area": "caregiving-and-ai", "date": "2026-12-02", "window": {"from": "2026-11-20", "to": "2026-12-02"}, "databases": [],
        })
        screen = {"decision": "include", "reason": "in scope", "borderline": False, "note": ""}
        fields = {
            "summary": "A summary in our own words.", "themes": ["caregiving-and-ai"], "evidence": "survey",
            "studied": "carers", "sample_n": 0, "sample_of": "", "peer_reviewed": False, "review_note": "",
        }

        def create(**params):
            text = json.dumps(screen if params["output_config"]["effort"] == "low" else fields)
            usage = SimpleNamespace(input_tokens=10, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=10)
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)], usage=usage)

        client = mock.Mock()
        client.messages.create.side_effect = create
        with mock.patch.object(library_draft, "make_client", return_value=client), \
                mock.patch.object(library_search, "full_text", return_value=read), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(library_draft.main(["--area", "caregiving-and-ai"]), 0)
        [entry] = library.load(library.REFERENCES)
        return entry

    def test_a_draft_whose_full_text_was_refused_says_why_it_was_read_from_the_abstract(self) -> None:
        entry = self.draft_one(("abstract", None, "arXiv refused the full text (HTTP 403)"))
        self.assertEqual(entry["custom"]["read"], "abstract")
        self.assertEqual(entry["custom"]["review-note"], "arXiv refused the full text (HTTP 403), so it was drafted from the abstract.")
        self.assertEqual(problems(entry), [])

    def test_the_control_a_draft_from_the_full_text_has_no_such_note(self) -> None:
        text = Path(tempfile.mkdtemp()) / "paper.txt"
        self.addCleanup(shutil.rmtree, text.parent)
        text.write_text("The paper's text.", encoding="utf-8")
        entry = self.draft_one(("full", text, ""))
        self.assertEqual(entry["custom"]["read"], "full")
        self.assertNotIn("review-note", entry["custom"])

    def test_a_request_id_the_batch_api_accepts(self) -> None:
        for key in ("pmid:12345", "arxiv:2605.29473", "url:https://example.org/a report.pdf"):
            with self.subTest(key=key):
                self.assertRegex(library_draft.custom_id(key), r"^[A-Za-z0-9_-]{1,64}$")


if __name__ == "__main__":
    unittest.main()
