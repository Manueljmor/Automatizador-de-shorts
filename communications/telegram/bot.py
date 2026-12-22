import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from communications.telegram.config import load_telegram_config
from orchestrator.core import (
    approve_research,
    approve_script,
    generate_script,
    generate_topic_proposals,
    run_research,
)

def is_authorized(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    user = update.effective_user

    if user is None:
        return False

    allowed_user_id = context.application.bot_data["allowed_user_id"]
    return user.id == allowed_user_id

def split_telegram_text(text: str, limit: int = 3500) -> list[str]:
    """Divide un texto largo en mensajes compatibles con Telegram."""

    chunks = []

    while len(text) > limit:
        split_at = text.rfind("\n", 0, limit)

        if split_at < limit // 2:
            split_at = text.rfind(" ", 0, limit)

        if split_at <= 0:
            split_at = limit

        chunks.append(text[:split_at].strip())
        text = text[split_at:].strip()

    if text:
        chunks.append(text)

    return chunks

async def start_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not is_authorized(update, context):
        if update.effective_message:
            await update.effective_message.reply_text(
                "Acceso no autorizado."
            )
        return

    keyboard = [[
        InlineKeyboardButton(
            "Elegir tema",
            callback_data="choose_topic",
        )
    ]]

    await update.effective_message.reply_text(
        "Bienvenido al automatizador de Historia militar.\n\n"
        "Selecciona una opción para continuar.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def choose_topic_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not is_authorized(update, context):
        await query.answer("Acceso no autorizado.", show_alert=True)
        return

    await query.answer()
    await query.message.reply_text(
        "Generando tres propuestas de historia militar. "
        "Esto puede tardar unos instantes..."
    )

    try:
        proposals = await asyncio.to_thread(generate_topic_proposals)
    except Exception:
        await query.message.reply_text(
            "No se pudieron generar las propuestas. "
            "Revisa los registros del servidor."
        )
        return

    context.user_data["topic_proposals"] = proposals

    keyboard = []

    for proposal in proposals:
        keyboard.append([
            InlineKeyboardButton(
                proposal["title"][:60],
                callback_data=f"select_topic:{proposal['id']}",
            )
        ])

    await query.message.reply_text(
        "Estas son las tres propuestas disponibles:\n\n"
        + "\n\n".join(
            f"{p['id']}. {p['title']}\n"
            f"{p['description']}\n"
            f"Periodo: {p['historical_period']}\n"
            f"Enfoque: {p['focus']}"
            for p in proposals
        )
        + "\n\nSelecciona el tema que quieres investigar:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def select_topic_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not is_authorized(update, context):
        await query.answer("Acceso no autorizado.", show_alert=True)
        return

    if context.user_data.get("research_started"):
        await query.answer(
            "Ya se ha iniciado una investigación para esta selección.",
            show_alert=True,
        )
        return

    try:
        proposal_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Selección inválida.", show_alert=True)
        return

    proposals = context.user_data.get("topic_proposals", [])

    selected = next(
        (
            proposal for proposal in proposals
            if proposal["id"] == proposal_id
        ),
        None,
    )

    if selected is None:
        await query.answer(
            "La propuesta ya no está disponible. Genera otras tres.",
            show_alert=True,
        )
        return

    context.user_data["selected_topic"] = selected
    context.user_data["research_started"] = True

    await query.answer("Investigación iniciada.")

    await query.message.reply_text(
        f"Has seleccionado:\n\n{selected['title']}\n\n"
        "Iniciando investigación documental. "
        "Este proceso puede tardar varios minutos."
    )

    try:
        result = await asyncio.to_thread(
            run_research,
            topic=selected["title"],
            channel="historia",
        )

    except Exception as error:
        context.user_data["research_started"] = False

        print(
            f"ERROR EN INVESTIGACIÓN: "
            f"{type(error).__name__}: {error}"
        )

        await query.message.reply_text(
            "No se pudo completar la investigación. "
            "Revisa los registros del servidor. "
            "Puedes volver a intentarlo."
        )
        return

    investigation_id = result["investigation_id"]
    summary_data = result.get("summary", {})
    summary = (
        summary_data.get("content", "Sin resumen disponible.")
        if isinstance(summary_data, dict)
        else str(summary_data)
    )
    verification = result.get("verification", {})
    findings = verification.get("findings", [])
    context.user_data["pending_investigation_id"] = investigation_id
    context.user_data["research_decision"] = "pending"

    await query.message.reply_text(
        f"INVESTIGACIÓN COMPLETADA\n\n"
        f"ID: {investigation_id}\n"
        f"Tema: {selected['title']}\n\n"
        "RESUMEN DOCUMENTAL:"
    )

    for index, chunk in enumerate(split_telegram_text(summary), start=1):
        await query.message.reply_text(
            f"Resumen ({index}):\n\n{chunk}"
        )

    keyboard = [
        [
            InlineKeyboardButton(
                "Aprobar investigación",
                callback_data=f"approve_research:{investigation_id}",
            ),
            InlineKeyboardButton(
                "Rechazar investigación",
                callback_data=f"reject_research:{investigation_id}",
            ),
        ]
    ]

    await query.message.reply_text(
        f"VERIFICACIÓN:\n"
        f"Hallazgos procesados: {len(findings)}\n\n"
        "Estado: PENDIENTE DE APROBACIÓN HUMANA.\n"
        "No se ha generado el guion.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def approve_research_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not is_authorized(update, context):
        await query.answer("Acceso no autorizado.", show_alert=True)
        return

    try:
        investigation_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Identificador inválido.", show_alert=True)
        return

    if (
        context.user_data.get("pending_investigation_id")
        != investigation_id
        or context.user_data.get("research_decision") != "pending"
    ):
        await query.answer(
            "Esta investigación ya no está pendiente.",
            show_alert=True,
        )
        return

    context.user_data["research_decision"] = "processing"
    await query.answer("Procesando aprobación...")

    try:
        result = await asyncio.to_thread(
            approve_research,
            investigation_id,
        )
    except Exception as error:
        context.user_data["research_decision"] = "pending"
        print(
            f"ERROR APROBANDO INVESTIGACIÓN: "
            f"{type(error).__name__}: {error}"
        )
        await query.message.reply_text(
            "No se pudo aprobar la investigación. "
            "Puedes volver a intentarlo."
        )
        return

        context.user_data["research_decision"] = "approved"
    await query.edit_message_reply_markup(reply_markup=None)

    await query.message.reply_text(
        f"INVESTIGACIÓN {investigation_id} APROBADA.\n\n"
        "Iniciando generación del guion con el WritingAgent..."
    )

    context.user_data["script_generation"] = "processing"

    try:
        script_result = await asyncio.to_thread(
            generate_script,
            investigation_id,
        )
    except Exception as error:
        context.user_data["script_generation"] = "error"
        print(
            f"ERROR GENERANDO GUION: "
            f"{type(error).__name__}: {error}"
        )
        await query.message.reply_text(
            "No se pudo generar el guion. "
            "La investigación permanece aprobada. "
            "Revisa los registros del servidor."
        )
        return

    script_status = script_result.get("status")

    if script_status != "awaiting_approval":
        context.user_data["script_generation"] = script_status

        await query.message.reply_text(
            f"GENERACIÓN DEL GUION: {script_status.upper()}\n\n"
            f"Resultado WR-05: "
            f"{script_result.get('traceability', {}).get('valid')}\n"
            f"Resultado WR-07: "
            f"{script_result.get('evaluation', {}).get('status')}\n\n"
            "El guion no está disponible para aprobación."
        )
        return

    script = script_result["script"]
    context.user_data["script_generation"] = "awaiting_approval"
    context.user_data["pending_script_id"] = investigation_id

    await query.message.reply_text(
        f"GUION GENERADO\n"
        f"Investigación: {investigation_id}\n"
        f"Estado: PENDIENTE DE APROBACIÓN\n\n"
        "WR-05: Trazabilidad validada\n"
        "WR-07: Evaluación superada"
    )

    for index, chunk in enumerate(
        split_telegram_text(script),
        start=1,
    ):
        await query.message.reply_text(
            f"Guion ({index}):\n\n{chunk}"
        )

    keyboard = [
        [
            InlineKeyboardButton(
                "Aprobar guion",
                callback_data=f"approve_script:{investigation_id}",
            ),

        ]
    ]

    await query.message.reply_text(
        "Revisa el guion completo y selecciona cómo continuar:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def reject_research_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not is_authorized(update, context):
        await query.answer("Acceso no autorizado.", show_alert=True)
        return

    try:
        investigation_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Identificador inválido.", show_alert=True)
        return

    if (
        context.user_data.get("pending_investigation_id")
        != investigation_id
        or context.user_data.get("research_decision") != "pending"
    ):
        await query.answer(
            "Esta investigación ya no está pendiente.",
            show_alert=True,
        )
        return

    context.user_data["research_decision"] = "rejected"

    await query.answer("Investigación rechazada.")
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(
        f"INVESTIGACIÓN {investigation_id} RECHAZADA.\n\n"
        "El flujo se detiene. No se generará ningún guion."
    )

async def approve_script_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not is_authorized(update, context):
        await query.answer("Acceso no autorizado.", show_alert=True)
        return

    try:
        investigation_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Identificador inválido.", show_alert=True)
        return

    if (
        context.user_data.get("pending_script_id") != investigation_id
        or context.user_data.get("script_generation") != "awaiting_approval"
    ):
        await query.answer(
            "Este guion ya no está pendiente de aprobación.",
            show_alert=True,
        )
        return

    context.user_data["script_generation"] = "processing_approval"
    await query.answer("Procesando aprobación...")

    try:
        result = await asyncio.to_thread(
            approve_script,
            investigation_id,
        )
    except Exception as error:
        context.user_data["script_generation"] = "awaiting_approval"
        print(
            f"ERROR APROBANDO GUION: "
            f"{type(error).__name__}: {error}"
        )
        await query.message.reply_text(
            "No se pudo aprobar el guion. Puedes volver a intentarlo."
        )
        return

    context.user_data["script_generation"] = "approved"
    await query.edit_message_reply_markup(reply_markup=None)

    await query.message.reply_text(
        f"GUION {investigation_id} APROBADO.\n\n"
        "La aprobación humana ha quedado registrada. "
        "La producción audiovisual no se ha iniciado."
    )

def run_bot() -> None:
    config = load_telegram_config()

    application = (
        Application.builder()
        .token(config["token"])
        .build()
    )

    application.bot_data["allowed_user_id"] = config["allowed_user_id"]

    application.add_handler(CommandHandler("start", start_command))

    application.add_handler(
        CallbackQueryHandler(
            choose_topic_callback,
            pattern=r"^choose_topic$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_topic_callback,
            pattern=r"^select_topic:\d+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_research_callback,
            pattern=r"^approve_research:\d+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_research_callback,
            pattern=r"^reject_research:\d+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_script_callback,
            pattern=r"^approve_script:\d+$",
        )
    )

    print("Bot de Telegram iniciado.")
    application.run_polling()


if __name__ == "__main__":
    run_bot()
