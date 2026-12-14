"""AI-LAB Resource Discovery Engine in esecuzione residente in background.

Rileva risorse locali e servizi collegati senza aprire finestre o richiedere GUI:
- File e cartelle monitorate (progetti, database, modelli locali)
- Processi di sistema attivi
- Endpoint locali / servizi (Ollama, AI-Server)

Reagisce agli eventi ``system.mode.changed`` sul bus (o allo stato corrente):
- In modalità ``gaming`` o ``sleep`` sospende le scansioni di scoperta risorse.
- In modalità ``background`` o ``active`` esegue il loop residente con priorità non invasiva.
- Pubblica su ``event_bus`` gli eventi ``resource.discovery.completed`` e ``resource.discovery.changed``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any

import psutil
import requests

logger = logging.getLogger("ai_lab.resource_discovery")


@dataclass
class DiscoveredResource:
    """Rappresentazione normalizzata di una risorsa rilevata."""

    resource_id: str
    kind: str  # "file" | "process" | "service"
    name: str
    location: str
    status: str = "online"
    last_seen_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    fingerprint: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class ResourceDiscoveryEngine:
    """Motore residente in background per la scoperta e il tracciamento di risorse locali."""

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        event_bus: Any | None = None,
        base_dir: str | Path | None = None,
    ) -> None:
        raw_cfg = config or {}
        rd_cfg = raw_cfg.get("resource_discovery", raw_cfg)

        self.base_dir = Path(base_dir) if base_dir is not None else Path.cwd()
        self.event_bus = event_bus

        self.enabled: bool = bool(rd_cfg.get("enabled", True))
        self.scan_interval_s: float = max(2.0, float(rd_cfg.get("scan_interval_s", 30.0)))
        self.suspend_in_gaming: bool = bool(rd_cfg.get("suspend_in_gaming", True))
        self.suspend_in_sleep: bool = bool(rd_cfg.get("suspend_in_sleep", True))
        self.check_network_endpoints: bool = bool(rd_cfg.get("check_network_endpoints", True))

        state_rel = str(rd_cfg.get("state_file", "data/discovered_resources.json"))
        self.state_file = Path(state_rel) if Path(state_rel).is_absolute() else (self.base_dir / state_rel)

        self.watch_paths: list[str] = list(rd_cfg.get("watch_paths", [".", "data", "src"]))
        self.watch_extensions: set[str] = {
            ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            for ext in rd_cfg.get("watch_extensions", [".py", ".json", ".toml", ".sqlite3", ".db", ".gguf"])
        }
        self.ollama_url: str = str(rd_cfg.get("ollama_url", "http://127.0.0.1:11434")).rstrip("/")
        self.ai_server_url: str = str(rd_cfg.get("ai_server_url", "http://127.0.0.1:8000")).rstrip("/")

        self._mode: str = str(raw_cfg.get("runtime", {}).get("default_mode", "background")).lower()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._resources: dict[str, DiscoveredResource] = {}
        self._last_scan_at: str | None = None
        self._last_scan_duration_ms: float = 0.0
        self._scans_completed: int = 0
        self._scans_skipped: int = 0
        self._last_error: str | None = None

        self._load_persisted_state()
        self._subscribe_bus()

    @staticmethod
    def _make_id(kind: str, location: str) -> str:
        digest = hashlib.sha256(f"{kind}:{location}".encode("utf-8")).hexdigest()[:16]
        return f"{kind}:{digest}"

    def _subscribe_bus(self) -> None:
        if self.event_bus is None:
            return
        subscribe = getattr(self.event_bus, "subscribe", None)
        if callable(subscribe):
            subscribe("system.mode.changed", self._on_mode_changed)

    def _on_mode_changed(self, payload: dict[str, Any] | Any) -> None:
        if not isinstance(payload, dict) or "mode" not in payload:
            return
        new_mode = str(payload["mode"]).strip().lower()
        if not new_mode:
            return
        with self._lock:
            prev = self._mode
            self._mode = new_mode
        logger.info("ResourceDiscoveryEngine: modalità %s -> %s", prev, new_mode)
        if not self.is_suspended():
            self._wake_event.set()

    def set_mode(self, mode: str) -> None:
        with self._lock:
            self._mode = str(mode).strip().lower()
        if not self.is_suspended():
            self._wake_event.set()

    def is_suspended(self) -> bool:
        with self._lock:
            mode = self._mode
        if mode == "gaming" and self.suspend_in_gaming:
            return True
        if mode == "sleep" and self.suspend_in_sleep:
            return True
        return False

    def _load_persisted_state(self) -> None:
        if not self.state_file.exists():
            return
        try:
            payload = json.loads(self.state_file.read_text(encoding="utf-8"))
            items = payload.get("resources", [])
            if isinstance(items, list):
                for entry in items:
                    if isinstance(entry, dict) and "resource_id" in entry:
                        res = DiscoveredResource(
                            resource_id=str(entry["resource_id"]),
                            kind=str(entry.get("kind", "unknown")),
                            name=str(entry.get("name", "")),
                            location=str(entry.get("location", "")),
                            status=str(entry.get("status", "persisted")),
                            last_seen_at=str(entry.get("last_seen_at", "")),
                            fingerprint=str(entry.get("fingerprint", "")),
                            metadata=dict(entry.get("metadata") or {}),
                        )
                        self._resources[res.resource_id] = res
        except Exception as exc:
            logger.warning("Impossibile caricare stato persistito risorse %s: %s", self.state_file, exc)

    def _persist_state(self) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "count": len(self._resources),
                "resources": [asdict(r) for r in self._resources.values()],
            }
            self.state_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning("Impossibile salvare stato risorse su %s: %s", self.state_file, exc)

    def _publish(self, topic: str, payload: dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        publish = getattr(self.event_bus, "publish", None)
        if callable(publish):
            try:
                publish(topic, payload)
            except Exception:
                logger.exception("Errore pubblicazione evento %s", topic)

    def _collect_local_files(self) -> list[DiscoveredResource]:
        found: list[DiscoveredResource] = []
        seen_paths: set[str] = set()
        now_iso = datetime.now(timezone.utc).isoformat()

        for rel in self.watch_paths:
            root = Path(rel) if Path(rel).is_absolute() else (self.base_dir / rel)
            if not root.exists():
                continue
            try:
                for dirpath, dirnames, filenames in os.walk(root):
                    # Escludi cartelle temporanee / cache / build pesanti
                    dirnames[:] = [
                        d
                        for d in dirnames
                        if d not in {"__pycache__", ".git", ".cleanup-backup", "build", ".pytest_cache"}
                    ]
                    for fname in filenames:
                        p = Path(dirpath) / fname
                        if self.watch_extensions and p.suffix.lower() not in self.watch_extensions:
                            continue
                        resolved = str(p.resolve())
                        if resolved in seen_paths:
                            continue
                        seen_paths.add(resolved)
                        try:
                            st = p.stat()
                            fp = f"{st.st_size}:{int(st.st_mtime)}"
                            found.append(
                                DiscoveredResource(
                                    resource_id=self._make_id("file", resolved),
                                    kind="file",
                                    name=p.name,
                                    location=resolved,
                                    status="present",
                                    last_seen_at=now_iso,
                                    fingerprint=fp,
                                    metadata={
                                        "extension": p.suffix.lower(),
                                        "size_bytes": st.st_size,
                                    },
                                )
                            )
                        except OSError:
                            continue
            except OSError:
                continue
        return found

    def _collect_processes(self) -> list[DiscoveredResource]:
        found: list[DiscoveredResource] = []
        now_iso = datetime.now(timezone.utc).isoformat()
        by_name: dict[str, int] = {}

        for proc in psutil.process_iter(["name", "exe"]):
            try:
                name = (proc.info.get("name") or "").strip()
                if not name:
                    continue
                key = name.lower()
                by_name[key] = by_name.get(key, 0) + 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception:
                continue

        for proc_name_lower, count in sorted(by_name.items()):
            res_id = self._make_id("process", proc_name_lower)
            found.append(
                DiscoveredResource(
                    resource_id=res_id,
                    kind="process",
                    name=proc_name_lower,
                    location=f"proc://{proc_name_lower}",
                    status="running",
                    last_seen_at=now_iso,
                    fingerprint=f"count={count}",
                    metadata={"instance_count": count},
                )
            )
        return found

    def _probe_http_service(self, name: str, base_url: str, health_path: str) -> DiscoveredResource:
        now_iso = datetime.now(timezone.utc).isoformat()
        url = f"{base_url}{health_path}"
        online = False
        code: int | None = None
        try:
            resp = requests.get(url, timeout=1.5)
            code = resp.status_code
            online = resp.status_code < 500
        except Exception:
            online = False

        status = "online" if online else "offline"
        return DiscoveredResource(
            resource_id=self._make_id("service", base_url),
            kind="service",
            name=name,
            location=base_url,
            status=status,
            last_seen_at=now_iso,
            fingerprint=f"{status}:{code}",
            metadata={"health_endpoint": url, "http_status": code},
        )

    def _collect_services(self) -> list[DiscoveredResource]:
        if not self.check_network_endpoints:
            return []
        return [
            self._probe_http_service("ollama", self.ollama_url, "/api/tags"),
            self._probe_http_service("ai_server", self.ai_server_url, "/health"),
        ]

    def scan_now(self, *, force: bool = False) -> dict[str, Any]:
        """Esegue una scansione completa delle risorse locali e rileva le variazioni."""
        if not self.enabled:
            return {"status": "disabled", "resources_count": len(self._resources)}

        if not force and self.is_suspended():
            with self._lock:
                self._scans_skipped += 1
                mode = self._mode
            return {
                "status": "suspended",
                "reason": f"Scansione sospesa in modalità {mode}",
                "resources_count": len(self._resources),
            }

        t0 = time.perf_counter()
        try:
            collected = (
                self._collect_local_files()
                + self._collect_processes()
                + self._collect_services()
            )
            now_iso = datetime.now(timezone.utc).isoformat()
            added: list[str] = []
            changed: list[str] = []
            seen_ids: set[str] = set()

            with self._lock:
                for item in collected:
                    seen_ids.add(item.resource_id)
                    existing = self._resources.get(item.resource_id)
                    if existing is None:
                        self._resources[item.resource_id] = item
                        added.append(item.resource_id)
                    else:
                        if existing.fingerprint != item.fingerprint or existing.status != item.status:
                            changed.append(item.resource_id)
                        existing.status = item.status
                        existing.fingerprint = item.fingerprint
                        existing.last_seen_at = item.last_seen_at
                        existing.metadata = item.metadata

                # Marca come stale/offline eventuali risorse non più osservate nella scansione
                for rid, existing in self._resources.items():
                    if rid not in seen_ids and existing.status != "stale":
                        existing.status = "stale"
                        existing.last_seen_at = now_iso
                        changed.append(rid)

                self._last_scan_at = now_iso
                self._last_scan_duration_ms = round((time.perf_counter() - t0) * 1000, 2)
                self._scans_completed += 1
                self._last_error = None
                total_count = len(self._resources)
                dur_ms = self._last_scan_duration_ms
                mode = self._mode

            self._persist_state()

            if added or changed:
                self._publish(
                    "resource.discovery.changed",
                    {
                        "mode": mode,
                        "added_count": len(added),
                        "changed_count": len(changed),
                        "total_count": total_count,
                        "timestamp": now_iso,
                    },
                )

            self._publish(
                "resource.discovery.completed",
                {
                    "mode": mode,
                    "total_count": total_count,
                    "added_count": len(added),
                    "changed_count": len(changed),
                    "duration_ms": dur_ms,
                    "timestamp": now_iso,
                },
            )

            return {
                "status": "completed",
                "mode": mode,
                "total_count": total_count,
                "added_count": len(added),
                "changed_count": len(changed),
                "duration_ms": dur_ms,
                "scanned_at": now_iso,
            }
        except Exception as exc:
            logger.exception("Errore durante la scansione ResourceDiscoveryEngine")
            with self._lock:
                self._last_error = str(exc)
            return {"status": "error", "error": str(exc)}

    def start(self) -> None:
        """Avvia il loop residente di scoperta risorse in background (nessuna GUI)."""
        if not self.enabled:
            logger.info("ResourceDiscoveryEngine disabilitato da configurazione")
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="resource-discovery-engine",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "ResourceDiscoveryEngine avviato in background (interval=%.1fs, base_dir=%s)",
            self.scan_interval_s,
            self.base_dir,
        )

    def _run_loop(self) -> None:
        # Prima scansione immediata se non già in stato sospeso
        if not self.is_suspended():
            self.scan_now(force=False)

        while not self._stop_event.is_set():
            self._wake_event.wait(timeout=self.scan_interval_s)
            self._wake_event.clear()
            if self._stop_event.is_set():
                break
            self.scan_now(force=False)

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout)
        self._persist_state()
        logger.info("ResourceDiscoveryEngine arrestato")

    def list_resources(self, kind: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._resources.values())
        if kind:
            k = kind.strip().lower()
            items = [r for r in items if r.kind.lower() == k]
        return [asdict(r) for r in items[: max(1, int(limit))]]

    def status(self) -> dict[str, Any]:
        with self._lock:
            by_kind: dict[str, int] = {}
            for r in self._resources.values():
                by_kind[r.kind] = by_kind.get(r.kind, 0) + 1
            return {
                "engine": "AI-LAB-Resource-Discovery-Engine",
                "enabled": self.enabled,
                "running": self._thread is not None and self._thread.is_alive(),
                "mode": self._mode,
                "suspended": self.is_suspended(),
                "scan_interval_s": self.scan_interval_s,
                "scans_completed": self._scans_completed,
                "scans_skipped": self._scans_skipped,
                "last_scan_at": self._last_scan_at,
                "last_scan_duration_ms": self._last_scan_duration_ms,
                "total_resources": len(self._resources),
                "by_kind": by_kind,
                "state_file": str(self.state_file),
                "last_error": self._last_error,
            }
