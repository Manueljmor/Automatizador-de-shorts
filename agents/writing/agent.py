from shared.ai_client import AIClient

from database.sqlite.repository import (
    get_investigation,
    get_document_summaries,
    get_research_findings,
    get_finding_evidence,
    update_investigation_script
)


class WritingAgent:

    def __init__(self):
        self.name = "Writing Agent"
        self.status = "idle"
        self.ai = AIClient()

    def prepare_script(self, investigation_id):

        investigation = get_investigation(investigation_id)

        if investigation is None:
            raise ValueError("La investigación no existe.")

        if investigation["status"] != "completed":
            raise ValueError(
                "La investigación debe estar aprobada "
                "antes de generar el guion."
            )

        summaries = get_document_summaries(investigation_id)

        investigation_summary = next(
            (
                item["content"]
                for item in summaries
                if item["summary_type"] == "investigation"
            ),
            None
        )

        if not investigation_summary:
            raise ValueError(
                "La investigación no tiene una síntesis global."
            )

        findings = get_research_findings(investigation_id)

        verified_findings = []

        for finding in findings:

            if finding["verification_status"] != "corroborated":
                continue

            evidence_data = get_finding_evidence(finding["id"])

            if evidence_data is None:
                continue

            supporting_evidence = [
                evidence
                for evidence in evidence_data["evidence"]
                if evidence["relationship"] == "supports"
            ]

            if len(supporting_evidence) < 2:
                continue

            verified_findings.append({
                "claim": finding["claim"],
                "explanation": finding["explanation"],
                "evidence": supporting_evidence
            })

        if not verified_findings:
            raise ValueError(
                "No existen afirmaciones corroboradas "
                "con evidencias suficientes para elaborar el guion."
            )

        return {
            "investigation_id": investigation_id,
            "topic": investigation["topic"],
            "summary": investigation_summary,
            "findings": verified_findings
        }

    def build_script_prompt(self, research):

        evidence_text = []

        for index, finding in enumerate(
            research["findings"], start=1
        ):

            evidence_text.append(
                f"AFIRMACIÓN {index}:\n"
                f"{finding['claim']}\n"
                f"EXPLICACIÓN: {finding['explanation']}"
            )

            for evidence in finding["evidence"]:
                evidence_text.append(
                    f"FUENTE: {evidence['title']}\n"
                    f"DOMINIO: {evidence['domain']}\n"
                    f"URL: {evidence['url']}\n"
                    f"EVIDENCIA ORIGINAL: "
                    f"{evidence['evidence_excerpt']}"
                )

        return f"""
Eres un guionista especializado en historia militar.

Tu tarea es redactar un guion histórico en español
utilizando exclusivamente la documentación proporcionada.

TEMA:
{research['topic']}

SÍNTESIS DE LA INVESTIGACIÓN:
{research['summary']}

AFIRMACIONES CORROBORADAS Y SUS EVIDENCIAS:
{chr(10).join(evidence_text)}

INSTRUCCIONES:

1. Redacta un guion claro, narrativo y cronológico.
2. Utiliza únicamente hechos respaldados por la documentación.
3. No inventes fechas, cifras, personajes ni acontecimientos.
4. No añadas conocimientos externos.
5. No conviertas hipótesis en hechos.
6. No introduzcas afirmaciones que contradigan las evidencias.
7. Mantén la precisión histórica.
8. Evita repeticiones y explicaciones innecesarias.
9. Escribe en español natural, adecuado para narración audiovisual.
10. Devuelve únicamente el texto del guion.
"""

    def generate_script(self, investigation_id):

        research = self.prepare_script(investigation_id)

        prompt = self.build_script_prompt(research)

        script = self.ai.generate(
            prompt,
            max_tokens=4096
        )

        if not isinstance(script, str) or not script.strip():
            raise RuntimeError(
                "La IA no ha generado un guion válido."
            )

        return script

    def generate_and_save_script(self, investigation_id):

        script = self.generate_script(investigation_id)

        updated = update_investigation_script(
            investigation_id,
            script
        )

        if not updated:
            raise RuntimeError(
                "No se ha podido guardar el guion."
            )

        return {
            "investigation_id": investigation_id,
            "status": "awaiting_approval",
            "script": script
        }
