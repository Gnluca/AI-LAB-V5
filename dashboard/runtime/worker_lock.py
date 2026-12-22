"""Lock di processo portabile per il Cognitive Worker."""
from __future__ import annotations
import os
from pathlib import Path
class WorkerLock:
    def __init__(self, path): self.path=Path(path); self.handle=None
    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True); self.handle=open(self.path,"a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                if self.handle.read(1)==b"": self.handle.seek(0); self.handle.write(b"0"); self.handle.flush()
                self.handle.seek(0); msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except (OSError, IOError):
            self.handle.close(); self.handle=None; return False
    def release(self):
        if self.handle is None: return
        try:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0); msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally: self.handle.close(); self.handle=None
    def __enter__(self):
        if not self.acquire(): raise RuntimeError("AI-LAB Cognitive Worker già attivo")
        return self
    def __exit__(self, exc_type, exc, tb): self.release()
