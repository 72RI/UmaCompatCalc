"""Compatibility calculation and tree puzzle search engine (Python 3.15+)."""

from collections import Counter
from heapq import heappop, heappush, heapreplace
from operator import itemgetter
from pathlib import Path as P
import re
import time

from core.race_data import RaceDatabase

_CHARA_PATTERN = re.compile(r'const val chara: String = """(.*?)"""', re.DOTALL)
_RELATION_PATTERN = re.compile(r'const val relation: String = """(.*?)"""', re.DOTALL)


def parse_chara_data(content: str) -> dict[str, set[str]]:
    """Source.kt のテキストからキャラクター名と相性要素セットの辞書を抽出する。"""
    chara_match = _CHARA_PATTERN.search(content)
    if not chara_match:
        return {}
    chara_lines = chara_match.group(1).strip().split("\n")
    data: dict[str, set[str]] = {}
    for line in chara_lines:
        line = line.strip()
        if not line or ":" not in line:
            continue
        name, elements_str = line.split(":", 1)
        name = name.strip()
        elements = {elem.strip() for elem in elements_str.split(",") if elem.strip()}
        data[name] = elements
    return data


class _LazySameDomainBranch:
    """同一ドメイン祖父母ペア (g1_id, g2_id, score) を厳密なスコア降順で遅延生成する。"""

    __slots__ = ("single_scores", "n", "max_score", "cache", "_heap", "_ranks")

    def __init__(self, single_scores: list[tuple[int, int]], ranks: list[int]):
        self.single_scores = single_scores
        self.n = len(single_scores)
        self._ranks = ranks
        self.cache: list[tuple[int, int, int]] = []
        if self.n >= 2:
            s0 = single_scores[0][0]
            s1 = single_scores[1][0]
            self.max_score = s0 + s1
            self._heap: list[tuple[int, int, int]] = [(-(s0 + s1), 0, 1)]
        else:
            self.max_score = 0
            self._heap = []

    def get(self, idx: int) -> tuple[int, int, int] | None:
        """idx 番目（0-indexed）の高スコア祖父母ペアを返す。"""
        cache = self.cache
        if idx < len(cache):
            return cache[idx]
        heap = self._heap
        ss = self.single_scores
        n = self.n
        ranks = self._ranks
        while len(cache) <= idx:
            if not heap:
                return None
            neg_s, i, j = heappop(heap)
            g1 = ss[i][1]
            g2 = ss[j][1]
            if ranks[g1] <= ranks[g2]:
                cache.append((g1, g2, -neg_s))
            else:
                cache.append((g2, g1, -neg_s))
            nj = j + 1
            if nj < n:
                heappush(heap, (-(ss[i][0] + ss[nj][0]), i, nj))
            if j == i + 1:
                ni = i + 1
                ni2 = ni + 1
                if ni2 < n:
                    heappush(heap, (-(ss[ni][0] + ss[ni2][0]), ni, ni2))
        return cache[idx]


class _LazyDiffDomainBranch:
    """異なるドメイン間のユニーク祖父母ペア (g1_id, g2_id, score) を厳密なスコア降順で遅延生成する。"""

    __slots__ = ("s1", "s2", "n1", "n2", "max_score", "cache", "_heap", "_seen", "_ranks")

    def __init__(
        self,
        s1: list[tuple[int, int]],
        s2: list[tuple[int, int]],
        ranks: list[int],
    ):
        self.s1 = s1
        self.s2 = s2
        self.n1 = len(s1)
        self.n2 = len(s2)
        self._ranks = ranks
        self.cache: list[tuple[int, int, int]] = []
        self._seen: set[int] = set()
        if self.n1 > 0 and self.n2 > 0:
            self._heap: list[tuple[int, int, int]] = [(-(s1[0][0] + s2[0][0]), 0, 0)]
            first = self.get(0)
            self.max_score = first[2] if first is not None else 0
        else:
            self._heap = []
            self.max_score = 0

    def get(self, idx: int) -> tuple[int, int, int] | None:
        """idx 番目（0-indexed）の高スコア祖父母ペアを返す。"""
        cache = self.cache
        if idx < len(cache):
            return cache[idx]
        heap = self._heap
        s1 = self.s1
        s2 = self.s2
        n1 = self.n1
        n2 = self.n2
        seen = self._seen
        ranks = self._ranks
        while len(cache) <= idx:
            if not heap:
                return None
            neg_s, i, j = heappop(heap)
            nj = j + 1
            if nj < n2:
                heappush(heap, (-(s1[i][0] + s2[nj][0]), i, nj))
            if j == 0:
                ni = i + 1
                if ni < n1:
                    heappush(heap, (-(s1[ni][0] + s2[0][0]), ni, 0))
            g1 = s1[i][1]
            g2 = s2[j][1]
            if g1 == g2:
                continue
            if ranks[g1] <= ranks[g2]:
                lo, hi = g1, g2
            else:
                lo, hi = g2, g1
            pair_key = (lo << 16) | hi
            if pair_key in seen:
                continue
            seen.add(pair_key)
            cache.append((lo, hi, -neg_s))
        return cache[idx]


class _StaticBranch:
    """固定ノード指定時など候補数が少ない場合に使用する事前ソート済み枝。"""

    __slots__ = ("max_score", "cache")

    def __init__(self, items: list[tuple[int, int, int]]):
        self.cache = items
        self.max_score = items[0][2] if items else 0

    def get(self, idx: int) -> tuple[int, int, int] | None:
        """idx 番目の候補を返す。"""
        return self.cache[idx] if idx < len(self.cache) else None


class CompatibilitySearcher:
    """ウマ娘継承ツリーの相性計算および厳密最良優先探索エンジン。"""

    def __init__(self, source_file_path: str):
        """Source.kt を読み込み、圧縮ビットマスクと 2 体相性テーブルを初期化する。"""
        self.source_path = P(source_file_path)
        self.character_data: dict[str, set[str]] = {}
        self.element_scores: dict[str, int] = {}
        self.characters: list[str] = []
        self.char_to_index: dict[str, int] = {}
        self._char_ranks: list[int] = []
        self._single_char_scores: dict[str, int] = {}
        self._masks2: list[int] = []
        self._deltas2: tuple[tuple[int, int], ...] = ()
        self._masks3: list[int] = []
        self._deltas3: tuple[tuple[int, int], ...] = ()
        self._score_2d_table: list[list[int]] = []
        self._last_v1_3d_cache: tuple[int, list[list[int]]] | None = None
        self.excluded_chars: set[str] = set()
        self.last_exclude_file_path: str | None = None
        self.active_exclude_profile: str | None = None
        self.use_race_bonus = False
        self._race_bonus_table: list[list[int]] = []
        self._race_table_built = False

        self._load_data_from_source()

    def set_use_race_bonus(self, enabled: bool) -> None:
        """共通 G1 レースボーナス考慮フラグを切り替える。"""
        self.use_race_bonus = enabled

    def reload_race_data(self) -> bool:
        """ファイルから最新の確定 G1 レースデータをリロードし、ボーナステーブルを無効化する。"""
        reloaded = RaceDatabase.reload_from_file()
        self._race_table_built = False
        return reloaded

    def set_excluded_characters(
        self, excluded: set[str], profile_name: str | None = None
    ) -> None:
        """プロファイル等から除外キャラクター集合を直接設定する。"""
        valid_chars = self.char_to_index
        self.excluded_chars = {s for c in excluded if (s := c.strip()) in valid_chars}
        self.active_exclude_profile = profile_name

    def clear_excluded_characters(self) -> None:
        """除外キャラクター設定を解除する。"""
        self.excluded_chars.clear()
        self.active_exclude_profile = None
        self.last_exclude_file_path = None

    def _ensure_race_bonus_table(self) -> None:
        """全キャラクター対の共通 G1 レースボーナステーブルを 44bit 整数マスクで構築する。"""
        if self._race_table_built:
            return
        n = len(self.characters)
        g1_map = RaceDatabase.DEFAULT_G1_RACES
        race_bits: dict[str, int] = {}
        rmasks = [0] * n
        for i, c in enumerate(self.characters):
            races = g1_map.get(c)
            if races:
                rm = 0
                for r in races:
                    bit = race_bits.get(r)
                    if bit is None:
                        bit = 1 << len(race_bits)
                        race_bits[r] = bit
                    rm |= bit
                rmasks[i] = rm

        rb_table = [[0] * n for _ in range(n)]
        for i in range(n):
            ri = rmasks[i]
            if not ri:
                continue
            row_i = rb_table[i]
            for j in range(i + 1, n):
                common = ri & rmasks[j]
                if common:
                    bonus = common.bit_count() * 3
                    row_i[j] = bonus
                    rb_table[j][i] = bonus
        self._race_bonus_table = rb_table
        self._race_table_built = True

    def _get_race_bonus(self, c1: str, c2: str) -> int:
        """2 頭間の共通 G1 レースボーナスを返す。"""
        if not self.use_race_bonus:
            return 0
        self._ensure_race_bonus_table()
        i1 = self.char_to_index.get(c1)
        i2 = self.char_to_index.get(c2)
        if i1 is not None and i2 is not None:
            return self._race_bonus_table[i1][i2]
        return RaceDatabase.get_bonus_score(c1, c2)

    def _load_data_from_source(self) -> None:
        """Source.kt をパースしてキャラクターデータ・重み・圧縮ビットマスクを構築する。"""
        if not self.source_path.exists():
            raise FileNotFoundError(f"ソースファイルが見つかりません: {self.source_path}")
        try:
            content = self.source_path.read_text(encoding="utf-8")
            self.character_data.clear()
            self.element_scores.clear()
            chara_data = parse_chara_data(content)
            if not chara_data:
                raise ValueError("ソースファイル内に 'const val chara' の定義が見つかりません。")
            self.character_data = chara_data
            self.characters = list(self.character_data.keys())
            print(f"キャラクターデータ読み込み: {len(self.characters)}キャラクター")

            relation_match = _RELATION_PATTERN.search(content)
            if not relation_match:
                raise ValueError("ソースファイル内に 'const val relation' の定義が見つかりません。")
            for line in relation_match.group(1).strip().split("\n"):
                line = line.strip()
                if not line or ":" not in line:
                    continue
                element, score_str = line.split(":", 1)
                try:
                    self.element_scores[element.strip()] = int(score_str.strip())
                except ValueError:
                    print(f"要素 '{element}' の点数 '{score_str}' を数値に変換できませんでした。")
            print(f"要素スコアデータ読み込み: {len(self.element_scores)}要素")

            self._build_bitmasks()
            self._build_2d_score_table()
            self._last_v1_3d_cache = None
            self._race_table_built = False
        except Exception as e:
            raise RuntimeError(f"ソースファイルの解析中にエラーが発生しました: {e}") from e

    def load_excluded_characters(self, file_path: str) -> bool:
        """外部テキストファイルから除外キャラクターを読み込む。"""
        try:
            clean_path = file_path.strip("\"'")
            abs_path = str(P(clean_path).resolve())
            content = P(abs_path).read_text(encoding="utf-8")
            self.excluded_chars = {name.strip() for name in content.split(",") if name.strip()}
            self.last_exclude_file_path = abs_path
            print(f"除外キャラクターを読み込みました: {len(self.excluded_chars)}人")
            return True
        except FileNotFoundError:
            print(f"除外キャラクターファイルが見つかりません: {file_path}")
            return False
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"除外キャラクターファイルの読み込み中にエラーが発生しました: {e}")
            return False

    def get_available_characters(self) -> list[str]:
        """除外キャラクターを除いた利用可能キャラクター一覧を返す。"""
        excluded = self.excluded_chars
        if not excluded:
            return list(self.characters)
        return [c for c in self.characters if c not in excluded]

    def _build_bitmasks(self) -> None:
        """出現頻度で剪定した 2D/3D 用圧縮ビットマスクと重み差分マスクを構築する。"""
        self.char_to_index = {c: i for i, c in enumerate(self.characters)}
        rank_map = {name: r for r, name in enumerate(sorted(self.characters))}
        self._char_ranks = [rank_map[c] for c in self.characters]

        es = self.element_scores
        self._single_char_scores = {
            name: sum(es.get(e, 1) for e in elems)
            for name, elems in self.character_data.items()
        }

        freq = Counter(e for elems in self.character_data.values() for e in elems)

        def _build_compact(min_freq: int) -> tuple[list[int], tuple[tuple[int, int], ...]]:
            elems_filtered = [e for e, cnt in freq.items() if cnt >= min_freq]
            elems_filtered.sort(key=lambda e: (es.get(e, 1) == 1, es.get(e, 1), e))
            emap = {e: idx for idx, e in enumerate(elems_filtered)}
            w_masks: dict[int, int] = {}
            for e, idx in emap.items():
                w = es.get(e, 1)
                if w != 1:
                    w_masks[w] = w_masks.get(w, 0) | (1 << idx)
            deltas = tuple((w - 1, wm) for w, wm in sorted(w_masks.items()))
            masks: list[int] = []
            for name in self.characters:
                m = 0
                for e in self.character_data[name]:
                    bit = emap.get(e)
                    if bit is not None:
                        m |= 1 << bit
                masks.append(m)
            return masks, deltas

        self._masks2, self._deltas2 = _build_compact(2)
        self._masks3, self._deltas3 = _build_compact(3)

    @staticmethod
    def _score_mask(mask: int, deltas: tuple[tuple[int, int], ...]) -> int:
        """int.bit_count() によりビットマスクの合計スコアを O(重み種類数) で算出する。"""
        if not mask:
            return 0
        score = mask.bit_count()
        for delta, wm in deltas:
            sub = mask & wm
            if sub:
                score += delta * sub.bit_count()
        return score

    def _build_2d_score_table(self) -> None:
        """全キャラクター対の 2 体共通相性スコアテーブルを事前構築する。"""
        n = len(self.characters)
        masks2 = self._masks2
        deltas2 = self._deltas2
        table = [[0] * n for _ in range(n)]
        for i in range(n):
            mi = masks2[i]
            if not mi:
                continue
            row_i = table[i]
            for j in range(i + 1, n):
                m = mi & masks2[j]
                if m:
                    s = m.bit_count()
                    for delta, wm in deltas2:
                        sub = m & wm
                        if sub:
                            s += delta * sub.bit_count()
                    row_i[j] = s
                    table[j][i] = s
        self._score_2d_table = table

    def _get_v1_3d_table(self, v1_id: int) -> list[list[int]]:
        """子キャラクター v1_id に対する 3 体共通相性テーブル c3[vp][g] を取得（1 件キャッシュ）。"""
        cached = self._last_v1_3d_cache
        if cached is not None and cached[0] == v1_id:
            return cached[1]

        n = len(self.characters)
        m_v1 = self._masks3[v1_id]
        table = [[0] * n for _ in range(n)]
        if not m_v1:
            self._last_v1_3d_cache = (v1_id, table)
            return table

        v1_masks = [m_v1 & m for m in self._masks3]
        v1_masks[v1_id] = 0
        active_deltas = tuple(
            (d, masked) for d, wm in self._deltas3 if (masked := m_v1 & wm)
        )

        n_d = len(active_deltas)
        if n_d == 0:
            for i in range(n - 1):
                mi = v1_masks[i]
                if not mi:
                    continue
                row_i = table[i]
                for j in range(i + 1, n):
                    m = mi & v1_masks[j]
                    if m:
                        s = m.bit_count()
                        row_i[j] = s
                        table[j][i] = s
        elif n_d == 1:
            d0, wm0 = active_deltas[0]
            for i in range(n - 1):
                mi = v1_masks[i]
                if not mi:
                    continue
                row_i = table[i]
                mi_w0 = mi & wm0
                if mi_w0:
                    for j in range(i + 1, n):
                        mj = v1_masks[j]
                        m = mi & mj
                        if m:
                            sub0 = mi_w0 & mj
                            s = m.bit_count() + (d0 * sub0.bit_count() if sub0 else 0)
                            row_i[j] = s
                            table[j][i] = s
                else:
                    for j in range(i + 1, n):
                        m = mi & v1_masks[j]
                        if m:
                            s = m.bit_count()
                            row_i[j] = s
                            table[j][i] = s
        elif n_d == 2:
            (d0, wm0), (d1, wm1) = active_deltas
            for i in range(n - 1):
                mi = v1_masks[i]
                if not mi:
                    continue
                row_i = table[i]
                mi_w0 = mi & wm0
                mi_w1 = mi & wm1
                for j in range(i + 1, n):
                    mj = v1_masks[j]
                    m = mi & mj
                    if m:
                        s = m.bit_count()
                        if mi_w0:
                            sub0 = mi_w0 & mj
                            if sub0:
                                s += d0 * sub0.bit_count()
                        if mi_w1:
                            sub1 = mi_w1 & mj
                            if sub1:
                                s += d1 * sub1.bit_count()
                        row_i[j] = s
                        table[j][i] = s
        else:
            for i in range(n - 1):
                mi = v1_masks[i]
                if not mi:
                    continue
                row_i = table[i]
                row_deltas = tuple((d, sub) for d, wm in active_deltas if (sub := mi & wm))
                for j in range(i + 1, n):
                    mj = v1_masks[j]
                    m = mi & mj
                    if m:
                        s = m.bit_count()
                        for d, dwm in row_deltas:
                            sub = dwm & mj
                            if sub:
                                s += d * sub.bit_count()
                        row_i[j] = s
                        table[j][i] = s

        self._last_v1_3d_cache = (v1_id, table)
        return table

    def _common_elements_score(self, chars: list[str]) -> int:
        """指定されたキャラクター群の共通相性スコアを返す。"""
        n_chars = len(chars)
        if n_chars == 0:
            return 0
        if n_chars == 1:
            return self._single_char_scores.get(chars[0], 0)
        c2i = self.char_to_index
        if n_chars == 2:
            i0 = c2i.get(chars[0])
            i1 = c2i.get(chars[1])
            if i0 is None or i1 is None or i0 == i1:
                return 0
            return self._score_2d_table[i0][i1]
        if n_chars == 3:
            i0 = c2i.get(chars[0])
            i1 = c2i.get(chars[1])
            i2 = c2i.get(chars[2])
            if i0 is None or i1 is None or i2 is None:
                return 0
            if i0 == i1 or i0 == i2 or i1 == i2:
                return 0
            m = self._masks3[i0] & self._masks3[i1] & self._masks3[i2]
            return self._score_mask(m, self._deltas3)

        # 4 キャラ以上（汎用パス）
        first_idx = c2i.get(chars[0])
        if first_idx is None:
            return 0
        mask = self._masks3[first_idx]
        for c in chars[1:]:
            ci = c2i.get(c)
            if ci is None:
                return 0
            mask &= self._masks3[ci]
            if not mask:
                return 0
        return self._score_mask(mask, self._deltas3)

    def _make_branch(
        self,
        v1_id: int,
        vp_id: int,
        c3_row: list[int],
        rb_row: list[int] | None,
        dom_g1_ids: list[int],
        dom_g2_ids: list[int],
        fixed_g1_id: int | None,
        fixed_g2_id: int | None,
        allow_duplicates: bool,
    ) -> _LazySameDomainBranch | _LazyDiffDomainBranch | _StaticBranch:
        """親 vp_id に対する祖父母候補枝（遅延最良優先または静的枝）を生成する。"""
        ranks = self._char_ranks

        if fixed_g1_id is not None and fixed_g2_id is not None:
            if not allow_duplicates and (
                fixed_g1_id == fixed_g2_id
                or fixed_g1_id in (v1_id, vp_id)
                or fixed_g2_id in (v1_id, vp_id)
            ):
                return _StaticBranch([])
            s1 = c3_row[fixed_g1_id] + (rb_row[fixed_g1_id] if rb_row is not None else 0)
            s2 = c3_row[fixed_g2_id] + (rb_row[fixed_g2_id] if rb_row is not None else 0)
            if ranks[fixed_g1_id] <= ranks[fixed_g2_id]:
                return _StaticBranch([(fixed_g1_id, fixed_g2_id, s1 + s2)])
            return _StaticBranch([(fixed_g2_id, fixed_g1_id, s1 + s2)])

        if fixed_g1_id is not None or fixed_g2_id is not None:
            fg = fixed_g1_id if fixed_g1_id is not None else fixed_g2_id
            assert fg is not None
            if not allow_duplicates and fg in (v1_id, vp_id):
                return _StaticBranch([])
            dom = dom_g2_ids if fixed_g1_id is not None else dom_g1_ids
            s1 = c3_row[fg] + (rb_row[fg] if rb_row is not None else 0)
            r_fg = ranks[fg]
            items: list[tuple[int, int, int]] = []
            if rb_row is None:
                for g in dom:
                    if g == v1_id or g == vp_id or g == fg:
                        continue
                    total = s1 + c3_row[g]
                    if r_fg <= ranks[g]:
                        items.append((fg, g, total))
                    else:
                        items.append((g, fg, total))
            else:
                for g in dom:
                    if g == v1_id or g == vp_id or g == fg:
                        continue
                    total = s1 + c3_row[g] + rb_row[g]
                    if r_fg <= ranks[g]:
                        items.append((fg, g, total))
                    else:
                        items.append((g, fg, total))
            items.sort(key=itemgetter(2), reverse=True)
            return _StaticBranch(items)

        # 未固定: 1 次元スコア（最大 N-2 件）のみ計算・ソートし、ペアは遅延生成する
        if dom_g1_ids is dom_g2_ids or dom_g1_ids == dom_g2_ids:
            if rb_row is None:
                single_scores = [
                    (c3_row[g], g) for g in dom_g1_ids if g != v1_id and g != vp_id
                ]
            else:
                single_scores = [
                    (c3_row[g] + rb_row[g], g)
                    for g in dom_g1_ids
                    if g != v1_id and g != vp_id
                ]
            single_scores.sort(key=itemgetter(0), reverse=True)
            return _LazySameDomainBranch(single_scores, ranks)

        if rb_row is None:
            s1_list = [(c3_row[g], g) for g in dom_g1_ids if g != v1_id and g != vp_id]
            s2_list = [(c3_row[g], g) for g in dom_g2_ids if g != v1_id and g != vp_id]
        else:
            s1_list = [
                (c3_row[g] + rb_row[g], g)
                for g in dom_g1_ids
                if g != v1_id and g != vp_id
            ]
            s2_list = [
                (c3_row[g] + rb_row[g], g)
                for g in dom_g2_ids
                if g != v1_id and g != vp_id
            ]
        s1_list.sort(key=itemgetter(0), reverse=True)
        s2_list.sort(key=itemgetter(0), reverse=True)
        return _LazyDiffDomainBranch(s1_list, s2_list, ranks)

    def solve_tree_puzzle(
        self,
        fixed_nodes: dict[int, str],
        allow_duplicates: bool,
        max_results: int = 10,
        time_limit: int = 120,
        max_per_parent: int | None = None,
        domain_nodes: dict[int, list[str]] | None = None,
        use_race_bonus: bool | None = None,
    ) -> list[dict]:
        """厳密最良優先探索により最大相性の継承ツリー上位 max_results 件を探索する。"""
        if use_race_bonus is not None:
            orig_use_race_bonus = self.use_race_bonus
            self.use_race_bonus = use_race_bonus
            try:
                return self.solve_tree_puzzle(
                    fixed_nodes,
                    allow_duplicates,
                    max_results,
                    time_limit,
                    max_per_parent,
                    domain_nodes,
                )
            finally:
                self.use_race_bonus = orig_use_race_bonus

        if domain_nodes is None:
            domain_nodes = {}
        start_time = time.perf_counter()

        use_rb = self.use_race_bonus
        if use_rb:
            self._ensure_race_bonus_table()

        c2i = self.char_to_index
        chars = self.characters
        ranks = self._char_ranks

        v1 = fixed_nodes.get(1)
        if not v1:
            raise ValueError("The root node (1) is required.")
        v1_id = c2i.get(v1)
        if v1_id is None:
            return []

        excluded = self.excluded_chars
        avail_ids = (
            [i for i, c in enumerate(chars) if c not in excluded]
            if excluded
            else list(range(len(chars)))
        )

        def _to_ids(names: list[str] | None) -> list[int]:
            if names is None:
                return avail_ids
            return list(dict.fromkeys(c2i[c] for c in names if c in c2i))

        def _fixed_id(node_id: int) -> int | None:
            if node_id not in fixed_nodes:
                return None
            return c2i.get(fixed_nodes[node_id])

        if 2 in fixed_nodes:
            f2 = _fixed_id(2)
            v2_dom = [f2] if f2 is not None else []
        else:
            v2_dom = _to_ids(domain_nodes.get(2))

        if 3 in fixed_nodes:
            f3 = _fixed_id(3)
            v3_dom = [f3] if f3 is not None else []
        else:
            v3_dom = _to_ids(domain_nodes.get(3))

        dom4 = _to_ids(domain_nodes.get(4))
        dom5 = _to_ids(domain_nodes.get(5))
        dom6 = _to_ids(domain_nodes.get(6))
        dom7 = _to_ids(domain_nodes.get(7))

        f4 = _fixed_id(4)
        f5 = _fixed_id(5)
        f6 = _fixed_id(6)
        f7 = _fixed_id(7)
        # 未知キャラが固定指定された場合は有効解なし
        if (
            (4 in fixed_nodes and f4 is None)
            or (5 in fixed_nodes and f5 is None)
            or (6 in fixed_nodes and f6 is None)
            or (7 in fixed_nodes and f7 is None)
        ):
            return []

        c3_table = self._get_v1_3d_table(v1_id)
        rb_table = self._race_bonus_table if use_rb else None

        same_branch_spec = f4 == f6 and f5 == f7 and dom4 == dom6 and dom5 == dom7

        left_branches: dict[int, _LazySameDomainBranch | _LazyDiffDomainBranch | _StaticBranch] = {}
        for vp in v2_dom:
            if vp == v1_id:
                continue
            left_branches[vp] = self._make_branch(
                v1_id,
                vp,
                c3_table[vp],
                rb_table[vp] if rb_table is not None else None,
                dom4,
                dom5,
                f4,
                f5,
                allow_duplicates,
            )

        if same_branch_spec and v2_dom == v3_dom:
            right_branches = left_branches
        else:
            right_branches = {}
            for vp in v3_dom:
                if vp == v1_id:
                    continue
                if same_branch_spec and vp in left_branches:
                    right_branches[vp] = left_branches[vp]
                else:
                    right_branches[vp] = self._make_branch(
                        v1_id,
                        vp,
                        c3_table[vp],
                        rb_table[vp] if rb_table is not None else None,
                        dom6,
                        dom7,
                        f6,
                        f7,
                        allow_duplicates,
                    )

        is_symmetric_search = (
            not any(k in fixed_nodes for k in (2, 3, 4, 5, 6, 7))
            and domain_nodes.get(2) == domain_nodes.get(3)
            and domain_nodes.get(4) == domain_nodes.get(6)
            and domain_nodes.get(5) == domain_nodes.get(7)
        )

        s2d = self._score_2d_table
        s2d_v1 = s2d[v1_id]

        parent_pairs: list[tuple[int, int, int, int]] = []
        if is_symmetric_search:
            for i2 in v2_dom:
                if i2 == v1_id:
                    continue
                r2 = ranks[i2]
                b2 = s2d_v1[i2]
                l_max = left_branches[i2].max_score
                s2d_i2 = s2d[i2]
                rb_i2 = rb_table[i2] if rb_table is not None else None
                for i3 in v3_dom:
                    if i3 == v1_id or r2 >= ranks[i3]:
                        continue
                    base = b2 + s2d_v1[i3] + s2d_i2[i3]
                    if rb_i2 is not None:
                        base += rb_i2[i3]
                    ub = base + l_max + right_branches[i3].max_score
                    parent_pairs.append((ub, base, i2, i3))
        else:
            for i2 in v2_dom:
                if i2 == v1_id:
                    continue
                b2 = s2d_v1[i2]
                l_max = left_branches[i2].max_score
                s2d_i2 = s2d[i2]
                rb_i2 = rb_table[i2] if rb_table is not None else None
                for i3 in v3_dom:
                    if i3 == v1_id or i2 == i3:
                        continue
                    base = b2 + s2d_v1[i3] + s2d_i2[i3]
                    if rb_i2 is not None:
                        base += rb_i2[i3]
                    ub = base + l_max + right_branches[i3].max_score
                    parent_pairs.append((ub, base, i2, i3))

        parent_pairs.sort(key=itemgetter(0), reverse=True)

        results: list[tuple[int, tuple[str, ...]]] = []
        min_score_in_k = -1
        count = 0

        for ub, base, i2, i3 in parent_pairs:
            count += 1
            if count % 100 == 0 and time.perf_counter() - start_time > time_limit:
                print("The time limit has been reached.")
                break
            if len(results) >= max_results and ub <= min_score_in_k:
                break

            l_br = left_branches[i2]
            r_br = right_branches[i3]
            l0 = l_br.get(0)
            r0 = r_br.get(0)
            if l0 is None or r0 is None:
                continue

            r2 = ranks[i2]
            r3 = ranks[i3]
            pair_count = 0
            # 厳密 2 次元最良優先ヒープ: (-total_score, left_idx, right_idx)
            p_heap = [(-(base + l0[2] + r0[2]), 0, 0)]

            while p_heap:
                neg_tot, a, b = heappop(p_heap)
                total_score = -neg_tot
                if len(results) >= max_results and total_score <= min_score_in_k:
                    break

                la = l_br.get(a)
                rb = r_br.get(b)
                assert la is not None and rb is not None
                v4, v5, s_left = la
                v6, v7, _s_right = rb

                if b == 0:
                    lnext = l_br.get(a + 1)
                    if lnext is not None:
                        cand_s = base + lnext[2] + r0[2]
                        if len(results) < max_results or cand_s > min_score_in_k:
                            heappush(p_heap, (-cand_s, a + 1, 0))

                if not allow_duplicates and (v4 == i3 or v5 == i3):
                    continue

                rnext = r_br.get(b + 1)
                if rnext is not None:
                    cand_s = base + s_left + rnext[2]
                    if len(results) < max_results or cand_s > min_score_in_k:
                        heappush(p_heap, (-cand_s, a, b + 1))

                if not allow_duplicates and (
                    v6 == i2
                    or v7 == i2
                    or v6 == v4
                    or v6 == v5
                    or v7 == v4
                    or v7 == v5
                ):
                    continue

                if r2 < r3 or (
                    r2 == r3 and (ranks[v4], ranks[v5]) <= (ranks[v6], ranks[v7])
                ):
                    assignment = (
                        v1,
                        chars[i2],
                        chars[i3],
                        chars[v4],
                        chars[v5],
                        chars[v6],
                        chars[v7],
                    )
                else:
                    assignment = (
                        v1,
                        chars[i3],
                        chars[i2],
                        chars[v6],
                        chars[v7],
                        chars[v4],
                        chars[v5],
                    )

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

        final_list = sorted(results, key=itemgetter(0), reverse=True)
        return [{"score": r[0], "assignment": r[1]} for r in final_list]

    def search_puzzle_path(
        self,
        root_character: str,
        partial_nodes: dict[int, str],
        allow_duplicates: bool,
        domain_nodes: dict[int, list[str]] | None = None,
        use_race_bonus: bool | None = None,
        **kwargs,
    ) -> list[dict]:
        """ルートキャラクターと部分固定ノードを指定して継承ツリーを探索する。"""
        fixed = {1: root_character}
        fixed.update(partial_nodes)
        return self.solve_tree_puzzle(
            fixed,
            allow_duplicates,
            domain_nodes=domain_nodes,
            use_race_bonus=use_race_bonus,
            **kwargs,
        )

    def create_default_exclusion_file(self) -> None:
        """全キャラクターを列挙したデフォルト除外ファイルを出力する。"""
        output_path = P.cwd() / "default_excluded.txt"
        try:
            output_path.write_text(",\n".join(self.characters), encoding="utf-8")
            print(f"デフォルト除外ファイルを作成しました: {output_path}")
        except Exception as e:  # pylint: disable=broad-exception-caught
            print(f"ファイル作成中にエラーが発生しました: {e}")
