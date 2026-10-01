"""Data persistence, local caching, and GitHub update synchronization."""

import os
import json
import time
from pathlib import Path as P
import urllib.request
import urllib.parse

from typing import List, Dict, Set, Optional

from core.constants import (
    APP_NAME, OWNER, REPO, BRANCH, FILE_PATH, IS_OFFLINE
)
from core.searcher import parse_chara_data

def get_data_dir() -> P:
    """get_data_dir function"""
    return P(os.environ.get("LOCALAPPDATA", P.home())) / APP_NAME

def _get_settings_file() -> P:
    """_get_settings_file function"""
    return get_data_dir() / "settings.json"

def _get_cache_file() -> P:
    """_get_cache_file function"""
    return get_data_dir() / "matrix_cache.bin"

def load_settings() -> dict:
    """load_settings function"""
    f = _get_settings_file()
    if not f.exists():
        return {}
    try:
        with open(f, 'r', encoding="utf-8") as fp:
            return json.load(fp)
    except Exception: # pylint: disable=broad-exception-caught
        return {}

def _load_history() -> list:
    """_load_history function"""
    settings = load_settings()
    return settings.get("update_history", [])

def save_settings(data: dict):
    """save_settings function"""
    f = _get_settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    current_settings = load_settings()
    current_settings.update(data)
    with open(f, 'w', encoding="utf-8") as fp:
        json.dump(current_settings, fp, indent=2)

def _save_history(hist: list):
    """_save_history function"""
    save_settings({"update_history": hist})

def _is_rate_limited() -> bool:
    """_is_rate_limited function"""
    hist = _load_history()
    if not hist:
        return False
    if time.time() - hist[-1] < 180:
        return True
    return False

def _record_update_timestamp():
    """_record_update_timestamp function"""
    hist = _load_history()
    hist.append(time.time())
    if len(hist) > 1:
        hist = hist[-1:]
    _save_history(hist)

class UpdateResult:
    """アップデート結果とキャラクター差分メタデータ"""
    def __init__(
        self,
        is_updated: bool = False,
        added_characters: Optional[List[str]] = None,
        updated_characters: Optional[List[str]] = None
    ):
        self.is_updated = is_updated
        self.added_characters = added_characters or []
        self.updated_characters = updated_characters or []

    def __bool__(self) -> bool:
        return self.is_updated

def update_file(local_file: P, sha_file: P, force: bool = False) -> UpdateResult:
    """update_file function"""
    if IS_OFFLINE:
        print("スキップ : オフラインモードのため")
        return UpdateResult(False)
    if not force and _is_rate_limited():
        print("スキップ : 前回チェックから3分経過していないため")
        return UpdateResult(False)
    try:
        api_url = f"https://api.github.com/repos/{OWNER}/{REPO}/commits"
        query_params = urllib.parse.urlencode({"path": FILE_PATH, "per_page": 1, "sha": BRANCH})
        req = urllib.request.Request(
            f"{api_url}?{query_params}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            commits = json.loads(response.read().decode("utf-8"))
        _record_update_timestamp()
        latest_sha = commits[0]["sha"]
        local_sha = sha_file.read_text().strip() if sha_file.exists() else None
        if local_sha != latest_sha:
            print("更新あり → ダウンロードします")
            old_chara_data: Dict[str, Set[str]] = {}
            is_existing_file = local_file.exists()
            if is_existing_file:
                try:
                    old_content = local_file.read_text(encoding="utf-8")
                    old_chara_data = parse_chara_data(old_content)
                except Exception as e: # pylint: disable=broad-exception-caught
                    print(f"旧データの解析に失敗しました: {e}")

            raw_url = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/{FILE_PATH}"
            req_raw = urllib.request.Request(
                raw_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"}
            )
            with urllib.request.urlopen(req_raw, timeout=10) as response:
                data = response.read().decode("utf-8")
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_text(data, encoding="utf-8")
            sha_file.write_text(latest_sha)

            new_chara_data = parse_chara_data(data)
            added_characters: List[str] = []
            updated_characters: List[str] = []

            if is_existing_file and old_chara_data:
                added_characters = [
                    c for c in new_chara_data if c not in old_chara_data
                ]
                updated_characters = [
                    c for c in new_chara_data
                    if c in old_chara_data and new_chara_data[c] != old_chara_data[c]
                ]

            return UpdateResult(
                is_updated=True,
                added_characters=added_characters,
                updated_characters=updated_characters
            )
        print("更新なし")
        return UpdateResult(False)
    except Exception as e: # pylint: disable=broad-exception-caught
        print(f"更新チェック中にエラーが発生しました: {e}")
        return UpdateResult(False)
