import type { AuthenticatedUser } from '@/lib/apiClient';

export const INTERNAL_WORKBENCH_PERMISSIONS = ['support.tickets.read'] as const;
export const INTERNAL_AGENTS_PERMISSIONS = [
  'support.diagnostics.execute',
  'platform.users.manage',
] as const;
export const INTERNAL_SLA_PERMISSIONS = ['support.sla.read'] as const;
export const INTERNAL_INCIDENTS_PERMISSIONS = ['support.incidents.read'] as const;
export const INTERNAL_PROBLEMS_PERMISSIONS = ['support.problems.read'] as const;
export const INTERNAL_KNOWLEDGE_PERMISSIONS = ['support.knowledge.read'] as const;
export const INTERNAL_RUNBOOKS_PERMISSIONS = ['support.runbooks.read'] as const;

export function hasAnyPermission(
  user: AuthenticatedUser | null | undefined,
  requiredPermissions: readonly string[],
): boolean {
  if (!user) return false;
  const perms = user.permissions ?? [];
  return requiredPermissions.some((permission) => perms.includes(permission));
}

export function isPlatformAdminUser(user: AuthenticatedUser | null | undefined): boolean {
  if (!user || user.account_type !== 'internal') return false;
  return (user.global_roles ?? []).includes('platform_admin');
}

export function resolveDefaultRouteForUser(
  user: AuthenticatedUser | null | undefined,
): string {
  if (!user) return '/login';
  if (user.account_type === 'customer') return '/portal';
  if (user.account_type === 'internal') {
    if (hasAnyPermission(user, INTERNAL_WORKBENCH_PERMISSIONS)) {
      return '/internal';
    }
    if (isPlatformAdminUser(user)) {
      return '/internal/admin';
    }
    if (hasAnyPermission(user, INTERNAL_KNOWLEDGE_PERMISSIONS)) {
      return '/internal/knowledge';
    }
    return '/system-status';
  }
  return '/';
}

export function canUserAccessInternalPath(
  user: AuthenticatedUser,
  pathname: string,
): boolean {
  if (user.account_type !== 'internal') return false;
  if (
    pathname === '/internal/admin' ||
    pathname.startsWith('/internal/admin/') ||
    pathname === '/internal/operations'
  ) {
    return isPlatformAdminUser(user);
  }
  if (pathname === '/internal/agents' || pathname.startsWith('/internal/agents/')) {
    return hasAnyPermission(user, INTERNAL_AGENTS_PERMISSIONS);
  }
  if (pathname === '/internal/sla' || pathname.startsWith('/internal/sla/')) {
    return hasAnyPermission(user, INTERNAL_SLA_PERMISSIONS);
  }
  if (pathname === '/internal/incidents' || pathname.startsWith('/internal/incidents/')) {
    return hasAnyPermission(user, INTERNAL_INCIDENTS_PERMISSIONS);
  }
  if (pathname === '/internal/problems' || pathname.startsWith('/internal/problems/')) {
    return hasAnyPermission(user, INTERNAL_PROBLEMS_PERMISSIONS);
  }
  if (pathname === '/internal/knowledge' || pathname.startsWith('/internal/knowledge/')) {
    return hasAnyPermission(user, INTERNAL_KNOWLEDGE_PERMISSIONS);
  }
  if (
    pathname === '/internal/runbooks' ||
    pathname.startsWith('/internal/runbooks/') ||
    pathname === '/internal/runbook-sessions' ||
    pathname.startsWith('/internal/runbook-sessions/')
  ) {
    return hasAnyPermission(user, INTERNAL_RUNBOOKS_PERMISSIONS);
  }
  return hasAnyPermission(user, INTERNAL_WORKBENCH_PERMISSIONS);
}

export function resolvePostLoginTarget(
  user: AuthenticatedUser,
  explicitRedirect: string | null | undefined,
): string {
  if (explicitRedirect) {
    if (
      explicitRedirect === '/notifications' ||
      explicitRedirect.startsWith('/notifications/')
    ) {
      return explicitRedirect;
    }
    if (user.account_type === 'customer' && explicitRedirect.startsWith('/portal')) {
      return explicitRedirect;
    }
    if (
      user.account_type === 'internal' &&
      explicitRedirect.startsWith('/internal') &&
      canUserAccessInternalPath(user, explicitRedirect)
    ) {
      return explicitRedirect;
    }
  }
  return resolveDefaultRouteForUser(user);
}
