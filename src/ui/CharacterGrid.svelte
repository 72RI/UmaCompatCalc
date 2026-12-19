<script lang="ts">
  import { groupCharactersByKana } from "../data";
  import { appBridge } from "../lib/appState.svelte";

  interface Props {
    characters: readonly string[];
    selected: ReadonlySet<string>;
    onChange: (next: Set<string>) => void;
    readonly?: boolean;
  }

  let { characters, selected, onChange, readonly = false }: Props = $props();
  let keyword = $state("");

  const groups = $derived(groupCharactersByKana(characters));
  const visibleSelectedCount = $derived(
    characters.reduce((acc, c) => acc + (selected.has(c) ? 1 : 0), 0),
  );

  const filteredGroups = $derived.by(() => {
    const kw = keyword.trim().toLowerCase();
    if (!kw) return groups;
    return groups
      .map((g) => ({
        rowName: g.rowName,
        characters: g.characters.filter(
          (c) =>
            c.toLowerCase().includes(kw) ||
            appBridge.trChara(c).toLowerCase().includes(kw),
        ),
      }))
      .filter((g) => g.characters.length > 0);
  });

  function toggleChar(chara: string): void {
    if (readonly) return;
    const next = new Set(selected);
    if (next.has(chara)) {
      next.delete(chara);
    } else {
      next.add(chara);
    }
    onChange(next);
  }

  function setGroupChecked(chars: readonly string[], checked: boolean): void {
    if (readonly) return;
    const next = new Set(selected);
    for (const c of chars) {
      if (checked) next.add(c);
      else next.delete(c);
    }
    onChange(next);
  }

  function selectAllVisible(): void {
    if (readonly) return;
    const next = new Set(selected);
    for (const g of filteredGroups) {
      for (const c of g.characters) next.add(c);
    }
    onChange(next);
  }

  function clearAllVisible(): void {
    if (readonly) return;
    const next = new Set(selected);
    for (const g of filteredGroups) {
      for (const c of g.characters) next.delete(c);
    }
    onChange(next);
  }

  function invertVisible(): void {
    if (readonly) return;
    const next = new Set(selected);
    for (const g of filteredGroups) {
      for (const c of g.characters) {
        if (next.has(c)) next.delete(c);
        else next.add(c);
      }
    }
    onChange(next);
  }
</script>

<div class="flex flex-col gap-3">
  <div class="flex flex-wrap items-center gap-2">
    <input
      type="search"
      bind:value={keyword}
      placeholder={appBridge.tr("grid.search_placeholder")}
      class="min-w-48 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
    />
    <button
      type="button"
      disabled={readonly}
      class="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={selectAllVisible}
    >
      {appBridge.tr("grid.select_all")}
    </button>
    <button
      type="button"
      disabled={readonly}
      class="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={clearAllVisible}
    >
      {appBridge.tr("grid.clear_all")}
    </button>
    <button
      type="button"
      disabled={readonly}
      class="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={invertVisible}
    >
      {appBridge.tr("grid.invert")}
    </button>
    <span class="ml-auto text-xs font-semibold text-cyan-700 dark:text-cyan-400">
      {appBridge.tr("grid.count_badge", {
        count: visibleSelectedCount,
        total: characters.length,
      })}
    </span>
  </div>

  <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
    {#each filteredGroups as group (group.rowName)}
      <div
        class="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900"
      >
        <div class="mb-2 flex items-center justify-between gap-2 border-b border-slate-100 pb-1.5 dark:border-slate-800">
          <span class="text-xs font-bold">
            {appBridge.trKanaRow(group.rowName)} ({group.characters.length})
          </span>
          <div class="flex gap-1">
            <button
              type="button"
              disabled={readonly}
              class="rounded border border-slate-300 px-1.5 py-0.5 text-[11px] hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
              onclick={() => setGroupChecked(group.characters, true)}
            >
              {appBridge.tr("grid.row_select")}
            </button>
            <button
              type="button"
              disabled={readonly}
              class="rounded border border-slate-300 px-1.5 py-0.5 text-[11px] hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
              onclick={() => setGroupChecked(group.characters, false)}
            >
              {appBridge.tr("grid.row_clear")}
            </button>
          </div>
        </div>
        <div class="grid grid-cols-2 gap-x-2 gap-y-1">
          {#each group.characters as chara (chara)}
            {@const isChecked = selected.has(chara)}
            <label
              class={`flex items-center gap-1.5 text-xs ${readonly ? "cursor-default" : "cursor-pointer"}`}
            >
              <span class="relative inline-flex shrink-0 items-center justify-center">
                <input
                  type="checkbox"
                  checked={isChecked}
                  disabled={readonly}
                  onchange={() => toggleChar(chara)}
                  class={readonly
                    ? `accent-cyan-600 dark:h-3.5 dark:w-3.5 dark:appearance-none dark:rounded-[3px] dark:border ${isChecked ? "dark:border-cyan-500/65 dark:bg-cyan-700/75" : "dark:border-slate-600/90 dark:bg-slate-950/70"}`
                    : "accent-cyan-600"}
                />
                {#if readonly && isChecked}
                  <svg
                    viewBox="0 0 12 12"
                    aria-hidden="true"
                    class="pointer-events-none absolute hidden h-2.5 w-2.5 text-slate-100 dark:block"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2.2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M2.2 6.2 4.8 8.8 9.8 3.2" />
                  </svg>
                {/if}
              </span>
              <span class="truncate">{appBridge.trChara(chara)}</span>
            </label>
          {/each}
        </div>
      </div>
    {/each}
  </div>
</div>
