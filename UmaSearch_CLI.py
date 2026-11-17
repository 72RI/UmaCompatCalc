import sys
import unicodedata
from os import path
from pathlib import Path as P

from umasearch.constants import FILE_PATH, TAG_ERROR, TAG_OK, TAG_CAUTION
from umasearch.config import get_data_dir, get_cache_file, load_settings, save_settings
from umasearch.updater import update_file
from umasearch.searcher import CompatibilitySearcher

def main():
    local_file = get_data_dir() / path.basename(FILE_PATH)
    sha_file = local_file.with_suffix(local_file.suffix + ".sha")
    is_updated = False
    if not local_file.exists():
        print("ローカルにファイルが存在しません。GitHubから取得します。")
        is_updated = update_file(local_file, sha_file, force=True)
    else:
        is_updated = update_file(local_file, sha_file)
    try:
        searcher = CompatibilitySearcher(str(local_file))
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"{TAG_ERROR}: {e}")
        return
    except Exception as e:
        print(f"{TAG_ERROR}: {e}")
        return
    cache_file = get_cache_file()
    settings = load_settings()
    if is_updated or not cache_file.exists():
        searcher.build_and_save_matrix(cache_file)
        searcher.load_matrix(cache_file)
    elif cache_file.exists():
        try:
            searcher.load_matrix(cache_file)
        except Exception as e:
            print(f"{TAG_ERROR}: キャッシュの読み込み中にエラーが発生しました: {e}")
            return
    last_exclude_path = settings.get("last_exclude_path")
    path_to_load = None
    if last_exclude_path and P(last_exclude_path).exists():
        prompt = f"前回使用した除外ファイルを読み込みますか？ (y:はい / n:いいえ / パス入力:別ファイル指定) [{last_exclude_path}]: "
        user_input = input(prompt).strip()
        user_input = unicodedata.normalize('NFKC', user_input)
        if user_input.lower() == 'y' or user_input == '':
            path_to_load = last_exclude_path
        elif user_input.lower() != 'n':
            path_to_load = user_input
    if path_to_load is None:
        path_to_load = input("除外キャラクターTXTファイルのパス (任意、なければEnter): ").strip()
    if path_to_load:
        if searcher._load_excluded_characters(path_to_load):
            save_settings({"last_exclude_path": searcher.last_exclude_file_path})
    while True:
        sys.stdout.flush()
        print("\n")
        print("="*20 + " モード選択 " + "="*20)
        print("1. 頂点指定探索 (子を指定して親・祖父母を探す)")
        print("2. 最適祖父母探索 (子と親を指定して祖父母を探す)")
        print("3. 任意探索 (子と任意の親・祖父母を指定して最適な穴埋めを探す)")
        print("")
        print("9. 除外設定ファイルのデフォルト作成")
        print("")
        print("0. 終了")
        sys.stdout.flush()
        mode = input("実行するモードを選択してください: ").strip()
        mode = unicodedata.normalize('NFKC', mode)
        if mode == "0":
            print("プログラムを終了します。")
            break
        elif mode == "1":
            root_character = input("頂点となるキャラクター名を入力してください: ").strip()
            if root_character not in searcher.characters:
                print(f"{TAG_ERROR}: そのキャラクターは存在しません。")
                continue
            allow_dup_input = input("親・祖父母の重複を許可しますか？ (y/n): ").strip().lower()
            allow_duplicates = True if allow_dup_input == 'y' else False
            max_per_parent = None
            while True:
                max_per_parent_input = input("同一の親ペアからの最大選出数 (無制限ならEnter, 1以上の整数): ").strip()
                if not max_per_parent_input:
                    break
                if max_per_parent_input.isdigit() and int(max_per_parent_input) >= 1:
                    max_per_parent = int(max_per_parent_input)
                    break
                print(f"{TAG_ERROR}: 1以上の整数を入力してください。")
            print(f"探索開始 (頂点: {root_character}, 重複許可: {allow_duplicates}, 親ペア制限: {max_per_parent or 'なし'})")
            results = searcher.search_by_root(root_character, allow_duplicates, max_results=10, time_limit=120, max_per_parent=max_per_parent)
            searcher.print_results(results, max_display=10)
        elif mode == "2":
            root_character = input("頂点となるキャラクター名を入力してください: ").strip()
            if root_character not in searcher.characters:
                print(f"{TAG_ERROR}: そのキャラクターは存在しません。")
                continue
            parent1 = input("親1のキャラクター名を入力してください: ").strip()
            if parent1 not in searcher.characters:
                print(f"{TAG_ERROR}: そのキャラクターは存在しません。")
                continue
            parent2 = input("親2のキャラクター名を入力してください: ").strip()
            if parent2 not in searcher.characters:
                print(f"{TAG_ERROR}: そのキャラクターは存在しません。")
                continue
            allow_dup_input = input("祖父母の重複を許可しますか？ (y/n): ").strip().lower()
            allow_duplicates = True if allow_dup_input == 'y' else False
            print(f"探索開始 (頂点: {root_character}, 親: {parent1}, {parent2})")
            results = searcher.search_best_grandparents(root_character, parent1, parent2, allow_duplicates, max_results=10)
            searcher.print_results(results, max_display=10)
        elif mode == "3":
            root_character = input("頂点となるキャラクター名を入力してください: ").strip()
            if root_character not in searcher.characters:
                print(f"{TAG_ERROR}: そのキャラクターは存在しません。")
                continue
            print("固定したいキャラクター名、またはキャラクターリストのTXTファイルパスを入力してください。")
            print("指定しない場合はEnterを押してください。")
            partial_nodes = {}
            domain_nodes = {}
            node_labels = {2: "左の親 (v2)", 3: "右の親 (v3)", 4: "左の祖父母1 (v4)", 5: "左の祖父母2 (v5)", 6: "右の祖父母1 (v6)", 7: "右の祖父母2 (v7)"}
            for k, label in node_labels.items():
                val = input(f"{label}: ").strip()
                if val:
                    val_clean = val.strip('"\'')
                    if val_clean in searcher.characters:
                        partial_nodes[k] = val_clean
                    elif P(val_clean).is_file():
                        try:
                            with open(val_clean, 'r', encoding='utf-8') as f:
                                content = f.read()
                                raw_chars = [c.strip() for c in content.replace('\n', ',').split(',') if c.strip()]
                                valid_chars = [c for c in raw_chars if c in searcher.characters and c not in searcher.excluded_chars]
                                if valid_chars:
                                    domain_nodes[k] = list(set(valid_chars))
                                    print(f"{TAG_OK} {len(domain_nodes[k])} 人のキャラクターを読み込みました。")
                                else:
                                    print(f"{TAG_ERROR} ファイル内に有効なキャラクターが見つかりませんでした。制限なしで探索します。")
                        except Exception as e:
                            print(f"{TAG_ERROR} ファイル読み込みエラー: {e}。制限なしで探索します。")
                    else:
                        print(f"{TAG_CAUTION}: '{val}' はキャラクター名でも有効なファイルパスでもないため無視されます。")
            allow_dup_input = input("重複を許可しますか？ (y/n): ").strip().lower()
            allow_duplicates = True if allow_dup_input == 'y' else False
            print(f"探索開始 (頂点: {root_character}, 固定ノード数: {len(partial_nodes)}, ドメイン制限ノード数: {len(domain_nodes)})")
            results = searcher.search_puzzle_path(root_character, partial_nodes, allow_duplicates, domain_nodes=domain_nodes, max_results=10)
            searcher.print_results(results, max_display=10)
        elif mode == "9":
            searcher.create_default_exclusion_file()
        else:
            print("無効なモードが選択されました。")

if __name__ == "__main__":
    main()