import { Component, type ReactNode } from 'react';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  override componentDidCatch(): void {
    // Error details are intentionally suppressed in the rendered UI.
  }

  override render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-zinc-50 p-6">
          <div className="max-w-md rounded-md border border-zinc-200 bg-white p-6">
            <h1 className="text-base font-semibold text-zinc-950">Application rendering error</h1>
            <p className="mt-2 text-sm text-zinc-600">
              An unexpected client error occurred. Reload the page to restore the application
              shell.
            </p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
