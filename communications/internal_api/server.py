import argparse
import grp
import json
import os
import socketserver
import threading
from pathlib import Path

from config.channels import CHANNELS
from database.sqlite.idempotency import (
    calculate_request_hash,
    complete_request,
    fail_request,
    initialize_idempotency,
    register_request,
)
from orchestrator.core import (
    approve_research,
    approve_script,
    generate_script,
    generate_topic_proposals,
    run_research,
)

MAX_REQUEST_BYTES = 16_384


def _positive_integer(value, field):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"'{field}' debe ser un entero positivo.")
    return value


def _required_text(value, field, max_length=500):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' debe ser un texto no vacío.")
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"'{field}' supera la longitud permitida.")
    return value


def dispatch_request(request):
    if not isinstance(request, dict):
        raise ValueError("La petición debe ser un objeto JSON.")

    operation = request.get("operation")
    if not isinstance(operation, str):
        raise ValueError("Falta la operación de la petición.")

    if operation == "health":
        return {"status": "ok"}

    if operation == "proposals":
        return {"proposals": generate_topic_proposals()}

    if operation == "research":
        topic = _required_text(request.get("topic"), "topic")
        channel = _required_text(request.get("channel"), "channel", 100)
        channel_config = CHANNELS.get(channel)

        if channel_config is None:
            raise ValueError("El canal solicitado no existe.")
        if not channel_config.get("enabled", False):
            raise ValueError("El canal solicitado está deshabilitado.")

        max_results = request.get("max_results", 5)
        if (
            isinstance(max_results, bool)
            or not isinstance(max_results, int)
            or not 1 <= max_results <= 5
        ):
            raise ValueError("'max_results' debe estar entre 1 y 5.")

        return run_research(
            topic=topic,
            channel=channel,
            max_results=max_results,
        )

    if operation == "approve_research":
        investigation_id = _positive_integer(
            request.get("investigation_id"), "investigation_id"
        )
        return approve_research(investigation_id)

    if operation == "generate_script":
        investigation_id = _positive_integer(
            request.get("investigation_id"), "investigation_id"
        )
        return generate_script(investigation_id)

    if operation == "approve_script":
        investigation_id = _positive_integer(
            request.get("investigation_id"), "investigation_id"
        )
        return approve_script(investigation_id)

    raise ValueError("Operación no autorizada o desconocida.")


def execute_idempotent_request(request):
    if not isinstance(request, dict):
        raise ValueError("La petición debe ser un objeto JSON.")

    if request.get("operation") == "health":
        return {"ok": True, "result": dispatch_request(request)}

    request_id = request.get("request_id")
    if (
        not isinstance(request_id, str)
        or not request_id.strip()
        or len(request_id) > 128
    ):
        raise ValueError(
            "'request_id' es obligatorio y debe tener entre 1 y 128 caracteres."
        )

    operation = request.get("operation")
    payload = {
        key: value
        for key, value in request.items()
        if key != "request_id"
    }
    request_hash = calculate_request_hash(payload)

    record = register_request(request_id, operation, request_hash)

    if not record["_created"]:
        if record["status"] == "completed":
            return {
                "ok": True,
                "result": json.loads(record["result"]),
                "replayed": True,
            }

        if record["status"] == "processing":
            return {
                "ok": False,
                "error": "La petición sigue en processing. Requiere revisión; no se repetirá automáticamente.",
                "request_status": "processing",
            }

        return {
            "ok": False,
            "error": "La petición anterior terminó en failed. Revise el caso y use un nuevo request_id si procede.",
            "request_status": "failed",
        }

    try:
        result = dispatch_request(request)

        if not complete_request(request_id, result):
            raise RuntimeError("No se pudo persistir el resultado.")

        return {
            "ok": True,
            "result": result,
            "replayed": False,
        }

    except Exception as exc:
        fail_request(request_id, str(exc))
        raise


class _RequestHandler(socketserver.StreamRequestHandler):
    def handle(self):
        raw_request = self.rfile.readline(MAX_REQUEST_BYTES + 1)

        if not raw_request:
            return

        if len(raw_request) > MAX_REQUEST_BYTES:
            self._send({
                "ok": False,
                "error": "La petición supera el tamaño máximo.",
            })
            return

        if not raw_request.endswith(b"\n"):
            self._send({
                "ok": False,
                "error": "La petición debe terminar con un salto de línea.",
            })
            return

        try:
            request = json.loads(raw_request.decode("utf-8"))
            response = execute_idempotent_request(request)

        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            response = {"ok": False, "error": str(exc)}

        except Exception:
            response = {
                "ok": False,
                "error": "Error interno al ejecutar la operación.",
            }

        self._send(response)

    def _send(self, payload):
        response = (
            json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            + b"\n"
        )
        self.wfile.write(response)
        self.wfile.flush()


class _UnixStreamServer(socketserver.UnixStreamServer):
    allow_reuse_address = False
    request_queue_size = 5


class InternalAPIServer:
    def __init__(self, socket_path="/run/automatizacion.sock"):
        self.socket_path = Path(socket_path)
        self.server = None
        self._server_lock = threading.Lock()
        self._serve_thread = None

    def start(self):
        with self._server_lock:
            if self.server is not None:
                raise RuntimeError("El servidor ya está iniciado.")

            if self.socket_path.exists():
                raise FileExistsError(f"Ya existe: {self.socket_path}")

            self.socket_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            initialize_idempotency()

            server = _UnixStreamServer(
                str(self.socket_path),
                _RequestHandler,
            )
            self.server = server

        try:
            ipc_gid = grp.getgrnam("automatizacion-ipc").gr_gid
            os.chown(self.socket_path, -1, ipc_gid)
            os.chmod(self.socket_path, 0o660)

            serve_thread = threading.Thread(
                target=server.serve_forever,
                name="automatizacion-ipc-server",
                daemon=False,
            )

            with self._server_lock:
                self._serve_thread = serve_thread

            serve_thread.start()
            serve_thread.join()

        finally:
            self.close()

    def close(self):
        with self._server_lock:
            server = self.server
            serve_thread = self._serve_thread

        if server is None:
            return

        if serve_thread is not None and serve_thread.is_alive():
            server.shutdown()
            serve_thread.join()

        with self._server_lock:
            if self.server is server:
                self.server = None
                self._serve_thread = None
                should_close = True
            else:
                should_close = False

        if should_close:
            server.server_close()

        try:
            if self.socket_path.is_socket():
                self.socket_path.unlink()
        except FileNotFoundError:
            pass


def main():
    parser = argparse.ArgumentParser(
        description="API interna del Automatizador mediante socket Unix."
    )
    parser.add_argument("--socket", default="/run/automatizacion.sock")
    args = parser.parse_args()

    api_server = InternalAPIServer(args.socket)
    print(f"API interna escuchando en {args.socket}")

    try:
        api_server.start()
    except KeyboardInterrupt:
        print("Deteniendo API interna.")
    finally:
        api_server.close()


if __name__ == "__main__":
    main()
