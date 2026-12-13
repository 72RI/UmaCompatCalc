/**
 * Thin Svelte 5 Runes bridge over the framework-agnostic AppController.
 * Replace src/ui/* freely without touching src/engine, src/store, src/i18n, or src/sync.
 */

import { registerSW } from "virtual:pwa-register";
import type { HelpPageDoc, HelpPageId } from "../i18n";
import {
  AppController,
  type AppSnapshot,
  type ThemeMode,
} from "../store";

export interface ToastAction {
  label: string;
  onClick: () => void | Promise<void>;
}

export interface ToastItem {
  id: number;
  message: string;
  tone: "info" | "success" | "warning" | "error";
  actions?: ToastAction[];
}

class ReactiveAppBridge {
  readonly controller = new AppController();
  snap = $state<AppSnapshot>(this.controller.getSnapshot());
  toasts = $state<ToastItem[]>([]);
  pwaNeedRefresh = $state(false);
  pwaOfflineReady = $state(false);

  private nextToastId = 1;
  private updateSWFn: ((reloadPage?: boolean) => Promise<void>) | null = null;
  private unsubscribeController: (() => void) | null = null;
  private mediaQuery: MediaQueryList | null = null;

  constructor() {
    this.unsubscribeController = this.controller.subscribe((next) => {
      this.snap = next;
      this.applyThemeToDocument(next.settings.theme);
      if (typeof document !== "undefined") {
        document.documentElement.lang = next.locale;
      }
    });
  }

  tr(key: string, params?: Record<string, string | number>): string {
    void this.snap.locale;
    return this.controller.i18n.tr(key, params);
  }

  trChara(name: string): string {
    void this.snap.locale;
    return this.controller.i18n.trChara(name);
  }

  trRace(name: string): string {
    void this.snap.locale;
    return this.controller.i18n.trRace(name);
  }

  trGrade(name: string): string {
    void this.snap.locale;
    return this.controller.i18n.trGrade(name);
  }

  trPeriod(name: string): string {
    void this.snap.locale;
    return this.controller.i18n.trPeriod(name);
  }

  trKanaRow(name: string): string {
    void this.snap.locale;
    return this.controller.i18n.trKanaRow(name);
  }

  formatError(err: unknown): string {
    void this.snap.locale;
    return this.controller.i18n.formatError(err);
  }

  getHelpPage(pageId: HelpPageId): HelpPageDoc {
    void this.snap.locale;
    return this.controller.i18n.getHelpPage(pageId);
  }

  async init(): Promise<void> {
    this.setupThemeMediaListener();
    this.setupPwaRegistration();

    const { syncOutcome, newCharactersSinceLastVisit } =
      await this.controller.bootstrap();
    this.applyThemeToDocument(this.snap.settings.theme);
    if (typeof document !== "undefined") {
      document.documentElement.lang = this.snap.locale;
    }

    if (syncOutcome.diff.updatedCharacters.length > 0) {
      const names = syncOutcome.diff.updatedCharacters
        .map((c) => this.controller.i18n.trChara(c))
        .join(", ");
      this.pushToast(
        this.controller.i18n.tr("toast.compat_updated", { names }),
        "info",
        4500,
      );
    }

    if (newCharactersSinceLastVisit.length > 0) {
      this.notifyNewCharacters(newCharactersSinceLastVisit);
    }
  }

  notifyNewCharacters(added: string[]): void {
    const names = added.map((c) => this.controller.i18n.trChara(c)).join(", ");
    const targetId =
      this.snap.activeExcludeProfileId ?? this.snap.profiles[0]?.id ?? null;

    this.pushToast(
      this.controller.i18n.tr("toast.new_chara_added", { names }),
      "info",
      0,
      targetId
        ? [
            {
              label: this.controller.i18n.tr("toast.add_to_exclude"),
              onClick: async () => {
                const res = await this.controller.appendCharactersToProfile(
                  targetId,
                  added,
                  true,
                );
                this.pushToast(
                  this.controller.i18n.tr("toast.added_to_exclude_done", {
                    profile: res.profile.name,
                    count: res.addedCount,
                  }),
                  "success",
                  3500,
                );
              },
            },
          ]
        : undefined,
    );
  }

  pushToast(
    message: string,
    tone: ToastItem["tone"] = "info",
    durationMs = 3000,
    actions?: ToastAction[],
  ): number {
    const id = this.nextToastId++;
    this.toasts = [...this.toasts, { id, message, tone, actions }];
    if (durationMs > 0) {
      setTimeout(() => this.dismissToast(id), durationMs);
    }
    return id;
  }

  dismissToast(id: number): void {
    this.toasts = this.toasts.filter((t) => t.id !== id);
  }

  async applyPwaUpdate(): Promise<void> {
    if (this.updateSWFn) {
      await this.updateSWFn(true);
    }
  }

  private setupPwaRegistration(): void {
    if (typeof window === "undefined") return;
    try {
      this.updateSWFn = registerSW({
        immediate: true,
        onNeedRefresh: () => {
          this.pwaNeedRefresh = true;
          this.pushToast(
            this.tr("toast.pwa_update_available"),
            "info",
            0,
            [
              {
                label: this.tr("toast.pwa_update_action"),
                onClick: () => this.applyPwaUpdate(),
              },
            ],
          );
        },
        onOfflineReady: () => {
          this.pwaOfflineReady = true;
        },
      });
    } catch {
      // Ignored in dev or non-SW environments
    }
  }

  private setupThemeMediaListener(): void {
    if (typeof window === "undefined" || !window.matchMedia) return;
    this.mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    this.mediaQuery.addEventListener("change", () => {
      if (this.snap.settings.theme === "system") {
        this.applyThemeToDocument("system");
      }
    });
  }

  private applyThemeToDocument(mode: ThemeMode): void {
    if (typeof document === "undefined") return;
    const isDark =
      mode === "dark" ||
      (mode === "system" && Boolean(this.mediaQuery?.matches));
    document.documentElement.classList.toggle("dark", isDark);
  }

  dispose(): void {
    this.unsubscribeController?.();
    this.controller.dispose();
  }
}

export const appBridge = new ReactiveAppBridge();
