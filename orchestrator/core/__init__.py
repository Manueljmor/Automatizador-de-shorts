from config.channels import CHANNELS
from orchestrator.core.engine import AutomationEngine

engine = AutomationEngine(CHANNELS)


def start():
    print("Orquestador central iniciado.")
    engine.start()
