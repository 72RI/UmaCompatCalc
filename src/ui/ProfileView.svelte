<script lang="ts">
  import { appBridge } from "../lib/appState.svelte";
  import { copyTextToClipboard } from "../lib/clipboard";
  import { MAX_PROFILE_NAME_LENGTH } from "../store";
  import CharacterGrid from "./CharacterGrid.svelte";

  let selectedProfileId = $state("");
  let draftSelected = $state<Set<string>>(new Set());
  let shareInput = $state("");

  $effect(() => {
    const profiles = appBridge.snap.profiles;
    const presets = appBridge.snap.presetProfiles;
    if (profiles.length === 0 && presets.length === 0) return;
    const existsInUser = profiles.some((p) => p.id === selectedProfileId);
    const existsInPreset = presets.some((p) => p.id === selectedProfileId);
    if (!existsInUser && !existsInPreset) {
      selectedProfileId = profiles[0]?.id ?? presets[0]?.id ?? "";
    }
  });

  const activeProfile = $derived(
    appBridge.snap.profiles.find((p) => p.id === selectedProfileId) ?? null,
  );
  const activePreset = $derived(
    appBridge.snap.presetProfiles.find((p) => p.id === selectedProfileId) ?? null,
  );
  const isPresetSelected = $derived(activePreset !== null);

  let lastSyncedProfileKey = "";
  $effect(() => {
    const nextKey = activeProfile
      ? `u|${activeProfile.id}|${activeProfile.updatedAt}|${activeProfile.characters.join("\0")}`
      : activePreset
        ? `p|${activePreset.id}|${activePreset.characters.join("\0")}`
        : "";
    if (nextKey === lastSyncedProfileKey) return;
    lastSyncedProfileKey = nextKey;
    draftSelected = activeProfile
      ? new Set(activeProfile.characters)
      : activePreset
        ? new Set(activePreset.characters)
        : new Set();
  });

  async function onNewProfile(): Promise<void> {
    const name = await appBridge.prompt({
      title: appBridge.tr("profile.new"),
      message: `${appBridge.tr("profile.new_prompt")}${appBridge.tr("common.max_chars_hint", { max: MAX_PROFILE_NAME_LENGTH })}`,
      maxLength: MAX_PROFILE_NAME_LENGTH,
    });
    if (!name || !name.trim()) return;
    try {
      const created = await appBridge.controller.createProfile(name.trim());
      selectedProfileId = created.id;
      appBridge.pushToast(
        appBridge.tr("profile.created_toast", { name: created.name }),
        "success",
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error");
    }
  }

  async function onRenameProfile(): Promise<void> {
    if (!activeProfile) return;
    const newName = await appBridge.prompt({
      title: appBridge.tr("profile.rename"),
      message: `${appBridge.tr("profile.rename_prompt")}${appBridge.tr("common.max_chars_hint", { max: MAX_PROFILE_NAME_LENGTH })}`,
      defaultValue: activeProfile.name,
      maxLength: MAX_PROFILE_NAME_LENGTH,
    });
    if (!newName || !newName.trim() || newName.trim() === activeProfile.name) return;
    try {
      const oldName = activeProfile.name;
      const updated = await appBridge.controller.renameProfile(
        activeProfile.id,
        newName.trim(),
      );
      appBridge.pushToast(
        appBridge.tr("profile.renamed_toast", { old_name: oldName, new_name: updated.name }),
        "success",
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error");
    }
  }

  async function onDuplicateProfile(): Promise<void> {
    const targetId = activeProfile?.id ?? activePreset?.id;
    if (!targetId) return;
    const dup = await appBridge.controller.duplicateProfile(targetId);
    selectedProfileId = dup.id;
    appBridge.pushToast(
      appBridge.tr("profile.duplicated_toast", { name: dup.name }),
      "success",
    );
  }

  async function onDeleteProfile(): Promise<void> {
    if (!activeProfile) return;
    const ok = await appBridge.confirm({
      title: appBridge.tr("profile.delete"),
      message: appBridge.tr("profile.delete_body", { name: activeProfile.name }),
      confirmLabel: appBridge.tr("profile.delete"),
      tone: "danger",
    });
    if (!ok) {
      return;
    }
    const name = activeProfile.name;
    await appBridge.controller.deleteProfile(activeProfile.id);
    appBridge.pushToast(appBridge.tr("profile.deleted_toast", { name }), "info");
  }

  async function onSave(): Promise<void> {
    if (!activeProfile) return;
    const updated = await appBridge.controller.updateProfileCharacters(
      activeProfile.id,
      draftSelected,
    );
    appBridge.pushToast(
      appBridge.tr("profile.saved_toast", {
        name: updated.name,
        count: updated.characters.length,
      }),
      "success",
    );
  }

  async function onToggleGlobalExclude(checked: boolean): Promise<void> {
    if (!activeProfile) return;
    await appBridge.controller.setActiveExcludeProfile(
      checked ? activeProfile.id : null,
    );
    appBridge.pushToast(
      checked
        ? appBridge.tr("profile.toast_global_set", { name: activeProfile.name })
        : appBridge.tr("profile.toast_global_unset"),
      "info",
    );
  }

  async function onCopyShareCode(): Promise<void> {
    const code = appBridge.controller.encodeCharacterSelectionShareCode(draftSelected);
    const ok = await copyTextToClipboard(code);
    appBridge.pushToast(
      ok
        ? appBridge.tr("profile.share_copied", {
            len: code.length,
            count: draftSelected.size,
          })
        : appBridge.tr("toast.copy_failed"),
      ok ? "success" : "error",
      3000,
    );
  }

  async function onApplyShareCodeToCurrent(): Promise<void> {
    if (!activeProfile || !shareInput.trim()) return;
    try {
      const { profile: updated, unknownIdCount } =
        await appBridge.controller.applyShareCodeToProfile(
          activeProfile.id,
          shareInput.trim(),
        );
      shareInput = "";
      const note =
        unknownIdCount > 0
          ? appBridge.tr("profile.share_unknown_skipped", { count: unknownIdCount })
          : "";
      appBridge.pushToast(
        `${appBridge.tr("profile.share_applied", {
          name: updated.name,
          count: updated.characters.length,
        })}${note}`,
        "success",
        4000,
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 4500);
    }
  }

  async function onImportShareCodeAsNew(): Promise<void> {
    if (!shareInput.trim()) return;
    try {
      // Validate code before prompting for a name
      appBridge.controller.decodeProfileShareCode(shareInput.trim());
      const defaultShared = appBridge.tr("profile.default_shared_name");
      const name = await appBridge.prompt({
        title: appBridge.tr("profile.import_share_new"),
        message: `${appBridge.tr("profile.import_new_prompt")}${appBridge.tr("common.max_chars_hint", { max: MAX_PROFILE_NAME_LENGTH })}`,
        defaultValue: defaultShared,
        maxLength: MAX_PROFILE_NAME_LENGTH,
      });
      if (name === null) return;
      const { profile: created, unknownIdCount } =
        await appBridge.controller.importProfileShareCode(
          shareInput.trim(),
          name.trim() || defaultShared,
        );
      selectedProfileId = created.id;
      shareInput = "";
      const note =
        unknownIdCount > 0
          ? appBridge.tr("profile.share_unknown_skipped", { count: unknownIdCount })
          : "";
      appBridge.pushToast(
        `${appBridge.tr("profile.share_created", {
          name: created.name,
          count: created.characters.length,
        })}${note}`,
        "success",
        4000,
      );
    } catch (err) {
      appBridge.pushToast(appBridge.formatError(err), "error", 4500);
    }
  }
</script>

<div class="flex flex-col gap-4">
  <section class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <span class="text-xs font-bold">{appBridge.tr("profile.label")}</span>
    <select
      bind:value={selectedProfileId}
      class="min-w-44 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    >
      <optgroup label={appBridge.tr("profile.group_user")}>
        {#each appBridge.snap.profiles as prof (prof.id)}
          <option value={prof.id}>{prof.name} ({prof.characters.length})</option>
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

    <button
      type="button"
      class="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onNewProfile}
    >
      {appBridge.tr("profile.new")}
    </button>
    <button
      type="button"
      disabled={!activeProfile}
      class="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onRenameProfile}
    >
      {appBridge.tr("profile.rename")}
    </button>
    <button
      type="button"
      disabled={!activeProfile && !activePreset}
      class="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onDuplicateProfile}
    >
      {appBridge.tr("profile.duplicate")}
    </button>
    <button
      type="button"
      disabled={!activeProfile}
      class="rounded border border-rose-400 px-2.5 py-1.5 text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-40 dark:border-rose-700 dark:text-rose-400 dark:hover:bg-rose-950/40"
      onclick={onDeleteProfile}
    >
      {appBridge.tr("profile.delete")}
    </button>

    <label
      class={`flex items-center gap-1.5 text-xs ${activeProfile ? "cursor-pointer" : "cursor-not-allowed opacity-40"}`}
    >
      <input
        type="checkbox"
        disabled={!activeProfile}
        checked={Boolean(
          activeProfile &&
            appBridge.snap.activeExcludeProfileId === activeProfile.id,
        )}
        onchange={(e) => onToggleGlobalExclude(e.currentTarget.checked)}
        class="accent-cyan-600"
      />
      <span>{appBridge.tr("profile.apply_global_exclude")}</span>
    </label>

    <button
      type="button"
      disabled={!activeProfile}
      class="ml-auto rounded-lg bg-cyan-700 px-4 py-1.5 text-xs font-bold text-white hover:bg-cyan-600 disabled:opacity-40"
      onclick={onSave}
    >
      {appBridge.tr("profile.save")}
    </button>
  </section>

  {#if isPresetSelected}
    <div class="rounded-lg border border-cyan-500/30 bg-cyan-50/70 px-3 py-2 text-xs text-cyan-900 dark:border-cyan-500/30 dark:bg-cyan-950/40 dark:text-cyan-200">
      {appBridge.tr("profile.preset_readonly_badge")}
    </div>
  {/if}

  <!-- Compact Share Code Bar -->
  <section class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <button
      type="button"
      class="rounded border border-cyan-600 px-3 py-1.5 font-medium text-cyan-700 hover:bg-cyan-50 dark:text-cyan-400 dark:hover:bg-cyan-950"
      onclick={onCopyShareCode}
    >
      {appBridge.tr("profile.copy_share_code")}
    </button>
    <input
      type="text"
      bind:value={shareInput}
      placeholder={appBridge.tr("profile.share_placeholder")}
      class="min-w-56 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    />
    <button
      type="button"
      disabled={!shareInput.trim() || !activeProfile}
      class="rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onApplyShareCodeToCurrent}
    >
      {appBridge.tr("profile.apply_share_current")}
    </button>
    <button
      type="button"
      disabled={!shareInput.trim()}
      class="rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onImportShareCodeAsNew}
    >
      {appBridge.tr("profile.import_share_new")}
    </button>
  </section>

  <CharacterGrid
    characters={appBridge.snap.visibleCharacters}
    selected={draftSelected}
    readonly={isPresetSelected}
    onChange={(next) => (draftSelected = next)}
  />
</div>
