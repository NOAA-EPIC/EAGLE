#load configs

from pathlib import Path
import yaml

CONFIG_FILE = Path(__file__).parent / "case_config.yaml"

with open(CONFIG_FILE, "r") as f:
    CONFIG = yaml.safe_load(f)
