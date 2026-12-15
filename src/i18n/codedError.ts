/**
 * Framework-agnostic internationalized error carrier.
 * Backend modules throw CodedError with an i18n key + params (and Japanese fallback message)
 * so the UI layer can display errors in any of the 5 supported languages without coupling backend to i18n.
 */

export type ErrorParams = Record<string, string | number>;

export class CodedError extends Error {
  readonly code: string;
  readonly params?: ErrorParams;

  constructor(code: string, params?: ErrorParams, fallbackMessage?: string) {
    super(fallbackMessage ?? code);
    this.name = "CodedError";
    this.code = code;
    this.params = params;
  }
}

export function isCodedError(err: unknown): err is CodedError {
  return (
    err instanceof CodedError ||
    (typeof err === "object" &&
      err !== null &&
      "code" in err &&
      typeof (err as { code?: unknown }).code === "string" &&
      err instanceof Error)
  );
}
