import json
import time
from os import environ
from pathlib import Path as P
from typing import Dict, Any, List

from umasearch.constants import APP_NAME

def get_data_dir() -> P:
    return P(environ.get("LOCALAPPDATA", P.home())) / APP_NAME

def get_settings_file() -> P:
    return get_data_dir() / "settings.json"

def get_cache_file() -> P:
    return get_data_dir() / "matrix_cache.bin"

# 既存コードとの互換用エイリアス
_get_settings_file = get_settings_file
_get_cache_file = get_cache_file

def load_settings() -> Dict[str, Any]:
    f = get_settings_file()
    if not f.exists():
        return {}
    try:
        with open(f, 'r', encoding='utf-8') as fp:
            return json.load(fp)
    except:
        return {}

def load_history() -> List[float]:
    settings = load_settings()
    return settings.get("update_history", [])

_load_history = load_history

def save_settings(data: Dict[str, Any]) -> None:
    f = get_settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    current_settings = load_settings()
    current_settings.update(data)
    with open(f, 'w', encoding='utf-8') as fp:
        json.dump(current_settings, fp, indent=2)

def save_history(hist: List[float]) -> None:
    save_settings({"update_history": hist})

_save_history = save_history

def check_rate_limit() -> bool:
    hist = load_history()
    if not hist:
        return False
    if time.time() - hist[-1] < 180:
        return True
    return False

_check_rate_limit = check_rate_limit

def record_update_timestamp() -> None:
    hist = load_history()
    hist.append(time.time())
    if len(hist) > 1:
        hist = hist[-1:]
    save_history(hist)

_record_update_timestamp = record_update_timestamp
