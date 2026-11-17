"""Internationalization (i18n) foundation for UmaSearch (ja / en / zh)."""

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from core.constants import IS_OFFLINE
from core.storage import get_data_dir, load_settings, save_settings

DEFAULT_LOCALE = "ja"

SUPPORTED_LOCALES: Dict[str, str] = {
    "ja": "日本語",
    "en": "English",
    "zh": "中文",
}

LOCALE_INDEX: Dict[str, int] = {
    "ja": 0,
    "en": 1,
    "zh": 2,
}

# 将来リモートリポジトリ公開時に翻訳JSONを同期するための設定テンプレート
LOCALE_REPO_OWNER = "YOUR_GITHUB_OWNER"
LOCALE_REPO_NAME = "YOUR_REPO_NAME"
LOCALE_REPO_BRANCH = "main"
LOCALE_REMOTE_DIR = "locales"


# ==============================================================================
# 第1層: 組み込み UI テキスト辞書
# 形式: key: (locale_ja, locale_en, locale_zh)
# 未翻訳箇所は "" にしておくと自動的に locale_ja (index 0) にフォールバックする
# ==============================================================================

UI_STRINGS: Dict[str, Tuple[str, str, str]] = {
    # ウィンドウタイトル
    "app.title": ("UmaSearch GUI版", "UmaSearch GUI", "UmaSearch GUI版"),
    "app.title_g1": ("UmaSearch GUI版 - G1レースボーナス編集", "UmaSearch GUI - G1 Race Bonus Editor", "UmaSearch GUI版 - G1赛事加成编辑"),
    "app.title_profile": ("UmaSearch GUI版 - キャラクタープロファイル管理", "UmaSearch GUI - Character Profile Manager", "UmaSearch GUI版 - 角色配置文件管理"),

    # メニューバー
    "menu.options": ("オプション", "Options", "选项"),
    "menu.show_search": ("継承探索画面を表示", "Show Search View", "显示继承搜索界面"),
    "menu.show_g1_editor": ("G1レースボーナス編集画面を開く", "Open G1 Race Bonus Editor", "打开G1赛事加成编辑界面"),
    "menu.show_profile_editor": ("キャラクタープロファイル編集画面を開く", "Open Character Profile Editor", "打开角色配置文件编辑界面"),
    "menu.exclude_profile": ("除外プロファイルの選択・切替", "Exclude Profile", "选择/切换排除配置文件"),
    "menu.manage_profiles": ("プロファイル編集画面を開く...", "Open Profile Editor...", "打开配置文件编辑界面..."),
    "menu.reload_exclude": ("現在の除外プロファイルをリロード", "Reload Current Exclude Profile", "重新加载当前排除配置文件"),
    "menu.unload_exclude": ("除外プロファイルのアンロード", "Unload Exclude Profile", "卸载排除配置文件"),
    "menu.race_bonus": ("共通レースボーナス(+3点/G1)を考慮する", "Include Common Race Bonus (+3/G1)", "计入共同赛事加成 (+3点/G1)"),
    "menu.language": ("言語 (Language)", "Language", "语言 (Language)"),

    # 共通・状態
    "common.unselected": ("未選択", "Unselected", "未选择"),
    "common.ok": ("OK", "OK", "确定"),
    "common.cancel": ("キャンセル", "Cancel", "取消"),
    "common.warning": ("警告", "Warning", "警告"),
    "common.error": ("エラー", "Error", "错误"),
    "common.yes": ("はい", "Yes", "是"),
    "common.no": ("いいえ", "No", "否"),
    "common.not_initialized": ("初期化が完了していません", "", ""),
    "common.back_to_search": ("← 探索画面へ戻る", "← Back to Search", "← 返回搜索界面"),
    "common.back_to_search_tip": ("継承探索画面へ戻ります（変更内容は自動的にリロードされます）", "", ""),

    # 継承探索画面
    "search.role_child": ("子:", "Child:", "子代:"),
    "search.role_parent": ("親:", "Parent:", "亲代:"),
    "search.role_grandparent": ("祖:", "Grand:", "祖代:"),
    "search.slot_btn_tip": ("プロファイルまたはチェックボックスから候補ウマ娘リストを指定します", "", ""),
    "search.allow_dup": ("親祖の重複を許可:", "Allow Duplicates:", "允许亲祖重复:"),
    "search.max_parents": ("同一の親ペア数:", "Max Parent Pairs:", "相同亲代对数:"),
    "search.range_tip": ("入力可能範囲: {min} 〜 {max}", "", ""),
    "search.reset_all": ("すべて未選択に戻す", "Reset All", "全部重置为未选择"),
    "search.expand": ("探索拡張:", "Expand:", "扩展搜索:"),
    "search.submit": ("探索", "Search", "搜索"),
    "search.searching": ("探索中...", "Searching...", "搜索中..."),
    "search.slot_name_p1": ("親1", "Parent 1", "亲代1"),
    "search.slot_name_p2": ("親2", "Parent 2", "亲代2"),
    "search.slot_name_g1": ("祖1 (親1側)", "Grand 1 (P1)", "祖代1 (亲1侧)"),
    "search.slot_name_g2": ("祖2 (親1側)", "Grand 2 (P1)", "祖代2 (亲1侧)"),
    "search.slot_name_g3": ("祖3 (親2側)", "Grand 3 (P2)", "祖代3 (亲2侧)"),
    "search.slot_name_g4": ("祖4 (親2側)", "Grand 4 (P2)", "祖代4 (亲2侧)"),
    "search.slot_name_fallback": ("スロット({row},{col})", "", ""),
    "search.slot_label_profile": ("[P:{name}{suffix} ({count}人)]", "", ""),
    "search.slot_label_custom": ("[カスタム選択 ({count}人)]", "", ""),
    "search.slot_label_inverted": (" (反転)", "", ""),

    # トースト・通知
    "toast.startup": ("起動処理を開始します...", "", ""),
    "toast.fetching_source": ("ローカルにファイルが存在しません \n GitHubから取得します", "", ""),
    "toast.building_cache": ("キャッシュを構築しています...", "", ""),
    "toast.updating_cache": ("キャッシュ形式を更新しています...", "", ""),
    "toast.cache_error": ("キャッシュの読み込み中にエラーが発生しました: {error}", "", ""),
    "toast.compat_updated": ("相性データが更新されました:\n{names}", "", ""),
    "toast.new_chara_added": ("新キャラクターが追加されました:\n{names}", "", ""),
    "toast.add_to_exclude": ("除外プロファイルに追加", "", ""),
    "toast.added_to_exclude_done": ("プロファイル「{profile}」に {count} 名を追加し適用しました", "", ""),
    "toast.search_started": ("探索を開始しました...", "", ""),
    "toast.search_finished": ("探索を終了しました", "", ""),
    "toast.search_error": ("探索中にエラーが発生しました: {message}", "", ""),
    "toast.no_results": ("有効な結果が見つかりませんでした", "", ""),
    "toast.race_bonus_on": ("共通レースボーナス(+3点/G1)を有効化しました", "", ""),
    "toast.race_bonus_off": ("共通レースボーナスを無効化しました", "", ""),
    "toast.expand_warn": ("探索拡張を有効にすると、処理に時間がかかる場合があります", "", ""),
    "toast.clamped_max": ("値が上限値{max_val}に変更されました", "", ""),
    "toast.exclude_applied": ("除外プロファイル「{name}」を適用しました ({count}人除外)", "", ""),
    "toast.exclude_unloaded": ("除外プロファイルをアンロードしました", "", ""),
    "toast.slot_cleared": ("{slot} の候補絞り込みを解除しました", "", ""),
    "toast.slot_set": ("{slot} に {count} 人の候補を設定しました", "", ""),
    "toast.language_changed": ("表示言語を「{language}」に切り替えました", "Switched display language to {language}", "显示语言已切换为「{language}」"),
    "toast.stderr": ("エラー: {text}", "", ""),

    # ライトボックス
    "lightbox.title_default": ("タイトル", "", ""),
    "lightbox.title_detail": ("{title} の詳細", "{title} Details", "{title} 详情"),
    "lightbox.close": ("閉じる", "Close", "关闭"),

    # キャラクターチェックグリッド
    "grid.row_select": ("行選択", "Select Row", "全选本行"),
    "grid.row_clear": ("行解除", "Clear Row", "取消本行"),
    "grid.search_label": ("検索:", "Filter:", "筛选:"),
    "grid.search_placeholder": ("ウマ娘名でフィルタ...", "Filter by character name...", "按角色名称筛选..."),
    "grid.select_all": ("すべて選択", "Select All", "全选"),
    "grid.clear_all": ("すべて解除", "Clear All", "全部取消"),
    "grid.invert": ("選択を反転", "Invert Selection", "反选"),
    "grid.selected_title": ("選択中のウマ娘:", "Selected Characters:", "已选角色:"),
    "grid.count_badge": ("{count} / {total} 人", "{count} / {total}", "{count} / {total} 人"),
    "grid.none_selected": ("（選択なし）", "(None)", "（未选择）"),
    "grid.more_suffix": (" ... 他 {count} 人", "", ""),

    # G1レース編集ページ
    "g1.target_label": ("対象:", "Target:", "对象:"),
    "g1.unregistered_only": ("未登録のみ", "Unregistered Only", "仅未登记"),
    "g1.unregistered_only_tip": ("チェックを外すと登録済みのウマ娘も含めて全キャラクターを再編集できます", "", ""),
    "g1.progress_badge": ("未登録: {remaining} 人 / 登録済: {registered} / 全 {total} 人", "", ""),
    "g1.clear": ("選択クリア", "Clear", "清空选择"),
    "g1.clear_tip": ("現在のキャラクターの選択をすべて解除します", "", ""),
    "g1.skip": ("次へスキップ", "Skip", "跳过"),
    "g1.skip_tip": ("保存せずに次のキャラクターへ進みます", "", ""),
    "g1.save_next": ("保存して次へ", "Save & Next", "保存并下一个"),
    "g1.save_next_tip": ("選択内容を保存して次のウマ娘へ進みます (Ctrl + Enter)", "", ""),
    "g1.summary_title": ("選択中の確定G1レース (集合・set):", "", ""),
    "g1.race_count": ("{count} レース", "", ""),
    "g1.shortcut_hint": ("ショートカット: [Ctrl+Enter] 保存して次へ / [Ctrl+1~3] 級タブ切替", "", ""),
    "g1.no_races": ("（出走G1レースなし）", "", ""),
    "g1.warn_no_chara": ("ウマ娘が選択されていません。", "", ""),
    "g1.confirm_empty_title": ("確定G1レースなしの確認", "", ""),
    "g1.confirm_empty_body": ("「{chara}」には確定出走G1レースが1つも選択されていません。\n出走G1なし（空集合）として登録しますか？", "", ""),
    "g1.save_error_title": ("保存エラー", "", ""),
    "g1.save_error_body": ("G1レースデータの保存に失敗しました:\n{error}", "", ""),
    "g1.saved_toast": ("「{chara}」のG1レース({count}件)を保存しました", "", ""),
    "g1.all_done_title": ("登録完了", "", ""),
    "g1.all_done_body": ("すべての未登録キャラクターの確定G1レース登録が完了しました！\n全キャラクター表示モードへ切り替えます。", "", ""),

    # プロファイル編集ページ
    "profile.label": ("プロファイル:", "Profile:", "配置文件:"),
    "profile.new": ("新規作成", "New", "新建"),
    "profile.new_tip": ("新しい空のプロファイルを作成します", "", ""),
    "profile.rename": ("名前変更", "Rename", "重命名"),
    "profile.rename_tip": ("選択中のプロファイル名を変更します", "", ""),
    "profile.delete": ("削除", "Delete", "删除"),
    "profile.delete_tip": ("選択中のプロファイルを削除します", "", ""),
    "profile.apply_global_exclude": ("グローバル除外に適用", "Use as Global Exclude", "设为全局排除"),
    "profile.apply_global_exclude_tip": ("チェックを入れると、このプロファイルに含まれるウマ娘を探索全体から除外します", "", ""),
    "profile.save": ("プロファイルを保存", "Save Profile", "保存配置文件"),
    "profile.save_tip": ("チェック状態を現在のプロファイルに保存します (Ctrl + S / Ctrl + Enter)", "", ""),
    "profile.toast_global_set": ("「{name}」をグローバル除外プロファイルに設定しました", "", ""),
    "profile.toast_global_unset": ("グローバル除外プロファイルの適用を解除しました", "", ""),
    "profile.new_title": ("新規プロファイル作成", "", ""),
    "profile.new_prompt": ("新しいプロファイル名を入力してください:", "", ""),
    "profile.dup_title": ("重複エラー", "", ""),
    "profile.dup_body": ("プロファイル「{name}」は既に存在します。", "", ""),
    "profile.created_toast": ("プロファイル「{name}」を作成しました", "", ""),
    "profile.rename_title": ("プロファイル名変更", "", ""),
    "profile.rename_prompt": ("新しいプロファイル名を入力してください:", "", ""),
    "profile.renamed_toast": ("「{old_name}」を「{new_name}」に変更しました", "", ""),
    "profile.delete_title": ("プロファイル削除の確認", "", ""),
    "profile.delete_body": ("プロファイル「{name}」を削除しますか？", "", ""),
    "profile.deleted_toast": ("プロファイル「{name}」を削除しました", "", ""),
    "profile.warn_no_target": ("保存先のプロファイルが選択されていません。", "", ""),
    "profile.saved_toast": ("プロファイル「{name}」({count}人)を保存しました", "", ""),

    # スロット選択ダイアログ
    "slot.dialog_title": ("{slot} スロットの候補ウマ娘設定", "", ""),
    "slot.use_profile": ("使用するプロファイル:", "", ""),
    "slot.invert_profile": ("プロファイル反転（登録外のウマ娘を候補にする）", "", ""),
    "slot.invert_profile_tip": ("除外用プロファイル等を使って「そこに含まれないウマ娘」を候補にしたい場合にチェックします", "", ""),
    "slot.open_editor": ("プロファイル管理画面を開く...", "", ""),
    "slot.tab_profile": ("プロファイルからロード", "Load from Profile", "从配置文件加载"),
    "slot.tab_custom": ("チェックボックスで個別選択 (一回限り)", "Select Manually (One-time)", "通过复选框单次选择"),
    "slot.custom_info": ("このスロットに限定する候補ウマ娘をチェックボックスで選択してください（グローバル除外設定済みのキャラは除かれています）:", "", ""),
    "slot.save_as_profile": ("現在の選択を新規プロファイルとして保存...", "", ""),
    "slot.clear_slot": ("スロットの絞り込みを解除（未選択に戻す）", "", ""),
    "slot.apply_slot": ("このスロットに適用", "Apply to Slot", "应用到此槽位"),
    "slot.preview_count": ("有効な候補ウマ娘: {count} 人 （グローバル除外反映後）", "", ""),
    "slot.preview_empty": ("（有効なキャラクターが0人です。プロファイルにキャラクターを追加するか、「プロファイル反転」をお試しください）", "", ""),
    "slot.warn_empty_save": ("保存するキャラクターが1人も選択されていません。", "", ""),
    "slot.save_new_title": ("新規プロファイル保存", "", ""),
    "slot.save_new_prompt": ("保存するプロファイル名を入力してください:", "", ""),
    "slot.save_new_done_title": ("保存完了", "", ""),
    "slot.save_new_done_body": ("プロファイル「{name}」({count}人)を保存しました。", "", ""),
    "slot.warn_no_profile": ("プロファイルが選択されていません。", "", ""),
    "slot.warn_zero_candidates": ("対象となる有効なキャラクターが0人のため適用できません。", "", ""),
    "slot.warn_zero_checked": ("キャラクターが1人もチェックされていません。", "", ""),
}


# ==============================================================================
# 第1層: 組み込み データ表示名辞書（キャラクター名・レース名・級・時期・五十音行）
# 形式: category -> { key: (locale_ja, locale_en, locale_zh) }
# 内部IDとしては日本語原語をそのまま保持し、GUI表示時のみ変換する。
# ==============================================================================

DATA_STRINGS: Dict[str, Dict[str, Tuple[str, str, str]]] = {
    "chara": {
        # 例: "スペシャルウィーク": ("スペシャルウィーク", "Special Week", "特别周"),
    },
    "race": {
        # 例: "日本ダービー": ("日本ダービー", "Tokyo Yushun (Japanese Derby)", "日本德比"),
    },
    "grade": {
        "ジュニア級": ("ジュニア級", "Junior", "初级"),
        "クラシック級": ("クラシック級", "Classic", "经典级"),
        "シニア級": ("シニア級", "Senior", "资深级"),
    },
    "period": {},
    "kana_row": {
        "ア行": ("ア行", "A-row", "ア行"),
        "カ行": ("カ行", "Ka-row", "カ行"),
        "サ行": ("サ行", "Sa-row", "サ行"),
        "タ行": ("タ行", "Ta-row", "タ行"),
        "ナ行": ("ナ行", "Na-row", "ナ行"),
        "ハ行": ("ハ行", "Ha-row", "ハ行"),
        "マ行": ("マ行", "Ma-row", "マ行"),
        "ヤ行": ("ヤ行", "Ya-row", "ヤ行"),
        "ラ行": ("ラ行", "Ra-row", "ラ行"),
        "ワ行・他": ("ワ行・他", "Wa / Other", "ワ行・其他"),
    },
}


class I18nManager:
    """
    ローカライズ辞書管理・言語切替・settings.json 永続化・
    外部JSONオーバーライド読み込みを担当するマネージャクラス。
    """

    def __init__(self):
        self.current_locale: str = DEFAULT_LOCALE
        # 外部JSONから読み込まれた言語別オーバーライド辞書
        self._json_ui_overrides: Dict[str, Dict[str, str]] = {}
        self._json_data_overrides: Dict[str, Dict[str, Dict[str, str]]] = {}

    def get_locales_dir(self) -> Path:
        """ローカル翻訳JSONの保存ディレクトリ (<AppData>/Local/UmaSearch/locales) を返す。"""
        return get_data_dir() / "locales"

    def load_locale_from_settings(self) -> str:
        """
        settings.json から 'last_locale' を読み込み、起動時の言語として適用する。
        """
        settings = load_settings()
        saved_locale = settings.get("last_locale")
        if isinstance(saved_locale, str) and saved_locale in SUPPORTED_LOCALES:
            self.current_locale = saved_locale
        else:
            self.current_locale = DEFAULT_LOCALE

        self.load_local_json_override(self.current_locale)
        return self.current_locale

    def set_locale(self, locale_code: str, save: bool = True) -> None:
        """
        現在の表示言語を切り替え、必要に応じて settings.json の 'last_locale' に保存する。
        """
        if locale_code not in SUPPORTED_LOCALES:
            locale_code = DEFAULT_LOCALE

        self.current_locale = locale_code
        self.load_local_json_override(locale_code)
        if save:
            save_settings({"last_locale": locale_code})

    def load_local_json_override(self, locale_code: str) -> bool:
        """
        第2層: ローカルディレクトリ内の {locale_code}.json が存在すれば読み込み、
        メモリ上のオーバーライド辞書に格納する。
        JSONスキーマ例:
        {
            "ui": {"menu.options": "..."},
            "chara": {"スペシャルウィーク": "..."},
            "race": {"日本ダービー": "..."},
            "grade": {...},
            "period": {...},
            "kana_row": {...}
        }
        """
        candidates = [
            self.get_locales_dir() / f"{locale_code}.json",
            Path(__file__).resolve().parent.parent / "locales" / f"{locale_code}.json",
        ]
        for json_path in candidates:
            if not json_path.exists():
                continue
            try:
                raw = json.loads(json_path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    continue
                ui_part = raw.get("ui")
                if isinstance(ui_part, dict):
                    self._json_ui_overrides[locale_code] = {
                        str(k): str(v) for k, v in ui_part.items() if v
                    }
                data_part: Dict[str, Dict[str, str]] = {}
                for cat in ("chara", "race", "grade", "period", "kana_row"):
                    cat_dict = raw.get(cat)
                    if isinstance(cat_dict, dict):
                        data_part[cat] = {
                            str(k): str(v) for k, v in cat_dict.items() if v
                        }
                if data_part:
                    self._json_data_overrides[locale_code] = data_part
                return True
            except Exception as e:  # pylint: disable=broad-exception-caught
                print(f"翻訳JSON({json_path})の読み込みに失敗しました: {e}")
        return False

    def sync_remote_locale_json(self, locale_code: str, force: bool = False) -> bool:
        """
        リモートリポジトリから翻訳JSON ({locale_code}.json) を urllib で同期するフック。
        ※ 現在リポジトリが非公開のため、実際の通信部分はコメントアウトしています。
           リポジトリ公開時に LOCALE_REPO_OWNER / LOCALE_REPO_NAME を設定のうえ、
           コメントアウトを解除してご利用ください。
        """
        if locale_code not in SUPPORTED_LOCALES or locale_code == DEFAULT_LOCALE:
            return False
        if IS_OFFLINE:
            return False

        locales_dir = self.get_locales_dir()
        local_json_path = locales_dir / f"{locale_code}.json"
        sha_path = locales_dir / f"{locale_code}.json.sha"
        remote_file_path = f"{LOCALE_REMOTE_DIR}/{locale_code}.json"

        # ----------------------------------------------------------------------
        # TODO: リポジトリ公開時に以下のブロックのコメントアウトを解除してください
        # ----------------------------------------------------------------------
        # _ = (force, local_json_path, sha_path, remote_file_path)
        # try:
        #     api_url = f"https://api.github.com/repos/{LOCALE_REPO_OWNER}/{LOCALE_REPO_NAME}/commits"
        #     query_params = urllib.parse.urlencode({
        #         "path": remote_file_path,
        #         "per_page": 1,
        #         "sha": LOCALE_REPO_BRANCH,
        #     })
        #     headers = {
        #         "User-Agent": (
        #             "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        #             "AppleWebKit/537.36 (KHTML, like Gecko) "
        #             "Chrome/138.0.0.0 Safari/537.36"
        #         )
        #     }
        #     req = urllib.request.Request(f"{api_url}?{query_params}", headers=headers)
        #     with urllib.request.urlopen(req, timeout=5) as response:
        #         commits = json.loads(response.read().decode("utf-8"))
        #
        #     if not commits:
        #         return False
        #     latest_sha = commits[0]["sha"]
        #     local_sha = sha_path.read_text(encoding="utf-8").strip() if sha_path.exists() else None
        #
        #     if force or local_sha != latest_sha or not local_json_path.exists():
        #         raw_url = (
        #             f"https://raw.githubusercontent.com/{LOCALE_REPO_OWNER}/"
        #             f"{LOCALE_REPO_NAME}/{LOCALE_REPO_BRANCH}/{remote_file_path}"
        #         )
        #         req_raw = urllib.request.Request(raw_url, headers=headers)
        #         with urllib.request.urlopen(req_raw, timeout=10) as response:
        #             raw_text = response.read().decode("utf-8")
        #         # JSON 妥当性チェック
        #         json.loads(raw_text)
        #         locales_dir.mkdir(parents=True, exist_ok=True)
        #         local_json_path.write_text(raw_text, encoding="utf-8")
        #         sha_path.write_text(latest_sha, encoding="utf-8")
        #         return self.load_local_json_override(locale_code)
        # except Exception as e:  # pylint: disable=broad-exception-caught
        #     print(f"翻訳JSONの同期チェック中にエラーが発生しました: {e}")
        #     return False
        # ----------------------------------------------------------------------

        _ = (force, local_json_path, sha_path, remote_file_path, urllib.request, urllib.parse)
        return False

    def tr(self, key: str, **kwargs: Any) -> str:
        """
        UI文言を現在の言語で取得する。
        優先順: 外部JSONオーバーライド -> 組み込みUI辞書(現在言語) -> 組み込みUI辞書(ja) -> key
        """
        locale = self.current_locale
        text: Optional[str] = None

        json_ui = self._json_ui_overrides.get(locale)
        if json_ui and key in json_ui and json_ui[key]:
            text = json_ui[key]

        if not text:
            entry = UI_STRINGS.get(key)
            if isinstance(entry, (tuple, list)) and entry:
                idx = LOCALE_INDEX.get(locale, 0)
                if idx < len(entry) and entry[idx]:
                    text = entry[idx]
                elif entry[0]:
                    text = entry[0]

        if not text:
            text = key

        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, ValueError, IndexError):
                return text
        return text

    def tr_data(self, category: str, name: str) -> str:
        """
        データ表示名（キャラクター名・レース名・級・時期・五十音行）を現在の言語で取得する。
        未翻訳の場合は原語（日本語）をそのまま返す。
        """
        if not name:
            return name
        locale = self.current_locale

        json_data = self._json_data_overrides.get(locale, {}).get(category)
        if json_data and name in json_data and json_data[name]:
            return json_data[name]

        entry = DATA_STRINGS.get(category, {}).get(name)
        if isinstance(entry, (tuple, list)):
            if len(entry) == 2:
                # 2要素 (en, zh) 形式にも対応
                if locale == "en" and entry[0]:
                    return entry[0]
                if locale == "zh" and entry[1]:
                    return entry[1]
            elif len(entry) >= 3:
                idx = LOCALE_INDEX.get(locale, 0)
                if idx < len(entry) and entry[idx]:
                    return entry[idx]
                if entry[0]:
                    return entry[0]

        return name


_MANAGER = I18nManager()


def get_i18n() -> I18nManager:
    """シングルトン I18nManager インスタンスを返す。"""
    return _MANAGER


def get_locale() -> str:
    """現在の表示言語コードを返す。"""
    return _MANAGER.current_locale


def set_locale(locale_code: str, save: bool = True) -> None:
    """現在の表示言語を設定する。"""
    _MANAGER.set_locale(locale_code, save=save)


def tr(key: str, **kwargs: Any) -> str:
    """UI文言の翻訳文字列を返す。"""
    return _MANAGER.tr(key, **kwargs)


def tr_chara(name: str) -> str:
    """キャラクター名の表示用文字列を返す。"""
    return _MANAGER.tr_data("chara", name)


def tr_race(name: str) -> str:
    """G1レース名の表示用文字列を返す。"""
    return _MANAGER.tr_data("race", name)


def tr_grade(name: str) -> str:
    """級名（ジュニア級/クラシック級/シニア級）の表示用文字列を返す。"""
    return _MANAGER.tr_data("grade", name)


def tr_period(name: str) -> str:
    """開催時期名の表示用文字列を返す。"""
    return _MANAGER.tr_data("period", name)


def tr_kana_row(name: str) -> str:
    """五十音グループ名の表示用文字列を返す。"""
    return _MANAGER.tr_data("kana_row", name)
