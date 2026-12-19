<script lang="ts">
  import { onMount } from "svelte";
  import {
    APP_LICENSE_SPDX,
    APP_REPO_URL,
    DATA_SOURCE_REPO_NAME,
    DATA_SOURCE_REPO_URL,
  } from "./config/links";
  import type { HelpModalTabId, HelpPageId } from "./i18n";
  import { appBridge } from "./lib/appState.svelte";
  import {
    decodeSearchStateFromHash,
    extractProfileShareCodeFromHash,
    type ShareableSearchState,
  } from "./store";
  import CharaNameEditorView from "./ui/CharaNameEditorView.svelte";
  import DialogHost from "./ui/DialogHost.svelte";
  import G1EditorView from "./ui/G1EditorView.svelte";
  import HelpModal from "./ui/HelpModal.svelte";
  import ProfileView from "./ui/ProfileView.svelte";
  import RaceNameEditorView from "./ui/RaceNameEditorView.svelte";
  import SearchView from "./ui/SearchView.svelte";
  import SettingsBar from "./ui/SettingsBar.svelte";
  import ToastHost from "./ui/ToastHost.svelte";

  type ActivePageId = HelpPageId | "charaNames" | "raceNames";

  let activePage = $state<ActivePageId>("search");
  let showHelp = $state(false);
  let helpTab = $state<HelpModalTabId | null>(null);
  let bootError = $state<string | null>(null);
  let initialQuery = $state<ShareableSearchState | null>(null);
  let syncingSource = $state(false);
  let syncCooldownSec = $state(0);
  let syncCooldownTimer: ReturnType<typeof setInterval> | null = null;

  function stopSyncCooldownTimer(): void {
    if (syncCooldownTimer !== null) {
      clearInterval(syncCooldownTimer);
      syncCooldownTimer = null;
    }
  }

  function startSyncCooldownCountdown(): void {
    const refresh = (): void => {
      const remainingMs = appBridge.controller.getSourceSyncCooldownRemainingMs();
      syncCooldownSec = Math.ceil(remainingMs / 1000);
      if (syncCooldownSec <= 0) {
        stopSyncCooldownTimer();
      }
    };
    stopSyncCooldownTimer();
    refresh();
    if (syncCooldownSec > 0) {
      syncCooldownTimer = setInterval(refresh, 1000);
    }
  }

  async function onFetchLatestSource(): Promise<void> {
    if (syncingSource || syncCooldownSec > 0) return;
    syncingSource = true;
    try {
      const outcome = await appBridge.controller.syncFromGitHubRaw();
      startSyncCooldownCountdown();
      if (!outcome.isUpdated) {
        appBridge.pushToast(appBridge.tr("toast.source_up_to_date"), "info");
      } else {
        appBridge.pushToast(
          appBridge.tr("toast.source_updated", {
            count: appBridge.snap.characters.length,
          }),
          "success",
        );
        if (outcome.diff.addedCharacters.length > 0) {
          appBridge.notifyNewCharacters(outcome.diff.addedCharacters);
        }
      }
    } catch (err) {
      startSyncCooldownCountdown();
      appBridge.pushToast(appBridge.formatError(err), "error", 5000);
    } finally {
      syncingSource = false;
    }
  }

  const showCharaEditorTab = $derived(
    appBridge.snap.locale !== "ja" &&
      appBridge.snap.settings.showCharaNameEditorTab,
  );

  const showRaceEditorTab = $derived(
    appBridge.snap.locale !== "ja" &&
      appBridge.snap.settings.showRaceNameEditorTab,
  );

  $effect(() => {
    if (!showCharaEditorTab && activePage === "charaNames") {
      activePage = "search";
    }
    if (!showRaceEditorTab && activePage === "raceNames") {
      activePage = "search";
    }
  });

  $effect(() => {
    if (appBridge.snap.locale === "ja" && helpTab === "translation") {
      helpTab = "search";
    }
  });

  function openHelp(): void {
    if (helpTab === null) {
      helpTab =
        activePage === "charaNames" || activePage === "raceNames"
          ? appBridge.snap.locale === "ja"
            ? "search"
            : "translation"
          : activePage;
    } else if (helpTab === "translation" && appBridge.snap.locale === "ja") {
      helpTab = "search";
    }
    showHelp = true;
  }

  onMount(() => {
    void (async () => {
      try {
        await appBridge.init();
        const hash = window.location.hash;
        if (hash) {
          const decodedQuery = decodeSearchStateFromHash(hash);
          if (decodedQuery) {
            initialQuery = decodedQuery;
          }
          const sharedProfileCode = extractProfileShareCodeFromHash(hash);
          if (sharedProfileCode) {
            try {
              const { profile: prof, unknownIdCount } =
                await appBridge.controller.importProfileShareCode(sharedProfileCode);
              const note =
                unknownIdCount > 0
                  ? appBridge.tr("profile.share_unknown_skipped", {
                      count: unknownIdCount,
                    })
                  : "";
              appBridge.pushToast(
                `${appBridge.tr("profile.share_link_imported", {
                  name: prof.name,
                  count: prof.characters.length,
                })}${note}`,
                "success",
                4000,
              );
            } catch (err) {
              appBridge.pushToast(appBridge.formatError(err), "error", 4500);
            }
          }
        }
      } catch (err) {
        bootError = appBridge.formatError(err);
      }
    })();

    return () => {
      stopSyncCooldownTimer();
      appBridge.dispose();
    };
  });
</script>

<div class="mx-auto flex min-h-screen max-w-7xl flex-col gap-3 p-3 sm:p-4">
  <header class="flex flex-wrap items-center justify-between gap-2">
    <div class="flex flex-wrap items-center gap-2">
      <h1 class="text-lg font-extrabold tracking-tight text-cyan-700 dark:text-cyan-400">
        {appBridge.tr("app.title")}
      </h1>
      {#if appBridge.snap.sourceMeta}
        <span class="rounded bg-slate-200 px-2 py-0.5 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
          {appBridge.tr("app.char_count_badge", {
            count: appBridge.snap.characters.length,
            origin: appBridge.tr(`app.origin.${appBridge.snap.sourceMeta.origin}`),
          })}
        </span>
        {#if appBridge.snap.initialized}
          <button
            type="button"
            disabled={syncingSource || syncCooldownSec > 0}
            class="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
            onclick={onFetchLatestSource}
          >
            {syncingSource
              ? appBridge.tr("settings.checking_source")
              : syncCooldownSec > 0
                ? appBridge.tr("settings.check_source_cooldown", {
                    seconds: syncCooldownSec,
                  })
                : appBridge.tr("settings.check_source")}
          </button>
        {/if}
      {/if}
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <nav class="flex gap-1 rounded-lg bg-slate-200/80 p-1 text-xs font-semibold dark:bg-slate-800">
        <button
          type="button"
          class={`rounded-md px-3 py-1.5 ${activePage === "search" ? "bg-white text-cyan-700 shadow-sm dark:bg-slate-900 dark:text-cyan-400" : "opacity-75 hover:opacity-100"}`}
          onclick={() => (activePage = "search")}
        >
          {appBridge.tr("menu.show_search")}
        </button>
        <button
          type="button"
          class={`rounded-md px-3 py-1.5 ${activePage === "profiles" ? "bg-white text-cyan-700 shadow-sm dark:bg-slate-900 dark:text-cyan-400" : "opacity-75 hover:opacity-100"}`}
          onclick={() => (activePage = "profiles")}
        >
          {appBridge.tr("menu.show_profile_editor")}
        </button>
        <button
          type="button"
          class={`rounded-md px-3 py-1.5 ${activePage === "g1" ? "bg-white text-cyan-700 shadow-sm dark:bg-slate-900 dark:text-cyan-400" : "opacity-75 hover:opacity-100"}`}
          onclick={() => (activePage = "g1")}
        >
          {appBridge.tr("menu.show_g1_editor")}
        </button>
        {#if showCharaEditorTab}
          <button
            type="button"
            class={`rounded-md px-3 py-1.5 ${activePage === "charaNames" ? "bg-white text-cyan-700 shadow-sm dark:bg-slate-900 dark:text-cyan-400" : "opacity-75 hover:opacity-100"}`}
            onclick={() => (activePage = "charaNames")}
          >
            {appBridge.tr("menu.show_chara_name_editor")}
          </button>
        {/if}
        {#if showRaceEditorTab}
          <button
            type="button"
            class={`rounded-md px-3 py-1.5 ${activePage === "raceNames" ? "bg-white text-cyan-700 shadow-sm dark:bg-slate-900 dark:text-cyan-400" : "opacity-75 hover:opacity-100"}`}
            onclick={() => (activePage = "raceNames")}
          >
            {appBridge.tr("menu.show_race_name_editor")}
          </button>
        {/if}
      </nav>
      <button
        type="button"
        class="rounded-lg border border-cyan-600/50 bg-cyan-50 px-3 py-1.5 text-xs font-semibold text-cyan-800 hover:bg-cyan-100 dark:bg-cyan-950/50 dark:text-cyan-300 dark:hover:bg-cyan-900/60"
        onclick={openHelp}
      >
        ? {appBridge.tr("menu.help")}
      </button>
    </div>
  </header>

  {#if bootError}
    <div class="rounded-xl border border-rose-500/40 bg-rose-50 p-4 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-200">
      {appBridge.tr("app.init_error", { message: bootError })}
    </div>
  {:else if !appBridge.snap.initialized}
    <div class="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
      {appBridge.tr("toast.startup")}
    </div>
  {:else}
    <SettingsBar />
    <main class="flex-1">
      {#if activePage === "search"}
        <SearchView {initialQuery} />
      {:else if activePage === "profiles"}
        <ProfileView />
      {:else if activePage === "g1"}
        <G1EditorView />
      {:else if activePage === "charaNames"}
        <CharaNameEditorView />
      {:else}
        <RaceNameEditorView />
      {/if}
    </main>
  {/if}

  <footer class="mt-auto flex flex-wrap items-center justify-end gap-x-4 gap-y-1 border-t border-slate-200/80 pt-2.5 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
    <span>{appBridge.tr("footer.license", { license: APP_LICENSE_SPDX })}</span>
    <a
      href={APP_REPO_URL}
      target="_blank"
      rel="noopener noreferrer"
      class="underline decoration-slate-400/60 underline-offset-2 hover:text-cyan-700 dark:hover:text-cyan-400"
    >
      {appBridge.tr("footer.source_code")}
    </a>
    <span>
      {appBridge.tr("footer.data_source")}
      <a
        href={DATA_SOURCE_REPO_URL}
        target="_blank"
        rel="noopener noreferrer"
        class="underline decoration-slate-400/60 underline-offset-2 hover:text-cyan-700 dark:hover:text-cyan-400"
      >
        {DATA_SOURCE_REPO_NAME}
      </a>
    </span>
  </footer>
</div>

<ToastHost />
<DialogHost />

{#if showHelp}
  <HelpModal
    activeTab={helpTab ?? "search"}
    onTabChange={(tab) => (helpTab = tab)}
    onClose={() => (showHelp = false)}
  />
{/if}
