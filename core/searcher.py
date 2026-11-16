"""Compatibility calculation and tree puzzle search engine."""

import time
from typing import List, Dict, Set, Optional, Tuple
from re import search, DOTALL
from math import comb as nCr
from itertools import combinations, product
from heapq import heappush, heapreplace
from pathlib import Path as P
from zlib import compress, decompress

from core.race_data import RaceDatabase

def parse_chara_data(content: str) -> Dict[str, Set[str]]:
    """Source.kt のテキストからキャラクター名と相性要素セットの辞書を抽出する"""
    chara_match = search(r'const val chara: String = """(.*?)"""', content, DOTALL)
    if not chara_match:
        return {}
    chara_lines = chara_match.group(1).strip().split('\n')
    data: Dict[str, Set[str]] = {}
    for line in chara_lines:
        line = line.strip()
        if not line or ':' not in line:
            continue
        name, elements_str = line.split(':', 1)
        name = name.strip()
        elements = {elem.strip() for elem in elements_str.split(',') if elem.strip()}
        data[name] = elements
    return data

class CompatibilitySearcher:
    """CompatibilitySearcher Class"""
    def __init__(self, source_file_path: str):
        """__init__ function"""
        self.source_path = P(source_file_path)
        self.character_data: Dict[str, Set[str]] = {}
        self.element_scores: Dict[str, int] = {}
        self.characters: List[str] = []
        self.character_masks: Dict[str, int] = {}
        self.bit_scores: List[int] = []
        self._load_data_from_source()
        self.excluded_chars: Set[str] = set()
        self.last_exclude_file_path: Optional[str] = None
        self.active_exclude_profile: Optional[str] = None
        self.b_2d: Optional[bytes] = None
        self.b_3d: Optional[bytes] = None
        self.char_to_index = {}
        self.has_matrix_cache = False
        self._score_cache = {}
        self.use_race_bonus = False
        self._race_bonus_cache: Dict[Tuple[str, str], int] = {}

    def set_use_race_bonus(self, enabled: bool):
        """set_use_race_bonus function"""
        self.use_race_bonus = enabled

    def reload_race_data(self) -> bool:
        """ファイルから最新の確定G1レースデータをリロードし、ボーナスキャッシュをクリアする"""
        reloaded = RaceDatabase.reload_from_file()
        self._race_bonus_cache.clear()
        return reloaded

    def set_excluded_characters(
        self, excluded: Set[str], profile_name: Optional[str] = None
    ) -> None:
        """プロファイル等から除外キャラクター集合を直接設定する"""
        valid_chars = set(self.characters)
        self.excluded_chars = {c.strip() for c in excluded if c.strip() in valid_chars}
        self.active_exclude_profile = profile_name

    def clear_excluded_characters(self) -> None:
        """除外キャラクター設定を解除する"""
        self.excluded_chars.clear()
        self.active_exclude_profile = None
        self.last_exclude_file_path = None

    def _get_race_bonus(self, c1: str, c2: str) -> int:
        """_get_race_bonus function"""
        if not self.use_race_bonus:
            return 0
        key = (c1, c2) if c1 <= c2 else (c2, c1)
        if key in self._race_bonus_cache:
            return self._race_bonus_cache[key]
        bonus = RaceDatabase.get_bonus_score(c1, c2)
        self._race_bonus_cache[key] = bonus
        return bonus

    def _get_2d_idx(self, num_chars: int, i: int, j: int) -> int:
        """_get_2d_idx function"""
        return i * num_chars - i * (i + 1) // 2 + j - i - 1

    def _get_3d_idx(self, num_chars: int, i: int, j: int, k: int) -> int:
        """_get_3d_idx function"""
        return nCr(num_chars, 3) - nCr(num_chars - i, 3) + nCr(num_chars - i - 1, 2) \
            - nCr(num_chars - j, 2) + (k - j - 1)

    def _load_data_from_source(self):
        """_load_data_from_source function"""
        if not self.source_path.exists():
            raise FileNotFoundError(f"ソースファイルが見つかりません: {self.source_path}")
        try:
            with open(self.source_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.character_data.clear()
            self.element_scores.clear()
            chara_data = parse_chara_data(content)
            if not chara_data:
                raise ValueError("ソースファイル内に 'const val chara' の定義が見つかりません。")
            self.character_data = chara_data
            self.characters = list(self.character_data.keys())
            print(f"キャラクターデータ読み込み: {len(self.characters)}キャラクター")
            relation_match = search(r'const val relation: String = """(.*?)"""', content, DOTALL)
            if not relation_match:
                raise ValueError("ソースファイル内に 'const val relation' の定義が見つかりません。")
            relation_lines = relation_match.group(1).strip().split('\n')
            for line in relation_lines:
                line = line.strip()
                if not line or ':' not in line:
                    continue
                element, score_str = line.split(':', 1)
                try:
                    self.element_scores[element.strip()] = int(score_str.strip())
                except ValueError:
                    print(f"要素 '{element}' の点数 '{score_str}' を数値に変換できませんでした。")
            print(f"要素スコアデータ読み込み: {len(self.element_scores)}要素")
            self._build_bitmasks()
        except Exception as e:
            raise RuntimeError(f"ソースファイルの解析中にエラーが発生しました: {e}") from e

    def load_excluded_characters(self, file_path: str) -> bool:
        """load_excluded_characters function"""
        try:
            clean_path = file_path.strip('"\'')
            abs_path = str(P(clean_path).resolve())
            with open(abs_path, 'r', encoding='utf-8') as f:
                content = f.read()
                excluded = {name.strip() for name in content.split(',') if name.strip()}
                self.excluded_chars = excluded
                self.last_exclude_file_path = abs_path
                print(f"除外キャラクターを読み込みました: {len(self.excluded_chars)}人")
                return True
        except FileNotFoundError:
            print(f"除外キャラクターファイルが見つかりません: {file_path}")
            return False
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"除外キャラクターファイルの読み込み中にエラーが発生しました: {e}")
            return False

    def get_available_characters(self) -> List[str]:
        """get_available_characters function"""
        return [c for c in self.characters if c not in self.excluded_chars]

    def build_and_save_matrix(self, cache_path: str):
        """build_and_save_matrix function"""
        b_2d = bytearray()
        b_3d = bytearray()
        for c1, c2 in combinations(self.characters, 2):
            score = self._calc_score_from_mask(self.character_masks[c1] & self.character_masks[c2])
            b_2d.append(score)
        for c1, c2, c3 in combinations(self.characters, 3):
            score = self._calc_score_from_mask(
                self.character_masks[c1] & self.character_masks[c2] & self.character_masks[c3]
            )
            b_3d.append(score)
        full_bytes = bytes(b_2d + b_3d)
        compressed_data = compress(full_bytes)
        with open(cache_path, 'wb') as file:
            file.write(compressed_data)
        print("キャッシュの保存が完了しました")

    def load_matrix(self, cache_path: str) -> bool:
        """load_matrix function"""
        try:
            with open(cache_path, 'rb') as file:
                compressed_data = file.read()
            decompressed_data = decompress(compressed_data)
            num_chars = len(self.characters)
            num_2d = nCr(num_chars, 2)
            expected_bytes = num_2d + nCr(num_chars, 3)
            if len(decompressed_data) < expected_bytes:
                return False
            self.b_2d = decompressed_data[:num_2d]
            self.b_3d = decompressed_data[num_2d:]
            self.char_to_index = {c: i for i, c in enumerate(self.characters)}
            self.has_matrix_cache = True
            print("キャッシュを読み込みました")
            return True
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"キャッシュの読み込みに失敗しました: {e}")
            return False

    def _build_bitmasks(self):
        """_build_bitmasks function"""
        all_elements = sorted(list(set().union(*self.character_data.values())))
        element_map = {e: i for i, e in enumerate(all_elements)}
        self.bit_scores = [self.element_scores.get(e, 1) for e in all_elements]
        self.character_masks = {}
        for name, elems in self.character_data.items():
            mask = 0
            for e in elems:
                if e in element_map:
                    mask |= (1 << element_map[e])
            self.character_masks[name] = mask

    def _common_elements_score(self, chars: List[str]) -> int:
        """_common_elements_score function"""
        n_chars = len(chars)
        if n_chars == 0:
            return 0
        if n_chars == 1:
            return self._calc_score_from_mask(self.character_masks.get(chars[0], 0))
        def fallback_score():
            """fallback_score function"""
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
        if not getattr(self, 'has_matrix_cache', False):
            return fallback_score()
        indices = []
        for c in chars:
            if c not in self.char_to_index:
                return fallback_score()
            indices.append(self.char_to_index[c])
        indices.sort()
        if len(set(indices)) < n_chars:
            return 0
        num_chars = len(self.characters)
        if n_chars == 2:
            idx = self._get_2d_idx(num_chars, indices[0], indices[1])
            return self.b_2d[idx]
        if n_chars == 3:
            idx = self._get_3d_idx(num_chars, indices[0], indices[1], indices[2])
            return self.b_3d[idx]
        return fallback_score()

    def _calc_score_from_mask(self, mask: int) -> int:
        """_calc_score_from_mask function"""
        if mask in self._score_cache:
            return self._score_cache[mask]
        orig_mask = mask
        score = 0
        while mask:
            lowbit = mask & -mask
            score += self.bit_scores[lowbit.bit_length() - 1]
            mask ^= lowbit
        self._score_cache[orig_mask] = score
        return score

    def _get_branch_candidates(
        self,
        v1: str,
        vp: str,
        domain_g1: List[str],
        domain_g2: List[str],
        fixed_g1: Optional[str] = None,
        fixed_g2: Optional[str] = None
    ) -> Tuple[int, List[Tuple[str, str, int]]]:
        """_get_branch_candidates function"""
        candidates = []
        if fixed_g1 and fixed_g2:
            s1 = self._common_elements_score([v1, vp, fixed_g1]) + self._get_race_bonus(vp, fixed_g1)
            s2 = self._common_elements_score([v1, vp, fixed_g2]) + self._get_race_bonus(vp, fixed_g2)
            total = s1 + s2
            return total, [(min(fixed_g1, fixed_g2), max(fixed_g1, fixed_g2), total)]
        if fixed_g1 or fixed_g2:
            fixed_g = fixed_g1 if fixed_g1 else fixed_g2
            if fixed_g is None:
                return 0, []
            domain_g = domain_g2 if fixed_g1 else domain_g1
            possible_g = [g for g in domain_g if g not in (v1, vp)]
            s1 = self._common_elements_score([v1, vp, fixed_g]) + self._get_race_bonus(vp, fixed_g)
            for g in possible_g:
                if g == fixed_g:
                    continue
                s2 = self._common_elements_score([v1, vp, g]) + self._get_race_bonus(vp, g)
                candidates.append((min(fixed_g, g), max(fixed_g, g), s1 + s2))
            sorted_candidates = sorted(candidates, key=lambda x: x[2], reverse=True)
            max_score = sorted_candidates[0][2] if sorted_candidates else 0
            return max_score, sorted_candidates
        possible_g1 = [g for g in domain_g1 if g not in (v1, vp)]
        possible_g2 = [g for g in domain_g2 if g not in (v1, vp)]
        base_mask = self.character_masks.get(v1, 0) & self.character_masks.get(vp, 0)
        if possible_g1 == possible_g2:
            single_scores = []
            for g in possible_g1:
                mask = base_mask & self.character_masks.get(g, 0)
                score = self._calc_score_from_mask(mask) + self._get_race_bonus(vp, g)
                single_scores.append((score, g))
            single_scores.sort(key=lambda x: x[0], reverse=True)
            for (s1, g1), (s2, g2) in combinations(single_scores, 2):
                candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
        else:
            g1_scores = [
                (self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)) + self._get_race_bonus(vp, g), g)
                for g in possible_g1
            ]
            g2_scores = [
                (self._calc_score_from_mask(base_mask & self.character_masks.get(g, 0)) + self._get_race_bonus(vp, g), g)
                for g in possible_g2
            ]
            for (s1, g1), (s2, g2) in product(g1_scores, g2_scores):
                if g1 == g2:
                    continue
                candidates.append((min(g1, g2), max(g1, g2), s1 + s2))
            unique_cands = {}
            for g1, g2, s in candidates:
                if (g1, g2) not in unique_cands or unique_cands[(g1, g2)] < s:
                    unique_cands[(g1, g2)] = s
            candidates = [(g1, g2, s) for (g1, g2), s in unique_cands.items()]
        sorted_candidates = sorted(candidates, key=lambda x: x[2], reverse=True)
        max_score = sorted_candidates[0][2] if sorted_candidates else 0
        return max_score, sorted_candidates

    def solve_tree_puzzle(
        self,
        fixed_nodes: Dict[int, str],
        allow_duplicates: bool,
        max_results: int = 10,
        time_limit: int = 120,
        max_per_parent: Optional[int] = None,
        domain_nodes: Optional[Dict[int, List[str]]] = None,
        use_race_bonus: Optional[bool] = None
    ) -> List[Dict]:
        """solve_tree_puzzle function"""
        if use_race_bonus is not None:
            orig_use_race_bonus = self.use_race_bonus
            self.use_race_bonus = use_race_bonus
            try:
                return self.solve_tree_puzzle(
                    fixed_nodes, allow_duplicates, max_results,
                    time_limit, max_per_parent, domain_nodes
                )
            finally:
                self.use_race_bonus = orig_use_race_bonus

        if domain_nodes is None:
            domain_nodes = {}
        start_time = time.time()
        available_chars = self.get_available_characters()
        v1 = fixed_nodes.get(1)
        if not v1:
            raise ValueError("The root node (1) is required.")
        v2_domain = [fixed_nodes[2]] if 2 in fixed_nodes else domain_nodes.get(2, available_chars)
        v3_domain = [fixed_nodes[3]] if 3 in fixed_nodes else domain_nodes.get(3, available_chars)
        domain_4 = domain_nodes.get(4, available_chars)
        domain_5 = domain_nodes.get(5, available_chars)
        domain_6 = domain_nodes.get(6, available_chars)
        domain_7 = domain_nodes.get(7, available_chars)
        left_branch_info = {}
        for vp in v2_domain:
            if vp == v1:
                continue
            left_branch_info[vp] = self._get_branch_candidates(
                v1, vp,
                domain_4, domain_5,
                fixed_nodes.get(4), fixed_nodes.get(5)
            )
        right_branch_info = {}
        for vp in v3_domain:
            if vp == v1:
                continue
            right_branch_info[vp] = self._get_branch_candidates(
                v1, vp,
                domain_6, domain_7,
                fixed_nodes.get(6), fixed_nodes.get(7)
            )
        is_symmetric_search = (
            not any(k in fixed_nodes for k in [2, 3, 4, 5, 6, 7])
            and domain_nodes.get(2) == domain_nodes.get(3)
            and domain_nodes.get(4) == domain_nodes.get(6)
            and domain_nodes.get(5) == domain_nodes.get(7)
        )
        parent_pairs = []
        v1_pair_cache = {vp: self._common_elements_score([v1, vp]) for vp in available_chars}
        for v2, v3 in product(v2_domain, v3_domain):
            if v1 in (v2, v3) or v2 == v3:
                continue
            if is_symmetric_search and v2 > v3:
                continue
            base = v1_pair_cache[v2] + v1_pair_cache[v3] + self._common_elements_score([v2, v3])
            if self.use_race_bonus:
                base += self._get_race_bonus(v2, v3)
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
                if len(results) >= max_results and (
                    base + s_left + right_branch_info[v3][0]
                ) <= min_score_in_k:
                    break
                for v6, v7, s_right in right_branch_info[v3][1]:
                    total_score = base + s_left + s_right
                    if len(results) >= max_results and total_score <= min_score_in_k:
                        break
                    left_branch = (v2, v4, v5)
                    right_branch = (v3, v6, v7)
                    if left_branch > right_branch:
                        left_branch, right_branch = right_branch, left_branch
                    assignment = (
                        v1,
                        left_branch[0],
                        right_branch[0],
                        left_branch[1],
                        left_branch[2],
                        right_branch[1],
                        right_branch[2]
                    )
                    if not allow_duplicates and len(set(assignment)) < 7:
                        continue
                    is_added = False
                    if len(results) < max_results:
                        heappush(results, (total_score, assignment))
                        is_added = True
                    elif total_score > min_score_in_k:
                        heapreplace(results, (total_score, assignment))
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

    def search_puzzle_path(
        self,
        root_character: str,
        partial_nodes: Dict[int, str],
        allow_duplicates: bool,
        domain_nodes: Optional[Dict[int, List[str]]] = None,
        use_race_bonus: Optional[bool] = None,
        **kwargs
    ) -> List[Dict]:
        """search_puzzle_path function"""
        fixed = {1: root_character}
        fixed.update(partial_nodes)
        return self.solve_tree_puzzle(
            fixed, allow_duplicates, domain_nodes=domain_nodes,
            use_race_bonus=use_race_bonus, **kwargs
        )

    def create_default_exclusion_file(self):
        """create_default_exclusion_file function"""
        output_path = P.cwd() / "default_excluded.txt"
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(",\n".join(self.characters))
            print(f"デフォルト除外ファイルを作成しました: {output_path}")
        except Exception as e: # pylint: disable=broad-exception-caught
            print(f"ファイル作成中にエラーが発生しました: {e}")
