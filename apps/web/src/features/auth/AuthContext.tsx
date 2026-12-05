import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  setUnauthorizedHandler,
  type AuthenticatedUser,
  type UserOrganizationSummary,
} from '@/lib/apiClient';

interface AuthContextValue {
  user: AuthenticatedUser | null;
  isLoading: boolean;
  activeOrganization: UserOrganizationSummary | null;
  setActiveOrganizationId: (organizationId: string) => void;
  login: (email: string, password: string) => Promise<AuthenticatedUser>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(null);

  const applyUser = useCallback((nextUser: AuthenticatedUser | null) => {
    setUser(nextUser);
    if (!nextUser || nextUser.organizations.length === 0) {
      setSelectedOrgId(null);
      return;
    }
    setSelectedOrgId((prev) => {
      if (prev && nextUser.organizations.some((org) => org.id === prev)) {
        return prev;
      }
      return nextUser.organizations[0]?.id ?? null;
    });
  }, []);

  const refreshSession = useCallback(async () => {
    try {
      const currentUser = await fetchCurrentUser();
      if (currentUser && typeof currentUser.id === 'string') {
        applyUser(currentUser);
      } else {
        applyUser(null);
      }
    } catch {
      applyUser(null);
    } finally {
      setIsLoading(false);
    }
  }, [applyUser]);

  useEffect(() => {
    setUnauthorizedHandler(() => applyUser(null));
    return () => setUnauthorizedHandler(null);
  }, [applyUser]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCurrentUser(controller.signal)
      .then((currentUser) => {
        if (currentUser && typeof currentUser.id === 'string') {
          applyUser(currentUser);
        } else {
          applyUser(null);
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        applyUser(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [applyUser]);

  const login = useCallback(
    async (email: string, password: string): Promise<AuthenticatedUser> => {
      const authenticated = await loginUser(email, password);
      applyUser(authenticated);
      setIsLoading(false);
      return authenticated;
    },
    [applyUser],
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      applyUser(null);
    }
  }, [applyUser]);

  const activeOrganization = useMemo(() => {
    if (!user || user.organizations.length === 0) {
      return null;
    }
    return (
      user.organizations.find((org) => org.id === selectedOrgId) ?? user.organizations[0] ?? null
    );
  }, [user, selectedOrgId]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      activeOrganization,
      setActiveOrganizationId: setSelectedOrgId,
      login,
      logout,
      refreshSession,
    }),
    [user, isLoading, activeOrganization, login, logout, refreshSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
