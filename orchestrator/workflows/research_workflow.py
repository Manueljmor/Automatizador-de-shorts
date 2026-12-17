from shared.document_processor import DocumentProcessor
from database.sqlite.repository import update_investigation_status

class ResearchWorkflow:

    def __init__(self, agents):
        self.research = agents["research"]
        self.verification = agents["verification"]
        self.document_processor = DocumentProcessor()

    def run(self, topic, channel, max_results=5):

        # 1. Registrar investigación
        investigation = self.research.register_investigation(
            topic,
            channel
        )

        investigation_id = investigation["id"]

        # 2. Buscar y extraer fuentes
        sources = self.research.research_sources(
            investigation_id,
            topic,
            max_results
        )

        valid_sources = [
            source for source in sources
            if source["extraction_status"] == "completed"
            and source["content"].strip()
        ]

        if not valid_sources:
            raise ValueError(
                "No existen fuentes documentales válidas."
            )

        # 3. Fragmentar y resumir documentos
        for source in valid_sources:

            self.document_processor.save_document_chunks(
                source["id"],
                source["content"]
            )

            chunk_result = self.research.summarize_document_chunks(
                investigation_id,
                source["id"]
            )

            if chunk_result["failed"] > 0:
                raise RuntimeError(
                    f"Error al resumir fragmentos de la fuente "
                    f"{source['id']}."
                )

            self.research.summarize_document(
                investigation_id,
                source["id"]
            )

        # 4. Generar síntesis global
        summary = self.research.summarize_investigation(
            investigation_id
        )

        # 5. Preparar verificación
        verification_data = self.verification.prepare_verification(
            investigation_id
        )

        prompt = self.verification.build_analysis_prompt(
            verification_data
        )

        # 6. Ejecutar análisis con NVIDIA
        response = self.verification.ai.generate(
    	    prompt,
    	    max_tokens=4096
	)

        # 7. Validar y guardar evidencias
        verification_result = (
            self.verification.process_verification_response(
                investigation_id,
                response
            )
        )

        # 8. Dejar investigación pendiente de aprobación humana
        update_investigation_status(
            investigation_id,
            "researching"
        )

        return {
            "investigation_id": investigation_id,
            "summary": summary,
            "verification": verification_result,
            "status": "awaiting_approval"
        }
