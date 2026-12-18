<script lang="ts">
  import {
    CELL_BY_NODE,
    getScoreRank,
    SLOT_NAME_I18N_KEYS,
    SLOT_NODE_IDS,
    validateBoardSelection,
    type CellKey,
    type ScoreBreakdown,
    type SearchResult,
    type SlotNodeId,
  } from "../engine";
  import { appBridge } from "../lib/appState.svelte";
  import { copyTextToClipboard } from "../lib/clipboard";
  import {
    encodeSearchStateToHash,
    type ShareableSearchState,
    type SlotDomainSpec,
  } from "../store";
  import SlotModal from "./SlotModal.svelte";

  interface Props {
    initialQuery?: ShareableSearchState | null;
  }

  let { initialQuery = null }: Props = $props();

  // 7-node board state
  let rootChar = $state("");
  let fixedSlots = $state<Partial<Record<SlotNodeId, string>>>({});
  let domainSlots = $state<Partial<Record<SlotNodeId, SlotDomainSpec>>>({});

  const MIN_RESULTS = 1;
  const MAX_RESULTS = 300;
  const DEFAULT_RESULTS = 30;

  // Search options (raw input strings keep typing smooth without corrupting sibling fields)
  let allowDuplicates = $state(false);
  let maxResults = $state(DEFAULT_RESULTS);
  let maxResultsInput = $state(String(DEFAULT_RESULTS));
  let maxPerParent = $state(1);
  let maxPerParentInput = $state("1");

  // Execution & results state
  let searching = $state(false);
  let lastElapsedMs = $state<number | null>(null);
  let results = $state<SearchResult[]>([]);
  let activeModalSlot = $state<SlotNodeId | null>(null);
  let searchSeq = 0;

  function parseStrictIntInRange(raw: string, min: number, max: number): number | null {
    const trimmed = raw.trim();
    if (!/^\d+$/.test(trimmed)) return null;
    const num = Number.parseInt(trimmed, 10);
    if (!Number.isFinite(num) || num < min || num > max) return null;
    return num;
  }

  function onMaxResultsInput(raw: string): void {
    maxResultsInput = raw;
    const parsed = parseStrictIntInRange(raw, MIN_RESULTS, MAX_RESULTS);
    if (parsed !== null) {
      maxResults = parsed;
      if (maxPerParent > parsed) {
        maxPerParent = parsed;
        maxPerParentInput = String(parsed);
      }
    }
  }

  function onMaxResultsBlur(): void {
    const parsed = parseStrictIntInRange(maxResultsInput, MIN_RESULTS, MAX_RESULTS);
    const resolved = parsed ?? MIN_RESULTS;
    maxResults = resolved;
    maxResultsInput = String(resolved);
    if (maxPerParent > resolved) {
      maxPerParent = resolved;
      maxPerParentInput = String(resolved);
    }
  }

  function onMaxPerParentInput(raw: string): void {
    maxPerParentInput = raw;
    const parsed = parseStrictIntInRange(raw, 1, maxResults);
    if (parsed !== null) {
      maxPerParent = parsed;
    }
  }

  function onMaxPerParentBlur(): void {
    const parsed = parseStrictIntInRange(maxPerParentInput, 1, maxResults);
    const resolved = parsed ?? 1;
    maxPerParent = resolved;
    maxPerParentInput = String(resolved);
  }

  // Lightbox detail state
  let detailResult = $state<SearchResult | null>(null);
  let detailBreakdown = $state<ScoreBreakdown | null>(null);
  let detailSeq = 0;

  // Hydrate from URL hash if provided
  let appliedInitialQuery = false;
  $effect(() => {
    if (appliedInitialQuery || !initialQuery || !appBridge.snap.initialized) return;
    appliedInitialQuery = true;
    const avail = new Set(appBridge.snap.availableCharacters);
    if (avail.has(initialQuery.root)) {
      rootChar = initialQuery.root;
    }
    if (initialQuery.fixed) {
      const nextFixed: Partial<Record<SlotNodeId, string>> = {};
      for (const nid of SLOT_NODE_IDS) {
        const c = initialQuery.fixed[nid];
        if (c && avail.has(c)) nextFixed[nid] = c;
      }
      fixedSlots = nextFixed;
    }
    if (typeof initialQuery.allowDuplicates === "boolean") {
      allowDuplicates = initialQuery.allowDuplicates;
    }
    if (
      typeof initialQuery.maxResults === "number" &&
      Number.isFinite(initialQuery.maxResults)
    ) {
      const clamped = Math.max(MIN_RESULTS, Math.min(MAX_RESULTS, Math.floor(initialQuery.maxResults)));
      maxResults = clamped;
      maxResultsInput = String(clamped);
    }
    if (
      typeof initialQuery.maxPerParent === "number" &&
      Number.isFinite(initialQuery.maxPerParent)
    ) {
      const clamped = Math.max(1, Math.min(maxResults, Math.floor(initialQuery.maxPerParent)));
      maxPerParent = clamped;
      maxPerParentInput = String(clamped);
    }
    if (typeof initialQuery.useRaceBonus === "boolean") {
      void appBridge.controller.applyTransientUseRaceBonus(initialQuery.useRaceBonus);
    }
  });

  // Clean removed characters if global exclusion changes
  $effect(() => {
    const avail = new Set(appBridge.snap.availableCharacters);
    if (rootChar && !avail.has(rootChar)) {
      rootChar = "";
    }
    let changed = false;
    const nextFixed: Partial<Record<SlotNodeId, string>> = { ...fixedSlots };
    for (const nid of SLOT_NODE_IDS) {
      const v = nextFixed[nid];
      if (v && !avail.has(v)) {
        delete nextFixed[nid];
        changed = true;
      }
    }
    if (changed) fixedSlots = nextFixed;
  });

  const validation = $derived.by(() => {
    const byCell: Partial<Record<CellKey, string | null>> = {
      "0,0": rootChar || null,
    };
    for (const nid of SLOT_NODE_IDS) {
      byCell[CELL_BY_NODE[nid]] = domainSlots[nid] ? null : (fixedSlots[nid] ?? null);
    }
    return validateBoardSelection(byCell);
  });

  // Always-on instant search whenever inputs or backend state change
  $effect(() => {
    if (!appBridge.snap.initialized) return;
    // Track reactive dependencies explicitly
    const currentRoot = rootChar;
    const currentFixed = $state.snapshot(fixedSlots);
    const currentDomains = domainSlots;
    const currentAllowDup = allowDuplicates;
    const currentMpp = maxPerParent;
    const currentMaxRes = maxResults;
    const currentUseRb = appBridge.snap.effectiveUseRaceBonus;
    void appBridge.snap.activeExcludeProfileId;
    void appBridge.snap.version;

    if (!validation.isValid || !currentRoot) {
      searchSeq++;
      searching = false;
      results = [];
      lastElapsedMs = null;
      return;
    }

    const reqSeq = ++searchSeq;
    searching = true;
    const resolvedDomains: Partial<Record<SlotNodeId, string[]>> = {};
    for (const nid of SLOT_NODE_IDS) {
      const spec = currentDomains[nid];
      if (spec) {
        resolvedDomains[nid] = appBridge.controller.resolveSlotDomain(spec);
      }
    }

    void appBridge.controller
      .search({
        rootCharacter: currentRoot,
        partialNodes: currentFixed,
        domainNodes: resolvedDomains,
        allowDuplicates: currentAllowDup,
        maxPerParent: currentMpp,
        maxResults: currentMaxRes,
        useRaceBonus: currentUseRb,
      })
      .then((res) => {
        if (reqSeq !== searchSeq) return;
        results = res.results;
        lastElapsedMs = res.elapsedMs;
      })
      .catch((err) => {
        if (reqSeq !== searchSeq) return;
        appBridge.pushToast(
          appBridge.tr("toast.search_error", {
            message: appBridge.formatError(err),
          }),
          "error",
          5000,
        );
      })
      .finally(() => {
        if (reqSeq === searchSeq) {
          searching = false;
        }
      });
  });

  function setSlotSingle(nodeId: SlotNodeId, chara: string): void {
    const nextDomain = { ...domainSlots };
    delete nextDomain[nodeId];
    domainSlots = nextDomain;

    const nextFixed = { ...fixedSlots };
    if (chara) nextFixed[nodeId] = chara;
    else delete nextFixed[nodeId];
    fixedSlots = nextFixed;
  }

  function applySlotDomain(nodeId: SlotNodeId, spec: SlotDomainSpec | null): void {
    const nextFixed = { ...fixedSlots };
    delete nextFixed[nodeId];
    fixedSlots = nextFixed;

    const nextDomain = { ...domainSlots };
    if (spec) {
      nextDomain[nodeId] = spec;
    } else {
      delete nextDomain[nodeId];
    }
    domainSlots = nextDomain;
  }

  function formatDomainBadge(spec: SlotDomainSpec): string {
    const resolved = appBridge.controller.resolveSlotDomain(spec);
    if (spec.type === "profile") {
      const prof = appBridge.snap.profiles.find((p) => p.id === spec.profileId);
      const suffix = spec.inverted ? appBridge.tr("search.slot_label_inverted") : "";
      return appBridge.tr("search.slot_label_profile", {
        name: prof?.name ?? "?",
        suffix,
        count: resolved.length,
      });
    }
    return appBridge.tr("search.slot_label_custom", { count: resolved.length });
  }

  function resetAll(): void {
    rootChar = "";
    fixedSlots = {};
    domainSlots = {};
    results = [];
    lastElapsedMs = null;
  }

  function closeDetail(): void {
    detailSeq++;
    detailResult = null;
    detailBreakdown = null;
  }

  function onDetailKeydown(e: KeyboardEvent): void {
    if (e.key === "Escape" && detailResult) {
      closeDetail();
    }
  }

  async function openDetail(res: SearchResult): Promise<void> {
    const reqSeq = ++detailSeq;
    detailResult = res;
    detailBreakdown = null;
    try {
      const bd = await appBridge.controller.calculateBreakdown(
        $state.snapshot(res.assignment),
        appBridge.snap.effectiveUseRaceBonus,
      );
      if (reqSeq !== detailSeq) return;
      detailBreakdown = bd;
    } catch {
      if (reqSeq !== detailSeq) return;
      detailBreakdown = null;
    }
  }

  function loadResultIntoBoard(res: SearchResult): void {
    const [v1, v2, v3, v4, v5, v6, v7] = res.assignment;
    rootChar = v1;
    domainSlots = {};
    fixedSlots = { 2: v2, 3: v3, 4: v4, 5: v5, 6: v6, 7: v7 };
    closeDetail();
    appBridge.pushToast(appBridge.tr("toast.board_loaded"), "info", 2000);
  }

  async function copyShareUrl(): Promise<void> {
    if (!rootChar) return;
    const hash = encodeSearchStateToHash({
      root: rootChar,
      fixed: $state.snapshot(fixedSlots),
      allowDuplicates,
      maxPerParent,
      maxResults,
      useRaceBonus: appBridge.snap.effectiveUseRaceBonus,
    });
    const url = `${window.location.origin}${window.location.pathname}${hash}`;
    const ok = await copyTextToClipboard(url);
    appBridge.pushToast(
      ok ? appBridge.tr("toast.url_copied") : appBridge.tr("toast.copy_failed"),
      ok ? "success" : "error",
      2500,
    );
  }

  async function copyResultText(res: SearchResult): Promise<void> {
    const [v1, v2, v3, v4, v5, v6, v7] = res.assignment.map((c) => appBridge.trChara(c));
    const text = appBridge.tr("search.copy_tree_format", {
      score: res.score,
      v1,
      v2,
      v3,
      v4,
      v5,
      v6,
      v7,
    });
    const ok = await copyTextToClipboard(text);
    appBridge.pushToast(
      ok ? appBridge.tr("toast.tree_copied") : appBridge.tr("toast.copy_failed"),
      ok ? "success" : "error",
      2000,
    );
  }

  function rankMeta(score: number): { symbol: string; cls: string } {
    const rank = getScoreRank(score);
    if (rank === "triangle") return { symbol: "▲", cls: "text-rose-500" };
    if (rank === "circle-dot") return { symbol: "◉", cls: "text-amber-500" };
    return { symbol: "◎", cls: "text-emerald-500" };
  }

  const slotRows: Array<{
    role: string;
    nodeId: SlotNodeId;
    cell: CellKey;
  }> = [
    { role: "search.role_parent", nodeId: 2, cell: "0,1" },
    { role: "search.role_grandparent", nodeId: 4, cell: "0,2" },
    { role: "search.role_grandparent", nodeId: 5, cell: "1,2" },
    { role: "search.role_parent", nodeId: 3, cell: "2,1" },
    { role: "search.role_grandparent", nodeId: 6, cell: "2,2" },
    { role: "search.role_grandparent", nodeId: 7, cell: "3,2" },
  ];
</script>

<svelte:window onkeydown={onDetailKeydown} />

<div class="flex flex-col gap-4">
  <!-- Minimal 7-node inheritance board -->
  <section class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <div class="grid grid-cols-1 gap-3 lg:grid-cols-3">
      <!-- Column 1: Child + Options -->
      <div class="flex flex-col gap-2">
        <label class="flex items-center gap-2 text-xs">
          <span class="w-10 shrink-0 font-bold">{appBridge.tr("search.role_child")}</span>
          <select
            bind:value={rootChar}
            class={`min-w-0 flex-1 rounded border px-2 py-1.5 text-xs dark:bg-slate-950 ${validation.errorCells.has("0,0") ? "border-rose-500 bg-rose-50 dark:bg-rose-950/40" : "border-slate-300 dark:border-slate-700"}`}
          >
            <option value="">{appBridge.tr("common.unselected")}</option>
            {#each appBridge.snap.availableCharacters as c (c)}
              <option value={c}>{appBridge.trChara(c)}</option>
            {/each}
          </select>
        </label>

        <div class="mt-1 flex flex-wrap items-center gap-3 text-xs">
          <label class="flex cursor-pointer items-center gap-1.5">
            <input type="checkbox" bind:checked={allowDuplicates} class="accent-cyan-600" />
            <span>{appBridge.tr("search.allow_dup")}</span>
          </label>
          {#if appBridge.snap.locale !== "ja" && appBridge.snap.settings.showExcludeUntranslatedOption}
            <label class="flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={appBridge.snap.settings.excludeUntranslated}
                onchange={(e) =>
                  appBridge.controller.setExcludeUntranslated(
                    e.currentTarget.checked,
                  )}
                class="accent-cyan-600"
              />
              <span>{appBridge.tr("search.exclude_untranslated")}</span>
            </label>
          {/if}
        </div>

        <div class="flex flex-wrap items-center gap-3 text-xs">
          <label class="flex items-center gap-1.5">
            <span>{appBridge.tr("search.max_results")}</span>
            <input
              type="text"
              inputmode="numeric"
              value={maxResultsInput}
              oninput={(e) => onMaxResultsInput(e.currentTarget.value)}
              onblur={onMaxResultsBlur}
              title={appBridge.tr("search.range_tip", { min: MIN_RESULTS, max: MAX_RESULTS })}
              class="w-16 rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label class="flex items-center gap-1.5">
            <span>{appBridge.tr("search.max_parents")}</span>
            <input
              type="text"
              inputmode="numeric"
              value={maxPerParentInput}
              oninput={(e) => onMaxPerParentInput(e.currentTarget.value)}
              onblur={onMaxPerParentBlur}
              title={appBridge.tr("search.range_tip", { min: 1, max: maxResults })}
              class="w-16 rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
        </div>
      </div>

      <!-- Column 2: Parent 1 + Grand 1, 2 -->
      <div class="flex flex-col gap-2">
        {#each slotRows.slice(0, 3) as slot (slot.nodeId)}
          {@const spec = domainSlots[slot.nodeId]}
          <div class="flex items-center gap-1.5 text-xs">
            <span class="w-12 shrink-0 text-right font-semibold text-slate-600 dark:text-slate-400">
              {appBridge.tr(SLOT_NAME_I18N_KEYS[slot.nodeId])}
            </span>
            {#if spec}
              <button
                type="button"
                class="min-w-0 flex-1 truncate rounded border border-cyan-600 bg-cyan-50 px-2 py-1.5 text-left text-xs font-medium text-cyan-800 dark:bg-cyan-950/50 dark:text-cyan-200"
                onclick={() => (activeModalSlot = slot.nodeId)}
              >
                {formatDomainBadge(spec)}
              </button>
            {:else}
              <select
                value={fixedSlots[slot.nodeId] ?? ""}
                onchange={(e) => setSlotSingle(slot.nodeId, e.currentTarget.value)}
                class={`min-w-0 flex-1 rounded border px-2 py-1.5 text-xs dark:bg-slate-950 ${validation.errorCells.has(slot.cell) ? "border-rose-500 bg-rose-50 dark:bg-rose-950/40" : "border-slate-300 dark:border-slate-700"}`}
              >
                <option value="">{appBridge.tr("common.unselected")}</option>
                {#each appBridge.snap.availableCharacters as c (c)}
                  <option value={c}>{appBridge.trChara(c)}</option>
                {/each}
              </select>
            {/if}
            <button
              type="button"
              title={appBridge.tr("search.slot_btn_tip")}
              class="shrink-0 rounded border border-slate-300 px-2 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              onclick={() => (activeModalSlot = slot.nodeId)}
            >
              {appBridge.tr("search.slot_btn")}
            </button>
          </div>
        {/each}
      </div>

      <!-- Column 3: Parent 2 + Grand 3, 4 -->
      <div class="flex flex-col gap-2">
        {#each slotRows.slice(3, 6) as slot (slot.nodeId)}
          {@const spec = domainSlots[slot.nodeId]}
          <div class="flex items-center gap-1.5 text-xs">
            <span class="w-12 shrink-0 text-right font-semibold text-slate-600 dark:text-slate-400">
              {appBridge.tr(SLOT_NAME_I18N_KEYS[slot.nodeId])}
            </span>
            {#if spec}
              <button
                type="button"
                class="min-w-0 flex-1 truncate rounded border border-cyan-600 bg-cyan-50 px-2 py-1.5 text-left text-xs font-medium text-cyan-800 dark:bg-cyan-950/50 dark:text-cyan-200"
                onclick={() => (activeModalSlot = slot.nodeId)}
              >
                {formatDomainBadge(spec)}
              </button>
            {:else}
              <select
                value={fixedSlots[slot.nodeId] ?? ""}
                onchange={(e) => setSlotSingle(slot.nodeId, e.currentTarget.value)}
                class={`min-w-0 flex-1 rounded border px-2 py-1.5 text-xs dark:bg-slate-950 ${validation.errorCells.has(slot.cell) ? "border-rose-500 bg-rose-50 dark:bg-rose-950/40" : "border-slate-300 dark:border-slate-700"}`}
              >
                <option value="">{appBridge.tr("common.unselected")}</option>
                {#each appBridge.snap.availableCharacters as c (c)}
                  <option value={c}>{appBridge.trChara(c)}</option>
                {/each}
              </select>
            {/if}
            <button
              type="button"
              title={appBridge.tr("search.slot_btn_tip")}
              class="shrink-0 rounded border border-slate-300 px-2 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              onclick={() => (activeModalSlot = slot.nodeId)}
            >
              {appBridge.tr("search.slot_btn")}
            </button>
          </div>
        {/each}
      </div>
    </div>

    <!-- Action Bar -->
    <div class="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
      <button
        type="button"
        class="rounded-lg border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={resetAll}
      >
        {appBridge.tr("search.reset_all")}
      </button>
      <button
        type="button"
        disabled={!rootChar}
        class="rounded-lg border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={copyShareUrl}
      >
        {appBridge.tr("search.copy_url")}
      </button>
      {#if validation.errorCells.size > 0}
        <span class="text-xs font-semibold text-rose-500">
          {appBridge.tr("search.dup_error")}
        </span>
      {:else if rootChar && !searching && lastElapsedMs !== null && results.length === 0}
        <span class="text-xs font-semibold text-amber-600 dark:text-amber-400">
          {appBridge.tr("toast.no_results")}
        </span>
      {/if}
      <span class="ml-auto text-xs text-slate-500">
        {#if searching}
          {appBridge.tr("search.searching")}
        {:else if lastElapsedMs !== null}
          {appBridge.tr("search.status_summary", {
            count: results.length,
            ms: lastElapsedMs.toFixed(2),
          })}
        {/if}
      </span>
    </div>
  </section>

  <!-- Results Grid -->
  {#if results.length > 0}
    <section class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {#each results as item, idx (`${item.score}-${item.assignment.join("|")}-${idx}`)}
        {@const rm = rankMeta(item.score)}
        <button
          type="button"
          class="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-3 text-left transition hover:border-cyan-500 hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
          onclick={() => openDetail(item)}
        >
          <div class="flex items-center justify-between border-b border-slate-100 pb-1.5 dark:border-slate-800">
            <span class="text-xs text-slate-500">#{idx + 1}</span>
            <span class="text-sm font-bold">
              <span class={rm.cls}>{rm.symbol}</span> : {item.score}
            </span>
          </div>
          <div class="grid grid-cols-3 gap-1 text-[11px]">
            <div class="row-span-4 flex items-center justify-center rounded bg-slate-100 px-1 py-2 text-center font-semibold dark:bg-slate-800">
              {appBridge.trChara(item.assignment[0])}
            </div>
            <div class="row-span-2 flex items-center justify-center rounded bg-cyan-50 px-1 py-1 text-center font-medium dark:bg-cyan-950/40">
              {appBridge.trChara(item.assignment[1])}
            </div>
            <div class="truncate rounded bg-slate-50 px-1.5 py-0.5 text-center dark:bg-slate-800/60">
              {appBridge.trChara(item.assignment[3])}
            </div>
            <div class="truncate rounded bg-slate-50 px-1.5 py-0.5 text-center dark:bg-slate-800/60">
              {appBridge.trChara(item.assignment[4])}
            </div>
            <div class="row-span-2 flex items-center justify-center rounded bg-cyan-50 px-1 py-1 text-center font-medium dark:bg-cyan-950/40">
              {appBridge.trChara(item.assignment[2])}
            </div>
            <div class="truncate rounded bg-slate-50 px-1.5 py-0.5 text-center dark:bg-slate-800/60">
              {appBridge.trChara(item.assignment[5])}
            </div>
            <div class="truncate rounded bg-slate-50 px-1.5 py-0.5 text-center dark:bg-slate-800/60">
              {appBridge.trChara(item.assignment[6])}
            </div>
          </div>
        </button>
      {/each}
    </section>
  {/if}
</div>

<!-- Slot Selector Modal -->
{#if activeModalSlot !== null}
  {@const slotId = activeModalSlot}
  <SlotModal
    slotLabel={appBridge.tr(SLOT_NAME_I18N_KEYS[slotId])}
    initialSpec={domainSlots[slotId] ?? null}
    onApply={(spec) => applySlotDomain(slotId, spec)}
    onClose={() => (activeModalSlot = null)}
  />
{/if}

<!-- Lightbox Detail + Score Breakdown Modal -->
{#if detailResult}
  {@const res = detailResult}
  {@const rm = rankMeta(res.score)}
  <div
    class="fixed inset-0 z-40 flex items-center justify-center bg-black/60 p-4"
    role="dialog"
    aria-modal="true"
    tabindex="-1"
    aria-label={appBridge.tr("lightbox.title_detail", {
      title: appBridge.trChara(res.assignment[0]),
    })}
    onkeydown={onDetailKeydown}
    onclick={(e) => {
      if (e.target === e.currentTarget) closeDetail();
    }}
  >
    <div class="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-700 dark:bg-slate-900">
      <div class="mb-3 flex items-center justify-between border-b border-slate-200 pb-2 dark:border-slate-800">
        <h3 class="text-base font-bold">
          <span class={rm.cls}>{rm.symbol}</span> : {res.score}
        </h3>
        <button
          type="button"
          class="text-sm opacity-70 hover:opacity-100"
          aria-label={appBridge.tr("lightbox.close")}
          onclick={closeDetail}
        >
          ✕
        </button>
      </div>

      <div class="mb-4 grid grid-cols-3 gap-2 text-xs">
        <div class="row-span-4 flex items-center justify-center rounded-lg bg-slate-100 p-2 text-center font-bold dark:bg-slate-800">
          {appBridge.trChara(res.assignment[0])}
        </div>
        <div class="row-span-2 flex items-center justify-center rounded-lg bg-cyan-50 p-2 text-center font-semibold dark:bg-cyan-950/50">
          {appBridge.trChara(res.assignment[1])}
        </div>
        <div class="rounded bg-slate-50 p-2 text-center dark:bg-slate-800/60">
          {appBridge.trChara(res.assignment[3])}
        </div>
        <div class="rounded bg-slate-50 p-2 text-center dark:bg-slate-800/60">
          {appBridge.trChara(res.assignment[4])}
        </div>
        <div class="row-span-2 flex items-center justify-center rounded-lg bg-cyan-50 p-2 text-center font-semibold dark:bg-cyan-950/50">
          {appBridge.trChara(res.assignment[2])}
        </div>
        <div class="rounded bg-slate-50 p-2 text-center dark:bg-slate-800/60">
          {appBridge.trChara(res.assignment[5])}
        </div>
        <div class="rounded bg-slate-50 p-2 text-center dark:bg-slate-800/60">
          {appBridge.trChara(res.assignment[6])}
        </div>
      </div>

      {#if detailBreakdown}
        <div class="mb-4 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
          <p class="mb-2 font-bold">
            {appBridge.tr("detail.breakdown_header", {
              base: detailBreakdown.baseCompat,
              bonus: detailBreakdown.raceBonusTotal,
              total: detailBreakdown.total,
            })}
          </p>
          <div class="grid grid-cols-2 gap-1 text-[11px] text-slate-600 dark:text-slate-400">
            <span>{appBridge.tr("detail.pair_c_p1", { score: detailBreakdown.childParent1 })}</span>
            <span>{appBridge.tr("detail.pair_c_p2", { score: detailBreakdown.childParent2 })}</span>
            <span>{appBridge.tr("detail.pair_p1_p2", { score: detailBreakdown.parent1Parent2 })}</span>
            <span>{appBridge.tr("detail.pair_c_p1_g1", { score: detailBreakdown.leftGrand1 })}</span>
            <span>{appBridge.tr("detail.pair_c_p1_g2", { score: detailBreakdown.leftGrand2 })}</span>
            <span>{appBridge.tr("detail.pair_c_p2_g3", { score: detailBreakdown.rightGrand3 })}</span>
            <span>{appBridge.tr("detail.pair_c_p2_g4", { score: detailBreakdown.rightGrand4 })}</span>
          </div>
          {#if detailBreakdown.racePairs.some((p) => p.commonRaces.length > 0)}
            <div class="mt-2 border-t border-slate-200 pt-2 dark:border-slate-800">
              <p class="mb-1 font-semibold">{appBridge.tr("detail.common_g1_title")}</p>
              <ul class="space-y-1 text-[11px]">
                {#each detailBreakdown.racePairs as rp}
                  {#if rp.commonRaces.length > 0}
                    <li>
                      <span class="font-medium">
                        {appBridge.trChara(rp.pair[0])} × {appBridge.trChara(rp.pair[1])}
                        (+{rp.bonus}):
                      </span>
                      <span class="text-slate-500">
                        {rp.commonRaces.map((r) => appBridge.trRace(r)).join(", ")}
                      </span>
                    </li>
                  {/if}
                {/each}
              </ul>
            </div>
          {/if}
        </div>
      {/if}

      <div class="flex flex-wrap justify-end gap-2">
        <button
          type="button"
          class="rounded border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          onclick={() => copyResultText(res)}
        >
          {appBridge.tr("detail.copy_text")}
        </button>
        <button
          type="button"
          class="rounded border border-cyan-600 px-3 py-1.5 text-xs text-cyan-700 hover:bg-cyan-50 dark:text-cyan-400 dark:hover:bg-cyan-950"
          onclick={() => loadResultIntoBoard(res)}
        >
          {appBridge.tr("detail.load_to_board")}
        </button>
        <button
          type="button"
          class="rounded bg-slate-800 px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
          onclick={closeDetail}
        >
          {appBridge.tr("lightbox.close")}
        </button>
      </div>
    </div>
  </div>
{/if}
