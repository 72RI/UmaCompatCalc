"""
ウマ娘プリティーダービーの「継承イベント」で最も相性の良い祖父母・親の組み合わせを探すツールのGUI版。

# 動作環境:
  - Python 3.15 以降（PEP 814 frozendict 定数ブロブ最適化・Nuitka コンパイル前提）
  - PySide6 : GUIの描画に使用します（通信・探索処理等はすべて標準ライブラリで動作します）。

# 使用データの配置先:
  - データは次のパスに配置されます : <USER>/AppData/Local/UmaSearch/
  - 使用しない場合は、フォルダを削除することができます(後述の方法を使用できます)。

# ファイル名変更による処理内容の変更(小ネタ)
  - ファイル名に"offline"の文字列を入れて実行した場合、オンラインデータの更新確認を行わずに起動します。
  - ファイル名に"reset"の文字列を入れて実行した場合、データフォルダの内容を全て削除したのち、起動します。オンラインデータの強制再取得を意図しています。
  - ファイル名に"delete"の文字列を入れて実行した場合、データフォルダの内容とフォルダ自体の削除を試みます。起動は行いません。

# 使い方
  - 最低限、子のウマ娘を選択して探索で結果が出力されます。デフォルトでは親と祖に同じウマ娘を選択しません。また、同じ親ペアを持つ親祖ツリーは1つに制限されています。探索結果は10件出力されます。結果が10件に満たない場合、10件以下の出力となる可能性も存在します。
  - 親祖に同じウマ娘を入れることを容認する場合、"親祖の重複を許可"のチェックボックスを"はい"に切り替えて探索してください。
  - 同じ親ペアで祖の組み合わせが違うものを容認する場合、"同一の親ペア数"の数値欄を増やしてください。上限は下記の探索結果出力数によって変動します。
  - 探索結果出力数を増やしたい場合、"探索拡張"のチェックボックスを入れて、数値欄を増やしてください。上限は100に制限しています。
  - メニューバーの「オプション」から「G1レースボーナス編集画面」および「キャラクタープロファイル編集画面」へ内部フレームを切り替えることができます。
  - 所持していないウマ娘や探索から除外したいウマ娘は、プロファイル編集画面でチェックボックスにより定義し、「除外プロファイルの選択・切替」から個別にリロードして適用できます。
  - 各親祖ボックスの横にあるリスト選択ボタンから、定義済みプロファイルの個別ロード、または一回限りのキャラクターリストをチェックボックスで選択して探索候補を絞り込むことができます。
  - 「子と祖のような関係に同じウマ娘を入れたい」→できません。ここでは相性0になる組み合わせは探索ボタンを無効化する処理を行っています。

"""

import sys
import os
import subprocess
from PySide6.QtWidgets import QApplication, QMessageBox

# 各モジュールからの絶対インポート（主ファイルとしての集約と再エクスポート）
from core.constants import (
    CURRENT_EXE_NAME, IS_RESET, IS_DELETE, IS_OFFLINE,
    OWNER, REPO, BRANCH, FILE_PATH, APP_NAME
)
from core.puzzle import PuzzleStructure
from core.storage import (
    get_data_dir, load_settings, save_settings, update_file, UpdateResult
)
from core.race_data import (
    RaceDatabase, load_race_schedule, save_race_data, save_race_data_to_file
)
from core.profile_data import ProfileDatabase, ProfileManager, save_profiles_to_code_file
from core.i18n import (
    I18nManager, SUPPORTED_LOCALES, get_locale, set_locale, tr, tr_chara, tr_race
)
from core.searcher import CompatibilitySearcher, parse_chara_data
from gui.theme import THEME_PALETTE, get_global_stylesheet
from gui.layout import AnimatedFlowLayout
from gui.widgets import ResultGridWidget, ClickableBox, LightboxOverlay
from gui.toast import ToastNotification, ToastManager
from gui.worker import SearchWorker
from gui.stream import EmittingStream
from gui.character_check_grid import CharacterCheckGridWidget
from gui.g1_editor_page import G1RaceEditorPage
from gui.profile_editor_page import ProfileEditorPage, SlotSelectorDialog
from gui.main_window import MainWindow

__all__ = [
    "CURRENT_EXE_NAME", "IS_RESET", "IS_DELETE", "IS_OFFLINE",
    "OWNER", "REPO", "BRANCH", "FILE_PATH", "APP_NAME",
    "PuzzleStructure",
    "get_data_dir", "load_settings", "save_settings", "update_file", "UpdateResult",
    "RaceDatabase", "load_race_schedule", "save_race_data", "save_race_data_to_file",
    "ProfileDatabase", "ProfileManager", "save_profiles_to_code_file",
    "I18nManager", "SUPPORTED_LOCALES", "get_locale", "set_locale", "tr", "tr_chara", "tr_race",
    "CompatibilitySearcher", "parse_chara_data",
    "THEME_PALETTE", "get_global_stylesheet",
    "AnimatedFlowLayout",
    "ResultGridWidget", "ClickableBox", "LightboxOverlay",
    "ToastNotification", "ToastManager",
    "SearchWorker",
    "EmittingStream",
    "CharacterCheckGridWidget",
    "G1RaceEditorPage",
    "ProfileEditorPage", "SlotSelectorDialog",
    "MainWindow",
]

if __name__ == "__main__":
    app = QApplication(sys.argv)

    is_reset = IS_RESET
    is_delete = IS_DELETE

    if is_reset or is_delete:
        data_dir = get_data_dir()
        if data_dir.exists() and data_dir.is_dir():
            safe_files = frozenset({
                "settings.json",
                "matrix_cache.bin",  # 旧バージョンの残存キャッシュ掃除用
                os.path.basename(FILE_PATH),
                os.path.basename(FILE_PATH) + ".sha",
            })
            # 安全装置: ホワイトリストに含まれるファイルのみ削除
            for f in data_dir.iterdir():
                if f.is_file() and f.name in safe_files:
                    try:
                        f.unlink()
                    except Exception as e: # pylint: disable=broad-exception-caught
                        print(f"Failed to delete {f.name}: {e}")
        else:
            msg = QMessageBox()
            msg.setWindowTitle("処理結果")
            msg.setText("データフォルダが見つかりませんでした")
            msg.exec()
            sys.exit(1)

        if is_delete:
            delete_success = False
            if data_dir.exists() and data_dir.is_dir():
                try:
                    os.rmdir(data_dir)
                    delete_success = True
                except OSError:
                    pass

            msg = QMessageBox()
            msg.setWindowTitle("処理結果")
            if delete_success:
                msg.setText("データフォルダの削除が完了しました")
            else:
                msg.setText(f"データフォルダの削除に失敗しました\n手動で以下のフォルダを削除する必要があります\n\n{data_dir}")
            msg.exec()
            if not delete_success:
                abs_path = os.path.abspath(data_dir)
                if sys.platform == 'win32':
                    subprocess.run(['explorer', abs_path])
                elif sys.platform == 'darwin':
                    subprocess.run(['open', abs_path])
                else:
                    subprocess.run(['xdg-open', abs_path])
                sys.exit(1)
            sys.exit(0)
        msg = QMessageBox()
        msg.setWindowTitle("処理結果")
        msg.setText("データフォルダのリセットが完了しました\n\n起動します")
        msg.exec()

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
