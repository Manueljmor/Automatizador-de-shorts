"""
Motor central de automatización de canales.
"""

from orchestrator.core import start

APP_NAME = "Automatizacion"
VERSION = "0.1.0"


def main():
    print(f"Iniciando {APP_NAME} v{VERSION}")
    start()


if __name__ == "__main__":
    main()
