<script lang="ts">
  import { appBridge } from "../lib/appState.svelte";

  const toneClasses: Record<string, string> = {
    info: "border-cyan-600/40 bg-slate-900/95 text-slate-100",
    success: "border-emerald-500/50 bg-emerald-950/95 text-emerald-50",
    warning: "border-amber-500/50 bg-amber-950/95 text-amber-50",
    error: "border-rose-500/50 bg-rose-950/95 text-rose-50",
  };
</script>

{#if appBridge.toasts.length > 0}
  <div
    class="fixed right-3 bottom-3 z-50 flex max-w-sm flex-col gap-2"
    aria-live="polite"
  >
    {#each appBridge.toasts as toast (toast.id)}
      <div
        class={`rounded-lg border px-3.5 py-2.5 text-sm shadow-lg backdrop-blur ${toneClasses[toast.tone] ?? toneClasses.info}`}
      >
        <div class="flex items-start justify-between gap-3">
          <p class="whitespace-pre-line leading-snug">{toast.message}</p>
          <button
            type="button"
            class="shrink-0 text-xs opacity-70 hover:opacity-100"
            onclick={() => appBridge.dismissToast(toast.id)}
            aria-label={appBridge.tr("common.close")}
          >
            ✕
          </button>
        </div>
        {#if toast.actions && toast.actions.length > 0}
          <div class="mt-2 flex flex-wrap gap-2">
            {#each toast.actions as act}
              <button
                type="button"
                class="rounded bg-cyan-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-cyan-500"
                onclick={async () => {
                  await act.onClick();
                  appBridge.dismissToast(toast.id);
                }}
              >
                {act.label}
              </button>
            {/each}
          </div>
        {/if}
      </div>
    {/each}
  </div>
{/if}
