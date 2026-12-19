<script lang="ts">
  import { untrack } from "svelte";
  import { appBridge } from "../lib/appState.svelte";
  import { MAX_PROFILE_NAME_LENGTH, type SlotDomainSpec } from "../store";
  import CharacterGrid from "./CharacterGrid.svelte";

  interface Props {
    slotLabel: string;
    initialSpec: SlotDomainSpec | null;
    onApply: (spec: SlotDomainSpec | null) => void;
    onClose: () => void;
  }

  let { slotLabel, initialSpec, onApply, onClose }: Props = $props();

  let activeTab = $state<"profile" | "custom">("profile");
  let selectedProfileId = $state("");
  let inverted = $state(false);
  let customSet = $state<Set<string>>(new Set());

  $effect(() => {
    const spec = initialSpec;
    untrack(() => {
      if (spec?.type === "custom") {
        activeTab = "custom";
        customSet = new Set(spec.characters);
        if (!selectedProfileId) {
          selectedProfileId = appBridge.snap.profiles[0]?.id ?? "";
        }
      } else if (spec?.type === "profile") {
        activeTab = "profile";
        selectedProfileId = spec.profileId;
        inverted = spec.inverted;
      } else {
        selectedProfileId = appBridge.snap.profiles[0]?.id ?? "";
        inverted = false;
        customSet = new Set();
      }
    });
  });

  function onKeydown(e: KeyboardEvent): void {
    if (appBridge.activeDialog) return;
    if (e.key === "Escape") {
      onClose();
    }
  }

  const previewChars = $derived.by(() => {
    if (!selectedProfileId) return [];
    return appBridge.controller.resolveSlotDomain({
      type: "profile",
      profileId: selectedProfileId,
      inverted,
    });
  });

  function applySelection(): void {
    if (activeTab === "profile") {
      if (!selectedProfileId || previewChars.length === 0) {
        appBridge.pushToast(appBridge.tr("slot.warn_zero_candidates"), "warning");
        return;
      }
      onApply({ type: "profile", profileId: selectedProfileId, inverted });
      onClose();
      return;
    }

    const availSet = new Set(appBridge.snap.availableCharacters);
    const chosen = Array.from(customSet).filter((c) => availSet.has(c));
    if (chosen.length === 0) {
      appBridge.pushToast(appBridge.tr("slot.warn_zero_checked"), "warning");
      return;
    }
    onApply({ type: "custom", characters: chosen });
    onClose();
  }

  async function saveCustomAsProfile(): Promise<void> {
    if (customSet.size === 0) {
      appBridge.pushToast(appBridge.tr("slot.warn_empty_save"), "warning");
      return;
    }
    const name = await appBridge.prompt({
      title: appBridge.tr("slot.save_as_profile"),
      message: `${appBridge.tr("slot.save_new_prompt")}${appBridge.tr("common.max_chars_hint", { max: MAX_PROFILE_NAME_LENGTH })}`,
      maxLength: MAX_PROFILE_NAME_LENGTH,
    });
    if (!name || !name.trim()) return;
    try {
      const created = await appBridge.controller.createProfile(
        name.trim(),
        customSet,
      );
      selectedProfileId = created.id;
      appBridge.pushToast(
        appBridge.tr("slot.save_new_done_body", {
          name: created.name,
          count: created.characters.length,
        }),
        "success",
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error");
    }
  }
</script>

<svelte:window onkeydown={onKeydown} />

<div
  class="fixed inset-0 z-40 flex items-center justify-center bg-black/60 p-4"
  role="dialog"
  aria-modal="true"
  tabindex="-1"
  aria-label={appBridge.tr("slot.dialog_title", { slot: slotLabel })}
  onkeydown={onKeydown}
  onclick={(e) => {
    if (e.target === e.currentTarget) onClose();
  }}
>
  <div
    class="flex max-h-[88vh] w-full max-w-3xl flex-col rounded-xl border border-slate-200 bg-slate-50 shadow-2xl dark:border-slate-700 dark:bg-slate-950"
  >
    <div class="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
      <h2 class="text-sm font-bold">
        {appBridge.tr("slot.dialog_title", { slot: slotLabel })}
      </h2>
      <button
        type="button"
        class="text-sm opacity-70 hover:opacity-100"
        onclick={onClose}
      >
        ✕
      </button>
    </div>

    <div class="flex border-b border-slate-200 px-4 pt-2 dark:border-slate-800">
      <button
        type="button"
        class={`border-b-2 px-3 py-1.5 text-xs font-semibold ${activeTab === "profile" ? "border-cyan-600 text-cyan-600 dark:text-cyan-400" : "border-transparent opacity-70"}`}
        onclick={() => (activeTab = "profile")}
      >
        {appBridge.tr("slot.tab_profile")}
      </button>
      <button
        type="button"
        class={`border-b-2 px-3 py-1.5 text-xs font-semibold ${activeTab === "custom" ? "border-cyan-600 text-cyan-600 dark:text-cyan-400" : "border-transparent opacity-70"}`}
        onclick={() => (activeTab = "custom")}
      >
        {appBridge.tr("slot.tab_custom")}
      </button>
    </div>

    <div class="flex-1 overflow-y-auto p-4">
      {#if activeTab === "profile"}
        <div class="flex flex-col gap-3">
          <div class="flex flex-wrap items-center gap-3">
            <label class="flex items-center gap-2 text-xs font-semibold">
              <span>{appBridge.tr("slot.use_profile")}</span>
              <select
                bind:value={selectedProfileId}
                class="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              >
                <optgroup label={appBridge.tr("profile.group_user")}>
                  {#each appBridge.snap.profiles as prof (prof.id)}
                    <option value={prof.id}>
                      {prof.name} ({prof.characters.length})
                    </option>
                  {/each}
                </optgroup>
                <optgroup label={appBridge.tr("profile.group_presets")}>
                  {#each appBridge.snap.presetProfiles as preset (preset.id)}
                    <option value={preset.id}>
                      {appBridge.tr(preset.i18nKey)} ({preset.characters.length})
                    </option>
                  {/each}
                </optgroup>
              </select>
            </label>
            <label class="flex cursor-pointer items-center gap-1.5 text-xs">
              <input type="checkbox" bind:checked={inverted} class="accent-cyan-600" />
              <span>{appBridge.tr("slot.invert_profile")}</span>
            </label>
          </div>

          <div class="rounded-lg border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-900">
            <p class="mb-2 font-semibold text-cyan-700 dark:text-cyan-400">
              {appBridge.tr("slot.preview_count", { count: previewChars.length })}
            </p>
            {#if previewChars.length === 0}
              <p class="italic text-slate-500">{appBridge.tr("slot.preview_empty")}</p>
            {:else}
              <p class="leading-relaxed">
                {previewChars.map((c) => appBridge.trChara(c)).join(" / ")}
              </p>
            {/if}
          </div>
        </div>
      {:else}
        <div class="mb-2 flex items-center justify-between gap-2">
          <p class="text-xs text-slate-600 dark:text-slate-400">
            {appBridge.tr("slot.custom_info")}
          </p>
          <button
            type="button"
            class="shrink-0 rounded border border-cyan-600 px-2.5 py-1 text-xs text-cyan-700 hover:bg-cyan-50 dark:text-cyan-400 dark:hover:bg-cyan-950"
            onclick={saveCustomAsProfile}
          >
            {appBridge.tr("slot.save_as_profile")}
          </button>
        </div>
        <CharacterGrid
          characters={appBridge.snap.availableCharacters}
          selected={customSet}
          onChange={(next) => (customSet = next)}
        />
      {/if}
    </div>

    <div class="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-3 dark:border-slate-800">
      <button
        type="button"
        class="rounded border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={() => {
          onApply(null);
          onClose();
        }}
      >
        {appBridge.tr("slot.clear_slot")}
      </button>
      <div class="flex gap-2">
        <button
          type="button"
          class="rounded border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          onclick={onClose}
        >
          {appBridge.tr("common.cancel")}
        </button>
        <button
          type="button"
          class="rounded bg-cyan-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-cyan-600"
          onclick={applySelection}
        >
          {appBridge.tr("slot.apply_slot")}
        </button>
      </div>
    </div>
  </div>
</div>
