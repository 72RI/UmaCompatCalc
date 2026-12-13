<script lang="ts">
  import type { HelpPageId } from "../i18n";
  import { appBridge } from "../lib/appState.svelte";

  interface Props {
    initialPage: HelpPageId;
    onClose: () => void;
  }

  let { initialPage, onClose }: Props = $props();
  let activeTab = $state<HelpPageId>("search");

  $effect(() => {
    activeTab = initialPage;
  });

  const doc = $derived(appBridge.getHelpPage(activeTab));

  const tabs: readonly { id: HelpPageId; labelKey: string }[] = [
    { id: "search", labelKey: "help.tab_search" },
    { id: "profiles", labelKey: "help.tab_profiles" },
    { id: "g1", labelKey: "help.tab_g1" },
  ];

  function onKeydown(e: KeyboardEvent): void {
    if (e.key === "Escape") {
      onClose();
    }
  }
</script>

<svelte:window onkeydown={onKeydown} />

<div
  class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3 sm:p-4"
  role="dialog"
  aria-modal="true"
  tabindex="-1"
  aria-label={appBridge.tr("help.modal_title")}
  onkeydown={onKeydown}
  onclick={(e) => {
    if (e.target === e.currentTarget) onClose();
  }}
>
  <div
    class="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-xl border border-slate-200 bg-slate-50 shadow-2xl dark:border-slate-700 dark:bg-slate-950"
  >
    <!-- Header -->
    <div class="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
      <h2 class="text-sm font-bold text-cyan-700 dark:text-cyan-400">
        {appBridge.tr("help.modal_title")} — {doc.title}
      </h2>
      <button
        type="button"
        class="rounded px-2 py-0.5 text-sm opacity-70 hover:bg-slate-200 hover:opacity-100 dark:hover:bg-slate-800"
        aria-label={appBridge.tr("common.close")}
        onclick={onClose}
      >
        ✕
      </button>
    </div>

    <!-- 3-Page Help Switch Tabs -->
    <div class="flex flex-wrap gap-1 border-b border-slate-200 bg-white px-4 pt-2 dark:border-slate-800 dark:bg-slate-900">
      {#each tabs as tab (tab.id)}
        <button
          type="button"
          class={`border-b-2 px-3 py-1.5 text-xs font-semibold transition ${activeTab === tab.id ? "border-cyan-600 text-cyan-700 dark:text-cyan-400" : "border-transparent opacity-65 hover:opacity-100"}`}
          onclick={() => (activeTab = tab.id)}
        >
          {appBridge.tr(tab.labelKey)}
        </button>
      {/each}
    </div>

    <!-- Help Body -->
    <div class="flex-1 space-y-5 overflow-y-auto p-4 text-xs leading-relaxed sm:p-5">
      <p class="rounded-lg border border-cyan-600/20 bg-cyan-50/70 p-3 text-slate-800 dark:bg-cyan-950/30 dark:text-slate-200">
        {doc.lead}
      </p>

      <!-- Quick Start -->
      <section class="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
        <h3 class="mb-2 text-xs font-bold text-cyan-700 dark:text-cyan-400">
          {doc.quickStartHeading}
        </h3>
        <ol class="list-decimal space-y-1.5 pl-5 text-slate-700 dark:text-slate-300">
          {#each doc.quickStart as step}
            <li>{step}</li>
          {/each}
        </ol>
      </section>

      <!-- Sections -->
      {#each doc.sections as sec}
        <section class="space-y-2.5">
          <h3 class="border-b border-slate-200 pb-1 text-xs font-bold text-slate-900 dark:border-slate-800 dark:text-slate-100">
            {sec.heading}
          </h3>

          {#if sec.recipes && sec.recipes.length > 0}
            <div class="space-y-2.5">
              {#each sec.recipes as recipe}
                <div class="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
                  <p class="mb-1.5 font-bold text-slate-900 dark:text-slate-100">
                    {recipe.goal}
                  </p>
                  <ul class="list-disc space-y-1 pl-5 text-slate-700 dark:text-slate-300">
                    {#each recipe.steps as s}
                      <li>{s}</li>
                    {/each}
                  </ul>
                  {#if recipe.note}
                    <p class="mt-2 rounded bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                      {recipe.note}
                    </p>
                  {/if}
                </div>
              {/each}
            </div>
          {/if}

          {#if sec.items && sec.items.length > 0}
            <dl class="space-y-2 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
              {#each sec.items as item}
                <div class="border-b border-slate-100 pb-2 last:border-b-0 last:pb-0 dark:border-slate-800">
                  <dt class="font-bold text-slate-900 dark:text-slate-100">{item.label}</dt>
                  <dd class="mt-0.5 text-slate-700 dark:text-slate-300">{item.detail}</dd>
                </div>
              {/each}
            </dl>
          {/if}

          {#if sec.notes && sec.notes.length > 0}
            <ul class="list-disc space-y-1.5 rounded-lg border border-slate-200 bg-white p-3 pl-7 text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
              {#each sec.notes as note}
                <li>{note}</li>
              {/each}
            </ul>
          {/if}
        </section>
      {/each}
    </div>

    <!-- Footer -->
    <div class="flex justify-end border-t border-slate-200 px-4 py-2.5 dark:border-slate-800">
      <button
        type="button"
        class="rounded-lg bg-slate-800 px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-700 dark:bg-slate-700 dark:hover:bg-slate-600"
        onclick={onClose}
      >
        {appBridge.tr("common.close")}
      </button>
    </div>
  </div>
</div>
