"""Character profile definition and management for UmaSearch."""

import ast
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Set

from core.storage import load_settings, save_settings


def get_profile_data_file_path() -> Path:
    """core/profile_data.py のファイルパスを返す。"""
    return Path(__file__).resolve()


def save_profiles_to_code_file(
    updated_dict: Dict[str, Set[str]],
    profile_data_path: Optional[Path] = None
) -> None:
    """
    core/profile_data.py の DEFAULT_PROFILES 定義部分を上書き保存する。
    安全のため、.bak バックアップを作成し、ast.parse による構文チェックを行う。
    """
    if profile_data_path is None:
        profile_data_path = get_profile_data_file_path()

    if not profile_data_path.exists():
        raise FileNotFoundError(f"profile_data.py が見つかりません: {profile_data_path}")

    bak_path = profile_data_path.with_suffix(".py.bak")
    shutil.copy2(profile_data_path, bak_path)

    lines: List[str] = ["    DEFAULT_PROFILES: Dict[str, FrozenSet[str]] = {"]
    for prof_name, chars in updated_dict.items():
        char_list = sorted(list(chars))
        if not char_list:
            lines.append(f'        "{prof_name}": frozenset(),')
        else:
            chunks: List[str] = []
            for i in range(0, len(char_list), 4):
                chunk = [f'"{c}"' for c in char_list[i : i + 4]]
                chunks.append(", ".join(chunk))
            joined = ",\n            ".join(chunks)
            lines.append(
                f'        "{prof_name}": frozenset({{\n            {joined}\n        }}),'
            )
    lines.append("    }")
    new_block = "\n".join(lines)

    with open(profile_data_path, "r", encoding="utf-8") as f:
        content = f.read()

    pattern = re.compile(
        r"    DEFAULT_PROFILES: Dict\[str, FrozenSet\[str\]\] = \{[\s\S]*?\n    \}",
        re.MULTILINE
    )
    if not pattern.search(content):
        raise ValueError("DEFAULT_PROFILES の定義ブロックが見つかりませんでした。")

    new_content = pattern.sub(new_block, content, count=1)

    try:
        ast.parse(new_content)
    except SyntaxError as e:
        raise ValueError(f"生成されたコードに構文エラーがあります: {e}") from e

    with open(profile_data_path, "w", encoding="utf-8") as f:
        f.write(new_content)


class ProfileDatabase:
    """コード内デフォルトプロファイル定義を保持するクラス"""

    # コード内で定義するデフォルトのプロファイル辞書
    # { "プロファイル名": frozenset({"キャラ名1", "キャラ名2", ...}) }
    DEFAULT_PROFILES: Dict[str, FrozenSet[str]] = {
        "未所持・除外デフォルト": frozenset(),
    }

    @classmethod
    def reload_from_code_file(cls, profile_data_path: Optional[Path] = None) -> bool:
        """
        core/profile_data.py から DEFAULT_PROFILES を再読み込みしてクラス変数を更新する。
        Nuitka 等でコンパイルされたバイナリ環境ではスキップする。
        """
        if getattr(sys, "frozen", False) or "__compiled__" in globals():
            return False
        if profile_data_path is None:
            profile_data_path = get_profile_data_file_path()
        if not profile_data_path.exists():
            return False

        try:
            content = profile_data_path.read_text(encoding="utf-8")
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name == "ProfileDatabase":
                    for item in node.body:
                        target_name = None
                        value_node = None
                        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                            target_name = item.target.id
                            value_node = item.value
                        elif isinstance(item, ast.Assign):
                            for t in item.targets:
                                if isinstance(t, ast.Name):
                                    target_name = t.id
                                    value_node = item.value
                        if target_name == "DEFAULT_PROFILES" and isinstance(value_node, ast.Dict):
                            new_dict: Dict[str, FrozenSet[str]] = {}
                            for k_node, v_node in zip(value_node.keys, value_node.values):
                                if isinstance(k_node, ast.Constant) and isinstance(k_node.value, str):
                                    prof_name = k_node.value
                                    chars: Set[str] = set()
                                    if isinstance(v_node, ast.Call) and v_node.args:
                                        arg0 = v_node.args[0]
                                        if isinstance(arg0, (ast.Set, ast.List, ast.Tuple)):
                                            for elt in arg0.elts:
                                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                                    chars.add(elt.value)
                                    new_dict[prof_name] = frozenset(chars)
                            cls.DEFAULT_PROFILES = new_dict
                            return True
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"ProfileDatabase のリロード中にエラーが発生しました: {e}")
        return False


class ProfileManager:
    """
    コード内デフォルトプロファイル (ProfileDatabase.DEFAULT_PROFILES) と
    settings.json 内のユーザー編集プロファイルを統合管理するクラス。
    """

    def __init__(self):
        self.profiles: Dict[str, Set[str]] = {}
        self.active_exclude_profile: Optional[str] = None
        self.reload()

    def reload(self) -> None:
        """
        コード定義 (core/profile_data.py) および settings.json から最新のプロファイル状態を再読み込みする。
        QStackedWidget のフレーム切替時や初期化時に呼び出される。
        """
        ProfileDatabase.reload_from_code_file()
        settings = load_settings()

        deleted_defaults = set(settings.get("deleted_default_profiles", []))
        user_profiles = settings.get("profiles", {})

        merged: Dict[str, Set[str]] = {}
        for name, chars in ProfileDatabase.DEFAULT_PROFILES.items():
            if name not in deleted_defaults:
                merged[name] = set(chars)

        if isinstance(user_profiles, dict):
            for name, char_list in user_profiles.items():
                if isinstance(char_list, list):
                    merged[name] = {str(c).strip() for c in char_list if str(c).strip()}

        if not merged:
            merged["未所持・除外デフォルト"] = set()

        self.profiles = merged
        active = settings.get("active_exclude_profile")
        if active and active in self.profiles:
            self.active_exclude_profile = active
        else:
            self.active_exclude_profile = None

    def get_profile_names(self) -> List[str]:
        """定義されているプロファイル名の一覧を返す。"""
        return list(self.profiles.keys())

    def get_profile(self, name: str) -> Set[str]:
        """指定プロファイルのキャラクター集合のコピーを返す。"""
        return set(self.profiles.get(name, set()))

    def save_profile(self, name: str, chars: Set[str]) -> None:
        """プロファイルを保存して settings.json を更新する。"""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("プロファイル名が空です。")

        self.profiles[clean_name] = set(chars)
        self._persist_to_settings()

    def delete_profile(self, name: str) -> bool:
        """指定したプロファイルを削除する。"""
        if name not in self.profiles:
            return False

        del self.profiles[name]
        settings = load_settings()
        deleted_defaults = set(settings.get("deleted_default_profiles", []))
        if name in ProfileDatabase.DEFAULT_PROFILES:
            deleted_defaults.add(name)

        if self.active_exclude_profile == name:
            self.active_exclude_profile = None

        if not self.profiles:
            self.profiles["未所持・除外デフォルト"] = set()
            deleted_defaults.discard("未所持・除外デフォルト")

        user_profiles_serializable = {
            k: sorted(list(v)) for k, v in self.profiles.items()
        }
        save_settings({
            "profiles": user_profiles_serializable,
            "deleted_default_profiles": sorted(list(deleted_defaults)),
            "active_exclude_profile": self.active_exclude_profile,
        })
        return True

    def rename_profile(self, old_name: str, new_name: str) -> bool:
        """プロファイル名を変更する。"""
        clean_new = new_name.strip()
        if not clean_new or old_name not in self.profiles:
            return False
        if old_name == clean_new:
            return True

        chars = self.profiles.pop(old_name)
        self.profiles[clean_new] = chars

        settings = load_settings()
        deleted_defaults = set(settings.get("deleted_default_profiles", []))
        if old_name in ProfileDatabase.DEFAULT_PROFILES:
            deleted_defaults.add(old_name)
        deleted_defaults.discard(clean_new)

        if self.active_exclude_profile == old_name:
            self.active_exclude_profile = clean_new

        user_profiles_serializable = {
            k: sorted(list(v)) for k, v in self.profiles.items()
        }
        save_settings({
            "profiles": user_profiles_serializable,
            "deleted_default_profiles": sorted(list(deleted_defaults)),
            "active_exclude_profile": self.active_exclude_profile,
        })
        return True

    def set_active_exclude_profile(self, name: Optional[str]) -> None:
        """グローバル除外として使用するアクティブプロファイルを設定・保存する。"""
        if name is not None and name not in self.profiles:
            name = None
        self.active_exclude_profile = name
        save_settings({"active_exclude_profile": self.active_exclude_profile})

    def append_characters_to_profile(self, name: str, characters: List[str]) -> int:
        """指定プロファイルにキャラクターリストを追記し、新規追加された人数を返す。"""
        existing = self.profiles.get(name, set())
        before_count = len(existing)
        updated = set(existing) | {c.strip() for c in characters if c.strip()}
        added_count = len(updated) - before_count
        self.profiles[name] = updated
        self._persist_to_settings()
        return added_count

    def export_all_to_code_file(self, profile_data_path: Optional[Path] = None) -> None:
        """
        現在の全プロファイルを core/profile_data.py の DEFAULT_PROFILES として書き出す。
        """
        save_profiles_to_code_file(self.profiles, profile_data_path)
        ProfileDatabase.reload_from_code_file(profile_data_path)
        save_settings({"deleted_default_profiles": []})

    def _persist_to_settings(self) -> None:
        """現在のプロファイル辞書を settings.json に保存する。"""
        settings = load_settings()
        deleted_defaults = set(settings.get("deleted_default_profiles", []))
        for k in self.profiles:
            deleted_defaults.discard(k)

        user_profiles_serializable = {
            k: sorted(list(v)) for k, v in self.profiles.items()
        }
        save_settings({
            "profiles": user_profiles_serializable,
            "deleted_default_profiles": sorted(list(deleted_defaults)),
            "active_exclude_profile": self.active_exclude_profile,
        })
