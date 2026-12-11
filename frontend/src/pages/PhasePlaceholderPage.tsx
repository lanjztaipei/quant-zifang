import { Activity, CheckCircle2, Layers } from "lucide-react";
import type { NavTab } from "../context/appContextDef";
import { useApp } from "../context/useApp";

const TAB_DETAILS: Record<
  NavTab,
  { title: string; subtitle: string; nextPhase: string }
> = {
  calculator: {
    title: "策略試算與儀表板（Calculator & Dashboard）",
    subtitle:
      "即將在 Phase 2.2 接入即時行情抓取（含 Demo 快照降級提示）、策略參數表單、Recharts 網格價位階梯與資金分布圖，以及子母單試算表。",
    nextPhase: "Phase 2.2",
  },
  holdings: {
    title: "持股與停利結算管理（Holdings & Settlement）",
    subtitle:
      "即將在 Phase 2.3 接入各標的持股參數與 Lots CRUD，以及「少賣留股併入底倉」停利結算即時預覽與原子結算表單。",
    nextPhase: "Phase 2.3",
  },
  orders: {
    title: "人工審查下單佇列（Order Review Queue）",
    subtitle:
      "即將在 Phase 2.4 接入試算子母單勾選匯入、預檢、冪等送單確認、Mock 模擬成交／撤單與完整稽核時間軸。",
    nextPhase: "Phase 2.4",
  },
};

export function PhasePlaceholderPage({ tab }: { tab: NavTab }) {
  const {
    meta,
    brokerHealth,
    symbols,
    activeSymbol,
    setActiveSymbol,
    bootstrapLoading,
  } = useApp();
  const detail = TAB_DETAILS[tab];

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-semibold text-sky-700">
              <Layers className="h-3.5 w-3.5" />
              <span>{detail.nextPhase} 預定實作</span>
            </span>
            <h1 className="mt-2.5 text-xl font-bold tracking-tight text-slate-900">
              {detail.title}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              {detail.subtitle}
            </p>
          </div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Activity className="h-4 w-4 text-sky-600" />
            <span>後端同源連線與 Session 狀態（Phase 2.1 驗證）</span>
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-xl bg-slate-50 p-3">
              <dt className="text-xs text-slate-500">App Mode</dt>
              <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                {bootstrapLoading ? "載入中…" : (meta?.app_mode ?? "未連線")}
              </dd>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <dt className="text-xs text-slate-500">Broker Adapter</dt>
              <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                {bootstrapLoading
                  ? "載入中…"
                  : brokerHealth
                    ? `${brokerHealth.broker} (${brokerHealth.mode})`
                    : "未連線"}
              </dd>
            </div>
          </dl>
          {brokerHealth?.message && (
            <p className="mt-3 flex items-center gap-1.5 text-xs text-emerald-700">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{brokerHealth.message}</span>
            </p>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-900">
              目前 Session 已載入標的（{symbols.length}）
            </span>
            {activeSymbol && (
              <span className="font-mono text-xs font-semibold text-sky-700">
                Active: {activeSymbol}
              </span>
            )}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {bootstrapLoading ? (
              <span className="text-xs text-slate-500">載入持股清單中…</span>
            ) : symbols.length === 0 ? (
              <span className="text-xs text-slate-500">
                目前工作階段尚無已儲存標的
              </span>
            ) : (
              symbols.map((sym) => {
                const selected = sym === activeSymbol;
                return (
                  <button
                    key={sym}
                    type="button"
                    onClick={() => setActiveSymbol(sym)}
                    className={`rounded-lg border px-3 py-1.5 font-mono text-xs font-semibold transition-colors ${
                      selected
                        ? "border-sky-600 bg-sky-600 text-white shadow-2xs"
                        : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-white"
                    }`}
                  >
                    {sym}
                  </button>
                );
              })
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
