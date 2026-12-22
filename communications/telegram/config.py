import os

from dotenv import load_dotenv


ENV_FILE = "/opt/automatizacion/.env"


def load_telegram_config() -> dict[str, str | int]:
    load_dotenv(ENV_FILE)

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    raw_user_id = os.getenv("TELEGRAM_ALLOWED_USER_ID", "").strip()

    if not token:
        raise RuntimeError("Falta TELEGRAM_BOT_TOKEN en .env")

    if not raw_user_id:
        raise RuntimeError("Falta TELEGRAM_ALLOWED_USER_ID en .env")

    try:
        allowed_user_id = int(raw_user_id)
    except ValueError as exc:
        raise RuntimeError(
            "TELEGRAM_ALLOWED_USER_ID debe ser un entero."
        ) from exc

    return {
        "token": token,
        "allowed_user_id": allowed_user_id,
    }
