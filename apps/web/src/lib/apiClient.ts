import { appEnv } from './env';

export interface HealthPayload {
  status: string;
  service: string;
}

export interface ReadinessPayload {
  status: string;
  service: string;
  dependencies: {
    database: {
      status: string;
    };
  };
}

export interface ApiProbeResult<T> {
  ok: boolean;
  statusCode: number | null;
  httpStatus: number | null;
  correlationId: string | null;
  data: T | null;
  error: string | null;
  errorMessage: string | null;
}

export type HealthResponse = HealthPayload;
export type ReadinessResponse = ReadinessPayload;
export type ProbeResult<T> = ApiProbeResult<T>;

export interface UserOrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role_key: 'customer_admin' | 'customer_user';
}

export interface AuthenticatedUser {
  id: string;
  email: string;
  display_name: string;
  account_type: 'internal' | 'customer';
  status: 'active' | 'suspended' | 'disabled';
  organizations: UserOrganizationSummary[];
}

export type TicketStatus =
  | 'new'
  | 'open'
  | 'in_progress'
  | 'waiting_on_customer'
  | 'resolved'
  | 'closed';

export type TicketImpact = 'low' | 'medium' | 'high' | 'critical';

export type TicketCategory =
  | 'bug'
  | 'configuration'
  | 'performance'
  | 'security'
  | 'integration'
  | 'question';

export interface CustomerTicketSummary {
  id: string;
  organization_id: string;
  reference: string;
  title: string;
  product_service: string;
  category: TicketCategory;
  impact: TicketImpact;
  status: TicketStatus;
  created_at: string;
  updated_at: string;
}

export interface CustomerTicketDetail extends CustomerTicketSummary {
  description: string;
  assigned_engineer_display_name: string | null;
  resolved_at: string | null;
}

export interface CustomerTicketListResponse {
  items: CustomerTicketSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface TicketCreatePayload {
  title: string;
  description: string;
  product_service: string;
  category: TicketCategory;
  impact: TicketImpact;
}

export interface CsrfTokenResponse {
  csrf_token: string;
  header_name: string;
}

export class ApiError extends Error {
  status: number;
  retryAfterSeconds: number | undefined;

  constructor(status: number, message: string, retryAfterSeconds?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

function buildApiUrl(path: string): string {
  return `${appEnv.apiBaseUrl}${appEnv.apiV1Prefix}${path}`;
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: unknown;
      message?: unknown;
      error?: { message?: unknown };
    };
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0] as { msg?: unknown; loc?: unknown[] };
      if (typeof first?.msg === 'string') {
        return first.msg;
      }
    }
    if (typeof body.error?.message === 'string' && body.error.message.trim()) {
      return body.error.message;
    }
    if (typeof body.message === 'string' && body.message.trim()) {
      return body.message;
    }
  } catch {
    // Ignore JSON parse errors on non-JSON error responses.
  }
  return `Request failed with status ${response.status}.`;
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(buildApiUrl(path), {
    ...init,
    headers,
    credentials: 'include',
  });

  if (!response.ok) {
    const retryAfterRaw = response.headers.get('Retry-After');
    const retryAfter = retryAfterRaw ? Number.parseInt(retryAfterRaw, 10) : undefined;
    const message = await extractErrorMessage(response);
    throw new ApiError(
      response.status,
      message,
      Number.isFinite(retryAfter) ? retryAfter : undefined,
    );
  }

  return (await response.json()) as T;
}

export async function probeEndpoint<T>(
  path: string,
  signal?: AbortSignal,
): Promise<ProbeResult<T>> {
  const url = buildApiUrl(path);
  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      credentials: 'include',
      signal: signal ?? null,
    });
    const correlationId = response.headers.get('X-Correlation-ID');
    const payload = (await response.json()) as T;
    return {
      ok: response.ok,
      statusCode: response.status,
      httpStatus: response.status,
      correlationId,
      data: payload,
      error: null,
      errorMessage: null,
    };
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    const errMsg = err instanceof Error ? err.message : 'Network error while reaching API';
    return {
      ok: false,
      statusCode: null,
      httpStatus: null,
      correlationId: null,
      data: null,
      error: errMsg,
      errorMessage: errMsg,
    };
  }
}

export function fetchHealth(signal?: AbortSignal): Promise<ProbeResult<HealthResponse>> {
  return probeEndpoint<HealthResponse>('/health', signal);
}

export function fetchReadiness(signal?: AbortSignal): Promise<ProbeResult<ReadinessResponse>> {
  return probeEndpoint<ReadinessResponse>('/ready', signal);
}

export function loginUser(email: string, password: string): Promise<AuthenticatedUser> {
  return requestJson<AuthenticatedUser>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
}

export function fetchCurrentUser(signal?: AbortSignal): Promise<AuthenticatedUser> {
  return requestJson<AuthenticatedUser>('/auth/me', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function fetchCsrfToken(): Promise<CsrfTokenResponse> {
  return requestJson<CsrfTokenResponse>('/auth/csrf', {
    method: 'GET',
  });
}

export async function logoutUser(): Promise<void> {
  const csrf = await fetchCsrfToken();
  await requestJson<{ status: string }>('/auth/logout', {
    method: 'POST',
    headers: {
      [csrf.header_name]: csrf.csrf_token,
    },
  });
}

export function listOrganizationTickets(
  organizationId: string,
  params: { status?: TicketStatus | ''; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<CustomerTicketListResponse> {
  const search = new URLSearchParams();
  if (params.status) {
    search.set('status', params.status);
  }
  if (params.limit !== undefined) {
    search.set('limit', String(params.limit));
  }
  if (params.offset !== undefined) {
    search.set('offset', String(params.offset));
  }
  const qs = search.toString();
  return requestJson<CustomerTicketListResponse>(
    `/organizations/${organizationId}/tickets${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function getOrganizationTicket(
  organizationId: string,
  ticketId: string,
  signal?: AbortSignal,
): Promise<CustomerTicketDetail> {
  return requestJson<CustomerTicketDetail>(
    `/organizations/${organizationId}/tickets/${ticketId}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createOrganizationTicket(
  organizationId: string,
  payload: TicketCreatePayload,
): Promise<CustomerTicketDetail> {
  const csrf = await fetchCsrfToken();
  return requestJson<CustomerTicketDetail>(
    `/organizations/${organizationId}/tickets`,
    {
      method: 'POST',
      headers: {
        [csrf.header_name]: csrf.csrf_token,
      },
      body: JSON.stringify(payload),
    },
  );
}
