import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <div className="rounded-md border border-zinc-200 bg-white p-6">
      <p className="font-mono text-xs text-zinc-500">404</p>
      <h1 className="mt-1 text-base font-semibold text-zinc-950">Route not found</h1>
      <p className="mt-1 text-sm text-zinc-600">
        The requested route does not exist in the M00 foundation shell.
      </p>
      <Link
        to="/"
        className="mt-4 inline-flex items-center rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-900 hover:bg-zinc-50"
      >
        Return to Foundation Overview
      </Link>
    </div>
  );
}
