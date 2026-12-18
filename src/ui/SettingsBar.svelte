<script lang="ts">
  import { SUPPORTED_LOCALES, type LocaleCode } from "../i18n";
  import { appBridge } from "../lib/appState.svelte";
  import { saveBackupViaFilePicker, type ThemeMode } from "../store";

  let backupFileInput: HTMLInputElement | undefined = $state();

  async function onLocaleChange(nextLocale: LocaleCode): Promise<void> {
    await appBridge.setLocale(nextLocale);
    appBridge.pushToast(
      appBridge.tr("toast.language_changed", {
        language: SUPPORTED_LOCALES[nextLocale] ?? nextLocale,
      }),
      "info",
      2500,
    );
  }

  async function onExportBackup(): Promise<void> {
    const json = appBridge.controller.exportBackup();
    try {
      const saved = await saveBackupViaFilePicker(json, "umacompatcalc-backup.json");
      if (saved) {
        appBridge.pushToast(appBridge.tr("toast.backup_saved"), "success");
      }
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 5000);
    }
  }

  async function onImportBackupFile(e: Event): Promise<void> {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    try {
      const text = await file.text();
      const res = await appBridge.controller.importBackup(text, "merge");
      appBridge.pushToast(
        appBridge.tr("toast.backup_imported", {
          profiles: res.importedProfiles,
          g1: res.importedG1Overrides,
        }),
        "success",
        4000,
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 5000);
    }
  }
</script>

<div class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
  <!-- Global Exclude Quick Switcher -->
  <label class="flex items-center gap-1.5">
    <span class="font-semibold text-slate-600 dark:text-slate-400">
      {appBridge.tr("settings.exclude_label")}
    </span>
    <select
      value={appBridge.snap.activeExcludeProfileId ?? ""}
      onchange={(e) =>
        appBridge.controller.setActiveExcludeProfile(
          e.currentTarget.value || null,
        )}
      class="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      <option value="">
        {appBridge.tr("settings.exclude_none", {
          count: appBridge.snap.visibleCharacters.length,
        })}
      </option>
      {#each appBridge.snap.profiles as prof (prof.id)}
        <option value={prof.id}>{prof.name} (-{prof.characters.length})</option>
      {/each}
    </select>
  </label>

  <!-- Race Bonus Toggle -->
  <label class="flex cursor-pointer items-center gap-1.5">
    <input
      type="checkbox"
      checked={appBridge.snap.effectiveUseRaceBonus}
      onchange={(e) =>
        appBridge.controller.setUseRaceBonus(e.currentTarget.checked)}
      class="accent-cyan-600"
    />
    <span>{appBridge.tr("menu.race_bonus")}</span>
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

  <div class="ml-auto flex flex-wrap items-center gap-1.5">
    <button
      type="button"
      class="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onExportBackup}
    >
      {appBridge.tr("settings.export_json")}
    </button>
    <button
      type="button"
      class="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={() => backupFileInput?.click()}
    >
      {appBridge.tr("settings.import_json")}
    </button>

    <!-- Language -->
    <select
      aria-label={appBridge.tr("menu.language")}
      value={appBridge.snap.locale}
      onchange={(e) => onLocaleChange(e.currentTarget.value as LocaleCode)}
      class="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      {#each Object.entries(SUPPORTED_LOCALES) as [code, label] (code)}
        <option value={code}>{label}</option>
      {/each}
    </select>

    <!-- Theme -->
    <select
      aria-label={appBridge.tr("settings.theme_aria")}
      value={appBridge.snap.settings.theme}
      onchange={(e) =>
        appBridge.controller.setTheme(e.currentTarget.value as ThemeMode)}
      class="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      <option value="system">{appBridge.tr("settings.theme_system")}</option>
      <option value="light">{appBridge.tr("settings.theme_light")}</option>
      <option value="dark">{appBridge.tr("settings.theme_dark")}</option>
    </select>
  </div>

  <input
    bind:this={backupFileInput}
    type="file"
    accept=".json,application/json"
    class="hidden"
    onchange={onImportBackupFile}
  />
</div>
