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

    def generate(self, prompt):

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=2048
        )

        return response.choices[0].message.content
