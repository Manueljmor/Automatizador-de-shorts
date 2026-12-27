import re
import html
import asyncio
import sys
from telegram.constants import ParseMode
from pathlib import Path

sys.path.insert(0, str(Path("/opt")))

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from asistente.config.settings import load_settings
from asistente.ai.client import AIClient
from asistente.core.assistant import Assistant
from asistente.database.repository import MemoryRepository
from asistente.memory.manager import MemoryManager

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

def markdown_to_telegram_html(text: str) -> str:
    """Convierte Markdown básico a HTML compatible con Telegram."""

    # Recuperar marcadores Markdown escapados.
    text = re.sub(r"\\([\\*_`])", r"\1", text)

    placeholders = {}

    def protect(value: str) -> str:
        key = f"MARKDOWNPLACEHOLDER{len(placeholders)}END"
        placeholders[key] = value
        return key

    # Bloques de código.
    def replace_code_block(match):
        code = html.escape(match.group(1).strip("\n"))
        return protect(f"<pre>{code}</pre>")

    text = re.sub(
        r"```(?:[a-zA-Z0-9_+-]+)?\s*\n(.*?)```",
        replace_code_block,
        text,
        flags=re.DOTALL,
    )

    # Código en línea.
    def replace_inline_code(match):
        code = html.escape(match.group(1))
        return protect(f"<code>{code}</code>")

    text = re.sub(r"`([^`\n]+)`", replace_inline_code, text)

    # Escapar HTML para evitar etiquetas inválidas.
    text = html.escape(text)

    # Encabezados Markdown.
    text = re.sub(
        r"(?m)^#{1,6}\s+(.+)$",
        r"<b>\1</b>",
        text,
    )

    # Negrita.
    text = re.sub(
        r"\*\*(.+?)\*\*",
        r"<b>\1</b>",
        text,
    )

    # Cursiva.
    text = re.sub(
        r"(?<!\*)\*([^*\n]+?)\*(?!\*)",
        r"<i>\1</i>",
        text,
    )

    text = re.sub(
        r"(?<!_)_([^_\n]+?)_(?!_)",
        r"<i>\1</i>",
        text,
    )

    # Viñetas.
    text = re.sub(
        r"(?m)^[ \t]*[-+*][ \t]+",
        "• ",
        text,
    )

    # Recuperar código protegido.
    for key, value in placeholders.items():
        text = text.replace(key, value)

    return text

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

async def assistant_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not is_authorized(update, context):
        await update.effective_message.reply_text(
            "Acceso no autorizado."
        )
        return

    assistant = context.application.bot_data["assistant"]

    context.user_data["assistant_mode"] = True
    context.user_data["assistant_session_id"] = assistant.default_session_id

    await update.effective_message.reply_text(
        "Asistente personal activado.\n\n"
        "Puedes escribirme directamente. "
        "Utiliza /shorts para volver al Automatizador."
    )


async def new_conversation_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not is_authorized(update, context):
        await update.effective_message.reply_text(
            "Acceso no autorizado."
        )
        return

    assistant = context.application.bot_data["assistant"]

    session_id = assistant.create_session()

    context.user_data["assistant_session_id"] = session_id
    context.user_data["assistant_mode"] = True

    await update.effective_message.reply_text(
        "Conversación reiniciada correctamente.\n"
        "Puedes empezar a hablar conmigo desde cero."
    )

async def shorts_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not is_authorized(update, context):
        await update.effective_message.reply_text(
            "Acceso no autorizado."
        )
        return

    context.user_data["assistant_mode"] = False
    await start_command(update, context)


async def assistant_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not is_authorized(update, context):
        return

    if not context.user_data.get("assistant_mode"):
        return

    message = update.effective_message

    if message is None or not message.text:
        return

    assistant = context.application.bot_data["assistant"]
    session_id = context.user_data.get("assistant_session_id")

    if not session_id:
        await message.reply_text(
            "No se ha encontrado tu sesión. "
            "Utiliza /asistente para iniciar una nueva."
        )
        return

    await message.chat.send_action("typing")

    try:
        response = await asyncio.to_thread(
            assistant.respond,
            message.text,
            session_id,
        )
    except Exception as error:
        print(
            "ERROR ASISTENTE TELEGRAM: "
            f"{type(error).__name__}: {error}"
        )
        await message.reply_text(
            "No he podido generar una respuesta. "
            "Inténtalo de nuevo."
        )
        return

    for chunk in split_telegram_text(response):
        formatted_chunk = markdown_to_telegram_html(chunk)

        await message.reply_text(
            formatted_chunk,
            parse_mode=ParseMode.HTML,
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

    assistant_settings = load_settings()
    ai_client = AIClient(assistant_settings)
    memory_repository = MemoryRepository(assistant_settings.database_path)
    memory_manager = MemoryManager(memory_repository)
    assistant = Assistant(
        ai_client,
        memory_manager,
        session_repository=memory_repository,
    )

    application = (
        Application.builder()
        .token(config["token"])
        .build()
    )

    application.bot_data["allowed_user_id"] = config["allowed_user_id"]

    application.bot_data["assistant"] = assistant

    application.add_handler(
    CommandHandler("nueva", new_conversation_command)
    )
    application.add_handler(
    CommandHandler("asistente", assistant_command)
    )

    application.add_handler(
    CommandHandler("shorts", shorts_command)
    )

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

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            assistant_message,
        )
    )

    print("Bot de Telegram iniciado.")

    try:
        application.run_polling()
    finally:
        ai_client.close()

if __name__ == "__main__":
    run_bot()
