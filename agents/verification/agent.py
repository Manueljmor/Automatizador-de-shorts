import json
import re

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

        if get_research_findings(investigation_id):
            raise ValueError(
                "La investigación ya contiene afirmaciones verificadas."
            )

        sources = get_research_sources(investigation_id)

        completed_sources = [
            source
            for source in sources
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

    def build_evidence_catalog(self, verification):

        catalog = {}
        evidence_id = 1

        for source in verification["sources"]:

            content = source["content"]

            paragraphs = [
                paragraph.strip()
                for paragraph in content.splitlines()
                if paragraph.strip()
            ]

            for paragraph in paragraphs:

                sentences = re.split(
                    r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÜÑ0-9¿¡])',
                    paragraph
                )

                current_sentences = []
                current_words = 0

                for sentence in sentences:

                    sentence_words = len(sentence.split())

                    if (
                        current_sentences
                        and current_words + sentence_words > 40
                    ):
                        fragment = " ".join(current_sentences)

                        fragment_id = f"E{evidence_id:05d}"

                        catalog[fragment_id] = {
                            "source_id": source["id"],
                            "title": source["title"],
                            "domain": source.get("domain"),
                            "text": fragment
                        }

                        evidence_id += 1
                        current_sentences = []
                        current_words = 0

                    current_sentences.append(sentence)
                    current_words += sentence_words

                if current_sentences:

                    fragment = " ".join(current_sentences)

                    fragment_id = f"E{evidence_id:05d}"

                    catalog[fragment_id] = {
                        "source_id": source["id"],
                        "title": source["title"],
                        "domain": source.get("domain"),
                        "text": fragment
                    }

                    evidence_id += 1

        return catalog

    def build_analysis_prompt(self, verification):

        catalog = self.build_evidence_catalog(verification)

        evidence_text = []

        for fragment_id, fragment in catalog.items():

            evidence_text.append(
                f"ID: {fragment_id}\n"
                f"FUENTE: {fragment['title']}\n"
                f"DOMINIO: {fragment['domain']}\n"
                f"TEXTO ORIGINAL: {fragment['text']}"
            )

        prompt = f"""
Actúa como analista documental especializado en historia militar.

OBJETIVO

Identifica afirmaciones históricas concretas y verificables
utilizando exclusivamente los documentos proporcionados.

No utilices conocimientos externos.
No completes información ausente mediante inferencias.

FASE 1. ANÁLISIS DOCUMENTAL

1. Examina individualmente los fragmentos de todas las fuentes.
2. Identifica fechas, lugares, protagonistas, unidades,
   acontecimientos, cifras, desarrollo y consecuencias.
3. Distingue claramente los hechos documentados de las interpretaciones.
4. Conserva la procedencia de cada evidencia.
5. No inventes información ni completes datos ausentes.

FASE 2. FORMULACIÓN DE AFIRMACIONES

1. Cada afirmación debe expresar un único hecho histórico verificable.
2. No combines fechas, cifras, protagonistas, causas o consecuencias
   diferentes en una misma afirmación.
3. Divide las afirmaciones cuando sus elementos puedan verificarse
   independientemente.
4. Evita afirmaciones vagas, generales o redundantes.
5. No introduzcas relaciones causales que las fuentes no demuestren.
6. No conviertas una interpretación en un hecho demostrado.
7. No formules afirmaciones más amplias que la evidencia disponible.
8. Máximo 8 afirmaciones.

Ejemplo INCORRECTO:

"La flota británica tenía 27 navíos, Nelson rompió la línea enemiga
y consiguió una victoria decisiva."

Ejemplos CORRECTOS:

"La flota británica estaba compuesta por 27 navíos."

"Nelson empleó la táctica de romper la línea enemiga."

"La batalla terminó con una victoria británica."

Cada afirmación debe verificarse por separado.

FASE 3. SELECCIÓN DE EVIDENCIAS

Cada evidencia debe incluir:

- fragment_id: identificador exacto de un fragmento proporcionado.
- relationship: relación documental con la afirmación.

RELACIONES PERMITIDAS

supports:
El fragmento demuestra directamente el hecho expresado
en la afirmación.

context:
El fragmento aporta contexto, pero no demuestra directamente
la afirmación.

contradicts:
El fragmento contradice directamente la afirmación.

REGLAS OBLIGATORIAS

1. Selecciona únicamente identificadores existentes.
2. No inventes identificadores.
3. No reproduzcas citas ni redactes extractos.
4. No combines fragmentos diferentes.
5. Comprueba que cada fragmento respalda la afirmación concreta.
6. Una evidencia que solo respalda una parte de una afirmación
   no permite clasificarla como supports.
7. No utilices supports por similitud temática.
8. No marques contradicts por ausencia de información.
9. No presentes varias evidencias de un mismo documento como
   fuentes independientes.
10. Máximo 2 evidencias por afirmación.
11. Si no existe evidencia suficiente, omite la afirmación.
12. No fuerces la utilización de todas las fuentes.

FASE 4. CORROBORACIÓN

1. Una afirmación solo debe considerarse respaldada por varias fuentes
   cuando cada una aporta evidencia directa del mismo hecho.
2. Los fragmentos deben proceder de documentos diferentes.
3. Dos fragmentos del mismo dominio no constituyen dos fuentes
   independientes por sí solos.
4. No confundas coincidencia temática con corroboración.
5. Si solo existe una fuente adecuada, no inventes una segunda.
6. Si las fuentes discrepan, conserva la discrepancia.

FASE 5. CONTROL DE CALIDAD

Antes de responder:

1. Comprueba cada afirmación individualmente.
2. Identifica todos los elementos que contiene.
3. Comprueba que las evidencias respaldan cada uno de esos elementos.
4. Divide cualquier afirmación que contenga hechos independientes.
5. Comprueba que cada identificador existe.
6. Comprueba que las relaciones documentales son correctas.
7. No añadas fechas, cifras, nombres o relaciones causales
   que no estén respaldados.
8. Si una afirmación no puede verificarse, omítela.
9. Prioriza precisión documental frente a cantidad de afirmaciones.

FRAGMENTOS DOCUMENTALES

{chr(10).join(evidence_text)}

RESTRICCIONES DE SALIDA

- Máximo 8 afirmaciones.
- Máximo 2 evidencias por afirmación.
- JSON válido.
- Sin Markdown.
- Sin explicaciones fuera del JSON.
- Sin campos adicionales.

ESTRUCTURA OBLIGATORIA

{{
    "findings": [
        {{
            "claim": "Una única afirmación histórica verificable",
            "explanation": "Explicación breve",
            "evidence": [
                {{
                    "fragment_id": "E00001",
                    "relationship": "supports"
                }}
            ]
        }}
    ]
}}

Devuelve exclusivamente el objeto JSON.
"""

        return prompt

    def process_verification_response(self, investigation_id, response):

        verification = self.prepare_verification(investigation_id)

        try:
            data = json.loads(response)
        except (TypeError, json.JSONDecodeError):
            raise ValueError(
                "La respuesta de verificación no contiene JSON válido."
            )

        if not isinstance(data, dict):
            raise ValueError("La respuesta JSON debe ser un objeto.")

        findings = data.get("findings")

        if not isinstance(findings, list):
            raise ValueError("El campo findings debe ser una lista.")

        if len(findings) > 8:
            raise ValueError(
                "La respuesta supera el máximo de 8 afirmaciones."
            )

        catalog = self.build_evidence_catalog(verification)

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

            if len(evidence) > 2:
                raise ValueError(
                    "Una afirmación supera el máximo de 2 evidencias."
                )

            valid_evidence = []
            used_ids = set()

            for item in evidence:

                if not isinstance(item, dict):
                    continue

                fragment_id = item.get("fragment_id")
                relationship = item.get("relationship")

                if not isinstance(fragment_id, str):
                    continue

                if fragment_id not in catalog:
                    continue

                if fragment_id in used_ids:
                    continue

                if relationship not in (
                    "supports",
                    "contradicts",
                    "context"
                ):
                    continue

                fragment = catalog[fragment_id]

                valid_evidence.append({
                    "source_id": fragment["source_id"],
                    "excerpt": fragment["text"],
                    "relationship": relationship
                })

                used_ids.add(fragment_id)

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
