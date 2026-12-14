"""Storage tests that do not require Tk or external dependencies."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from models import Artifact, Conversation, Message, Project
from storage import ArtifactRepository, ConversationRepository, Database, MessageRepository, ProjectRepository


class StorageTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "data" / "ai_lab_studio.db"
        self.database = Database(self.database_path)
        self.projects = ProjectRepository(self.database)
        self.conversations = ConversationRepository(self.database)
        self.messages = MessageRepository(self.database)
        self.artifacts = ArtifactRepository(self.database)

    def tearDown(self) -> None:
        self.database.close()
        self.temp_dir.cleanup()

    def test_empty_database_is_migrated_and_default_project_is_created(self) -> None:
        project = self.projects.get_or_create_default()
        self.assertEqual(project.name, "AI-LAB")
        self.assertEqual(self.projects.get_by_name("AI-LAB"), project)
        self.assertEqual(self.database.current_version, 1)

    def test_entities_round_trip_and_cascade(self) -> None:
        project = self.projects.get_or_create_default()
        conversation = self.conversations.create(Conversation(project_id=project.id, title="Test"))
        message = self.messages.create(Message(conversation_id=conversation.id, role="user", content="Ciao"))
        artifact = self.artifacts.create(Artifact(project_id=project.id, name="note.txt", artifact_type="txt", path="artifacts/note.txt"))

        self.assertEqual(self.conversations.get(conversation.id), conversation)
        self.assertEqual(self.messages.list_by_conversation(conversation.id), [message])
        self.assertEqual(self.artifacts.list_by_project(project.id), [artifact])

        self.assertTrue(self.conversations.delete(conversation.id))
        self.assertIsNone(self.messages.get(message.id))
        self.assertIsNotNone(self.artifacts.get(artifact.id))

    def test_data_survives_database_reopen(self) -> None:
        project = self.projects.get_or_create_default()
        project_id = project.id
        self.database.close()
        reopened = Database(self.database_path)
        try:
            self.assertEqual(ProjectRepository(reopened).get(project_id), project)
            self.assertEqual(ProjectRepository(reopened).get_or_create_default().id, project_id)
        finally:
            reopened.close()
            self.database = Database(self.database_path)


if __name__ == "__main__":
    unittest.main()
