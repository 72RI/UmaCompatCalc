"""Constants and environment flags for UmaSearch."""

from pathlib import Path as P
import sys

CURRENT_EXE_NAME = P(sys.argv[0]).name.lower()
_KEYWORDS = ("reset", "delete", "offline")
_found_keywords = [kw for kw in _KEYWORDS if kw in CURRENT_EXE_NAME]
if len(_found_keywords) > 1:
    IS_RESET = False
    IS_DELETE = False
    IS_OFFLINE = False
else:
    IS_RESET = "reset" in _found_keywords
    IS_DELETE = "delete" in _found_keywords
    IS_OFFLINE = "offline" in _found_keywords

OWNER = "mee1080"
REPO = "umaishow"
BRANCH = "main"
FILE_PATH = "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt"
APP_NAME = "UmaSearch"
