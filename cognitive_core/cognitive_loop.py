import json
import os
import sys

from pathlib import Path
from datetime import datetime, timezone

#
# PATH
#

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

#
# IMPORTS
#
# Import relativo quando il modulo e' caricato come pacchetto
# (cognitive_core.cognitive_loop), assoluto quando e' caricato da solo.
# Un errore REALE dentro i moduli (es. "framework" mancante) non viene
# piu' mascherato da un secondo ImportError fuorviante.
#

if __package__:
    from .observation import build_observation
    from .context_builder import build_context
    from .reasoning_engine import reason
    from .goal_generator import goal_generator
else:
    from observation import build_observation
    from context_builder import build_context
    from reasoning_engine import reason
    from goal_generator import goal_generator

try:
    from projects.MCP.mpc_core import mpc
except Exception as e:

    print(f"[ERROR] MPC Core non disponibile: {e}")

    mpc = None

#
# FILES
#
# Stessa cartella di stato usata da launcher, app e master_loop V5:
#   AI_LAB_STATE_DIR  (profilo V5: production -> <root>/data,
#                      staging -> <root>/data/staging)
#   AI_LAB_DATA_DIR   (staging di ai_lab_runtime.py)
# Senza variabili resta <root>/data, esattamente come prima.
#

_state_override = os.getenv("AI_LAB_STATE_DIR") or os.getenv("AI_LAB_DATA_DIR")

DATA_DIR = (
    Path(_state_override).resolve()
    if _state_override
    else BASE_DIR / "data"
)

DATA_DIR.mkdir(
    parents=True,
    exist_ok=True
)

REPORT_FILE = DATA_DIR / "cognitive_report.json"
FEEDBACK_FILE = DATA_DIR / "feedback.json"


def _now():
    # Stesso formato di datetime.utcnow().isoformat() (naive, UTC),
    # senza il DeprecationWarning di Python 3.12+.
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


def _write_json_atomic(path, payload):
    # Scrittura atomica: launcher e API leggono questi file mentre il ciclo
    # li aggiorna, quindi non devono mai vedere un JSON a meta'.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")

    with open(
        tmp,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            payload,
            f,
            indent=2,
            ensure_ascii=False
        )

    os.replace(tmp, path)


#
# REPORT
#

def save_report(
    observation,
    context,
    reasoning,
    goals
):

    report = {
        "timestamp": _now(),
        "observation": observation,
        "context": context,
        "reasoning": reasoning,
        "goals": goals
    }

    _write_json_atomic(REPORT_FILE, report)


#
# FEEDBACK
#

def save_feedback(results):

    feedback = []

    if FEEDBACK_FILE.exists():

        try:

            with open(
                FEEDBACK_FILE,
                "r",
                encoding="utf-8"
            ) as f:

                feedback = json.load(f)

        except Exception:

            feedback = []

    if not isinstance(feedback, list):
        feedback = []

    feedback.append({"timestamp": _now(), "results": results})
    feedback = feedback[-200:]

    _write_json_atomic(FEEDBACK_FILE, feedback)


#
# EXECUTION
#

def execute_tasks(max_tasks=50):

    if not mpc:

        return []

    results = []

    safety_counter = 0
    max_tasks = max(1, int(max_tasks))

    while True:

        status = mpc.status()

        if status["queue_size"] == 0:
            break

        result = mpc.execute_next()

        results.append(result)

        print(result)

        safety_counter += 1

        if safety_counter >= max_tasks:

            print("[WARNING] task budget reached")
            results.append({"status": "deferred", "remaining": status.get("queue_size", 0)})
            break

    return results


#
# CYCLE
#

def run_cycle():

    print()
    print("===================================")
    print("AI-LAB COGNITIVE CYCLE")
    print("===================================")

    #
    # OBSERVATION
    #

    observation = build_observation()

    print()
    print("[OBSERVATION]")
    print(observation)

    #
    # CONTEXT
    #

    context = build_context(
        observation
    )

    print()
    print("[CONTEXT]")
    print(context)

    #
    # REASONING
    #

    reasoning = reason(
        context
    )

    print()
    print("[REASONING]")
    print(reasoning)

    #
    # GOALS
    #

    goals = goal_generator.parse(
        reasoning
    )

    print()
    print("[GOALS]")
    print(goals)

    save_report(
        observation,
        context,
        reasoning,
        goals
    )

    if not mpc:

        return {
            "status": "warning",
            "message": "MPC non disponibile"
        }

    #
    # MPC
    #
    # NOTA: i goal generati sopra vengono salvati nel report ma NON
    # accodati in MPC (created_goals resta vuoto, come nella versione
    # funzionante). Non modificato di proposito: serve l'API di mpc_core.
    #

    created_goals = []


    results = execute_tasks()
    save_feedback(results)
    return {"status": "success", "goals": created_goals, "results": results}
