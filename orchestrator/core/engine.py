class AutomationEngine:

    def __init__(self, channels, agents):
        self.channels = channels
        self.agents = agents
        self.running = False

    def start(self):
        if self.running:
            return

        self.running = True
        print("Motor de automatización iniciado.")

        for channel_id, channel in self.channels.items():
            status = "ACTIVO" if channel["enabled"] else "INACTIVO"
            print(f"Canal {channel['name']}: {status}")

        print(f"Agentes registrados: {len(self.agents)}")

    def stop(self):
        self.running = False
        print("Motor de automatización detenido.")
