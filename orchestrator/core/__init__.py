import json

from config.channels import CHANNELS
from agents.research.agent import ResearchAgent
from agents.verification.agent import VerificationAgent
from orchestrator.core.engine import AutomationEngine
from orchestrator.workflows.research_workflow import ResearchWorkflow
from agents.writing.agent import WritingAgent
from database.sqlite.repository import (
    get_investigation,
    get_investigation_script,
    update_investigation_status,
    approve_investigation_script
)

agents = {
    "research": ResearchAgent(),
    "verification": VerificationAgent(),
    "writing": WritingAgent()
}

engine = AutomationEngine(CHANNELS, agents)

research_workflow = ResearchWorkflow(agents)

def generate_topic_proposals():
    prompt = """
Actúa como investigador especializado en historia militar.

Propón exactamente tres temas diferentes para vídeos documentales
de un canal de historia militar.

Los temas deben:
- Tener interés histórico y potencial narrativo.
- Estar delimitados y ser investigables documentalmente.
- Evitar afirmaciones sensacionalistas.
- Ser distintos entre sí.

Devuelve exclusivamente un JSON válido, sin Markdown ni explicaciones,
con esta estructura:

{
    "proposals": [
        {
            "title": "Título del tema",
            "description": "Descripción breve",
            "historical_period": "Periodo histórico",
            "focus": "Enfoque militar"
        }
    ]
}
"""

    response = agents["research"].ai.generate(
        prompt,
        max_tokens=2048
    )

    try:
        data = json.loads(response)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "NVIDIA NIM no devolvió un JSON válido para las propuestas."
        ) from exc

    proposals = data.get("proposals")

    if not isinstance(proposals, list) or len(proposals) != 3:
        raise ValueError(
            "La respuesta debe contener exactamente tres propuestas."
        )

    validated_proposals = []

    for index, proposal in enumerate(proposals, start=1):
        if not isinstance(proposal, dict):
            raise ValueError("Formato de propuesta incorrecto.")

        required_fields = (
            "title",
            "description",
            "historical_period",
            "focus",
        )

        if any(
            not isinstance(proposal.get(field), str)
            or not proposal[field].strip()
            for field in required_fields
        ):
            raise ValueError(
                f"La propuesta {index} contiene campos inválidos."
            )

        validated_proposals.append({
            "id": index,
            "title": proposal["title"].strip(),
            "description": proposal["description"].strip(),
            "historical_period": proposal["historical_period"].strip(),
            "focus": proposal["focus"].strip(),
        })

    return validated_proposals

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

def generate_script(investigation_id):
    investigation = get_investigation(investigation_id)

    if investigation is None:
        raise ValueError("La investigación no existe.")

    if investigation["status"] != "completed":
        raise ValueError(
            "La investigación debe estar aprobada "
            "antes de generar el guion."
        )

    return agents["writing"].generate_and_save_script(
        investigation_id
    )

def approve_script(investigation_id):

    investigation = get_investigation(investigation_id)

    if investigation is None:
        raise ValueError("La investigación no existe.")

    if investigation["status"] != "completed":
        raise ValueError(
            "La investigación debe estar aprobada "
            "antes de aprobar el guion."
        )

    script = get_investigation_script(investigation_id)

    if not isinstance(script, str) or not script.strip():
        raise ValueError(
            "No existe un guion válido para aprobar."
        )

    approved = approve_investigation_script(investigation_id)

    if not approved:
        raise ValueError(
            "El guion no está pendiente de aprobación "
            "o no cumple los requisitos."
        )

    return {
        "investigation_id": investigation_id,
        "status": "script_approved"
    }
