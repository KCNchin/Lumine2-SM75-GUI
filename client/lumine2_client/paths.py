"""Locate editable checkout settings and packaged game prompts."""
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = PACKAGE_ROOT.parent
# Frozen (PyInstaller) builds keep writable settings next to the executable and
# read bundled prompts from the unpacked data directory.
if getattr(sys, "frozen", False):
    CLIENT_ROOT = Path(sys.executable).resolve().parent
    PROMPT_ROOT = Path(getattr(sys, "_MEIPASS", CLIENT_ROOT)) / "prompts"
else:
    # Editable installs use the checkout's configuration even from another cwd.
    # A wheel installation reads user configuration from the working directory.
    CLIENT_ROOT = SOURCE_ROOT if (SOURCE_ROOT / "pyproject.toml").is_file() else Path.cwd()
    PROMPT_ROOT = SOURCE_ROOT / "prompts"
    if not PROMPT_ROOT.is_dir():
        PROMPT_ROOT = PACKAGE_ROOT / "prompts"
CONFIG_PATH = CLIENT_ROOT / "config.json"
