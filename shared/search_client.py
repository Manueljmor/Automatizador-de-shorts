import os
from dotenv import load_dotenv
from tavily import TavilyClient


load_dotenv("/opt/automatizacion/.env")


class SearchClient:

    def __init__(self):
        api_key = os.getenv("TAVILY_API_KEY")

        if not api_key:
            raise ValueError("No se ha encontrado TAVILY_API_KEY.")

        self.client = TavilyClient(api_key=api_key)

    def search(self, query, max_results=5):

        if not query or not query.strip():
            raise ValueError("La consulta de búsqueda está vacía.")

        response = self.client.search(
            query=query,
            search_depth="basic",
            max_results=max_results
        )

        return response.get("results", [])

    def extract(self, urls):

        if not urls:
            raise ValueError("No se han proporcionado URL.")

        response = self.client.extract(
            urls=urls,
            extract_depth="advanced",
            format="markdown",
            include_images=False
        )

        return {
            "results": response.get("results", []),
            "failed_results": response.get("failed_results", [])
        }
