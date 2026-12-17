from dotenv import load_dotenv
import os
from openai import OpenAI

load_dotenv("/opt/automatizacion/.env")


class AIClient:

    def __init__(self):
        api_key = os.getenv("NVIDIA_API_KEY")

        if not api_key:
            raise ValueError("No se ha encontrado NVIDIA_API_KEY.")

        self.client = OpenAI(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=api_key
        )

        self.model = "nvidia/nemotron-3-ultra-550b-a55b"

    def generate(self, prompt, max_tokens=2048):

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=max_tokens,
            extra_body={
                "chat_template_kwargs": {
                    "enable_thinking": False
                }
            }
        )

        if not response.choices:
            raise RuntimeError(
                "NVIDIA ha devuelto una respuesta sin opciones."
            )

        choice = response.choices[0]

        if choice.finish_reason == "length":
            raise RuntimeError(
                f"NVIDIA ha truncado la respuesta. "
                f"Límite utilizado: {max_tokens} tokens."
            )

        content = choice.message.content

        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(
                "NVIDIA no ha devuelto contenido. "
                f"finish_reason={choice.finish_reason!r}"
            )

        return content
