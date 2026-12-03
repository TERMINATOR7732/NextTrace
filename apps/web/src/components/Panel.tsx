import type { ReactNode } from 'react';

interface PanelProps {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
}

export function Panel({ title, description, action, children }: PanelProps) {
  return (
    <section className="rounded-md border border-zinc-200 bg-white">
      <header className="flex items-start justify-between gap-4 border-b border-zinc-200 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-zinc-950">{title}</h2>
          {description ? <p className="mt-0.5 text-xs text-zinc-500">{description}</p> : null}
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </header>
      <div className="p-5">{children}</div>
    </section>
  );
}
