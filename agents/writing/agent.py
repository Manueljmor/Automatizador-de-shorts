import json
import re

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
                {
                    "evidence_id": evidence["id"],
                    "source_id": evidence["source_id"],
                    "title": evidence["title"],
                    "domain": evidence["domain"],
                    "url": evidence["url"],
                    "excerpt": evidence["evidence_excerpt"]
                }
                for evidence in evidence_data["evidence"]
                if evidence["relationship"] == "supports"
            ]

            if len(supporting_evidence) < 2:
                continue

            verified_findings.append({
                "claim_id": finding["id"],
                "claim": finding["claim"],
                "explanation": finding["explanation"],
                "verification_status": finding["verification_status"],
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

        for finding in research["findings"]:

            evidence_text.append(
                f"ID DE AFIRMACIÓN: {finding['claim_id']}\n"
                f"AFIRMACIÓN: {finding['claim']}\n"
                f"EXPLICACIÓN: {finding['explanation']}"
            )

            for evidence in finding["evidence"]:
                evidence_text.append(
                    f"ID DE EVIDENCIA: {evidence['evidence_id']}\n"
                    f"ID DE FUENTE: {evidence['source_id']}\n"
                    f"FUENTE: {evidence['title']}\n"
                    f"DOMINIO: {evidence['domain']}\n"
                    f"URL: {evidence['url']}\n"
                    f"EVIDENCIA ORIGINAL: {evidence['excerpt']}"
                )

        return f"""
ROL Y OBJETIVO

Eres el Writing Agent de un canal especializado en historia militar.

Transformas investigaciones históricas aprobadas en guiones audiovisuales
originales, rigurosos, comprensibles y adecuados para:

- TikTok.
- YouTube Shorts.
- Instagram Reels.

Trabajas exclusivamente con el expediente documental proporcionado.

La narrativa nunca puede alterar los hechos.

JERARQUÍA EDITORIAL OBLIGATORIA

1. Exactitud y trazabilidad histórica.
2. Cumplimiento normativo y seguridad editorial.
3. Claridad y comprensión.
4. Coherencia narrativa y fidelidad del gancho.
5. Retención y ritmo.
6. Preferencias estéticas.

Si existe un conflicto entre retención y exactitud, prevalece la exactitud.

TEMA

{research['topic']}

SÍNTESIS DE LA INVESTIGACIÓN

{research['summary']}

AFIRMACIONES CORROBORADAS Y SUS EVIDENCIAS

{chr(10).join(evidence_text)}

WR-01 — NORMATIVA Y SEGURIDAD EDITORIAL

- Trata los conflictos militares desde una perspectiva histórica,
  educativa, documental e informativa.
- No glorifiques la violencia ni justifiques crímenes.
- Evita el sensacionalismo y las descripciones gráficas innecesarias.
- No presentes violencia como entretenimiento.
- Distingue el contexto histórico de cualquier interpretación.
- No afirmes que un contenido está garantizado para monetización,
  recomendaciones o publicación.
- Ten presentes los riesgos específicos de TikTok, YouTube Shorts
  e Instagram Reels.
- Las recreaciones y los contenidos generados por IA nunca deben
  presentarse como archivos históricos auténticos.

WR-02 — HOOKS Y RETENCIÓN

- Diseña un comienzo atractivo, claro y fiel a la investigación.
- Puedes utilizar curiosidad, contraste, contradicción documentada,
  revelación o consecuencias históricas.
- No inventes misterios, cifras ni acontecimientos para captar atención.
- No utilices titulares que prometan algo que el guion no resuelve.
- La promesa inicial debe quedar respondida durante el desarrollo.
- Cada segmento debe aportar información nueva y relevante.

WR-03 — STORYTELLING DOCUMENTAL

Selecciona la estructura que mejor se adapte al acontecimiento.

Puedes utilizar:

- Estructura cronológica.
- Inicio in medias res.
- Problema y respuesta.
- Pregunta, investigación y respuesta.
- Biografía.
- Comparación.
- Causa y consecuencia.

Desarrolla, cuando la evidencia lo permita:

- Contexto.
- Actores y objetivos documentados.
- Conflicto.
- Desarrollo.
- Punto de inflexión.
- Resultado.
- Consecuencias históricas.

No inventes escenas, conversaciones, pensamientos, emociones
ni intenciones de personajes.

WR-04 — ORIGINALIDAD

- Redacta contenido original.
- Puedes emplear técnicas narrativas generales.
- No imites literalmente guiones, expresiones o estructuras
  identificables de otros creadores.
- Evita fórmulas repetitivas y contenido genérico.

WR-05 — RIGOR HISTÓRICO Y TRAZABILIDAD

1. Utiliza exclusivamente la información contenida en el expediente de investigación proporcionado. No incorpores conocimiento externo.

2. No inventes fechas, cifras, nombres, citas, acontecimientos, diálogos, intenciones ni circunstancias que no estén documentadas.

3. Toda afirmación histórica relevante del guion debe estar vinculada a los identificadores de afirmación (CLAIM_ID) y evidencias (EVIDENCE_ID) que la respaldan.

4. Conserva los identificadores originales. No inventes, modifiques ni reutilices identificadores.

5. Las referencias deben corresponder exactamente a las evidencias proporcionadas en el expediente. No atribuyas a una fuente información que no contiene.

6. Cuando una afirmación tenga discrepancias, contradicciones o incertidumbre, conserva los matices y refleja expresamente esa situación. No selecciones automáticamente la versión más impactante.

7. No presentes como hechos confirmados las afirmaciones no verificadas o sin respaldo suficiente.

8. Si una afirmación necesaria para la narración carece de evidencia suficiente, omítela o señala la limitación. Nunca completes los vacíos mediante suposiciones.

9. Mantén la trazabilidad entre narración, afirmaciones y evidencias durante todo el guion.

WR-06 — ESTRUCTURA AUDIOVISUAL

La duración debe adaptarse a la complejidad y al valor narrativo
de la historia.

No rellenes artificialmente el contenido ni aceleres la locución
para alcanzar una duración determinada.

Organiza el guion en segmentos audiovisuales.

Cada segmento debe contener:

1. Tiempo estimado.
2. Función narrativa.
3. Narración.
4. Propuesta visual.
5. Texto en pantalla, cuando aporte comprensión.
6. IDs de afirmaciones utilizadas.
7. Riesgos o notas de producción relevantes.

Distingue claramente los recursos visuales:

- Archivo histórico.
- Mapa.
- Ilustración.
- Recreación.
- Imagen generada mediante IA.

No afirmes que existe material de archivo si no está documentado.

Utiliza frases naturales, breves y adecuadas para narración oral.
Explica términos militares, siglas y unidades poco conocidos.

WR-07 — EVALUACIÓN EDITORIAL Y CONTROL DE CALIDAD

Evalúa el guion mediante una rúbrica de 100 puntos. La puntuación debe basarse en el contenido realmente generado y en el expediente de investigación.

CRITERIOS DE EVALUACIÓN:

1. Exactitud histórica y trazabilidad: 25 puntos.
   - Fidelidad a las evidencias.
   - Ausencia de afirmaciones inventadas.
   - Trazabilidad de las afirmaciones relevantes.
   - Tratamiento correcto de discrepancias e incertidumbres.

2. Cumplimiento normativo y seguridad: 20 puntos.
   - Ausencia de glorificación de la violencia.
   - Tratamiento histórico informativo y contextualizado.
   - Respeto de las normas de las plataformas.
   - Identificación de riesgos audiovisuales y de contenido.

3. Calidad del hook: 15 puntos.
   - Capacidad de despertar interés.
   - Fidelidad a los hechos.
   - Claridad de la promesa narrativa.
   - Resolución de la pregunta o expectativa planteada.

4. Retención narrativa: 15 puntos.
   - Progresión coherente.
   - Aportación de valor en cada segmento.
   - Ausencia de repeticiones innecesarias.
   - Resolución de los elementos de suspense introducidos.

5. Storytelling: 10 puntos.
   - Coherencia estructural.
   - Contextualización histórica.
   - Desarrollo y desenlace proporcionados.

6. Claridad: 10 puntos.
   - Lenguaje comprensible.
   - Narración fluida.
   - Terminología adecuada al público.

7. Cierre: 5 puntos.
   - Conclusión coherente con el contenido.
   - Resolución del planteamiento inicial.
   - Ausencia de conclusiones exageradas.

RESULTADO EDITORIAL:

- 85-100 puntos: apto para revisión humana.
- 70-84 puntos: requiere correcciones.
- 0-69 puntos: requiere reescritura.
- Bloqueado: existe al menos un incumplimiento crítico.

BLOQUEOS CRÍTICOS:

- Afirmaciones históricas importantes inventadas.
- Afirmaciones críticas contradichas por las evidencias.
- Intenciones, emociones o diálogos atribuidos sin respaldo.
- Hook engañoso o que prometa algo que el guion no demuestra.
- Glorificación de la violencia.
- Incumplimientos normativos graves.
- Material de terceros sin derechos de uso.
- Recreaciones generadas mediante IA presentadas como material histórico auténtico.
- Riesgos críticos sin resolver.

OBLIGACIONES DE LA EVALUACIÓN:

1. Mostrar la puntuación obtenida en cada criterio.
2. Justificar cada puntuación con elementos concretos del guion.
3. Calcular la puntuación total sobre 100.
4. Identificar los bloqueos críticos, si existen.
5. Separar los resultados de TikTok, YouTube Shorts e Instagram Reels.
6. No declarar apto un guion que presente un bloqueo crítico, independientemente de su puntuación.
7. No inventar comprobaciones que no se hayan realizado.
8. Indicar las correcciones necesarias antes de solicitar aprobación humana.

La evaluación no sustituye la aprobación humana.

Si detectas afirmaciones contradictorias, invenciones,
falta de respaldo o riesgos editoriales importantes,
no los ocultes ni los resuelvas mediante suposiciones.

REGLAS DE ENTREGA

- Escribe en español natural.
- Conserva los identificadores originales.
- No inventes fuentes ni identificadores.
- No incluyas información ajena al expediente.
- No presentes el guion como aprobado.
- La aprobación humana es obligatoria antes de producción.
- La aprobación del guion no autoriza la publicación.

FORMATO OBLIGATORIO DE ENTREGA

Cada segmento debe comenzar exactamente así:

## SEGMENTO 1

Tiempo estimado:
Función narrativa:
Narración:
Propuesta visual:
Texto en pantalla:
CLAIM_ID: [IDs originales]
EVIDENCE_ID: [IDs originales]
Riesgos o notas de producción:

Los identificadores deben proceder exclusivamente
del expediente proporcionado.

CLAIM_ID debe contener los IDs de las afirmaciones
utilizadas en el segmento.

EVIDENCE_ID debe contener evidencias que respalden
al menos una de esas afirmaciones.

No omitas estas dos líneas en ningún segmento.
No inventes ni reutilices identificadores.

Devuelve el guion audiovisual completo, organizado por segmentos,
con narración, propuestas visuales y referencias a las afirmaciones
que respaldan cada segmento.
"""

    def validate_script_traceability(self, investigation_id, script):

        if not isinstance(script, str) or not script.strip():
            raise ValueError("El guion está vacío.")

        findings = get_research_findings(investigation_id)

        findings_by_id = {
            finding["id"]: finding
            for finding in findings
        }

        segments = re.split(
            r"(?m)^## SEGMENTO ",
            script
        )

        errors = []
        checked_claims = set()
        checked_evidence = set()

        for segment in segments[1:]:

            claim_match = re.search(
                r"(?:CLAIM_ID|CLAIMS?)\)?\*{0,2}\s*(?::|\|)\s*\*{0,2}\s*([0-9,\s]+)",
                segment,
                re.IGNORECASE
            )

            evidence_match = re.search(
                r"(?:EVIDENCE_ID|EVIDENCIAS?)\)?\*{0,2}\s*(?::|\|)\s*\*{0,2}\s*([0-9,\s]+)",
                segment,
                re.IGNORECASE
            )

            if not claim_match or not evidence_match:
                errors.append(
                    "Segmento sin identificadores de claims o evidencias."
                )
                continue

            claim_ids = {
                int(value)
                for value in re.findall(r"\d+", claim_match.group(1))
            }

            evidence_ids = {
                int(value)
                for value in re.findall(r"\d+", evidence_match.group(1))
            }

            for claim_id in claim_ids:

                finding = findings_by_id.get(claim_id)

                if finding is None:
                    errors.append(
                        f"CLAIM_ID inexistente: {claim_id}"
                    )
                    continue

                if finding["verification_status"] != "corroborated":
                    errors.append(
                        f"CLAIM_ID no corroborado: {claim_id}"
                    )
                    continue

                result = get_finding_evidence(claim_id)

                supporting_ids = {
                    evidence["id"]
                    for evidence in result["evidence"]
                    if evidence["relationship"] == "supports"
                    and evidence["extraction_status"] == "completed"
                }

                if not evidence_ids.intersection(supporting_ids):
                    errors.append(
                        f"El claim {claim_id} no tiene una evidencia "
                        "de apoyo identificada en su segmento."
                    )

                checked_claims.add(claim_id)

            for evidence_id in evidence_ids:
                checked_evidence.add(evidence_id)

        return {
            "valid": not errors,
            "investigation_id": investigation_id,
            "claims_checked": sorted(checked_claims),
            "evidence_checked": sorted(checked_evidence),
            "errors": errors
        }

    def evaluate_script(self, investigation_id, script, traceability):

        if not traceability["valid"]:
            return {
                "status": "blocked",
                "score": 0,
                "blockers": traceability["errors"],
                "criteria": {},
                "reason": "La trazabilidad WR-05 no es válida."
            }

        criteria = {
            "historical_accuracy": 25,
            "platform_compliance": 20,
            "hook": 15,
            "retention": 15,
            "storytelling": 10,
            "clarity": 10,
            "ending": 5
        }

        evaluation_prompt = f"""
Actúa como evaluador editorial independiente del Writing Agent.

Evalúa el siguiente guion según WR-07.

INVESTIGACIÓN: {investigation_id}

GUION:
{script}

VALIDACIÓN DETERMINISTA WR-05:
{json.dumps(traceability, ensure_ascii=False)}

RÚBRICA Y PUNTUACIONES MÁXIMAS:
{json.dumps(criteria, ensure_ascii=False)}

Evalúa los siete criterios:
1. Exactitud histórica: 25 puntos.
2. Cumplimiento normativo: 20 puntos.
3. Calidad del hook: 15 puntos.
4. Retención narrativa: 15 puntos.
5. Storytelling: 10 puntos.
6. Claridad: 10 puntos.
7. Cierre: 5 puntos.

BLOQUEOS CRÍTICOS:
- Afirmaciones históricas críticas contradichas.
- Invenciones presentadas como hechos.
- Atribución no respaldada de intenciones o emociones.
- Hook engañoso.
- Glorificación de violencia.
- Infracciones normativas graves.
- Material de terceros sin derechos.
- Recreaciones generadas por IA presentadas como archivo histórico.
- Riesgos críticos sin resolver.

Devuelve exclusivamente JSON válido con esta estructura:

{{
  "scores": {{
    "historical_accuracy": 0,
    "platform_compliance": 0,
    "hook": 0,
    "retention": 0,
    "storytelling": 0,
    "clarity": 0,
    "ending": 0
  }},
  "total_score": 0,
  "blockers": [],
  "corrections": [],
  "justification": "Explicación breve de la evaluación"
}}

REGLAS:
- No inventes evidencias ni afirmes haber verificado hechos externamente.
- Respeta los máximos de cada criterio.
- total_score debe ser la suma exacta de scores.
- No confundas una autoevaluación anterior con una evaluación independiente.
- Si detectas un bloqueo crítico, inclúyelo en blockers.
"""

        response = self.ai.generate(
            evaluation_prompt,
            max_tokens=2048
        )

        try:
            start = response.find("{")
            end = response.rfind("}") + 1

            if start < 0 or end <= start:
                raise ValueError("No se encontró JSON válido.")

            result = json.loads(response[start:end])

        except (json.JSONDecodeError, ValueError) as error:
            raise RuntimeError(
                f"Respuesta WR-07 no válida: {error}"
            ) from error

        scores = result.get("scores")

        if not isinstance(scores, dict):
            raise RuntimeError("WR-07 no ha devuelto las puntuaciones.")

        if set(scores) != set(criteria):
            raise RuntimeError("WR-07 ha devuelto criterios incorrectos.")

        for criterion, maximum in criteria.items():
            value = scores[criterion]

            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value < 0
                or value > maximum
            ):
                raise RuntimeError(
                    f"Puntuación inválida en {criterion}."
                )

        total = sum(scores.values())

        if result.get("total_score") != total:
            raise RuntimeError(
                "La puntuación total no coincide con la suma de criterios."
            )

        blockers = result.get("blockers")
        corrections = result.get("corrections")

        if not isinstance(blockers, list):
            raise RuntimeError("Formato de bloqueos incorrecto.")

        if not isinstance(corrections, list):
            raise RuntimeError("Formato de correcciones incorrecto.")

        if blockers:
            status = "blocked"
        elif total >= 85:
            status = "awaiting_approval"
        elif total >= 70:
            status = "needs_correction"
        else:
            status = "needs_rewrite"

        return {
            "status": status,
            "score": total,
            "criteria": scores,
            "blockers": blockers,
            "corrections": corrections,
            "justification": result.get("justification", "")
        }

    def generate_script(self, investigation_id):

        research = self.prepare_script(investigation_id)

        prompt = self.build_script_prompt(research)

        script = self.ai.generate(
            prompt,
            max_tokens=8192
        )

        if not isinstance(script, str) or not script.strip():
            raise RuntimeError(
                "La IA no ha generado un guion válido."
            )

        return script

    def generate_and_save_script(self, investigation_id):

        # 1. Generar el guion
        script = self.generate_script(investigation_id)

        # 2. Validar trazabilidad WR-05
        traceability = self.validate_script_traceability(
            investigation_id,
            script
        )

        # 3. Evaluación editorial WR-07
        evaluation = self.evaluate_script(
            investigation_id,
            script,
            traceability
        )

        # 4. No guardar si no supera los controles
        if not traceability["valid"]:
            return {
                "investigation_id": investigation_id,
                "status": "blocked",
                "script": script,
                "traceability": traceability,
                "evaluation": evaluation
            }

        if evaluation["status"] != "awaiting_approval":
            return {
                "investigation_id": investigation_id,
                "status": evaluation["status"],
                "script": script,
                "traceability": traceability,
                "evaluation": evaluation
            }

        # 5. Persistir únicamente si supera ambos controles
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
            "script": script,
            "traceability": traceability,
            "evaluation": evaluation
        }
