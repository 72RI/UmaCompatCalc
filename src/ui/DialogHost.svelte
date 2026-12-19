<script lang="ts">
  import { appBridge } from "../lib/appState.svelte";

  let inputValue = $state("");
  let inputEl: HTMLInputElement | undefined = $state();
  let confirmBtnEl: HTMLButtonElement | undefined = $state();
  let cancelBtnEl: HTMLButtonElement | undefined = $state();

  let lastDialogId = -1;
  let previouslyFocused: HTMLElement | null = null;

  $effect(() => {
    const dialog = appBridge.activeDialog;
    if (!dialog) {
      lastDialogId = -1;
      if (previouslyFocused && typeof previouslyFocused.focus === "function") {
        const toRestore = previouslyFocused;
        previouslyFocused = null;
        queueMicrotask(() => toRestore.focus());
      }
      return;
    }

    if (dialog.id === lastDialogId) return;
    lastDialogId = dialog.id;

    if (
      typeof document !== "undefined" &&
      document.activeElement instanceof HTMLElement
    ) {
      previouslyFocused = document.activeElement;
    }

    if (dialog.kind === "prompt") {
      inputValue = dialog.defaultValue;
      queueMicrotask(() => {
        inputEl?.focus();
        inputEl?.select();
      });
    } else {
      queueMicrotask(() => {
        if (dialog.tone === "danger") {
          cancelBtnEl?.focus();
        } else {
          confirmBtnEl?.focus();
        }
      });
    }
  });

  function cancel(): void {
    const dialog = appBridge.activeDialog;
    if (!dialog) return;
    appBridge.resolveActiveDialog(dialog.kind === "confirm" ? false : null);
  }

  function submit(): void {
    const dialog = appBridge.activeDialog;
    if (!dialog) return;
    if (dialog.kind === "confirm") {
      appBridge.resolveActiveDialog(true);
    } else {
      appBridge.resolveActiveDialog(inputValue);
    }
  }

  function onWindowKeydown(e: KeyboardEvent): void {
    if (!appBridge.activeDialog) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      cancel();
    }
  }
</script>

<svelte:window onkeydown={onWindowKeydown} />

{#if appBridge.activeDialog}
  {@const dialog = appBridge.activeDialog}
  <div
    class="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4 backdrop-blur-[1px]"
    role="dialog"
    aria-modal="true"
    aria-label={dialog.title ?? dialog.message}
    tabindex="-1"
    onkeydown={onWindowKeydown}
    onclick={(e) => {
      if (e.target === e.currentTarget) cancel();
    }}
  >
    <div
      class="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-700 dark:bg-slate-900"
    >
      {#if dialog.title}
        <div class="mb-2.5 flex items-center justify-between gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
          <h2 class="text-sm font-bold text-slate-900 dark:text-slate-100">
            {dialog.title}
          </h2>
          <button
            type="button"
            class="text-sm opacity-70 hover:opacity-100"
            aria-label={appBridge.tr("common.close")}
            onclick={cancel}
          >
            ✕
          </button>
        </div>
      {/if}

      <p class="whitespace-pre-line text-sm leading-relaxed text-slate-700 dark:text-slate-200">
        {dialog.message}
      </p>

      {#if dialog.kind === "prompt"}
        <form
          class="mt-3 flex flex-col gap-3"
          onsubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <div>
            <input
              bind:this={inputEl}
              type="text"
              bind:value={inputValue}
              maxlength={dialog.maxLength}
              placeholder={dialog.placeholder}
              class="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-cyan-600 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
            {#if dialog.maxLength}
              <p class="mt-1 text-right text-[11px] text-slate-500 dark:text-slate-400">
                {Array.from(inputValue).length} / {dialog.maxLength}
              </p>
            {/if}
          </div>

          <div class="flex justify-end gap-2">
            <button
              bind:this={cancelBtnEl}
              type="button"
              class="rounded-lg border border-slate-300 px-3.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              onclick={cancel}
            >
              {dialog.cancelLabel ?? appBridge.tr("common.cancel")}
            </button>
            <button
              bind:this={confirmBtnEl}
              type="submit"
              class="rounded-lg bg-cyan-700 px-4 py-1.5 text-xs font-bold text-white hover:bg-cyan-600"
            >
              {dialog.confirmLabel ?? appBridge.tr("common.ok")}
            </button>
          </div>
        </form>
      {:else}
        <div class="mt-4 flex justify-end gap-2">
          <button
            bind:this={cancelBtnEl}
            type="button"
            class="rounded-lg border border-slate-300 px-3.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
            onclick={cancel}
          >
            {dialog.cancelLabel ?? appBridge.tr("common.cancel")}
          </button>
          <button
            bind:this={confirmBtnEl}
            type="button"
            class={dialog.tone === "danger"
              ? "rounded-lg bg-rose-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-rose-500"
              : "rounded-lg bg-cyan-700 px-4 py-1.5 text-xs font-bold text-white hover:bg-cyan-600"}
            onclick={submit}
          >
            {dialog.confirmLabel ?? appBridge.tr("common.ok")}
          </button>
        </div>
      {/if}
    </div>
  </div>
{/if}
