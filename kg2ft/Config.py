import os
from pathlib import Path

# Derived from the location of this file, so the project can live anywhere and be run from any working directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = PROJECT_ROOT / "img"
OUT_DIR = PROJECT_ROOT / "out"

# Override these with environment variables (see .env.example).
ENDPOINT = os.environ.get("KG2FT_ENDPOINT", "http://localhost:7200/repositories/trash")
ONTOLOGY_PREFIX = os.environ.get("KG2FT_ONTOLOGY_PREFIX", "http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/trash/")
