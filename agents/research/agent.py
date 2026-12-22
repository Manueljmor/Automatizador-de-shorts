from config.channels import CHANNELS
from shared.search_client import SearchClient
from shared.ai_client import AIClient

from database.sqlite.repository import (
    save_investigation,
    get_investigation,
    update_investigation_results,
    save_research_source,
    get_research_sources,
    update_investigation_status,
    update_investigation_draft,
    save_document_chunk,
    get_document_chunks,
    save_document_summary,
    get_document_summaries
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


    def summarize_document_chunks(self, investigation_id, source_id):

        source = next(
            (
                item for item in get_research_sources(
                    investigation_id
                )
                if item["id"] == source_id
            ),
            None
        )

        if not source:
            raise ValueError("La fuente documental no existe.")

        chunks = get_document_chunks(source_id)

        if not chunks:
            raise ValueError("El documento no tiene fragmentos.")

        processed = 0
        failed = 0

        for chunk in chunks:

            if (
                chunk["processing_status"] == "completed"
                and chunk["summary"]
            ):
                continue

            try:
                prompt = self.build_chunk_summary_prompt(
                    source,
                    chunk
                )

                summary = self.ai.generate(prompt, max_tokens=4096)

                if not summary or not summary.strip():
                    raise ValueError("La IA devolvió un resumen vacío.")

                save_document_chunk(
                    source_id=source_id,
                    chunk_index=chunk["chunk_index"],
                    content=chunk["content"],
                    summary=summary.strip(),
                    processing_status="completed"
                )

                processed += 1
            except Exception as error:
                print(
                    f"Error procesando fragmento "
                    f"{chunk['chunk_index']}: "
                    f"{type(error).__name__}: {error}"
                )

                save_document_chunk(
                    source_id=source_id,
                    chunk_index=chunk["chunk_index"],
                    content=chunk["content"],
                    summary=None,
                    processing_status="failed"
                )

                failed += 1

        return {
            "source_id": source_id,
            "processed": processed,
            "failed": failed
        }


    def summarize_document(self, investigation_id, source_id):

        source = next(
            (
                item for item in get_research_sources(investigation_id)
                if item["id"] == source_id
            ),
            None
        )

        if not source:
            raise ValueError("La fuente documental no existe.")

        chunks = get_document_chunks(source_id)

        if not chunks:
            raise ValueError("El documento no tiene fragmentos.")

        if any(
            chunk["processing_status"] != "completed"
            or not chunk["summary"]
            for chunk in chunks
        ):
            raise ValueError(
                "Todos los fragmentos deben estar resumidos."
            )

        prompt = self.build_document_summary_prompt(
            source,
            chunks
        )

        summary = self.ai.generate(prompt, max_tokens=8192)

        if not summary or not summary.strip():
            raise ValueError(
                "La IA devolvió un resumen documental vacío."
            )

        summary_id = save_document_summary(
            investigation_id=investigation_id,
            content=summary.strip(),
            summary_type="document",
            source_id=source_id
        )

        return {
            "summary_id": summary_id,
            "source_id": source_id,
            "status": "completed"
        }

    def summarize_investigation(self, investigation_id):

        investigation = get_investigation(investigation_id)

        if not investigation:
            raise ValueError("La investigación no existe.")

        document_summaries = [
            item for item in get_document_summaries(investigation_id)
            if item["summary_type"] == "document"
        ]

        if not document_summaries:
            raise ValueError(
                "La investigación no tiene resúmenes documentales."
            )

        sources = {
            source["id"]: source
            for source in get_research_sources(investigation_id)
        }

        prepared_summaries = []

        for document in document_summaries:

            source = sources.get(document["source_id"])

            if not source:
                raise ValueError(
                    "No se encuentra la fuente de un resumen documental."
                )

            prepared_summaries.append({
                "title": source["title"],
                "content": document["content"]
            })

        prompt = self.build_investigation_summary_prompt(
            investigation["topic"],
            prepared_summaries
        )

        summary = self.ai.generate(prompt, max_tokens=8192)

        if not summary or not summary.strip():
            raise ValueError(
                "La IA devolvió una síntesis de investigación vacía."
            )

        summary_id = save_document_summary(
            investigation_id=investigation_id,
            content=summary.strip(),
            summary_type="investigation",
            source_id=None
        )

        return {
            "summary_id": summary_id,
            "investigation_id": investigation_id,
            "status": "completed",
            "content": summary.strip()
        }
    def build_chunk_summary_prompt(self, source, chunk):

        if not chunk["content"]:
            raise ValueError("El fragmento no contiene texto.")

        prompt = f"""
Actúa como investigador histórico profesional.

Resume el siguiente fragmento documental.

DOCUMENTO:
{source["title"]}

URL:
{source["url"]}

FRAGMENTO:
{chunk["chunk_index"] + 1}

CONTENIDO:
{chunk["content"]}

INSTRUCCIONES:
1. Identifica los hechos históricos relevantes.
2. Conserva fechas, nombres, lugares y cifras.
3. Distingue hechos de interpretaciones.
4. No añadas información que no aparezca en el documento.
5. Conserva las posibles contradicciones o incertidumbres.
6. No inventes referencias ni fuentes.

Elabora un resumen preciso, estructurado y conciso.
"""

        return prompt

    def build_document_summary_prompt(self, source, chunks):

        if not chunks:
            raise ValueError("El documento no contiene fragmentos.")

        summaries = []

        for chunk in chunks:

            summary = chunk["summary"]

            if not summary:
                raise ValueError(
                    "Todos los fragmentos necesitan un resumen."
                )

            summaries.append(
                f"Fragmento {chunk['chunk_index'] + 1}:\n{summary}"
            )

        prompt = f"""
Actúa como investigador histórico profesional.

Elabora una síntesis del siguiente documento utilizando
exclusivamente los resúmenes de sus fragmentos.

DOCUMENTO:
{source["title"]}

URL:
{source["url"]}

RESÚMENES DE LOS FRAGMENTOS:

{"".join(summary + chr(10) + chr(10) for summary in summaries)}

INSTRUCCIONES:
1. Integra la información sin repetir datos.
2. Conserva fechas, nombres y acontecimientos relevantes.
3. Mantén las relaciones cronológicas y causales.
4. Señala contradicciones e incertidumbres.
5. No añadas información externa.
6. No inventes referencias.

Elabora una síntesis documental coherente y estructurada.
"""

        return prompt

    def build_investigation_summary_prompt(
        self,
        topic,
        document_summaries
    ):

        if not document_summaries:
            raise ValueError("No existen resúmenes documentales.")

        summaries = []

        for document in document_summaries:

            if not document.get("content"):
                raise ValueError(
                    "Existe un resumen documental vacío."
                )

            summaries.append(
                f"DOCUMENTO: {document['title']}\n"
                f"RESUMEN:\n{document['content']}"
            )

        prompt = f"""
Actúa como investigador histórico profesional.

Elabora una síntesis global de la investigación.

TEMA:
{topic}

RESÚMENES DOCUMENTALES:

{"".join(summary + chr(10) + chr(10) for summary in summaries)}

INSTRUCCIONES:

1. Integra la información relevante de todas las fuentes.
2. Identifica coincidencias y diferencias entre documentos.
3. Señala las contradicciones documentales concretas.
4. Distingue los hechos respaldados por varias fuentes
   de las afirmaciones que necesitan verificación.
5. Conserva las fechas, acontecimientos, protagonistas
   y resultados históricos relevantes.
6. No inventes información, cifras ni referencias.
7. No presentes interpretaciones como hechos demostrados.
8. Evita repetir información entre apartados.
9. Prioriza la información históricamente relevante.
10. No añadas información externa a los documentos.

ESTRUCTURA:

- Contexto histórico.
- Desarrollo de los acontecimientos.
- Protagonistas y fuerzas participantes.
- Resultados y consecuencias.
- Coincidencias y contradicciones entre fuentes.
- Cuestiones pendientes de verificación.

EXTENSIÓN:
Máximo 2.500 palabras.
Utiliza una redacción clara, rigurosa y concisa.

Redacta la respuesta en español.
"""

        return prompt
