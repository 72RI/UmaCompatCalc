from pathlib import Path as P
from requests import get
from iro import Iro, FGColor

from umasearch.constants import OWNER, REPO, BRANCH, FILE_PATH, TAG_ERROR
from umasearch.config import check_rate_limit, record_update_timestamp

def update_file(local_file: P, sha_file: P, force: bool = False) -> bool:
    if not force and check_rate_limit():
        print(f"{Iro(FGColor.BRIGHT_MAGENTA, 'スキップ')} : {Iro(FGColor.BRIGHT_CYAN, '前回チェックから3分経過していないため')}")
        return False
    try:
        url = f"https://api.github.com/repos/{OWNER}/{REPO}/commits"
        params = {"path": FILE_PATH, "per_page": 1, "sha": BRANCH}
        r = get(url, params=params)
        r.raise_for_status()
        record_update_timestamp()
        latest_sha = r.json()[0]["sha"]
        local_sha = sha_file.read_text().strip() if sha_file.exists() else None
        if local_sha != latest_sha:
            print(f"{Iro(FGColor.BRIGHT_YELLOW, '更新あり → ダウンロードします')}")
            raw_url = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/{FILE_PATH}"
            data = get(raw_url).text
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_text(data, encoding="utf-8")
            sha_file.write_text(latest_sha)
            return True
        else:
            print(f"{Iro(FGColor.BRIGHT_CYAN, '更新なし')}")
            return False
    except Exception as e:
        print(f"{TAG_ERROR} 更新チェック中にエラーが発生しました: {e}")
        return False
