<script lang="ts">
  import { SUPPORTED_LOCALES, type LocaleCode } from "../i18n";
  import { appBridge } from "../lib/appState.svelte";
  import { saveBackupViaFilePicker, type ThemeMode } from "../store";

  let syncingSource = $state(false);
  let backupFileInput: HTMLInputElement | undefined = $state();

  async function onLocaleChange(nextLocale: LocaleCode): Promise<void> {
    await appBridge.controller.setLocale(nextLocale);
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
    await saveBackupViaFilePicker(json, "umasearch-backup.json");
    appBridge.pushToast("バックアップJSONを保存しました", "success");
  }

  async function onImportBackupFile(e: Event): Promise<void> {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    try {
      const text = await file.text();
      const res = await appBridge.controller.importBackup(text, "merge");
      const fmt =
        res.sourceFormat === "legacy-desktop"
          ? "デスクトップ版 settings.json"
          : "PWAバックアップ";
      appBridge.pushToast(
        `${fmt} を取り込みました (プロファイル:${res.importedProfiles}件, G1差分:${res.importedG1Overrides}件)`,
        "success",
        4000,
      );
    } catch (err) {
      appBridge.pushToast(
        err instanceof Error ? err.message : String(err),
        "error",
        5000,
      );
    }
  }

  async function onFetchLatestSource(): Promise<void> {
    syncingSource = true;
    try {
      const outcome = await appBridge.controller.syncFromGitHubRaw();
      if (!outcome.isUpdated) {
        appBridge.pushToast("相性データはすでに最新です", "info");
      } else {
        appBridge.pushToast(
          `相性データを更新しました (${appBridge.snap.characters.length}キャラ)`,
          "success",
        );
        if (outcome.diff.addedCharacters.length > 0) {
          appBridge.notifyNewCharacters(outcome.diff.addedCharacters);
        }
      }
    } catch (err) {
      appBridge.pushToast(
        err instanceof Error ? err.message : String(err),
        "error",
        5000,
      );
    } finally {
      syncingSource = false;
    }
  }

  async function onRequestPersist(): Promise<void> {
    const res = await appBridge.controller.requestPersistentStorage();
    appBridge.pushToast(
      res
        ? "ブラウザの永続ストレージ保護が有効になりました"
        : "永続ストレージ権限はブラウザ設定に委ねられました",
      res ? "success" : "info",
    );
  }
</script>

<div class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
  <!-- Global Exclude Quick Switcher -->
  <label class="flex items-center gap-1.5">
    <span class="font-semibold text-slate-600 dark:text-slate-400">除外:</span>
    <select
      value={appBridge.snap.activeExcludeProfileId ?? ""}
      onchange={(e) =>
        appBridge.controller.setActiveExcludeProfile(
          e.currentTarget.value || null,
        )}
      class="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      <option value="">なし (全 {appBridge.snap.characters.length} 人)</option>
      {#each appBridge.snap.profiles as prof (prof.id)}
        <option value={prof.id}>{prof.name} (-{prof.characters.length})</option>
      {/each}
    </select>
  </label>

  <!-- Race Bonus Toggle -->
  <label class="flex cursor-pointer items-center gap-1.5">
    <input
      type="checkbox"
      checked={appBridge.snap.settings.useRaceBonus}
      onchange={(e) =>
        appBridge.controller.setUseRaceBonus(e.currentTarget.checked)}
      class="accent-cyan-600"
    />
    <span>{appBridge.tr("menu.race_bonus")}</span>
  </label>

  <div class="ml-auto flex flex-wrap items-center gap-1.5">
    <button
      type="button"
      disabled={syncingSource}
      class="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onFetchLatestSource}
    >
      {syncingSource ? "確認中..." : "ソース更新確認"}
    </button>
    <button
      type="button"
      class="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onExportBackup}
    >
      JSON保存
    </button>
    <button
      type="button"
      class="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={() => backupFileInput?.click()}
    >
      JSON/旧設定読込
    </button>
    {#if appBridge.snap.persistence.persisted === false}
      <button
        type="button"
        class="rounded border border-amber-500 px-2 py-1 text-amber-600 hover:bg-amber-50 dark:text-amber-400"
        onclick={onRequestPersist}
      >
        永続化保護
      </button>
    {/if}

    <!-- Language -->
    <select
      aria-label="Language"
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
      aria-label="Theme"
      value={appBridge.snap.settings.theme}
      onchange={(e) =>
        appBridge.controller.setTheme(e.currentTarget.value as ThemeMode)}
      class="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      <option value="system">Auto</option>
      <option value="light">Light</option>
      <option value="dark">Dark</option>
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
