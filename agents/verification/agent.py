import json

from shared.ai_client import AIClient

from database.sqlite.repository import (
    get_investigation,
    get_research_sources,
    get_research_findings,
    save_research_finding,
    link_finding_source,
    update_finding_verification_status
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
        existing_findings = get_research_findings(investigation_id)

        if existing_findings:
            raise ValueError(
                "La investigación ya tiene afirmaciones registradas. "
                "No se repetirá el análisis automáticamente."
            )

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

1. Identifica afirmaciones históricas concretas y verificables.
2. Utiliza exclusivamente la documentación proporcionada.
3. No inventes citas, datos ni identificadores de fuentes.
4. Cada evidencia debe contener un fragmento literal del documento.
5. Comprueba que cada fragmento respalda directamente la afirmación.
6. No consideres el contexto general como prueba de una afirmación.
7. Una evidencia supports debe respaldar explícitamente
   todos los elementos relevantes de la afirmación.
8. Si solo respalda una parte de una afirmación compuesta,
   divide la afirmación en otras más concretas.
9. Si el fragmento aporta contexto, pero no demuestra la afirmación,
   utiliza context, nunca supports.
10. Utiliza contradicts únicamente cuando el fragmento
    contradiga directamente la afirmación.
11. No atribuyas a una fuente información que no aparece
    expresamente en su contenido.
12. No confundas coincidencia temática con corroboración documental.
13. Si no existe evidencia suficiente, devuelve la afirmación
    sin evidencias.
14. No declares una afirmación como históricamente verificada.
15. Cada evidencia debe incluir un fragmento literal breve
    y suficiente para justificar su clasificación.
16. Utiliza JSON compacto, sin Markdown ni bloques de código.
17. No incluyas comentarios ni explicaciones fuera del JSON.
18. Mantén las afirmaciones y explicaciones concisas.
19. Devuelve como máximo 8 afirmaciones históricas relevantes.
20. Incluye como máximo 2 evidencias por afirmación.
21. No repitas afirmaciones equivalentes.
22. Cierra correctamente todas las cadenas, listas y objetos JSON.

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

    def process_verification_response(self, investigation_id, response):

        verification = self.prepare_verification(investigation_id)

        try:
            data = json.loads(response)
        except (TypeError, json.JSONDecodeError):
            raise ValueError("La respuesta de verificación no contiene JSON válido.")

        if not isinstance(data, dict):
            raise ValueError("La respuesta JSON debe ser un objeto.")

        findings = data.get("findings")

        if not isinstance(findings, list):
            raise ValueError("El campo findings debe ser una lista.")

        sources = {
            source["id"]: source
            for source in verification["sources"]
        }

        prepared_findings = []

        for finding in findings:

            if not isinstance(finding, dict):
                raise ValueError("Formato de afirmación no válido.")

            claim = finding.get("claim")
            explanation = finding.get("explanation", "")
            evidence = finding.get("evidence", [])

            if not isinstance(claim, str) or not claim.strip():
                raise ValueError("Existe una afirmación vacía.")

            if not isinstance(explanation, str):
                raise ValueError("La explicación debe ser texto.")

            if not isinstance(evidence, list):
                raise ValueError("Las evidencias deben estar en una lista.")

            valid_evidence = []

            for item in evidence:

                if not isinstance(item, dict):
                    continue

                source_id = item.get("source_id")
                excerpt = item.get("excerpt")
                relationship = item.get("relationship")

                if (
                    not isinstance(source_id, int)
                    or isinstance(source_id, bool)
                    or source_id not in sources
                ):
                    continue

                if not isinstance(excerpt, str) or not excerpt.strip():
                    continue

                if relationship not in (
                    "supports",
                    "contradicts",
                    "context"
                ):
                    continue

                if excerpt not in sources[source_id]["content"]:
                    continue

                valid_evidence.append({
                    "source_id": source_id,
                    "excerpt": excerpt,
                    "relationship": relationship
                })

            relationships = {
                item["relationship"]
                for item in valid_evidence
            }

            supporting_domains = {
                sources[item["source_id"]]["domain"]
                .lower()
                .removeprefix("www.")
                for item in valid_evidence
                if item["relationship"] == "supports"
                and sources[item["source_id"]].get("domain")
            }

            if "contradicts" in relationships:
                status = "disputed"
            elif len(supporting_domains) >= 2:
                status = "corroborated"
            else:
                status = "unverified"

            prepared_findings.append({
                "claim": claim.strip(),
                "explanation": explanation.strip(),
                "evidence": valid_evidence,
                "status": status
            })

        results = []

        for finding in prepared_findings:

            finding_id = save_research_finding(
                investigation_id,
                finding["claim"],
                finding["explanation"]
            )

            for evidence in finding["evidence"]:

                link_finding_source(
                    finding_id,
                    evidence["source_id"],
                    evidence["excerpt"],
                    evidence["relationship"]
                )

            update_finding_verification_status(
                finding_id,
                finding["status"]
            )

            results.append({
                "finding_id": finding_id,
                "claim": finding["claim"],
                "status": finding["status"],
                "valid_evidence": len(finding["evidence"])
            })

        return {
            "investigation_id": investigation_id,
            "processed": len(results),
            "findings": results
        }
