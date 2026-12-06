"""Unit tests for governed custom template persistence (`save_template`)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from wiki_engine import WikiEngine  # noqa: E402
from wiki_manage import execute_wiki_action  # noqa: E402


class TestWikiTemplates(unittest.TestCase):
    def test_save_template_strips_embedded_frontmatter_and_preserves_metadata(self) -> None:
        raw_content = (
            "---\n"
            "title: Project & Architecture Idea Incubator\n"
            "document_type: idea\n"
            "default_ontology: [knowledge-synthesis, architecture-governance]\n"
            "required_sections: [Spark & Core Concept, Architecture & Candidate Black Boxes]\n"
            "template_slug: idea-incubator\n"
            "when_to_use: Capturing and evolving future project ideas before committing to an ADR.\n"
            "---\n\n"
            "# <Title>\n\n"
            "## Spark & Core Concept\n"
            "Core vision and horizon bucket.\n\n"
            "## Architecture & Candidate Black Boxes\n"
            "Candidate boundaries and [[related-note]].\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wiki_dir = root / "wiki"
            state_dir = root / ".state"

            res = execute_wiki_action(
                "save_template",
                wiki_dir=wiki_dir,
                state_dir=state_dir,
                template="idea-incubator",
                title="Project & Architecture Idea Incubator",
                required_sections="Spark & Core Concept, Architecture & Candidate Black Boxes",
                content=raw_content,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["path"], "03_resources/templates/idea-incubator.md")

            tpl_res = execute_wiki_action(
                "read_template",
                wiki_dir=wiki_dir,
                state_dir=state_dir,
                template="idea-incubator",
            )
            self.assertTrue(tpl_res["ok"])
            tpl = tpl_res["template"]
            self.assertEqual(tpl["slug"], "idea-incubator")
            self.assertEqual(tpl["document_type"], "idea")
            self.assertEqual(
                tpl["when_to_use"],
                "Capturing and evolving future project ideas before committing to an ADR.",
            )
            self.assertEqual(
                tpl["default_ontology"],
                ["knowledge-synthesis", "architecture-governance"],
            )
            self.assertTrue(tpl["skeleton"].startswith("# <Title>"))
            self.assertNotIn("template_slug:", tpl["skeleton"])

            wk = WikiEngine(wiki_dir=wiki_dir, state_dir=state_dir)
            try:
                ui_note = wk.read_note_for_ui("03_resources/templates/idea-incubator.md")
            finally:
                wk.close()
            self.assertTrue(ui_note["ok"])
            self.assertTrue(ui_note["body"].lstrip().startswith("# <Title>"))
            self.assertNotIn("template_slug:", ui_note["body"])
            self.assertNotIn("when_to_use:", ui_note["body"])

    def test_save_template_heals_stacked_duplicate_frontmatter(self) -> None:
        doubled_markdown = (
            "---\n"
            "title: Visual Concept & Mental Model Lesson\n"
            "document_type: reference\n"
            "default_ontology: [reference-knowledge]\n"
            "required_sections: [Everyday Scenario, Visual Mental Models]\n"
            "template_slug: visual-lesson\n"
            "when_to_use: Custom domain template.\n"
            "---\n\n"
            "---\n"
            "title: Visual Concept & Mental Model Lesson\n"
            "document_type: lesson\n"
            "default_ontology: [knowledge-synthesis, reference-knowledge]\n"
            "required_sections: [Everyday Scenario, Visual Mental Models]\n"
            "template_slug: visual-lesson\n"
            "when_to_use: Teaching mental models with everyday examples and ASCII diagrams.\n"
            "---\n\n"
            "# <Title>\n\n"
            "## Everyday Scenario\n"
            "Plain-English setup.\n\n"
            "## Visual Mental Models\n"
            "ASCII box-and-arrow contrast.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wiki_dir = root / "wiki"
            state_dir = root / ".state"

            res = execute_wiki_action(
                "save_template",
                wiki_dir=wiki_dir,
                state_dir=state_dir,
                content=doubled_markdown,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["slug"], "visual-lesson")

            tpl_res = execute_wiki_action(
                "read_template",
                wiki_dir=wiki_dir,
                state_dir=state_dir,
                template="visual-lesson",
            )
            self.assertTrue(tpl_res["ok"])
            tpl = tpl_res["template"]
            self.assertEqual(tpl["document_type"], "lesson")
            self.assertEqual(
                tpl["when_to_use"],
                "Teaching mental models with everyday examples and ASCII diagrams.",
            )
            self.assertEqual(
                tpl["default_ontology"],
                ["knowledge-synthesis", "reference-knowledge"],
            )
            self.assertEqual(
                tpl["required_sections"],
                ["Everyday Scenario", "Visual Mental Models"],
            )
            self.assertTrue(tpl["skeleton"].startswith("# <Title>"))
            self.assertNotIn("---", tpl["skeleton"])


if __name__ == "__main__":
    unittest.main()
