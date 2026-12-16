import json

from shared.ai_client import AIClient

from database.sqlite.repository import (
    get_investigation,
    get_research_sources,
    save_research_finding,
    link_finding_source
)


class VerificationAgent:

    def __init__(self):
        self.name = "Verification Agent"
        self.status = "idle"
        self.ai = AIClient()

    def prepare_verification(self, investigation_id):

        investigation = get_investigation(investigation_id)

        if not investigation:
            raise ValueError("La investigación no existe.")

        sources = get_research_sources(investigation_id)

        completed_sources = [
            source for source in sources
            if source["extraction_status"] == "completed"
            and source["content"].strip()
        ]

        if not completed_sources:
            raise ValueError(
                "No existen fuentes con contenido para verificar."
            )

        return {
            "agent": self.name,
            "investigation_id": investigation_id,
            "topic": investigation["topic"],
            "sources": completed_sources,
            "status": "pending"
        }


    def build_analysis_prompt(self, verification):

        documents = []

        for source in verification["sources"]:

            documents.append({
                "source_id": source["id"],
                "title": source["title"],
                "url": source["url"],
                "content": source["content"]
            })

        prompt = f"""
Actúa como analista documental especializado en historia.

INVESTIGACIÓN:
{verification["topic"]}

DOCUMENTACIÓN DISPONIBLE:
{json.dumps(documents, ensure_ascii=False)}

INSTRUCCIONES:

1. Identifica afirmaciones históricas concretas.
2. Utiliza únicamente la documentación proporcionada.
3. No inventes citas ni identificadores de fuentes.
4. Cada evidencia debe incluir un fragmento literal del documento.
5. Clasifica cada evidencia como supports, contradicts o context.
6. Si no existe evidencia suficiente, indícalo.
7. No declares una afirmación como históricamente verificada.

Devuelve exclusivamente JSON válido con esta estructura:

{{
    "findings": [
        {{
            "claim": "Afirmación histórica",
            "explanation": "Explicación",
            "evidence": [
                {{
                    "source_id": 1,
                    "excerpt": "Fragmento literal",
                    "relationship": "supports"
                }}
            ]
        }}
    ]
}}
"""

        return prompt
