import { AlertCircle, RefreshCw, X } from "lucide-react";
import { ApiError } from "../../api";

interface ErrorAlertProps {
  error: unknown;
  onRetry?: () => void;
  onDismiss?: () => void;
  className?: string;
}

export function ErrorAlert({ error, onRetry, onDismiss, className = "" }: ErrorAlertProps) {
  if (!error) return null;

  const isApi = error instanceof ApiError;
  const message =
    error instanceof Error ? error.message : typeof error === "string" ? error : "Something went wrong.";
  const badge =
    isApi && error.status > 0
      ? `HTTP ${error.status}`
      : isApi && error.code === "NETWORK"
        ? "NETWORK"
        : null;

  return (
    <div
      role="alert"
      className={`animate-rise rounded-2xl border border-crimson/20 bg-crimson-soft/90 p-4 text-sm text-crimson ${className}`}
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-4.5 w-4.5 shrink-0" aria-hidden="true" />
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold tracking-wide uppercase">Request interrupted</span>
            {badge && (
              <span className="font-mono-meta rounded-full bg-crimson/10 px-2 py-0.5 text-[10px]">
                {badge}
              </span>
            )}
          </div>
          <p className="text-xs leading-relaxed text-crimson/90 sm:text-sm">{message}</p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-full bg-porcelain px-3 py-1 text-xs font-medium text-crimson ring-1 ring-crimson/20 transition hover:bg-crimson hover:text-porcelain"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Retry
            </button>
          )}
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error"
            className="rounded-full p-1 text-crimson/80 transition hover:bg-crimson/10 hover:text-crimson"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  );
}
