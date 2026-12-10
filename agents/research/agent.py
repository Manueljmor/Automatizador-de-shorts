from shared.ai_client import AIClient
from database.sqlite.repository import (
    save_investigation,
    update_investigation_results,
    update_investigation_status,
    update_investigation_draft
)


class ResearchAgent:

    def __init__(self):
        self.name = "Research Agent"
        self.status = "idle"
        self.ai = AIClient()


    def prepare_research(self, topic, channel):
        if not topic or not channel:
            raise ValueError("El tema y el canal son obligatorios.")

        if channel not in CHANNELS:
            raise ValueError(f"El canal '{channel}' no existe.")

        if not CHANNELS[channel]["enabled"]:
            raise ValueError(f"El canal '{channel}' está desactivado.")

    def save_results(self, investigation_id, sources, findings):
        updated = update_investigation_results(
            investigation_id,
            sources,
            findings
        )

        if not updated:
            raise ValueError("La investigación no existe.")

        return True

    def complete_investigation(self, investigation_id):
        updated = update_investigation_status(
            investigation_id,
            "completed"
        )

        if not updated:
            raise ValueError("La investigación no existe.")

        return True

        return {
            "agent": self.name,
            "topic": topic,
            "channel": channel,
            "status": "pending",
            "sources": [],
            "findings": []
        }

    def register_investigation(self, topic, channel):
        investigation = self.prepare_research(topic, channel)
        save_investigation(investigation)

        return investigation

    def generate_research_draft(self, topic):
        prompt = f"""
        Actúa como investigador histórico profesional.

        Prepara un borrador de investigación sobre:
        {topic}

        Organiza la respuesta en estos apartados:
        1. Contexto histórico.
        2. Cronología de acontecimientos.
        3. Personajes relevantes.
        4. Causas principales.
        5. Consecuencias históricas.
        6. Cuestiones que requieren verificación documental.

        No inventes fuentes ni referencias bibliográficas.
        Señala claramente cualquier dato que necesite verificación.
        """

        return self.ai.generate(prompt)

    def generate_and_save_draft(self, investigation_id, topic):
        draft = self.generate_research_draft(topic)

        updated = update_investigation_draft(
            investigation_id,
            draft
        )

        if not updated:
            raise ValueError("La investigación no existe.")

        return draft
