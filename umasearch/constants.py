from iro import Iro, FGColor

OWNER = "mee1080"
REPO = "umaishow"
BRANCH = "main"
FILE_PATH = "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt"
APP_NAME = "UmaSearch"

TAG_OK = Iro([FGColor.GREEN, "[OK] "], collect_styles_first=False).str
TAG_CAUTION = Iro([FGColor.YELLOW, "[CAUTION] "], collect_styles_first=False).str
TAG_ERROR = Iro([FGColor.RED, "[ERROR] "], collect_styles_first=False).str
TAG_INFO = Iro([FGColor.BLUE, "[INFO] "], collect_styles_first=False).str
