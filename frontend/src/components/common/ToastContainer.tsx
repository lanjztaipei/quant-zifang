import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import type { ToastMessage, ToastTone } from "../../context/appContextDef";

const TONE_STYLES: Record<
  ToastTone,
  { container: string; icon: string; Icon: typeof CheckCircle2 }
> = {
  success: {
    container: "border-emerald-200 bg-white text-slate-900",
    icon: "text-emerald-600",
    Icon: CheckCircle2,
  },
  error: {
    container: "border-rose-200 bg-white text-slate-900",
    icon: "text-rose-600",
    Icon: XCircle,
  },
  warning: {
    container: "border-amber-200 bg-white text-slate-900",
    icon: "text-amber-600",
    Icon: AlertTriangle,
  },
  info: {
    container: "border-sky-200 bg-white text-slate-900",
    icon: "text-sky-600",
    Icon: Info,
  },
};

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) {
    return null;
  }

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2.5"
    >
      {toasts.map((toast) => {
        const { container, icon, Icon } = TONE_STYLES[toast.tone];
        return (
          <div
            key={toast.id}
            role="status"
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg shadow-slate-900/5 ${container}`}
          >
            <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${icon}`} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-slate-900">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="關閉通知"
              className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
