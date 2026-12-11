import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# ================================ RUST REQUEST CONSTS =======================

url = "https://companion-rust.facepunch.com/api/syncData"
token = os.environ["RUSTPLUS_AUTH_TOKEN"]
map_token = os.environ["RUST_MAP_TOKEN"]
rustBearer = os.environ["RUST_BEARER"]


# ===================== FILE DOWNLOAD PROPERTIES =======================

_HEADER_SETS = [
    {"User-Agent": "UnityPlayer/2022.3.62f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"},
    {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
     "Accept": "*/*"},
    {"User-Agent": "Rust/Client"},
]

BASE_DIR = PROJECT_ROOT / "maps"
MAPS_DIR = BASE_DIR / "maps"
ORE_DIR = BASE_DIR / "ore_nodes"
INDEX_FILE = PROJECT_ROOT / "cache" / "index.json"
QUERY_PORT_CACHE = {}

SERVER_PREFIXES = {
    "Reddit.com/r/PLayRust": "RedditMaps",
    "Rusticated.com": "RusticatedGeneratedMaps",
    "Rustopia.gg": "RustopiaMapping",
    "Rusty Moose": "MooseMaps",
    "Rustafied.com": "RustafiedCustomMap", 
}


# ========================== MAP PROPERTIES =======================

SIGMA = 0.025
MIN_Q = 0.55
FILL_ALPHA = 0.55
JUNGLE_SIGMA = 0.012
BRIGHT = [0.35, 0.50, 0.70, 0.85, 1.00]
FOREST_W = {"stone": 0.50, "sulfur": 0.25, "metal": 0.25}
OTHER_W = {"stone": 1 / 3, "sulfur": 1 / 3, "metal": 1 / 3}

ICON_DIRS = [
    PROJECT_ROOT / "images" / "icons",
    PROJECT_ROOT / "rust" / "images" / "icons",
]

LEVELS = 5
BAND_EDGES = [0.15, 0.32, 0.50, 0.70, 0.88]
BAND_ALPHA = [0.10, 0.20, 0.40, 0.60, 0.80]

ORES = {
    "stone":  {"title": "КАМЕНЬ", "color": (150, 150, 155)},
    "sulfur": {"title": "СЕРА",   "color": (40, 140, 60)},
    "metal":  {"title": "ЖЕЛЕЗО", "color": (175, 105, 50)},
    "hqm":    {"title": "МВК",    "color": (235, 240, 245)},
}

FONT_BOLD = ["arialbd.ttf", "DejaVuSans-Bold.ttf"]
FONT_REG = ["arial.ttf", "DejaVuSans.ttf"]


# ======================== IMAGE DECORATION PROPERTIES =======================

BG = (17, 19, 24)
TEXT = (236, 238, 242)
MUTED = (140, 146, 158)
LINE = (60, 66, 78)

REG = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "DejaVuSans.ttf"]
BOLD = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "DejaVuSans-Bold.ttf"]


# ============================ OUTPUT PROPERTIES =======================

OUT_DIR = PROJECT_ROOT / "output"
URL_CACHE = PROJECT_ROOT / "url_cache.json"
FLIP_Y = False
RESULT_CACHE = PROJECT_ROOT / "cache" / "results.json"
RESULT_TTL = 6 * 3600   # 6 часов