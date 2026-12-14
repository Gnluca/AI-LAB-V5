"""AppContext integration tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.app_context import AppContext


class AppContextStorageTestCase(unittest.TestCase):
    def test_context_initializes_storage_and_default_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            context = AppContext(Path(directory), workers=1)
            try:
                self.assertTrue(context.paths.database_file.exists())
                self.assertEqual(context.default_project.name, "AI-LAB")
                self.assertEqual(context.projects.get_by_name("AI-LAB"), context.default_project)
            finally:
                context.close()


if __name__ == "__main__":
    unittest.main()
