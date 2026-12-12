/** Internationalization service (ja / en / zh) ported from core/i18n.py. */

import builtinRaw from "./builtin.json";

export type LocaleCode = "ja" | "en" | "zh";
export type DataCategory = "chara" | "race" | "grade" | "period" | "kana_row";

export interface LocaleOverridePayload {
  ui?: Record<string, string>;
  chara?: Record<string, string>;
  race?: Record<string, string>;
  grade?: Record<string, string>;
  period?: Record<string, string>;
  kana_row?: Record<string, string>;
}

interface BuiltinI18nFile {
  supportedLocales: Record<LocaleCode, string>;
  ui: Record<string, [string, string, string]>;
  data: Record<DataCategory, Record<string, [string, string, string]>>;
}

const BUILTIN = builtinRaw as unknown as BuiltinI18nFile;

export const DEFAULT_LOCALE: LocaleCode = "ja";
export const SUPPORTED_LOCALES: Readonly<Record<LocaleCode, string>> =
  BUILTIN.supportedLocales;

const LOCALE_INDEX: Readonly<Record<LocaleCode, 0 | 1 | 2>> = {
  ja: 0,
  en: 1,
  zh: 2,
};

export function isSupportedLocale(code: unknown): code is LocaleCode {
  return typeof code === "string" && Object.prototype.hasOwnProperty.call(SUPPORTED_LOCALES, code);
}

/**
 * 2-tier i18n manager: external JSON override -> builtin locale -> builtin ja -> key.
 */
export class I18nService {
  private locale: LocaleCode = DEFAULT_LOCALE;
  private uiOverrides = new Map<LocaleCode, Record<string, string>>();
  private dataOverrides = new Map<
    LocaleCode,
    Partial<Record<DataCategory, Record<string, string>>>
  >();

  constructor(initialLocale: LocaleCode = DEFAULT_LOCALE) {
    this.locale = isSupportedLocale(initialLocale) ? initialLocale : DEFAULT_LOCALE;
  }

  getLocale(): LocaleCode {
    return this.locale;
  }

  setLocale(code: string): LocaleCode {
    this.locale = isSupportedLocale(code) ? code : DEFAULT_LOCALE;
    return this.locale;
  }

  setLocaleOverride(locale: LocaleCode, payload: LocaleOverridePayload): void {
    if (payload.ui) {
      const cleaned: Record<string, string> = {};
      for (const [k, v] of Object.entries(payload.ui)) {
        if (typeof v === "string" && v.length > 0) cleaned[k] = v;
      }
      this.uiOverrides.set(locale, cleaned);
    }

    const cats: DataCategory[] = ["chara", "race", "grade", "period", "kana_row"];
    const dataMap: Partial<Record<DataCategory, Record<string, string>>> = {};
    let hasAny = false;
    for (const cat of cats) {
      const src = payload[cat];
      if (!src) continue;
      const cleaned: Record<string, string> = {};
      for (const [k, v] of Object.entries(src)) {
        if (typeof v === "string" && v.length > 0) cleaned[k] = v;
      }
      dataMap[cat] = cleaned;
      hasAny = true;
    }
    if (hasAny) {
      this.dataOverrides.set(locale, dataMap);
    }
  }

  tr(key: string, params?: Record<string, string | number>): string {
    const loc = this.locale;
    let text = this.uiOverrides.get(loc)?.[key];

    if (!text) {
      const entry = BUILTIN.ui[key];
      if (entry) {
        const idx = LOCALE_INDEX[loc];
        text = entry[idx] || entry[0] || key;
      } else {
        text = key;
      }
    }

    if (!params) return text;
    return text.replace(/\{([a-zA-Z0-9_]+)\}/g, (match, name: string) => {
      if (Object.prototype.hasOwnProperty.call(params, name)) {
        return String(params[name]);
      }
      return match;
    });
  }

  trData(category: DataCategory, name: string): string {
    if (!name) return name;
    const loc = this.locale;

    const overridden = this.dataOverrides.get(loc)?.[category]?.[name];
    if (overridden) return overridden;

    const entry = BUILTIN.data[category]?.[name];
    if (entry) {
      const idx = LOCALE_INDEX[loc];
      return entry[idx] || entry[0] || name;
    }
    return name;
  }

  trChara(name: string): string {
    return this.trData("chara", name);
  }

  trRace(name: string): string {
    return this.trData("race", name);
  }

  trGrade(name: string): string {
    return this.trData("grade", name);
  }

  trPeriod(name: string): string {
    return this.trData("period", name);
  }

  trKanaRow(name: string): string {
    return this.trData("kana_row", name);
  }
}
