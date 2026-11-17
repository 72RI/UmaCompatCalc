import time
import sys
from typing import List, Dict, Set, Optional, Tuple
from math import comb as nCr
from pathlib import Path as P
from heapq import heappush, heapreplace
from bitarray import bitarray
from bitarray.util import int2ba, ba2int
if sys.version_info >= (3, 14):
    from compression.zstd import compress, decompress
else:
    from pyzstd import compress, decompress

from umasearch.constants import TAG_OK, TAG_CAUTION, TAG_ERROR
from umasearch.parser import parse_source_file, load_excluded_characters, create_default_exclusion_file as make_default_exclusion_file
from umasearch.display import print_results as display_results

class CompatibilitySearcher:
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
        return nCr(N, 3) - nCr(N - i, 3) + nCr(N - i - 1, 2) - nCr(N - j, 2) + (k - j - 1)
    
    def _load_data_from_source(self):
        self.character_data, self.element_scores, self.characters = parse_source_file(self.source_path)
        self._build_bitmasks()
        
    def _load_excluded_characters(self, file_path: str) -> bool:
        excluded, abs_path = load_excluded_characters(file_path)
        if excluded is not None:
            self.excluded_chars = excluded
            self.last_exclude_file_path = abs_path
            return True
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
                ba_2d.extend(int2ba(score, length=8))
        for i in range(N):
            c1 = self.characters[i]
            m1 = self.character_masks[c1]
            for j in range(i + 1, N):
                c2 = self.characters[j]
                m12 = m1 & self.character_masks[c2]
                for k in range(j + 1, N):
                    c3 = self.characters[k]
                    score = self._calc_score_from_mask(m12 & self.character_masks[c3])
                    ba_3d.extend(int2ba(score, length=8))
        full_ba = ba_2d + ba_3d
        compressed_data = compress(full_ba.tobytes())
        with open(cache_path, 'wb') as file:
            file.write(compressed_data)
        print(f"{TAG_OK} キャッシュの保存が完了しました")

    def load_matrix(self, cache_path: str) -> bool:
        try:
            with open(cache_path, 'rb') as file:
                compressed_data = file.read()
            decompressed_data = decompress(compressed_data)
            full_ba = bitarray()
            full_ba.frombytes(decompressed_data)
            N = len(self.characters)
            num_2d = nCr(N, 2)
            expected_bits = (num_2d + nCr(N, 3)) * 8
            if len(full_ba) < expected_bits:
                return False
            self.ba_2d = full_ba[:num_2d * 8]
            self.ba_3d = full_ba[num_2d * 8:]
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
                if e in element_map:
                    mask |= (1 << element_map[e])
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
            return ba2int(self.ba_2d[idx * 8 : (idx + 1) * 8])
        elif n_chars == 3:
            idx = self._get_3d_idx(N, indices[0], indices[1], indices[2])
            return ba2int(self.ba_3d[idx * 8 : (idx + 1) * 8])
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
                if g == fixed_g:
                    continue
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
            if vp == v1:
                continue
            left_branch_info[vp] = self._get_branch_candidates(v1, vp, domain_4, domain_5, fixed_nodes.get(4), fixed_nodes.get(5))

        right_branch_info = {}
        for vp in v3_domain:
            if vp == v1:
                continue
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
                    if left_branch > right_branch:
                        left_branch, right_branch = right_branch, left_branch
                    assignment = (v1, left_branch[0], right_branch[0], left_branch[1], left_branch[2], right_branch[1], right_branch[2])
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
        make_default_exclusion_file(self.characters)
            
    def print_results(self, results: List[Dict], max_display: int = 5):
        display_results(results, max_display=max_display)
