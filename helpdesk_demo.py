"""Pretend to be a company's help desk (like ServiceNow or Jira) that uses IncidentIQ.

The idea: IncidentIQ does NOT replace the help desk. When a new ticket arrives, the help desk
sends it to IncidentIQ's /triage endpoint and gets back the category, the team, and whether a
human must check it first. Then the help desk assigns the ticket. This script plays that help desk.

How to run (the server must be running, run_server.py):
    In VS Code open this file and click Run, or:  .venv\\Scripts\\python.exe helpdesk_demo.py
"""
import requests

INCIDENTIQ_URL = "http://127.0.0.1:8000/triage"

# What happens next, for each routing level.
NEXT_STEP = {
    "auto_route": "assigned automatically",
    "agent_confirm": "team agent confirms",
    "needs_human": "a person decides",
}

# Five new tickets arriving at the help desk. The ids look like ServiceNow incident numbers.
NEW_TICKETS = [
    {"external_id": "INC0010001", "subject": "Screen flickering",
     "description": "My laptop screen keeps flickering and sometimes goes black."},
    {"external_id": "INC0010002", "subject": "Shared drive access",
     "description": "Please give me access to the finance shared folder, my manager approved it."},
    {"external_id": "INC0010003", "subject": "New monitor",
     "description": "I would like to order a second monitor for my desk, please send a quote."},
    {"external_id": "INC0010004", "subject": "Admin rights",
     "description": "I need local administrator rights to install the new reporting software."},
    {"external_id": "INC0010005", "subject": "Question",
     "description": "Hello, I have a question, can someone call me back?"},
]


def main():
    print(f"{'Help desk ticket':<12} {'Category':<22} {'Sure':>5}  {'Routing':<14} {'Assign to':<20} Next step")
    print("-" * 100)
    for ticket in NEW_TICKETS:
        try:
            response = requests.post(INCIDENTIQ_URL, json=ticket, timeout=10)   # the actual API call
        except requests.ConnectionError:
            raise SystemExit("Can't reach IncidentIQ. Start run_server.py first.")
        response.raise_for_status()
        answer = response.json()

        # This is where a real help desk would update its own ticket, e.g. set its "assignment group".
        print(f"{answer['external_id']:<12} {answer['category']:<22} {answer['confidence']:>5.0%}  "
              f"{answer['routing']:<14} {answer['assign_to']:<20} {NEXT_STEP[answer['routing']]}")

    print()
    print("Each ticket is also saved in IncidentIQ (History page, source 'api').")
    print("Full answer for the last ticket, exactly as the help desk receives it:")
    print(answer)


if __name__ == "__main__":
    main()
