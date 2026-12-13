<script lang="ts">
  import { onMount } from "svelte";
  import { appBridge } from "./lib/appState.svelte";
  import {
    decodeSearchStateFromHash,
    extractProfileShareCodeFromHash,
    type ShareableSearchState,
  } from "./store";
  import G1EditorView from "./ui/G1EditorView.svelte";
  import ProfileView from "./ui/ProfileView.svelte";
  import SearchView from "./ui/SearchView.svelte";
  import SettingsBar from "./ui/SettingsBar.svelte";
  import ToastHost from "./ui/ToastHost.svelte";

  type PageId = "search" | "profiles" | "g1";

  let activePage = $state<PageId>("search");
  let bootError = $state<string | null>(null);
  let initialQuery = $state<ShareableSearchState | null>(null);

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
                unknownIdCount > 0 ? `（※未収録 ${unknownIdCount} 名スキップ）` : "";
              appBridge.pushToast(
                `共有リンクからプロファイル「${prof.name}」(${prof.characters.length}人)を取り込みました${note}`,
                "success",
                4000,
              );
            } catch (err) {
              appBridge.pushToast(
                err instanceof Error ? err.message : String(err),
                "error",
                4500,
              );
            }
          }
        }
      } catch (err) {
        bootError = err instanceof Error ? err.message : String(err);
      }
    })();

    return () => {
      appBridge.dispose();
    };
  });
</script>

<div class="mx-auto flex min-h-screen max-w-7xl flex-col gap-3 p-3 sm:p-4">
  <header class="flex flex-wrap items-center justify-between gap-2">
    <div class="flex items-center gap-2">
      <h1 class="text-lg font-extrabold tracking-tight text-cyan-700 dark:text-cyan-400">
        UmaSearch PWA
      </h1>
      {#if appBridge.snap.sourceMeta}
        <span class="rounded bg-slate-200 px-2 py-0.5 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
          {appBridge.snap.characters.length} キャラ ({appBridge.snap.sourceMeta.origin})
        </span>
      {/if}
    </div>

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
    </nav>
  </header>

  {#if bootError}
    <div class="rounded-xl border border-rose-500/40 bg-rose-50 p-4 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-200">
      初期化エラー: {bootError}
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
      {:else}
        <G1EditorView />
      {/if}
    </main>
  {/if}
</div>

<ToastHost />
