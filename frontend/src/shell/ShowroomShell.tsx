/**
 * Showroom shell: prototype switcher on top, demo pane on the left,
 * agent chat panel on the right. See docs/PROJECT.md §3.
 */
export function ShowroomShell() {
  return (
    <div className="flex h-screen flex-col bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="text-lg font-semibold">AI Showroom</h1>
        {/* TODO: prototype switcher (GET /api/prototypes) */}
        <div className="text-sm text-slate-500">No prototype selected</div>
      </header>

      <main className="flex min-h-0 flex-1">
        <section className="flex min-w-0 flex-1 items-center justify-center p-4">
          {/* TODO: LiveDemo (iframe + bridge) / CapturedDemo (image + overlay) */}
          <p className="text-slate-400">Demo pane</p>
        </section>

        <aside className="flex w-96 flex-col border-l border-slate-200 bg-white">
          {/* TODO: ChatPanel (streaming, consent, delete my data) */}
          <p className="p-4 text-slate-400">Agent chat</p>
        </aside>
      </main>
    </div>
  )
}
