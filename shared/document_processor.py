from tokenizers import Tokenizer
from database.sqlite.repository import save_document_chunk

TOKENIZER_PATH = (
    "/root/.cache/huggingface/hub/"
    "models--nvidia--NVIDIA-Nemotron-3-Ultra-550B-A55B-BF16/"
    "snapshots/77df655d5e9f8362164ed14dd8b48f8bce657498/"
    "tokenizer.json"
)


class DocumentProcessor:

    def __init__(self, max_chunk_tokens=3000):

        if max_chunk_tokens < 100:
            raise ValueError(
                "El tamaño mínimo es de 100 tokens."
            )

        self.max_chunk_tokens = max_chunk_tokens
        self.tokenizer = Tokenizer.from_file(TOKENIZER_PATH)

    def count_tokens(self, text):

        if not isinstance(text, str):
            raise ValueError("El texto debe ser una cadena.")

        return len(self.tokenizer.encode(text).ids)

    def split_document(self, content):

        if not isinstance(content, str) or not content:
            raise ValueError("El documento está vacío.")

        chunks = []
        current_chunk = ""

        lines = content.splitlines(keepends=True)

        for line in lines:

            candidate = current_chunk + line

            if self.count_tokens(candidate) <= self.max_chunk_tokens:
                current_chunk = candidate
                continue

            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            remaining = line

            while remaining:

                if self.count_tokens(remaining) <= self.max_chunk_tokens:
                    current_chunk = remaining
                    break

                low = 1
                high = len(remaining)
                best = 0

                while low <= high:

                    middle = (low + high) // 2
                    part = remaining[:middle]

                    if self.count_tokens(part) <= self.max_chunk_tokens:
                        best = middle
                        low = middle + 1
                    else:
                        high = middle - 1

                if best == 0:
                    raise ValueError(
                        "No se puede dividir el documento correctamente."
                    )

                chunks.append(remaining[:best])
                remaining = remaining[best:]

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    def save_document_chunks(self, source_id, content):

        if not source_id:
            raise ValueError("El identificador de la fuente es obligatorio.")

        chunks = self.split_document(content)

        saved_ids = []

        for index, chunk in enumerate(chunks):

            chunk_id = save_document_chunk(
                source_id=source_id,
                chunk_index=index,
                content=chunk,
                processing_status="pending"
            )

            saved_ids.append(chunk_id)

        return saved_ids
