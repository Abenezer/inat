from inat.config import Settings
from inat.deps import build_container

config = Settings()
container = build_container(config)
broker = container.broker