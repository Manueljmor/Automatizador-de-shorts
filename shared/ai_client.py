from collections import deque
import logging
import os
import threading
import time

from dotenv import load_dotenv
from openai import OpenAI, APIError


load_dotenv("/opt/automatizacion/.env")

logger = logging.getLogger(__name__)


class AIClient:
    """Cliente NVIDIA NIM con failover entre modelos."""

    MODELS = (
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "qwen/qwen4-35b-a3b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    )

    # Limitador compartido por todas las instancias del proceso.
    _rate_lock = threading.Lock()
    _request_times = deque()
    _last_request = 0.0

    MAX_REQUESTS = 30
    WINDOW_SECONDS = 60
    MIN_INTERVAL = 2

    REQUEST_TIMEOUT = 120.0

    def __init__(self):
        api_key = os.getenv("NVIDIA_API_KEY")

        if not api_key:
            raise ValueError("No se ha encontrado NVIDIA_API_KEY.")

        self.client = OpenAI(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=api_key,
            timeout=self.REQUEST_TIMEOUT,
            max_retries=0,
        )

        # Se conserva para compatibilidad con código existente.
        self.model = self.MODELS[0]

        # Modelo que respondió en la última llamada correcta.
        self.last_model = None

    @classmethod
    def _wait_for_slot(cls):
        """Reserva un turno respetando los límites de solicitudes."""

        while True:
            with cls._rate_lock:
                now = time.monotonic()

                while (
                    cls._request_times
                    and now - cls._request_times[0] >= cls.WINDOW_SECONDS
                ):
                    cls._request_times.popleft()

                wait_window = 0.0

                if len(cls._request_times) >= cls.MAX_REQUESTS:
                    wait_window = (
                        cls._request_times[0]
                        + cls.WINDOW_SECONDS
                        - now
                    )

                wait_interval = (
                    cls._last_request
                    + cls.MIN_INTERVAL
                    - now
                )

                wait_time = max(wait_window, wait_interval)

                if wait_time <= 0:
                    cls._request_times.append(now)
                    cls._last_request = now
                    return

            # Dormir fuera del bloqueo para no bloquear otros hilos.
            time.sleep(wait_time)

    def _generate_with_model(self, model, prompt, max_tokens):
        """Realiza una petición individual a un modelo."""

        self._wait_for_slot()

        response = self.client.chat.completions.create(
            model=model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=max_tokens,
            extra_body={
                "chat_template_kwargs": {
                    "enable_thinking": False
                }
            },
        )

        if not response.choices:
            raise RuntimeError("Respuesta sin opciones.")

        choice = response.choices[0]

        if choice.finish_reason == "content_filter":
            raise RuntimeError(
                "La respuesta ha sido bloqueada por el filtro de contenido."
            )

        if choice.finish_reason == "length":
            raise RuntimeError(
                f"Respuesta truncada al alcanzar {max_tokens} tokens."
            )

        content = choice.message.content

        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                f"Respuesta vacía. finish_reason={choice.finish_reason!r}"
            )

        return content

    def generate(self, prompt, max_tokens=2048):
        """
        Genera texto probando los modelos en el orden configurado.

        Mantiene la interfaz utilizada por los agentes:
        generate(prompt, max_tokens=2048) -> str
        """

        failures = []
        self.last_model = None

        for model in self.MODELS:
            try:
                content = self._generate_with_model(
                    model=model,
                    prompt=prompt,
                    max_tokens=max_tokens,
                )

                self.last_model = model

                logger.info(
                    "Generación completada correctamente con %s",
                    model,
                )

                return content

            except (APIError, RuntimeError) as error:
                message = str(error).replace("\n", " ")[:300]

                failures.append(f"{model}: {message}")

                logger.warning(
                    "Fallo en modelo %s: %s",
                    model,
                    message,
                )

        details = "\n".join(failures)

        raise RuntimeError(
            "Ningún modelo NVIDIA NIM pudo completar la generación.\n"
            f"Fallos registrados:\n{details}"
        )
