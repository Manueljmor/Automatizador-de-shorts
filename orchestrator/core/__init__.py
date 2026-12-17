from config.channels import CHANNELS
from agents.research.agent import ResearchAgent
from agents.verification.agent import VerificationAgent
from orchestrator.core.engine import AutomationEngine
from orchestrator.workflows.research_workflow import ResearchWorkflow


agents = {
    "research": ResearchAgent(),
    "verification": VerificationAgent()
}

engine = AutomationEngine(CHANNELS, agents)

research_workflow = ResearchWorkflow(agents)


def start():
    print("Orquestador central iniciado.")
    engine.start()
