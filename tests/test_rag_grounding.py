"""Test di retrieval, grounding e impostazioni (Fase 6). Non richiedono PyQt6 né Ollama."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.grounding import (GENERATE, NO_INFO_MESSAGE, REFUSE_INDEX, REFUSE_NO_INFO,
                            finalize_response, plan_response)
from core.rag_service import EMPTY_INDEX, NO_MATCH, OK, KnowledgeRetriever, split_into_chunks
from core.settings import Settings
from models.artifact import Artifact
from models.project import Project
from storage.artifact_repository import ArtifactRepository
from storage.database import DatabaseManager
from storage.project_repository import ProjectRepository


class RagGroundingTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self.temp.name) / "test.sqlite3")
        self.db.initialize()
        self.projects = ProjectRepository(self.db)
        self.artifacts = ArtifactRepository(self.db)
        self.project = self.projects.get_or_create_default()
        self.retriever = KnowledgeRetriever(self.artifacts, chunk_size=300, chunk_overlap=50,
                                            top_k=3, min_coverage=0.5)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def add(self, name, content, project_id=None):
        return self.artifacts.create(Artifact(
            id=None, project_id=project_id or self.project.id, conversation_id=None,
            name=name, artifact_type="txt", content=content))

    def test_empty_index_is_reported_as_index_problem(self):
        result = self.retriever.retrieve(self.project.id, "Quale database usa il progetto?")
        self.assertEqual(result.status, EMPTY_INDEX)
        plan = plan_response("Quale database usa il progetto?", result)
        self.assertEqual(plan.action, REFUSE_INDEX)
        self.assertEqual(plan.messages, ())
        self.assertIn("indicizzazione", plan.text)

    def test_relevant_question_retrieves_and_builds_constrained_prompt(self):
        self.add("README.md", "AI-LAB Studio usa SQLite tramite sqlite3, senza ORM.\n\nLa chat usa Ollama.")
        self.add("altro.txt", "Ricetta della carbonara: uova, guanciale, pecorino.")
        result = self.retriever.retrieve(self.project.id, "Quale database SQLite usa AI-LAB Studio?")
        self.assertEqual(result.status, OK)
        self.assertEqual(result.chunks[0].source, "README.md")
        plan = plan_response("Quale database SQLite usa AI-LAB Studio?", result)
        self.assertEqual(plan.action, GENERATE)
        self.assertEqual(plan.messages[0]["role"], "system")
        self.assertIn("CONTESTO:", plan.messages[1]["content"])
        self.assertIn("Fonte: README.md", plan.messages[1]["content"])
        self.assertNotIn("carbonara", plan.messages[1]["content"])

    def test_unrelated_question_returns_no_info_without_model_call(self):
        self.add("README.md", "AI-LAB Studio usa SQLite tramite sqlite3, senza ORM.")
        result = self.retriever.retrieve(self.project.id, "Qual è la capitale della Mongolia?")
        self.assertEqual(result.status, NO_MATCH)
        plan = plan_response("Qual è la capitale della Mongolia?", result)
        self.assertEqual(plan.action, REFUSE_NO_INFO)
        self.assertEqual(plan.text, NO_INFO_MESSAGE)
        self.assertEqual(plan.messages, ())

    def test_retrieval_is_scoped_to_project(self):
        other = self.projects.create(Project(id=None, name="Altro"))
        self.add("segreto.txt", "La porta del servizio è 9999.", project_id=other.id)
        result = self.retriever.retrieve(self.project.id, "Qual è la porta del servizio?")
        self.assertEqual(result.status, EMPTY_INDEX)

    def test_long_document_is_chunked_with_bounded_size(self):
        text = "\n\n".join(f"Paragrafo {i} " + "parola " * 40 for i in range(10))
        chunks = split_into_chunks(text, size=300, overlap=50)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 300 for chunk in chunks))
        long_word = "x" * 1000
        pieces = split_into_chunks(long_word, size=300, overlap=50)
        self.assertTrue(all(len(piece) <= 300 for piece in pieces))
        with self.assertRaises(ValueError):
            split_into_chunks("abc", size=10, overlap=10)

    def test_finalize_normalizes_no_info_and_adds_missing_sources(self):
        self.add("README.md", "AI-LAB Studio usa SQLite.")
        result = self.retriever.retrieve(self.project.id, "Quale database usa AI-LAB Studio SQLite?")
        chunks = result.chunks
        verbose = f"Non so. {NO_INFO_MESSAGE} Forse è PostgreSQL."
        normalized = finalize_response(verbose, chunks)
        self.assertEqual(normalized.text, NO_INFO_MESSAGE)
        self.assertTrue(normalized.suffix)
        exact = finalize_response(NO_INFO_MESSAGE, chunks)
        self.assertEqual((exact.text, exact.suffix), (NO_INFO_MESSAGE, ""))
        uncited = finalize_response("Usa SQLite.", chunks)
        self.assertIn("README.md", uncited.text)
        cited = finalize_response("Usa SQLite [Fonte: README.md].", chunks)
        self.assertEqual(cited.text, "Usa SQLite [Fonte: README.md].")
        self.assertEqual(cited.suffix, "")
        self.assertEqual(finalize_response("   ", chunks).text, "")

    def test_settings_alias_defaults_and_validation(self):
        path = Path(self.temp.name) / "settings.json"
        path.write_text(json.dumps({"ollama_host": "http://example:11434/", "rag_top_k": "x",
                                    "rag_chunk_size": 200, "rag_chunk_overlap": 500,
                                    "llm_temperature": 9}), encoding="utf-8")
        settings = Settings(path)
        self.assertEqual(settings.ollama_url, "http://example:11434")
        self.assertEqual(settings.rag_top_k, 4)
        self.assertEqual(settings.rag_chunk_overlap, 0)
        self.assertEqual(settings.llm_temperature, 0.0)
        settings.set_value("default_model", "llama3.1")
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["default_model"], "llama3.1")
        self.assertNotIn("ollama_host", saved)


if __name__ == "__main__":
    unittest.main()
