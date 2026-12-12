<script lang="ts">
  import { appBridge } from "../lib/appState.svelte";
  import { copyTextToClipboard } from "../lib/clipboard";
  import CharacterGrid from "./CharacterGrid.svelte";

  let selectedProfileId = $state("");
  let draftSelected = $state<Set<string>>(new Set());
  let shareInput = $state("");

  $effect(() => {
    const profiles = appBridge.snap.profiles;
    if (profiles.length === 0) return;
    if (!profiles.some((p) => p.id === selectedProfileId)) {
      selectedProfileId = profiles[0].id;
    }
  });

  const activeProfile = $derived(
    appBridge.snap.profiles.find((p) => p.id === selectedProfileId) ?? null,
  );

  $effect(() => {
    if (activeProfile) {
      draftSelected = new Set(activeProfile.characters);
    } else {
      draftSelected = new Set();
    }
  });

  async function onNewProfile(): Promise<void> {
    const name = window.prompt(appBridge.tr("profile.new_prompt"));
    if (!name || !name.trim()) return;
    try {
      const created = await appBridge.controller.createProfile(name.trim());
      selectedProfileId = created.id;
      appBridge.pushToast(
        appBridge.tr("profile.created_toast", { name: created.name }),
        "success",
      );
    } catch (err) {
      appBridge.pushToast(
        err instanceof Error ? err.message : String(err),
        "error",
      );
    }
  }

  async function onRenameProfile(): Promise<void> {
    if (!activeProfile) return;
    const newName = window.prompt(
      appBridge.tr("profile.rename_prompt"),
      activeProfile.name,
    );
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
      appBridge.pushToast(
        err instanceof Error ? err.message : String(err),
        "error",
      );
    }
  }

  async function onDuplicateProfile(): Promise<void> {
    if (!activeProfile) return;
    const dup = await appBridge.controller.duplicateProfile(activeProfile.id);
    selectedProfileId = dup.id;
    appBridge.pushToast(`「${dup.name}」に複製しました`, "success");
  }

  async function onDeleteProfile(): Promise<void> {
    if (!activeProfile) return;
    if (!window.confirm(appBridge.tr("profile.delete_body", { name: activeProfile.name }))) {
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
    if (!activeProfile) return;
    const code = appBridge.controller.encodeProfileShareCode(activeProfile.id);
    const ok = await copyTextToClipboard(code);
    appBridge.pushToast(
      ok
        ? `共有コードをコピーしました (${code.length}文字)`
        : "クリップボードへのコピーに失敗しました",
      ok ? "success" : "error",
      3000,
    );
  }

  async function onImportShareCode(): Promise<void> {
    if (!shareInput.trim()) return;
    try {
      const created = await appBridge.controller.importProfileShareCode(
        shareInput.trim(),
      );
      selectedProfileId = created.id;
      shareInput = "";
      appBridge.pushToast(
        `共有コードから「${created.name}」(${created.characters.length}人)を取り込みました`,
        "success",
      );
    } catch (err) {
      appBridge.pushToast(
        err instanceof Error ? err.message : String(err),
        "error",
      );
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
      {#each appBridge.snap.profiles as prof (prof.id)}
        <option value={prof.id}>{prof.name} ({prof.characters.length})</option>
      {/each}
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
      class="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onRenameProfile}
    >
      {appBridge.tr("profile.rename")}
    </button>
    <button
      type="button"
      class="rounded border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onDuplicateProfile}
    >
      複製
    </button>
    <button
      type="button"
      class="rounded border border-rose-400 px-2.5 py-1.5 text-xs text-rose-600 hover:bg-rose-50 dark:border-rose-700 dark:text-rose-400 dark:hover:bg-rose-950/40"
      onclick={onDeleteProfile}
    >
      {appBridge.tr("profile.delete")}
    </button>

    <label class="flex cursor-pointer items-center gap-1.5 text-xs">
      <input
        type="checkbox"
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
      class="ml-auto rounded-lg bg-cyan-700 px-4 py-1.5 text-xs font-bold text-white hover:bg-cyan-600"
      onclick={onSave}
    >
      {appBridge.tr("profile.save")}
    </button>
  </section>

  <!-- Compact Share Code Bar -->
  <section class="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900">
    <button
      type="button"
      class="rounded border border-cyan-600 px-3 py-1.5 font-medium text-cyan-700 hover:bg-cyan-50 dark:text-cyan-400 dark:hover:bg-cyan-950"
      onclick={onCopyShareCode}
    >
      共有コードをコピー (Bitset)
    </button>
    <input
      type="text"
      bind:value={shareInput}
      placeholder="UMA1.... の共有コードを貼り付けて取り込み"
      class="min-w-56 flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
    />
    <button
      type="button"
      disabled={!shareInput.trim()}
      class="rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
      onclick={onImportShareCode}
    >
      コード取込
    </button>
  </section>

  <CharacterGrid
    characters={appBridge.snap.characters}
    selected={draftSelected}
    onChange={(next) => (draftSelected = next)}
  />
</div>
