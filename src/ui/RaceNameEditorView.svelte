<script lang="ts">
  import { NORMALIZED_G1_RACES } from "../data";
  import { isNonJaLocale, type NonJaLocaleCode } from "../i18n";
  import { appBridge } from "../lib/appState.svelte";
  import { MAX_CUSTOM_RACE_NAME_LENGTH } from "../store";

  let keyword = $state("");
  let drafts = $state<Record<string, string>>({});

  const currentNonJaLocale = $derived<NonJaLocaleCode | null>(
    isNonJaLocale(appBridge.snap.locale) ? appBridge.snap.locale : null,
  );

  // Clear local unsaved drafts when switching languages
  $effect(() => {
    void appBridge.snap.locale;
    drafts = {};
  });

  const editedCount = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    return NORMALIZED_G1_RACES.filter(
      (r) => appBridge.getUserRaceOverride(r.baseName) !== null,
    ).length;
  });

  const totalLocaleOverrides = $derived.by(() => {
    if (!currentNonJaLocale) return 0;
    const map = appBridge.snap.raceNameOverrides[currentNonJaLocale];
    return map ? Object.keys(map).length : 0;
  });

  function matchesFilter(baseName: string, kw: string): boolean {
    if (!kw) return true;
    if (baseName.toLowerCase().includes(kw)) return true;
    const override = appBridge.getUserRaceOverride(baseName);
    if (override && override.toLowerCase().includes(kw)) return true;
    const draft = drafts[baseName];
    if (draft && draft.toLowerCase().includes(kw)) return true;
    return false;
  }

  const filteredRaces = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    const kw = keyword.trim().toLowerCase();
    return NORMALIZED_G1_RACES.filter((r) => matchesFilter(r.baseName, kw));
  });

  function getDraftValue(baseName: string): string {
    if (Object.prototype.hasOwnProperty.call(drafts, baseName)) {
      return drafts[baseName];
    }
    return appBridge.getUserRaceOverride(baseName) ?? "";
  }

  function setDraftValue(baseName: string, value: string): void {
    drafts = { ...drafts, [baseName]: value };
  }

  function clearDraftKey(baseName: string): void {
    if (!Object.prototype.hasOwnProperty.call(drafts, baseName)) return;
    const next = { ...drafts };
    delete next[baseName];
    drafts = next;
  }

  function isRowDirty(baseName: string): boolean {
    const saved = appBridge.getUserRaceOverride(baseName) ?? "";
    return getDraftValue(baseName).trim() !== saved;
  }

  async function onSaveRow(baseName: string): Promise<void> {
    if (!currentNonJaLocale) return;
    try {
      const raw = getDraftValue(baseName);
      const res = await appBridge.controller.setRaceNameOverride(
        currentNonJaLocale,
        baseName,
        raw,
      );
      clearDraftKey(baseName);
      if (res.isOverridden && res.savedName) {
        appBridge.pushToast(
          appBridge.tr("race_editor.saved_toast", {
            jp: baseName,
            name: res.savedName,
          }),
          "success",
        );
      } else {
        appBridge.pushToast(
          appBridge.tr("race_editor.cleared_toast", { jp: baseName }),
          "info",
        );
      }
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 4500);
    }
  }

  async function onResetRow(baseName: string): Promise<void> {
    if (!currentNonJaLocale) return;
    const changed = await appBridge.controller.resetRaceNameOverride(
      currentNonJaLocale,
      baseName,
    );
    clearDraftKey(baseName);
    if (changed) {
      appBridge.pushToast(
        appBridge.tr("race_editor.cleared_toast", { jp: baseName }),
        "info",
      );
    }
  }

  async function onResetAll(): Promise<void> {
    if (!currentNonJaLocale || totalLocaleOverrides === 0) return;
    const ok = await appBridge.confirm({
      title: appBridge.tr("race_editor.reset_all"),
      message: appBridge.tr("race_editor.reset_all_confirm", {
        count: totalLocaleOverrides,
      }),
      tone: "danger",
    });
    if (!ok) return;
    const count = await appBridge.controller.resetLocaleRaceNameOverrides(
      currentNonJaLocale,
    );
    drafts = {};
    if (count > 0) {
      appBridge.pushToast(
        appBridge.tr("race_editor.reset_all_toast", { count }),
        "info",
      );
    }
  }
</script>

<div class="flex flex-col gap-4">
  <!-- Toolbar -->
  <section class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <input
      type="search"
      bind:value={keyword}
      placeholder={appBridge.tr("race_editor.filter_placeholder")}
      class="min-w-52 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    />
    <button
      type="button"
      disabled={totalLocaleOverrides === 0}
      class="ml-auto rounded border border-rose-400 px-3 py-1.5 text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-40 dark:border-rose-700 dark:text-rose-400 dark:hover:bg-rose-950/40"
      onclick={onResetAll}
    >
      {appBridge.tr("race_editor.reset_all")}
    </button>
  </section>

  <!-- Normalized G1 Races (34 unique races) -->
  <section class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2 dark:border-slate-800">
      <h2 class="text-sm font-bold text-cyan-700 dark:text-cyan-400">
        {appBridge.tr("race_editor.heading")}
      </h2>
      <span class="text-xs font-semibold text-slate-500 dark:text-slate-400">
        {appBridge.tr("race_editor.count", {
          edited: editedCount,
          total: NORMALIZED_G1_RACES.length,
        })}
      </span>
    </div>

    {#if filteredRaces.length === 0}
      <p class="py-4 text-center text-xs text-slate-500">
        {appBridge.tr("race_editor.no_matches")}
      </p>
    {:else}
      <div class="divide-y divide-slate-100 dark:divide-slate-800">
        {#each filteredRaces as race (race.baseName)}
          {@const savedOverride = appBridge.getUserRaceOverride(race.baseName)}
          {@const dirty = isRowDirty(race.baseName)}
          <div class="flex flex-wrap items-center gap-2 py-2 text-xs">
            <div class="flex w-56 shrink-0 flex-col gap-0.5">
              <div class="flex items-center gap-1.5 font-medium">
                <span class="truncate">{race.baseName}</span>
                {#if savedOverride !== null}
                  <span class="shrink-0 rounded bg-cyan-100 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-800 dark:bg-cyan-950/70 dark:text-cyan-300">
                    {appBridge.tr("race_editor.badge_edited")}
                  </span>
                {/if}
              </div>
              <span class="text-[10px] text-slate-500 dark:text-slate-400">
                {race.grades.map((g) => appBridge.trGrade(g)).join(" / ")}
              </span>
            </div>
            <input
              type="text"
              maxlength={MAX_CUSTOM_RACE_NAME_LENGTH}
              value={getDraftValue(race.baseName)}
              placeholder={race.baseName}
              aria-label={`${race.baseName} ${appBridge.tr("race_editor.col_custom")}`}
              oninput={(e) => setDraftValue(race.baseName, e.currentTarget.value)}
              onkeydown={(e) => {
                if (e.key === "Enter" && dirty) {
                  void onSaveRow(race.baseName);
                }
              }}
              class="min-w-44 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="button"
              disabled={!dirty}
              class="rounded bg-cyan-700 px-3 py-1 text-xs font-semibold text-white hover:bg-cyan-600 disabled:opacity-40"
              onclick={() => onSaveRow(race.baseName)}
            >
              {appBridge.tr("race_editor.save")}
            </button>
            {#if savedOverride !== null}
              <button
                type="button"
                class="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                onclick={() => onResetRow(race.baseName)}
              >
                {appBridge.tr("race_editor.clear")}
              </button>
            {/if}
          </div>
        {/each}
      </div>
    {/if}
  </section>
</div>
