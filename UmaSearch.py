import json, sys, time, math, unicodedata, heapq, pyzstd
from os import path, environ
from re import search, DOTALL
from pathlib import Path as P
from typing import List, Dict, Set, Optional, Tuple
from requests import get
from iro import Iro, ColorRGB, FGColor, Style
from PrettyPrint import PrettyPrintTree
from bitarray import bitarray
from bitarray.util import int2ba, ba2int

OWNER = "mee1080"
REPO = "umaishow"
BRANCH = "main"
FILE_PATH = "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt"
APP_NAME = "UmaSearch"

TAG_OK = Iro([FGColor.GREEN, "[OK] "], collect_styles_first=False).str
TAG_CAUTION = Iro([FGColor.YELLOW, "[CAUTION] "], collect_styles_first=False).str
TAG_ERROR = Iro([FGColor.RED, "[ERROR] "], collect_styles_first=False).str
TAG_INFO = Iro([FGColor.BLUE, "[INFO] "], collect_styles_first=False).str

def get_data_dir():
    return P(environ.get("LOCALAPPDATA", P.home())) / APP_NAME

def _get_settings_file():
    return get_data_dir() / "settings.json"

def _get_cache_file():
    return get_data_dir() / "matrix_cache.bin"

def load_settings():
    f = _get_settings_file()
    if not f.exists():
        return {}
    try:
        with open(f, 'r') as fp:
            return json.load(fp)
    except:
        return {}

def _load_history():
    settings = load_settings()
    return settings.get("update_history", [])

def save_settings(data):
    f = _get_settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    current_settings = load_settings()
    current_settings.update(data)
    with open(f, 'w') as fp:
        json.dump(current_settings, fp, indent=2)

def _save_history(hist):
    save_settings({"update_history": hist})

def _check_rate_limit():
    hist = _load_history()
    if not hist:
        return False
    if time.time() - hist[-1] < 180:
        return True
    return False

def _record_update_timestamp():
    hist = _load_history()
    hist.append(time.time())
    if len(hist) > 1:
        hist = hist[-1:]
    _save_history(hist)

def update_file(local_file: P, sha_file: P, force: bool = False) -> bool:
    if not force and _check_rate_limit():
        print(f"{Iro(FGColor.BRIGHT_MAGENTA, 'スキップ')} : {Iro(FGColor.BRIGHT_CYAN, '前回チェックから3分経過していないため')}")
        return False
    try:
        url = f"https://api.github.com/repos/{OWNER}/{REPO}/commits"
        params = {"path": FILE_PATH, "per_page": 1, "sha": BRANCH}
        r = get(url, params=params)
        r.raise_for_status()
        _record_update_timestamp()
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

def score2color(score, global_max_score):
    s=max(0, min(score, global_max_score)) if global_max_score else score
    if s<51:
        red, green, blue = 189, 55, 55
    elif s < 151:
        red, green, blue = 189, 189, 55
    else:
        max_s = max(global_max_score, 151)
        t = (s - 151) / (max_s - 151) if max_s > 151 else 1.0
        if t < 0.4:
            t2 = t / 0.4
            red, green, blue = 55, 189, int(135 + (189 - 135) * t2)
        else:
            t2 = (t - 0.4) / 0.6
            red, green, blue = 55, int(189 + (108 - 189) * t2), 189
    return ColorRGB(red, green, blue)

class IntegratedCompatibilitySearcher:
    def __init__(self, source_file_path: str):
        self.source_path = P(source_file_path)
        self.character_data: Dict[str, Set[str]] = {}
        self.element_scores: Dict[str, int] = {}
        self.characters: List[str] = []
        self.character_masks: Dict[str, int] = {}
        self.bit_scores: List[int] = []
        self._load_data_from_source()
        self.excluded_chars: Set[str] = set()
        self.last_exclude_file_path: Optional[str] = None
    
    def _get_2d_idx(self, N: int, i: int, j: int) -> int:
        return i * N - i * (i + 1) // 2 + j - i - 1
    
    def _get_3d_idx(self, N: int, i: int, j: int, k: int) -> int:
        return math.comb(N, 3) - math.comb(N - i, 3) + math.comb(N - i - 1, 2) - math.comb(N - j, 2) + (k - j - 1)
    
    def _load_data_from_source(self):
        if not self.source_path.exists():
            raise FileNotFoundError(f"{Iro(FGColor.RED, 'ソースファイルが見つかりません')}: {self.source_path}")
        try:
            with open(self.source_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.character_data.clear()
            self.element_scores.clear()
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
                self.character_data[name] = elements
            self.characters = list(self.character_data.keys())
            print(f"{TAG_OK} キャラクターデータ読み込み: {len(self.characters)}キャラクター")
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
                    self.element_scores[element.strip()] = int(score_str.strip())
                except ValueError: print(f"{TAG_CAUTION} : 要素 '{element}' の点数 '{score_str}' を数値に変換できませんでした。")
            print(f"{TAG_OK} 要素スコアデータ読み込み: {len(self.element_scores)}要素")
            self._build_bitmasks()
        except Exception as e:
            raise RuntimeError(f"{TAG_ERROR} ソースファイルの解析中にエラーが発生しました: {e}")
        
    def _load_excluded_characters(self, file_path: str) -> bool:
        try:
            clean_path = file_path.strip('"\'')
            abs_path = str(P(clean_path).resolve())
            with open(abs_path, 'r', encoding='utf-8') as f:
                content = f.read()
                excluded = {name.strip() for name in content.split(',') if name.strip()}
                self.excluded_chars = excluded
                self.last_exclude_file_path = abs_path
                print(f"{TAG_OK} 除外キャラクターを読み込みました: {len(self.excluded_chars)}人")
                return True
        except FileNotFoundError:
            print(f"{TAG_CAUTION}: 除外キャラクターファイルが見つかりません: {file_path}")
            return False
        except Exception as e:
            print(f"{TAG_ERROR}: 除外キャラクターファイルの読み込み中にエラーが発生しました: {e}")
            return False
        
    def _get_available_characters(self) -> List[str]:
        return [c for c in self.characters if c not in self.excluded_chars]
    
    def build_and_save_matrix(self, cache_path: str):
        N = len(self.characters)
        ba_2d = bitarray()
        ba_3d = bitarray()
        for i in range(N):
            c1 = self.characters[i]
            m1 = self.character_masks[c1]
            for j in range(i + 1, N):
                c2 = self.characters[j]
                score = self._calc_score_from_mask(m1 & self.character_masks[c2])
                ba_2d.extend(int2ba(score, length=6))
        for i in range(N):
            c1 = self.characters[i]
            m1 = self.character_masks[c1]
            for j in range(i + 1, N):
                c2 = self.characters[j]
                m12 = m1 & self.character_masks[c2]
                for k in range(j + 1, N):
                    c3 = self.characters[k]
                    score = self._calc_score_from_mask(m12 & self.character_masks[c3])
                    ba_3d.extend(int2ba(score, length=6))
        full_ba = ba_2d + ba_3d
        compressed_data = pyzstd.compress(full_ba.tobytes())
        with open(cache_path, 'wb') as file:
            file.write(compressed_data)
        print(f"{TAG_OK} キャッシュの保存が完了しました")

    def load_matrix(self, cache_path: str) -> bool:
        try:
            with open(cache_path, 'rb') as file:
                compressed_data = file.read()
            decompressed_data = pyzstd.decompress(compressed_data)
            full_ba = bitarray()
            full_ba.frombytes(decompressed_data)
            N = len(self.characters)
            num_2d = math.comb(N, 2)
            expected_bits = (num_2d + math.comb(N, 3)) * 6
            if len(full_ba) < expected_bits:
                return False
            self.ba_2d = full_ba[:num_2d * 6]
            self.ba_3d = full_ba[num_2d * 6:]
            self.char_to_index = {c: i for i, c in enumerate(self.characters)}
            self.has_matrix_cache = True
            print(f"{TAG_OK} キャッシュを読み込みました")
            return True
        except Exception as e:
            print(f"{TAG_ERROR} キャッシュの読み込みに失敗しました: {e}")
            return False
        
    def _build_bitmasks(self):
        all_elements = sorted(list(set().union(*self.character_data.values())))
        element_map = {e: i for i, e in enumerate(all_elements)}
        self.bit_scores = [self.element_scores.get(e, 1) for e in all_elements]
        self.character_masks = {}
        for name, elems in self.character_data.items():
            mask = 0
            for e in elems:
                if e in element_map: mask |= (1 << element_map[e])
            self.character_masks[name] = mask

    def _original_common_elements_score(self, chars: List[str]) -> int:
        if not chars:
            return 0
        first = chars[0]
        if first not in self.character_masks:
            return 0
        mask = self.character_masks[first]
        for c in chars[1:]:
            if c not in self.character_masks:
                return 0
            mask &= self.character_masks[c]
            if mask == 0:
                return 0
        return self._calc_score_from_mask(mask)
    
    def _common_elements_score(self, chars: List[str]) -> int:
        n_chars = len(chars)
        if n_chars == 0:
            return 0
        if n_chars == 1:
            return self._calc_score_from_mask(self.character_masks.get(chars[0], 0))
        if not getattr(self, 'has_matrix_cache', False):
            return self._original_common_elements_score(chars)
        indices = []
        for c in chars:
            if c not in self.char_to_index:
                return self._original_common_elements_score(chars)
            indices.append(self.char_to_index[c])
        indices.sort()
        if len(set(indices)) < n_chars:
            return 0
        N = len(self.characters)
        if n_chars == 2:
            idx = self._get_2d_idx(N, indices[0], indices[1])
            return ba2int(self.ba_2d[idx * 6 : (idx + 1) * 6])
        elif n_chars == 3:
            idx = self._get_3d_idx(N, indices[0], indices[1], indices[2])
            return ba2int(self.ba_3d[idx * 6 : (idx + 1) * 6])
        else:
            return self._original_common_elements_score(chars)
        
    def _calc_score_from_mask(self, mask: int) -> int:
        score = 0
        while mask:
            lowbit = mask & -mask
            score += self.bit_scores[lowbit.bit_length() - 1]
            mask ^= lowbit
        return score
    
    def _get_branch_candidates(self, v1: str, vp: str, domain_g1: List[str], domain_g2: List[str], fixed_g1: Optional[str] = None, fixed_g2: Optional[str] = None) -> Tuple[int, List[Tuple[str, str, int]]]:
        candidates = []
        if fixed_g1 and fixed_g2:
            s1 = self._common_elements_score([v1, vp, fixed_g1])
            s2 = self._common_elements_score([v1, vp, fixed_g2])
            total = s1 + s2
            return total, [(min(fixed_g1, fixed_g2), max(fixed_g1, fixed_g2), total)]
        elif fixed_g1 or fixed_g2:
            fixed_g = fixed_g1 if fixed_g1 else fixed_g2
            domain_g = domain_g2 if fixed_g1 else domain_g1
            possible_g = [g for g in domain_g if g not in (v1, vp)]
            s1 = self._common_elements_score([v1, vp, fixed_g])
            for g in possible_g:
                if g == fixed_g: continue
                s2 = self._common_elements_score([v1, vp, g])
                candidates.append((min(fixed_g, g), max(fixed_g, g), s1 + s2))
        else:
            possible_g1 = [g for g in domain_g1 if g not in (v1, vp)]
            possible_g2 = [g for g in domain_g2 if g not in (v1, vp)]
            base_mask = self.character_masks.get(v1, 0) & self.character_masks.get(vp, 0)
            if possible_g1 == possible_g2:
                single_scores = []
                for g in possible_g1:
                    mask = base_mask & self.character_masks.get(g, 0)
                    single_scores.append((self._calc_score_from_mask(mask), g))
                single_scores.sort(key=lambda x: x[0], reverse=True)
                for i in range(len(single_scores)):
                    s1, g1 = single_scores[i]
                    for j in range(i + 1, len(single_scores)):
                        s2, g2 = single_scores[j]
                        candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
            else:
                g1_scores = [(self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)), g) for g in possible_g1]
                g2_scores = [(self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)), g) for g in possible_g2]
                for s1, g1 in g1_scores:
                    for s2, g2 in g2_scores:
                        if g1 == g2: continue
                        candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
                unique_cands = {}
                for g1, g2, s in candidates:
                    if (g1, g2) not in unique_cands or unique_cands[(g1, g2)] < s:
                        unique_cands[(g1, g2)] = s
                candidates = [(g1, g2, s) for (g1, g2), s in unique_cands.items()]
        sorted_candidates = sorted(candidates, key=lambda x: x[2], reverse=True)
        max_score = sorted_candidates[0][2] if sorted_candidates else 0
        return max_score, sorted_candidates
    
    def solve_tree_puzzle(self, fixed_nodes: Dict[int, str], allow_duplicates: bool, max_results: int = 10, time_limit: int = 120, max_per_parent: Optional[int] = None, domain_nodes: Dict[int, List[str]] = None) -> List[Dict]:
        if domain_nodes is None: domain_nodes = {}
        start_time = time.time()
        available_chars = self._get_available_characters()
        v1 = fixed_nodes.get(1)
        if not v1: raise ValueError("The root node (1) is required.")
        v2_domain = [fixed_nodes[2]] if 2 in fixed_nodes else domain_nodes.get(2, available_chars)
        v3_domain = [fixed_nodes[3]] if 3 in fixed_nodes else domain_nodes.get(3, available_chars)
        domain_4 = domain_nodes.get(4, available_chars)
        domain_5 = domain_nodes.get(5, available_chars)
        domain_6 = domain_nodes.get(6, available_chars)
        domain_7 = domain_nodes.get(7, available_chars)
        left_branch_info = {}
        for vp in v2_domain:
            if vp == v1: continue
            left_branch_info[vp] = self._get_branch_candidates(v1, vp, domain_4, domain_5, fixed_nodes.get(4), fixed_nodes.get(5))

        right_branch_info = {}
        for vp in v3_domain:
            if vp == v1: continue
            right_branch_info[vp] = self._get_branch_candidates(v1, vp, domain_6, domain_7, fixed_nodes.get(6), fixed_nodes.get(7))

        is_symmetric_search = (
            not any(k in fixed_nodes for k in [2, 3, 4, 5, 6, 7]) and
            domain_nodes.get(2) == domain_nodes.get(3) and
            domain_nodes.get(4) == domain_nodes.get(6) and
            domain_nodes.get(5) == domain_nodes.get(7)
        )
        parent_pairs = []
        v1_pair_cache = {vp: self._common_elements_score([v1, vp]) for vp in available_chars}
        for v2 in v2_domain:
            if v2 == v1:
                continue
            for v3 in v3_domain:
                if v3 in (v1, v2):
                    continue
                if is_symmetric_search and v2 > v3:
                    continue
                base = v1_pair_cache[v2] + v1_pair_cache[v3] + self._common_elements_score([v2, v3])
                ub = base + left_branch_info[v2][0] + right_branch_info[v3][0]
                parent_pairs.append((ub, base, v2, v3))
        parent_pairs.sort(key=lambda x: x[0], reverse=True)
        results = []
        min_score_in_k = -1
        count = 0
        for ub, base, v2, v3 in parent_pairs:
            count += 1
            if count % 100 == 0 and time.time() - start_time > time_limit:
                print("The time limit has been reached.")
                break
            if len(results) >= max_results and ub <= min_score_in_k:
                break
            pair_count = 0
            for v4, v5, s_left in left_branch_info[v2][1]:
                if max_per_parent is not None and pair_count >= max_per_parent:
                    break
                if len(results) >= max_results and (base + s_left + right_branch_info[v3][0]) <= min_score_in_k:
                    break
                for v6, v7, s_right in right_branch_info[v3][1]:
                    total_score = base + s_left + s_right
                    if len(results) >= max_results and total_score <= min_score_in_k:
                        break
                    left_branch = (v2, v4, v5)
                    right_branch = (v3, v6, v7)
                    if left_branch > right_branch: left_branch, right_branch = right_branch, left_branch
                    assignment = (v1, left_branch[0], right_branch[0], left_branch[1], left_branch[2], right_branch[1], right_branch[2])
                    if not allow_duplicates and len(set(assignment)) < 7:
                        continue
                    is_added = False
                    if len(results) < max_results:
                        heapq.heappush(results, (total_score, assignment))
                        is_added = True
                    elif total_score > min_score_in_k:
                        heapq.heapreplace(results, (total_score, assignment))
                        min_score_in_k = results[0][0]
                        is_added = True
                    if len(results) >= max_results:
                        min_score_in_k = results[0][0]
                    if is_added:
                        pair_count += 1
                        if max_per_parent is not None and pair_count >= max_per_parent:
                            break
        final_list = sorted(results, key=lambda x: x[0], reverse=True)
        return [{"score": r[0], "assignment": r[1]} for r in final_list]
    
    def search_by_root(self, root_character: str, allow_duplicates: bool, **kwargs) -> List[Dict]:
        fixed = {1: root_character}
        return self.solve_tree_puzzle(fixed, allow_duplicates, **kwargs)
    
    def search_best_grandparents(self, root_character: str, parent1: str, parent2: str, allow_duplicates: bool, **kwargs) -> List[Dict]:
        p1, p2 = min(parent1, parent2), max(parent1, parent2)
        fixed = {1: root_character, 2: p1, 3: p2}
        return self.solve_tree_puzzle(fixed, allow_duplicates, **kwargs)
    
    def search_puzzle_path(self, root_character: str, partial_nodes: Dict[int, str], allow_duplicates: bool, domain_nodes: Dict[int, List[str]] = None, **kwargs) -> List[Dict]:
        fixed = {1: root_character}
        fixed.update(partial_nodes)
        return self.solve_tree_puzzle(fixed, allow_duplicates, domain_nodes=domain_nodes, **kwargs)
    
    def create_default_exclusion_file(self):
        output_path = P.cwd() / "default_excluded.txt"
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(",\n".join(self.characters))
            print(f"{TAG_OK}デフォルト除外ファイルを作成しました: {output_path}")
        except Exception as e:
            print(f"{TAG_ERROR}ファイル作成中にエラーが発生しました: {e}")
            
    def print_results(self, results: List[Dict], max_display: int = 5):
        sys.stdout.flush()
        if not results:
            print(f"{TAG_CAUTION}結果が見つかりませんでした。")
            return
        settings = load_settings()
        global_max_score = settings.get("global_max_score", 0)
        class PrintNode:
            def __init__(self, val):
                self.val = val
                self.children = []
        pt = PrettyPrintTree(lambda x: x.children, lambda x: x.val, color='', orientation=PrettyPrintTree.Horizontal)
        print("="*20 + "  探索結果  " + "="*20)
        for i, tree in enumerate(results[:max_display]):
            assignment = tree['assignment']
            score = tree['score']
            score_color = score2color(score, global_max_score)
            score_text = Iro([score_color, f"{int(score)}"], disable_rgb=False).str
            print(f"[順位 {i+1}] スコア: {score_text}")
            n1 = PrintNode(assignment[0])
            n2 = PrintNode(assignment[1])
            n3 = PrintNode(assignment[2])
            n4 = PrintNode(assignment[3])
            n5 = PrintNode(assignment[4])
            n6 = PrintNode(assignment[5])
            n7 = PrintNode(assignment[6])
            n1.children = [n2, n3]
            n2.children = [n4, n5]
            n3.children = [n6, n7]
            pt(n1)
            print()
        sys.stdout.flush()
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
        searcher = IntegratedCompatibilitySearcher(str(local_file))
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"{TAG_ERROR}: {e}")
        return
    except Exception as e:
        print(f"{TAG_ERROR}: {e}")
        return

    cache_file = _get_cache_file()
    settings = load_settings()
    needs_max_calc = is_updated or ("global_max_score" not in settings)

    if is_updated or not cache_file.exists():
        searcher.build_and_save_matrix(cache_file)
        searcher.load_matrix(cache_file)
    elif cache_file.exists():
        try:
            searcher.load_matrix(cache_file)
        except Exception as e:
            print(f"{TAG_ERROR}: キャッシュの読み込み中にエラーが発生しました: {e}")
            return

    if needs_max_calc:
        print(f"\n{TAG_INFO} {Iro(Style.SLOW_BLINK, '少々お待ちください...')}")
        backup_excludes = searcher.excluded_chars.copy()
        searcher.excluded_chars = set()
        global_max_score = settings.get("global_max_score", 0)
        total_chars = len(searcher.characters)
        max_pair_score = 0
        for i in range(total_chars):
            c1 = searcher.characters[i]
            for j in range(i + 1, total_chars):
                c2 = searcher.characters[j]
                s = searcher._common_elements_score([c1, c2])
                if s > max_pair_score:
                    max_pair_score = s
        for i, chara in enumerate(searcher.characters):
            max_s_v1 = max((searcher._common_elements_score([chara, x]) for x in searcher.characters if x != chara), default=0)
            theoretical_ub = 6 * max_s_v1 + max_pair_score
            if theoretical_ub <= global_max_score:
                print(f"\r {i+1}/{total_chars}", end="", flush=True) # print(f"\r進捗: {i+1}/{total_chars} (暫定最大スコア: {global_max_score})", end="", flush=True)
                continue
            results = searcher.search_by_root(root_character=chara, allow_duplicates=False, max_results=1, time_limit=10)
            if results:
                score = results[0]['score']
                if score > global_max_score:
                    global_max_score = score
            print(f"\r {i+1}/{total_chars}", end="", flush=True) # print(f"\r進捗: {i+1}/{total_chars} (暫定最大スコア: {global_max_score})", end="", flush=True)
        print(f"\n{TAG_OK}") # print(f"\n{TAG_OK} 最大スコアを算出・保存しました: {global_max_score}")
        save_settings({"global_max_score": global_max_score})
        searcher.excluded_chars = backup_excludes
    # else: print(f"{TAG_INFO} 現在の最大スコア基準値: {settings.get('global_max_score')}")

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
        else: print("無効なモードが選択されました。")
if __name__ == "__main__":
    main()