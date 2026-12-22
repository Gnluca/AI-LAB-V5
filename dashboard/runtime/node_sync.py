"""Print the live status of every node (uses the root identity endpoint)."""
from runtime.network_monitor import NODES, check_node

if __name__ == "__main__":
    print("AI-LAB NODE SYNC")
    for name, url in NODES.items():
        result = check_node(name, url)
        info = result.get("info") or {}
        print(f"\n{name}\nSTATUS  : {result['status']}\nVERSION : {info.get('version')}\nUPTIME  : {info.get('uptime_seconds')}")
