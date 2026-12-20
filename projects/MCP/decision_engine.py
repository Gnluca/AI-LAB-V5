class DecisionEngine:
    """Map every planner task to the responsible agent."""
    MAP = {
        "memory_audit": "MemoryAgent", "memory_report": "MemoryAgent",
        "network_scan": "NetworkAgent", "network_report": "NetworkAgent",
        "hardware_check": "HardwareAgent", "hardware_report": "HardwareAgent",
        "service_check": "ServiceAgent", "service_report": "ServiceAgent",
        "knowledge_rebuild": "KnowledgeAgent", "knowledge_report": "KnowledgeAgent",
        "node_sync": "Node56Agent", "registry_update": "RegistryAgent",
        "passport_refresh": "RegistryAgent",
    }

    def select(self, task):
        return self.MAP.get(task)


decision_engine = DecisionEngine()
