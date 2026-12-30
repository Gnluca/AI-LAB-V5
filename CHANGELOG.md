# Changelog

## 7.3.1 - Consolidated stable release candidate

### Changed

- The canonical application is `server.app:app`.
- API and dashboard are started manually through `START_AI_LAB.bat` or `start.sh`.
- The Master Loop is disabled by default in every retained entry point.
- Cognitive worker execution requires an explicit start/run-once action.
- Ollama and Node56 are never started by the API or launcher.
- Dashboard polling pauses when the browser tab is hidden.
- The root MPC worker route now reports unavailable, failed or not implemented states truthfully.
- Staging and production state directories are separated by the launcher.

### Added

- Manual Master Loop start, stop, status and run-once controls.
- Gaming and resource execution guard.
- Portable Cognitive Worker lock.
- Remote mutation authentication and loopback-only default access.
- Explicit worker lock and stale launcher lock cleanup.
- Canonical runtime regression tests.

### Preserved

- Existing JSON, SQLite, registry and memory files and schemas.
- Legacy and duplicate files remain available for compatibility.
- Existing launcher lock, PID, port and targeted child shutdown protections.
- Recovery and protected branches remain unchanged.

### Known limitations

- Windows-specific behavior requires validation on a real Windows host.
- Ollama and Node56 remain external, explicitly started services.
- The nested `dashboard/` tree is compatibility code and will be consolidated in a later phase.
- Existing database migration is intentionally excluded.
