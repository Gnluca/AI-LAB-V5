from datetime import datetime

from ai_lab_config import settings


class NetworkAdapter:

    def run(self, task):
        # Lazy import: server.server imports the executor that uses this adapter.
        from server.server import probe_node

        state = probe_node(settings.node56_url, "node56")
        return {
            "task": task,
            "status": "completed",
            "timestamp": datetime.utcnow().isoformat(),
            "node56": state["status"],
        }


network_adapter = NetworkAdapter()
