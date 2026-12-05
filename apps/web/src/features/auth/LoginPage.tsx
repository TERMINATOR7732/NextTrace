import { useState, type FormEvent } from 'react';
import { Lock, ShieldCheck } from 'lucide-react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';

import { ErrorAlert } from '@/components/ui/StatePanel';
import { ApiError } from '@/lib/apiClient';
import { useAuth } from './AuthContext';

interface LocationState {
  from?: { pathname?: string };
}

export function LoginPage() {
  const { user, isLoading, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state as LocationState | null) ?? null;
  const explicitRedirect =
    state?.from?.pathname && state.from.pathname !== '/login'
      ? state.from.pathname
      : null;

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isLoading && user) {
    const canUseExplicit =
      explicitRedirect &&
      ((user.account_type === 'internal' && explicitRedirect.startsWith('/internal')) ||
        (user.account_type === 'customer' && explicitRedirect.startsWith('/portal')));
    const target =
      (canUseExplicit ? explicitRedirect : null) ??
      (user.account_type === 'internal' ? '/internal' : '/portal');
    return <Navigate to={target} replace />;
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrorMessage(null);
    setCorrelationId(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setErrorMessage('Enter both your email address and password.');
      return;
    }

    setIsSubmitting(true);
    try {
      const authenticated = await login(trimmedEmail, password);
      const canUseExplicit =
        explicitRedirect &&
        ((authenticated.account_type === 'internal' &&
          explicitRedirect.startsWith('/internal')) ||
          (authenticated.account_type === 'customer' &&
            explicitRedirect.startsWith('/portal')));
      const target =
        (canUseExplicit ? explicitRedirect : null) ??
        (authenticated.account_type === 'internal' ? '/internal' : '/portal');
      navigate(target, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setCorrelationId(err.correlationId);
        if (err.status === 429) {
          const waitText = err.retryAfterSeconds
            ? ` Please retry in ${err.retryAfterSeconds} seconds.`
            : ' Please wait before trying again.';
          setErrorMessage(`Too many sign-in attempts.${waitText}`);
        } else {
          setErrorMessage(err.message);
        }
      } else {
        setErrorMessage('Unable to reach the authentication service. Please try again.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md py-8">
      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2.5 border-b border-slate-100 pb-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-md bg-slate-900 text-white">
            <Lock className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">Sign in to NextTrace</h1>
            <p className="text-xs text-slate-500">Customer Support Operations Portal</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4" noValidate>
          {errorMessage && <ErrorAlert message={errorMessage} correlationId={correlationId} />}

          <div>
            <label htmlFor="login-email" className="block text-sm font-medium text-slate-700">
              Work Email
            </label>
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="alex@acme.example"
              className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="flex w-full items-center justify-center rounded-md bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? 'Signing in...' : 'Sign in'}
          </button>
        </form>

        <div className="mt-5 flex items-center gap-2 border-t border-slate-100 pt-4 text-xs text-slate-500">
          <ShieldCheck className="h-4 w-4 shrink-0 text-slate-400" />
          <span>Sessions are server-managed via HttpOnly cookies and CSRF protection.</span>
        </div>
      </div>
    </div>
  );
}
