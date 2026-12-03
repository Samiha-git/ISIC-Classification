"""Central configuration."""
import os
from pathlib import Path

APP_NAME = "ISIC Intelligence Engine"
APP_SUBTITLE = "Economic Activity Classification & Data Harmonization"
APP_VERSION = "0.9.8"
IS_HOSTED = os.environ.get("ISIC_DEPLOYMENT_MODE", "local").strip().lower() in {"hosted", "render", "cloud"}
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("ISIC_DATA_DIR", BASE_DIR / "data")).expanduser()  # set ISIC_DATA_DIR to keep data across upgrades
REFERENCE_DIR = DATA_DIR / "references"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "isic_engine.db"
SUPPORTED_REVISIONS = ["Rev.5", "Rev.4"]  # Rev.5 default
DEFAULT_REVISION = "Rev.5"
ALLOWED_EXTENSIONS = {".csv", ".txt", ".xlsx", ".xls"}
UNSD_URLS = [
    "https://unstats.un.org/unsd/classifications/Econ",
    "https://unstats.un.org/unsd/classifications/Family",
]
COLORS = {
    "navy": "#15365B", "blue": "#1769AA", "blue2": "#258CCB",
    "turquoise": "#10B7B0", "turq_light": "#E7F7F6", "orange": "#F59A23",
    "bg": "#F2F7FC", "white": "#FFFFFF", "text": "#172C4D", "muted": "#64748B",
}
# Optional local semantic model (a folder saved with SentenceTransformer.save(); never downloaded at runtime)
SEMANTIC_MODEL_DIR = DATA_DIR / "models" / "multilingual-sentence-model"
