<script lang="ts">
  import { isNonJaLocale, type NonJaLocaleCode } from "../i18n";
  import { appBridge } from "../lib/appState.svelte";
  import { MAX_CUSTOM_CHARA_NAME_LENGTH } from "../store";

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

  // Strictly iterate appBridge.snap.characters (Source.kt characters only — non-Source.kt entries never appear)
  const untranslatedChars = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    return appBridge.snap.characters.filter(
      (c) => !appBridge.hasBundledCharaTranslation(c),
    );
  });

  const existingChars = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    return appBridge.snap.characters.filter((c) =>
      appBridge.hasBundledCharaTranslation(c),
    );
  });

  const untranslatedEditedCount = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    return untranslatedChars.filter((c) => appBridge.getUserCharaOverride(c) !== null).length;
  });

  const existingEditedCount = $derived.by(() => {
    void appBridge.snap.locale;
    void appBridge.snap.version;
    return existingChars.filter((c) => appBridge.getUserCharaOverride(c) !== null).length;
  });

  const totalLocaleOverrides = $derived.by(() => {
    if (!currentNonJaLocale) return 0;
    const map = appBridge.snap.charaNameOverrides[currentNonJaLocale];
    return map ? Object.keys(map).length : 0;
  });

  function matchesFilter(jpName: string, kw: string): boolean {
    if (!kw) return true;
    if (jpName.toLowerCase().includes(kw)) return true;
    const bundled = appBridge.getBundledCharaName(jpName);
    if (bundled && bundled.toLowerCase().includes(kw)) return true;
    const override = appBridge.getUserCharaOverride(jpName);
    if (override && override.toLowerCase().includes(kw)) return true;
    const draft = drafts[jpName];
    if (draft && draft.toLowerCase().includes(kw)) return true;
    return false;
  }

  const filteredUntranslated = $derived.by(() => {
    const kw = keyword.trim().toLowerCase();
    return untranslatedChars.filter((c) => matchesFilter(c, kw));
  });

  const filteredExisting = $derived.by(() => {
    if (!appBridge.allowEditExistingCharaNames) return [];
    const kw = keyword.trim().toLowerCase();
    return existingChars.filter((c) => matchesFilter(c, kw));
  });

  function getDraftValue(jpName: string): string {
    if (Object.prototype.hasOwnProperty.call(drafts, jpName)) {
      return drafts[jpName];
    }
    return appBridge.getUserCharaOverride(jpName) ?? "";
  }

  function setDraftValue(jpName: string, value: string): void {
    drafts = { ...drafts, [jpName]: value };
  }

  function clearDraftKey(jpName: string): void {
    if (!Object.prototype.hasOwnProperty.call(drafts, jpName)) return;
    const next = { ...drafts };
    delete next[jpName];
    drafts = next;
  }

  function isRowDirty(jpName: string): boolean {
    const saved = appBridge.getUserCharaOverride(jpName) ?? "";
    return getDraftValue(jpName).trim() !== saved;
  }

  async function onSaveRow(jpName: string): Promise<void> {
    if (!currentNonJaLocale) return;
    try {
      const raw = getDraftValue(jpName);
      const res = await appBridge.controller.setCharaNameOverride(
        currentNonJaLocale,
        jpName,
        raw,
      );
      clearDraftKey(jpName);
      if (res.isOverridden && res.savedName) {
        appBridge.pushToast(
          appBridge.tr("chara_editor.saved_toast", { jp: jpName, name: res.savedName }),
          "success",
        );
      } else {
        appBridge.pushToast(
          appBridge.tr("chara_editor.cleared_toast", { jp: jpName }),
          "info",
        );
      }
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 4500);
    }
  }

  async function onResetRow(jpName: string): Promise<void> {
    if (!currentNonJaLocale) return;
    const changed = await appBridge.controller.resetCharaNameOverride(
      currentNonJaLocale,
      jpName,
    );
    clearDraftKey(jpName);
    if (changed) {
      appBridge.pushToast(
        appBridge.tr("chara_editor.cleared_toast", { jp: jpName }),
        "info",
      );
    }
  }

  async function onResetAll(): Promise<void> {
    if (!currentNonJaLocale || totalLocaleOverrides === 0) return;
    const ok = await appBridge.confirm({
      title: appBridge.tr("chara_editor.reset_all"),
      message: appBridge.tr("chara_editor.reset_all_confirm", {
        count: totalLocaleOverrides,
      }),
      tone: "danger",
    });
    if (!ok) return;
    const count = await appBridge.controller.resetLocaleCharaNameOverrides(
      currentNonJaLocale,
    );
    drafts = {};
    if (count > 0) {
      appBridge.pushToast(
        appBridge.tr("chara_editor.reset_all_toast", { count }),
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
      placeholder={appBridge.tr("chara_editor.filter_placeholder")}
      class="min-w-52 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    />
    {#if !appBridge.allowEditExistingCharaNames && existingEditedCount > 0}
      <span class="rounded bg-amber-100 px-2 py-1 text-[11px] font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
        {appBridge.tr("chara_editor.active_existing_hint", { count: existingEditedCount })}
      </span>
    {/if}
    <button
      type="button"
      disabled={totalLocaleOverrides === 0}
      class="ml-auto rounded border border-rose-400 px-3 py-1.5 text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-40 dark:border-rose-700 dark:text-rose-400 dark:hover:bg-rose-950/40"
      onclick={onResetAll}
    >
      {appBridge.tr("chara_editor.reset_all")}
    </button>
  </section>

  <!-- Untranslated Characters (Bundled null / absent) -->
  <section class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2 dark:border-slate-800">
      <h2 class="text-sm font-bold text-cyan-700 dark:text-cyan-400">
        {appBridge.tr("chara_editor.untranslated_heading")}
      </h2>
      <span class="text-xs font-semibold text-slate-500 dark:text-slate-400">
        {appBridge.tr("chara_editor.untranslated_count", {
          edited: untranslatedEditedCount,
          total: untranslatedChars.length,
        })}
      </span>
    </div>

    {#if untranslatedChars.length === 0}
      <p class="py-4 text-center text-xs text-slate-500">
        {appBridge.tr("chara_editor.untranslated_empty")}
      </p>
    {:else if filteredUntranslated.length === 0}
      <p class="py-4 text-center text-xs text-slate-500">
        {appBridge.tr("chara_editor.no_matches")}
      </p>
    {:else}
      <div class="divide-y divide-slate-100 dark:divide-slate-800">
        {#each filteredUntranslated as jpName (jpName)}
          {@const savedOverride = appBridge.getUserCharaOverride(jpName)}
          {@const dirty = isRowDirty(jpName)}
          <div class="flex flex-wrap items-center gap-2 py-2 text-xs">
            <div class="flex w-44 shrink-0 items-center gap-1.5 font-medium">
              <span class="truncate">{jpName}</span>
              {#if savedOverride !== null}
                <span class="shrink-0 rounded bg-cyan-100 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-800 dark:bg-cyan-950/70 dark:text-cyan-300">
                  {appBridge.tr("chara_editor.badge_edited")}
                </span>
              {/if}
            </div>
            <input
              type="text"
              maxlength={MAX_CUSTOM_CHARA_NAME_LENGTH}
              value={getDraftValue(jpName)}
              placeholder={jpName}
              aria-label={`${jpName} ${appBridge.tr("chara_editor.col_custom")}`}
              oninput={(e) => setDraftValue(jpName, e.currentTarget.value)}
              onkeydown={(e) => {
                if (e.key === "Enter" && dirty) {
                  void onSaveRow(jpName);
                }
              }}
              class="min-w-44 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="button"
              disabled={!dirty}
              class="rounded bg-cyan-700 px-3 py-1 text-xs font-semibold text-white hover:bg-cyan-600 disabled:opacity-40"
              onclick={() => onSaveRow(jpName)}
            >
              {appBridge.tr("chara_editor.save")}
            </button>
            {#if savedOverride !== null}
              <button
                type="button"
                class="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                onclick={() => onResetRow(jpName)}
              >
                {appBridge.tr("chara_editor.clear")}
              </button>
            {/if}
          </div>
        {/each}
      </div>
    {/if}
  </section>

  <!-- Existing Translated Characters (Danger Zone — unlocked via Help Tab 4 Toggle 3) -->
  {#if appBridge.allowEditExistingCharaNames}
    <section class="rounded-xl border border-rose-300/80 bg-white p-4 shadow-sm dark:border-rose-800/70 dark:bg-slate-900">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-rose-200/70 pb-2 dark:border-rose-900/70">
        <h2 class="text-sm font-bold text-rose-700 dark:text-rose-400">
          {appBridge.tr("chara_editor.existing_heading")}
        </h2>
        <span class="text-xs font-semibold text-rose-600/80 dark:text-rose-400/80">
          {appBridge.tr("chara_editor.existing_count", {
            edited: existingEditedCount,
            total: existingChars.length,
          })}
        </span>
      </div>

      {#if filteredExisting.length === 0}
        <p class="py-4 text-center text-xs text-slate-500">
          {appBridge.tr("chara_editor.no_matches")}
        </p>
      {:else}
        <div class="divide-y divide-slate-100 dark:divide-slate-800">
          {#each filteredExisting as jpName (jpName)}
            {@const bundled = appBridge.getBundledCharaName(jpName) ?? jpName}
            {@const savedOverride = appBridge.getUserCharaOverride(jpName)}
            {@const dirty = isRowDirty(jpName)}
            <div class="flex flex-wrap items-center gap-2 py-2 text-xs">
              <div class="flex w-44 shrink-0 flex-col">
                <div class="flex items-center gap-1.5 font-medium">
                  <span class="truncate">{jpName}</span>
                  {#if savedOverride !== null}
                    <span class="shrink-0 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-800 dark:bg-rose-950/70 dark:text-rose-300">
                      {appBridge.tr("chara_editor.badge_edited")}
                    </span>
                  {/if}
                </div>
                <span class="truncate text-[11px] text-slate-500 dark:text-slate-400">
                  {bundled}
                </span>
              </div>
              <input
                type="text"
                maxlength={MAX_CUSTOM_CHARA_NAME_LENGTH}
                value={getDraftValue(jpName)}
                placeholder={bundled}
                aria-label={`${jpName} ${appBridge.tr("chara_editor.col_custom")}`}
                oninput={(e) => setDraftValue(jpName, e.currentTarget.value)}
                onkeydown={(e) => {
                  if (e.key === "Enter" && dirty) {
                    void onSaveRow(jpName);
                  }
                }}
                class="min-w-44 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <button
                type="button"
                disabled={!dirty}
                class="rounded bg-rose-700 px-3 py-1 text-xs font-semibold text-white hover:bg-rose-600 disabled:opacity-40"
                onclick={() => onSaveRow(jpName)}
              >
                {appBridge.tr("chara_editor.save")}
              </button>
              {#if savedOverride !== null}
                <button
                  type="button"
                  class="rounded border border-amber-500 px-2.5 py-1 text-xs text-amber-700 hover:bg-amber-50 dark:text-amber-300 dark:hover:bg-amber-950/40"
                  onclick={() => onResetRow(jpName)}
                >
                  {appBridge.tr("chara_editor.reset_official")}
                </button>
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    </section>
  {/if}
</div>
