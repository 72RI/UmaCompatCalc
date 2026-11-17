from re import search, DOTALL
from pathlib import Path as P
from typing import Dict, Set, List, Tuple, Optional
from iro import Iro, FGColor

from umasearch.constants import TAG_OK, TAG_CAUTION, TAG_ERROR

def parse_source_file(source_path: P) -> Tuple[Dict[str, Set[str]], Dict[str, int], List[str]]:
    if not source_path.exists():
        raise FileNotFoundError(f"{Iro(FGColor.RED, 'ソースファイルが見つかりません')}: {source_path}")
    try:
        with open(source_path, 'r', encoding='utf-8') as f:
            content = f.read()
        character_data: Dict[str, Set[str]] = {}
        element_scores: Dict[str, int] = {}
        chara_match = search(r'const val chara: String = """(.*?)"""', content, DOTALL)
        if not chara_match:
            raise ValueError(f"{Iro(FGColor.RED, 'ソースファイル内に \'const val chara\' の定義が見つかりません。')}")
        chara_lines = chara_match.group(1).strip().split('\n')
        for line in chara_lines:
            line = line.strip()
            if not line or ':' not in line:
                continue
            name, elements_str = line.split(':', 1)
            name = name.strip()
            elements = {elem.strip() for elem in elements_str.split(',') if elem.strip()}
            character_data[name] = elements
        characters = list(character_data.keys())
        print(f"{TAG_OK} キャラクターデータ読み込み: {len(characters)}キャラクター")
        relation_match = search(r'const val relation: String = """(.*?)"""', content, DOTALL)
        if not relation_match:
            raise ValueError(f"{Iro(FGColor.RED, 'ソースファイル内に \'const val relation\' の定義が見つかりません。')}")
        relation_lines = relation_match.group(1).strip().split('\n')
        for line in relation_lines:
            line = line.strip()
            if not line or ':' not in line:
                continue
            element, score_str = line.split(':', 1)
            try:
                element_scores[element.strip()] = int(score_str.strip())
            except ValueError:
                print(f"{TAG_CAUTION} : 要素 '{element}' の点数 '{score_str}' を数値に変換できませんでした。")
        print(f"{TAG_OK} 要素スコアデータ読み込み: {len(element_scores)}要素")
        return character_data, element_scores, characters
    except Exception as e:
        if isinstance(e, (FileNotFoundError, ValueError)):
            raise
        raise RuntimeError(f"{TAG_ERROR} ソースファイルの解析中にエラーが発生しました: {e}")

def load_excluded_characters(file_path: str) -> Tuple[Optional[Set[str]], Optional[str]]:
    try:
        clean_path = file_path.strip('"\'')
        abs_path = str(P(clean_path).resolve())
        with open(abs_path, 'r', encoding='utf-8') as f:
            content = f.read()
            excluded = {name.strip() for name in content.split(',') if name.strip()}
            print(f"{TAG_OK} 除外キャラクターを読み込みました: {len(excluded)}人")
            return excluded, abs_path
    except FileNotFoundError:
        print(f"{TAG_CAUTION}: 除外キャラクターファイルが見つかりません: {file_path}")
        return None, None
    except Exception as e:
        print(f"{TAG_ERROR}: 除外キャラクターファイルの読み込み中にエラーが発生しました: {e}")
        return None, None

def create_default_exclusion_file(characters: List[str], output_path: Optional[P] = None) -> bool:
    target_path = output_path if output_path else P.cwd() / "default_excluded.txt"
    try:
        with open(target_path, 'w', encoding='utf-8') as f:
            f.write(",\n".join(characters))
        print(f"{TAG_OK}デフォルト除外ファイルを作成しました: {target_path}")
        return True
    except Exception as e:
        print(f"{TAG_ERROR}ファイル作成中にエラーが発生しました: {e}")
        return False
