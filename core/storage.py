"""Data persistence, local caching, and GitHub update synchronization."""

import os
import json
import time
from pathlib import Path as P
import urllib.request
import urllib.parse

from core.constants import (
    APP_NAME, OWNER, REPO, BRANCH, FILE_PATH, IS_OFFLINE
)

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

def update_file(local_file: P, sha_file: P, force: bool = False) -> bool:
    """update_file function"""
    if IS_OFFLINE:
        print("スキップ : オフラインモードのため")
        return False
    if not force and _is_rate_limited():
        print("スキップ : 前回チェックから3分経過していないため")
        return False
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
            raw_url = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}/{FILE_PATH}"
            req_raw = urllib.request.Request(raw_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"})
            with urllib.request.urlopen(req_raw, timeout=10) as response:
                data = response.read().decode("utf-8")
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_text(data, encoding="utf-8")
            sha_file.write_text(latest_sha)
            return True
        print("更新なし")
        return False
    except Exception as e: # pylint: disable=broad-exception-caught
        print(f"更新チェック中にエラーが発生しました: {e}")
        return False
