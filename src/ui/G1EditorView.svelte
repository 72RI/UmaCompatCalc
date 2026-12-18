<script lang="ts">
  import { DEFAULT_RACE_SCHEDULE, GRADE_TAB_ORDER, type GradeName } from "../data";
  import { appBridge } from "../lib/appState.svelte";
  import { saveBackupViaFilePicker } from "../store";

  let unregisteredOnly = $state(false);
  let activeGrade = $state<GradeName>("ジュニア級");
  let targetChara = $state("");
  let selectedRaces = $state<Set<string>>(new Set());

  const progress = $derived.by(() => {
    void appBridge.snap.version;
    return appBridge.controller.getG1RegistrationProgress();
  });

  const selectableChars = $derived(
    unregisteredOnly ? progress.unregistered : appBridge.snap.characters,
  );

  $effect(() => {
    if (selectableChars.length === 0) {
      targetChara = "";
      return;
    }
    if (!selectableChars.includes(targetChara)) {
      targetChara = selectableChars[0];
    }
  });

  let lastSyncedG1Key = "";
  $effect(() => {
    void appBridge.snap.version;
    const effective = targetChara
      ? appBridge.controller.g1Service.getEffectiveRaces(targetChara)
      : [];
    const nextKey = `${targetChara}|${effective.join("\0")}`;
    if (nextKey === lastSyncedG1Key) return;
    lastSyncedG1Key = nextKey;
    selectedRaces = new Set(effective);
  });

  const isTargetOverridden = $derived.by(() => {
    void appBridge.snap.version;
    return targetChara
      ? appBridge.controller.g1Service.isOverridden(targetChara)
      : false;
  });

  function isRaceDisabled(race: string, siblings: readonly string[]): boolean {
    if (siblings.length <= 1 || selectedRaces.has(race)) return false;
    return siblings.some((s) => s !== race && selectedRaces.has(s));
  }

  function toggleRace(race: string): void {
    const next = new Set(selectedRaces);
    if (next.has(race)) next.delete(race);
    else next.add(race);
    selectedRaces = next;
  }

  async function onSaveAndNext(): Promise<void> {
    if (!targetChara) return;
    if (selectedRaces.size === 0) {
      const ok = window.confirm(
        appBridge.tr("g1.confirm_empty_body", { chara: appBridge.trChara(targetChara) }),
      );
      if (!ok) return;
    }
    const savedChar = targetChara;
    await appBridge.controller.setCharacterG1Races(savedChar, selectedRaces);
    appBridge.pushToast(
      appBridge.tr("g1.saved_toast", {
        chara: appBridge.trChara(savedChar),
        count: selectedRaces.size,
      }),
      "success",
    );

    const list = selectableChars;
    const idx = list.indexOf(savedChar);
    if (idx !== -1 && idx + 1 < list.length) {
      targetChara = list[idx + 1];
    }
  }

  async function onResetCurrent(): Promise<void> {
    if (!targetChara) return;
    const changed = await appBridge.controller.resetCharacterG1Races(targetChara);
    if (changed) {
      const effective = appBridge.controller.g1Service.getEffectiveRaces(targetChara);
      lastSyncedG1Key = `${targetChara}|${effective.join("\0")}`;
      selectedRaces = new Set(effective);
      appBridge.pushToast(
        appBridge.tr("g1.reset_toast", { chara: appBridge.trChara(targetChara) }),
        "info",
      );
    }
  }

  async function onExportG1Json(): Promise<void> {
    const json = appBridge.controller.exportEffectiveG1Json();
    try {
      const saved = await saveBackupViaFilePicker(json, "default-g1.json");
      if (saved) {
        appBridge.pushToast(appBridge.tr("g1.exported_toast"), "success");
      }
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 5000);
    }
  }
</script>

<div class="flex flex-col gap-4">
  <section class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <span class="font-bold">{appBridge.tr("g1.target_label")}</span>
    <select
      bind:value={targetChara}
      class="min-w-48 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      {#each selectableChars as c (c)}
        <option value={c}>
          {appBridge.trChara(c)}{appBridge.snap.g1RaceOverrides[c] ? " *" : ""}
        </option>
      {/each}
    </select>

    <label class="flex cursor-pointer items-center gap-1.5">
      <input type="checkbox" bind:checked={unregisteredOnly} class="accent-cyan-600" />
      <span>{appBridge.tr("g1.unregistered_only")}</span>
    </label>

    <span class="text-slate-500">
      {appBridge.tr("g1.progress_badge", {
        remaining: progress.unregistered.length,
        registered: progress.registeredCount,
        total: progress.total,
      })}
    </span>

    <div class="ml-auto flex flex-wrap gap-2">
      <button
        type="button"
        class="rounded border border-slate-300 px-2.5 py-1.5 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={() => (selectedRaces = new Set())}
      >
        {appBridge.tr("g1.clear")}
      </button>
      {#if isTargetOverridden}
        <button
          type="button"
          class="rounded border border-amber-500 px-2.5 py-1.5 text-amber-600 hover:bg-amber-50 dark:text-amber-400 dark:hover:bg-amber-950/40"
          onclick={onResetCurrent}
        >
          {appBridge.tr("g1.reset_default")}
        </button>
      {/if}
      <button
        type="button"
        class="rounded border border-slate-300 px-2.5 py-1.5 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={onExportG1Json}
      >
        {appBridge.tr("g1.export_json")}
      </button>
      <button
        type="button"
        disabled={!targetChara}
        class="rounded-lg bg-cyan-700 px-4 py-1.5 font-bold text-white hover:bg-cyan-600 disabled:opacity-40"
        onclick={onSaveAndNext}
      >
        {appBridge.tr("g1.save_next")}
      </button>
    </div>
  </section>

  <!-- Grade Tabs -->
  <div class="flex gap-1 border-b border-slate-200 dark:border-slate-800">
    {#each GRADE_TAB_ORDER as grade (grade)}
      <button
        type="button"
        class={`border-b-2 px-4 py-2 text-xs font-bold ${activeGrade === grade ? "border-cyan-600 text-cyan-700 dark:text-cyan-400" : "border-transparent opacity-65 hover:opacity-100"}`}
        onclick={() => (activeGrade = grade)}
      >
        {appBridge.trGrade(grade)}
      </button>
    {/each}
    <span class="ml-auto self-center text-xs font-semibold text-cyan-700 dark:text-cyan-400">
      {appBridge.tr("g1.race_count", { count: selectedRaces.size })}
    </span>
  </div>

  <!-- Period Race Cards (simultaneous race exclusivity enforced) -->
  <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
    {#each Object.entries(DEFAULT_RACE_SCHEDULE[activeGrade] ?? {}) as [period, races] (period)}
      <div class="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <h3 class="mb-2 border-b border-slate-100 pb-1 text-xs font-bold dark:border-slate-800">
          {appBridge.trPeriod(period)}
        </h3>
        <div class="flex flex-col gap-1.5">
          {#each races as race (race)}
            {@const disabled = isRaceDisabled(race, races)}
            <label
              class={`flex items-center gap-2 text-xs ${disabled ? "cursor-not-allowed opacity-40" : "cursor-pointer"}`}
            >
              <input
                type="checkbox"
                checked={selectedRaces.has(race)}
                {disabled}
                onchange={() => toggleRace(race)}
                class="accent-cyan-600"
              />
              <span>{appBridge.trRace(race)}</span>
            </label>
          {/each}
        </div>
      </div>
    {/each}
  </div>
</div>
