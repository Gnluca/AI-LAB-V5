# DEPENDENCY_MAP_AUTOGEN

Generato il: **2026-12-03 08:52:00 UTC**

```text
__init__
 ↓
 Artifact
 Conversation
 Message
 Project
```

```text
api.app
 ↓
 __future__
 fastapi
 logging
 services.chat_service
 services.conversation_service
 typing
```

```text
app
 ↓
 PySide6.QtWidgets
 core.app_context
 sys
 ui.main_window
```

```text
app_context_old
 ↓
 core.event_bus
 core.logging_service
 core.ollama_service
 core.rag_service
 core.settings
 storage.artifact_repository
 storage.conversation_repository
 storage.database
 storage.message_repository
 storage.project_repository
```

```text
artifact.py
 ↓
 dataclasses
 datetime
 typing
```

```text
chat_service
 ↓
 __future__
 core.grounding
 core.ollama_service
 core.rag_service
 dataclasses
 models.message
 typing
```

```text
chat_widget
 ↓
 PyQt6.QtCore
 PyQt6.QtGui
 PyQt6.QtWidgets
 __future__
 core.grounding
 core.ollama_service
 ui.fonts
```

```text
cleanup_duplicates
 ↓
 __future__
 argparse
 ast
 datetime
 pathlib
 shutil
 sys
```

```text
conversation
 ↓
 __future__
 dataclasses
 datetime
 utc_now
 uuid
```

```text
conversation_service
 ↓
 __future__
 core.grounding
 core.ollama_service
 core.rag_service
 dataclasses
 models.conversation
 models.message
 typing
```

```text
core
 ↓
 __future__
 logging
```

```text
core.app_context
 ↓
 __future__
 core.control_cycle_manager
 core.event_bus
 core.logging_service
 core.ollama_service
 core.paths
 core.rag_service
 core.settings
 inspect
 models.conversation
 models.project
 pathlib
 storage.artifact_repository
 storage.conversation_repository
 storage.database
 storage.message_repository
 storage.project_repository
 typing
```

```text
core.control_cycle_manager
 ↓
 PyQt6.QtCore
 __future__
 abc
 dataclasses
 datetime
 enum
 logging
 pathlib
 time
 typing
```

```text
core.event_bus
 ↓
 PyQt6.QtCore
```

```text
core.grounding
 ↓
 __future__
 core.rag_service
 dataclasses
 typing
```

```text
core.logging_service
 ↓
 logging
 pathlib
```

```text
core.ollama_service
 ↓
 __future__
 abc
 json
 requests
 typing
```

```text
core.paths
 ↓
 pathlib
```

```text
core.rag_service
 ↓
 __future__
 collections
 dataclasses
 math
 re
 typing
 unicodedata
```

```text
core.settings
 ↓
 __future__
 core.ollama_service
 core.paths
 inspect
 json
 os
 pathlib
 typing
```

```text
core.task_runner
 ↓
 PyQt6.QtCore
```

```text
database_manager
 ↓
 abc
 contextlib
 logging
 os
 sqlite3
 typing
```

```text
message
 ↓
 __future__
 dataclasses
 datetime
 project
 uuid
```

```text
models
 ↓
 models.artifact
 models.conversation
 models.message
 models.project
```

```text
models.artifact
 ↓
 dataclasses
 datetime
 typing
```

```text
models.conversation
 ↓
 dataclasses
 datetime
 typing
```

```text
models.message
 ↓
 dataclasses
 datetime
 typing
```

```text
models.model_registry
 ↓
 __future__
 dataclasses
 logging
 typing
```

```text
models.project
 ↓
 dataclasses
 datetime
 typing
```

```text
project
 ↓
 __future__
 dataclasses
 datetime
 uuid
```

```text
providers.base_provider
 ↓
 abc
```

```text
providers.gguf_provider
 ↓
 __future__
 dataclasses
 logging
 pathlib
 typing
```

```text
providers.lmstudio_provider
 ↓
 __future__
 dataclasses
 logging
 typing
```

```text
providers.ollama_provider
 ↓
 __future__
 dataclasses
 logging
 typing
```

```text
providers.ollama_service
 ↓
 __future__
 abc
 json
 requests
 typing
```

```text
providers.openai_provider
 ↓
 __future__
 dataclasses
 logging
 typing
```

```text
rag.grounding
 ↓
 __future__
 core.rag_service
 dataclasses
 typing
```

```text
rag.rag_service
 ↓
 __future__
 collections
 dataclasses
 math
 re
 typing
 unicodedata
```

```text
services
 ↓
 __future__
 logging
```

```text
services.chat_service
 ↓
 __future__
 core.grounding
 core.ollama_service
 core.rag_service
 dataclasses
 models.message
 typing
```

```text
services.conversation_service
 ↓
 __future__
 core.grounding
 core.ollama_service
 core.rag_service
 dataclasses
 models.conversation
 models.message
 typing
```

```text
src.memory.long_term_memory
 ↓
 __future__
 dataclasses
 datetime
 logging
 typing
```

```text
src.memory.memory_manager
 ↓
 LongTermMemory
 MemoryRecord
 VectorEntry
 VectorMemory
 WorkingMemory
 __future__
 dataclasses
 logging
 typing
```

```text
src.memory.vector_memory
 ↓
 __future__
 dataclasses
 logging
 math
 typing
```

```text
src.memory.working_memory
 ↓
 __future__
 collections
 dataclasses
 logging
 typing
```

```text
storage
 ↓
 storage.artifact_repository
 storage.conversation_repository
 storage.database
 storage.message_repository
 storage.project_repository
```

```text
storage.artifact_repository
 ↓
 models.artifact
```

```text
storage.conversation_repository
 ↓
 models.conversation
 models.project
```

```text
storage.database
 ↓
 contextlib
 pathlib
 sqlite3
 threading
```

```text
storage.message_repository
 ↓
 models.message
```

```text
storage.project_repository
 ↓
 models.project
```

```text
test_app_context
 ↓
 __future__
 core.app_context
 pathlib
 tempfile
 unittest
```

```text
test_storage
 ↓
 __future__
 models
 pathlib
 storage
 tempfile
 unittest
```

```text
tests.test_empty_packages_smoke
 ↓
 __future__
 importlib
 logging
 pathlib
 sys
```

```text
tests.test_rag_grounding
 ↓
 core.grounding
 core.rag_service
 core.settings
 json
 models.artifact
 models.project
 pathlib
 storage.artifact_repository
 storage.database
 storage.project_repository
 sys
 tempfile
 unittest
```

```text
tools.repository_audit
 ↓
 __future__
 argparse
 ast
 collections
 dataclasses
 datetime
 hashlib
 json
 logging
 pathlib
 re
 sys
 typing
```

```text
ui.ai_console_view
 ↓
 PyQt6.QtCore
 PyQt6.QtGui
 PyQt6.QtWidgets
 core.grounding
 core.ollama_service
 models.message
 ui.fonts
```

```text
ui.artifacts_view
 ↓
 PyQt6.QtCore
 PyQt6.QtWidgets
 models.artifact
 pathlib
```

```text
ui.dashboard_view
 ↓
 PyQt6.QtWidgets
```

```text
ui.fonts
 ↓
 PyQt6.QtGui
 PyQt6.QtWidgets
 __future__
```

```text
ui.main_window
 ↓
 PyQt6.QtCore
 PyQt6.QtWidgets
 __future__
 ui.ai_console_view
 ui.artifacts_view
 ui.dashboard_view
 widgets.sidebar
 widgets.status_bar
```

```text
verify_and_archive_fase4
 ↓
 PySide6.QtWidgets
 __future__
 core.app_context
 datetime
 hashlib
 json
 os
 pathlib
 shutil
 storage.artifact_repository
 storage.conversation_repository
 storage.database
 storage.message_repository
 storage.project_repository
 sys
 ui.main_window
```

```text
widgets.sidebar
 ↓
 PyQt6.QtCore
 PyQt6.QtWidgets
```

```text
widgets.status_bar
 ↓
 PyQt6.QtWidgets
 core.control_cycle_manager
```
