# Quant Trading Intelligence - Configuration

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base directory - always relative to this project
BASE_DIR = Path(__file__).parent.parent.parent

# Database configuration
DATABASE_PATH = BASE_DIR / "data" / "database.db"
DATABASE_URL = str(DATABASE_PATH)

# Log directory
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

# Alpaca Market Data configuration
ALPACA_API_KEY_ID = os.getenv("ALPACA_API_KEY_ID", "")
ALPACA_API_SECRET_KEY = os.getenv("ALPACA_API_SECRET_KEY", "")
ALPACA_DATA_FEED = os.getenv("ALPACA_DATA_FEED", "iex")
ALPACA_WS_URL = os.getenv("ALPACA_WS_URL", "wss://stream.data.alpaca.markets/v2/iex")

# Request configuration
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "30"))
RETRY_COUNT = int(os.getenv("RETRY_COUNT", "3"))
RETRY_DELAY = float(os.getenv("RETRY_DELAY", "2"))

# Download configuration
DEFAULT_START_DATE = "2000-01-01"
DEFAULT_END_DATE = "2030-12-31"

# Instrument registry settings
INSTRUMENT_REGISTRY = BASE_DIR / "data" / "instruments.json"

# Ensure directories exist
LOG_DIR.mkdir(exist_ok=True)
(BASE_DIR / "data").mkdir(exist_ok=True)