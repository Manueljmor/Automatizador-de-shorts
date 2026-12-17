from config.channels import CHANNELS
from agents.research.agent import ResearchAgent
from agents.verification.agent import VerificationAgent
from orchestrator.core.engine import AutomationEngine
from orchestrator.workflows.research_workflow import ResearchWorkflow
from database.sqlite.repository import (
    get_investigation,
    update_investigation_status
)

agents = {
    "research": ResearchAgent(),
    "verification": VerificationAgent()
}

engine = AutomationEngine(CHANNELS, agents)

research_workflow = ResearchWorkflow(agents)


def start():
    print("Orquestador central iniciado.")
    engine.start()

def run_research(topic, channel, max_results=5):
    return research_workflow.run(
        topic=topic,
        channel=channel,
        max_results=max_results
    )

def approve_research(investigation_id):

    investigation = get_investigation(investigation_id)

    if investigation is None:
        raise ValueError("La investigación no existe.")

    if investigation["status"] != "researching":
        raise ValueError(
            "La investigación no está pendiente de aprobación."
        )

    update_investigation_status(
        investigation_id,
        "completed"
    )

    return {
        "investigation_id": investigation_id,
        "status": "approved"
    }
