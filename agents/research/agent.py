from config.channels import CHANNELS
from shared.search_client import SearchClient
from shared.ai_client import AIClient

from database.sqlite.repository import (
    save_investigation,
    update_investigation_results,
    save_research_source,
    get_research_sources,
    update_investigation_status,
    update_investigation_draft
)


class ResearchAgent:

    def __init__(self):
        self.name = "Research Agent"
        self.status = "idle"
        self.ai = AIClient()
        self.search = SearchClient()

    def prepare_research(self, topic, channel):

        if not topic or not channel:
            raise ValueError("El tema y el canal son obligatorios.")

        if channel not in CHANNELS:
            raise ValueError(f"El canal '{channel}' no existe.")

        if not CHANNELS[channel]["enabled"]:
            raise ValueError(f"El canal '{channel}' está desactivado.")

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

    	investigation_id = save_investigation(investigation)

    	investigation["id"] = investigation_id

    	return investigation


    def research_sources(self, investigation_id, topic, max_results=5):

        if not topic or not topic.strip():
            raise ValueError("El tema de investigación está vacío.")

        if max_results < 1:
            raise ValueError("El número de resultados debe ser mayor que cero.")

        search_results = self.search.search(
            topic,
            max_results=max_results
        )

        if not search_results:
            raise ValueError("No se encontraron fuentes.")

        urls = []

        for source in search_results:

            title = source.get("title")
            url = source.get("url")

            if not title or not url:
                continue

            self_source = {
                "title": title,
                "url": url,
                "raw_content": ""
            }

            save_research_source(
                investigation_id,
                self_source,
                "pending"
            )

            urls.append(url)

        if not urls:
            raise ValueError("Los resultados no contienen fuentes válidas.")

        extraction = self.search.extract(urls)

        extracted_sources = {
            source["url"]: source
            for source in extraction["results"]
        }

        failed_urls = {
            source["url"]
            for source in extraction["failed_results"]
        }

        for source in search_results:

            url = source.get("url")
            title = source.get("title")

            if not url or not title:
                continue

            extracted = extracted_sources.get(url)

            if extracted and extracted.get("raw_content"):

                source_data = {
                    "title": title,
                    "url": url,
                    "raw_content": extracted["raw_content"]
                }

                status = "completed"

            else:

                source_data = {
                    "title": title,
                    "url": url,
                    "raw_content": ""
                }

                status = "failed"

            save_research_source(
                investigation_id,
                source_data,
                status
            )

        return get_research_sources(investigation_id)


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
