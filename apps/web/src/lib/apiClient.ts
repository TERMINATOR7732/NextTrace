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

export interface SupportOrganizationSummary {
  id: string;
  name: string;
  slug: string;
  expires_at: string;
}

export interface AuthenticatedUser {
  id: string;
  email: string;
  display_name: string;
  account_type: 'internal' | 'customer';
  status: 'active' | 'suspended' | 'disabled';
  organizations: UserOrganizationSummary[];
  global_roles: string[];
  permissions: string[];
  support_organizations: SupportOrganizationSummary[];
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

export interface CustomerTicketReplyRead {
  id: string;
  author_display_name: string;
  body: string;
  created_at: string;
}

export interface CustomerTicketDetail extends CustomerTicketSummary {
  description: string;
  assigned_engineer_display_name: string | null;
  resolved_at: string | null;
  customer_replies?: CustomerTicketReplyRead[];
}

export type TicketPriority = 'low' | 'normal' | 'high' | 'urgent';

export type TicketMessageVisibility = 'internal_note' | 'customer_reply';

export type TicketActivityVisibility = 'internal_only' | 'customer_visible';

export interface InternalAssigneeSummary {
  id: string;
  display_name: string;
  role_keys: string[];
}

export interface InternalTicketMessageRead {
  id: string;
  ticket_id: string;
  author_user_id: string;
  author_display_name: string;
  visibility: TicketMessageVisibility;
  body: string;
  created_at: string;
}

export interface InternalTicketActivityRead {
  id: string;
  ticket_id: string;
  actor_user_id: string | null;
  actor_display_name: string | null;
  event_type: string;
  visibility: TicketActivityVisibility;
  summary: string;
  previous_value: string | null;
  new_value: string | null;
  created_at: string;
}

export interface InternalTicketSummary {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  reference: string;
  title: string;
  product_service: string;
  category: TicketCategory;
  impact: TicketImpact;
  status: TicketStatus;
  priority: TicketPriority;
  assigned_engineer_user_id: string | null;
  assigned_engineer_display_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface InternalTicketDetail extends InternalTicketSummary {
  description: string;
  resolved_at: string | null;
  customer_replies_count?: number;
  internal_notes_count?: number;
  messages: InternalTicketMessageRead[];
  activity: InternalTicketActivityRead[];
}

export type WorkbenchView =
  | 'my_queue'
  | 'team_queue'
  | 'unassigned'
  | 'waiting_on_customer'
  | 'recently_updated';

export interface InternalWorkbenchSummaryResponse {
  my_queue_count: number;
  team_queue_count: number;
  unassigned_count: number;
  waiting_on_customer_count: number;
  recently_updated_24h_count: number;
}

export type EvidenceCategory =
  | 'observation'
  | 'error_message'
  | 'configuration_detail'
  | 'api_summary'
  | 'log_excerpt'
  | 'reproduction_step'
  | 'environment_detail'
  | 'external_reference';

export type EvidenceClassification = 'relevant' | 'inconclusive' | 'needs_follow_up';

export interface InvestigationEvidenceRead {
  id: string;
  organization_id: string;
  ticket_id: string;
  category: EvidenceCategory;
  classification: EvidenceClassification;
  visibility: 'internal_only';
  title: string;
  description: string;
  content: string;
  source_reference: string | null;
  metadata: Record<string, string | number | boolean> | null;
  created_by_user_id: string;
  created_by_display_name: string;
  updated_by_user_id: string | null;
  updated_by_display_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvidenceListResponse {
  items: InvestigationEvidenceRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvidenceCreatePayload {
  category: EvidenceCategory;
  classification: EvidenceClassification;
  title: string;
  description: string;
  content: string;
  source_reference?: string | null;
}

export interface EvidenceUpdatePayload {
  classification?: EvidenceClassification;
  title?: string;
  description?: string;
  content?: string;
}

export interface TimelineEventRead {
  id: string;
  ticket_id: string;
  event_type: string;
  visibility: TicketActivityVisibility;
  actor_user_id: string | null;
  actor_display_name: string | null;
  is_system_event: boolean;
  summary: string;
  previous_value: string | null;
  new_value: string | null;
  created_at: string;
}

export interface TimelineListResponse {
  items: TimelineEventRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface InternalTicketListResponse {
  items: InternalTicketSummary[];
  total: number;
  limit: number;
  offset: number;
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
  code: string | null;
  correlationId: string | null;
  retryAfterSeconds: number | undefined;

  constructor(
    status: number,
    message: string,
    retryAfterSeconds?: number,
    options?: { code?: string | null; correlationId?: string | null },
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = options?.code ?? null;
    this.correlationId = options?.correlationId ?? null;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

function buildApiUrl(path: string): string {
  return `${appEnv.apiBaseUrl}${appEnv.apiV1Prefix}${path}`;
}

function parseJsonSafe(rawText: string): unknown {
  if (!rawText.trim()) {
    return null;
  }
  try {
    return JSON.parse(rawText) as unknown;
  } catch {
    return Symbol.for('invalid_json');
  }
}

const INVALID_JSON = Symbol.for('invalid_json');

function extractErrorDetails(
  parsed: unknown,
  status: number,
  headerCorrelationId: string | null,
): { message: string; code: string | null; correlationId: string | null } {
  if (parsed && typeof parsed === 'object') {
    const body = parsed as {
      detail?: unknown;
      message?: unknown;
      error?: { code?: unknown; message?: unknown; correlation_id?: unknown };
    };
    const corr =
      typeof body.error?.correlation_id === 'string' && body.error.correlation_id.trim()
        ? body.error.correlation_id
        : headerCorrelationId;
    const code =
      typeof body.error?.code === 'string' && body.error.code.trim() ? body.error.code : null;
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return { message: body.detail, code, correlationId: corr };
    }
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0] as { msg?: unknown };
      if (typeof first?.msg === 'string') {
        return { message: first.msg, code, correlationId: corr };
      }
    }
    if (typeof body.error?.message === 'string' && body.error.message.trim()) {
      return { message: body.error.message, code, correlationId: corr };
    }
    if (typeof body.message === 'string' && body.message.trim()) {
      return { message: body.message, code, correlationId: corr };
    }
    return { message: `Request failed with status ${status}.`, code, correlationId: corr };
  }
  return {
    message:
      status >= 500
        ? `Service unavailable or returned an unexpected response (HTTP ${status}).`
        : `Request failed with status ${status}.`,
    code: null,
    correlationId: headerCorrelationId,
  };
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit,
  timeoutMs = 15000,
): Promise<Response> {
  if (init.signal) {
    return fetch(url, init);
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response: Response;
  try {
    response = await fetchWithTimeout(buildApiUrl(path), {
      ...init,
      headers,
      credentials: 'include',
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError' && init.signal?.aborted) {
      throw err;
    }
    const isTimeout = err instanceof DOMException && err.name === 'AbortError';
    throw new ApiError(
      0,
      isTimeout
        ? 'Request timed out while waiting for the NextTrace API.'
        : 'Unable to reach the NextTrace API server.',
    );
  }

  const headerCorr = response.headers.get('X-Correlation-ID');
  const rawText = await response.text();
  const parsed = parseJsonSafe(rawText);

  if (!response.ok) {
    if (response.status === 401 && unauthorizedHandler && path !== '/auth/login' && path !== '/auth/me') {
      unauthorizedHandler();
    }
    const retryAfterRaw = response.headers.get('Retry-After');
    const retryAfter = retryAfterRaw ? Number.parseInt(retryAfterRaw, 10) : undefined;
    const details = extractErrorDetails(parsed, response.status, headerCorr);
    throw new ApiError(
      response.status,
      details.message,
      Number.isFinite(retryAfter) ? retryAfter : undefined,
      { code: details.code, correlationId: details.correlationId },
    );
  }

  if (response.status === 204 || parsed === null) {
    return undefined as T;
  }
  if (parsed === INVALID_JSON) {
    throw new ApiError(
      response.status,
      `Received an invalid non-JSON response from API (HTTP ${response.status}).`,
      undefined,
      { correlationId: headerCorr },
    );
  }

  return parsed as T;
}

export async function probeEndpoint<T>(
  path: string,
  signal?: AbortSignal,
): Promise<ProbeResult<T>> {
  const url = buildApiUrl(path);
  try {
    const response = await fetchWithTimeout(
      url,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
        credentials: 'include',
        ...(signal ? { signal } : {}),
      },
      10000,
    );
    const correlationId = response.headers.get('X-Correlation-ID');
    const rawText = await response.text();
    const parsed = parseJsonSafe(rawText);

    if (parsed === null) {
      const msg = `API returned an empty response (HTTP ${response.status}).`;
      return {
        ok: false,
        statusCode: response.status,
        httpStatus: response.status,
        correlationId,
        data: null,
        error: msg,
        errorMessage: msg,
      };
    }

    if (parsed === INVALID_JSON) {
      const msg = `API returned non-JSON content (HTTP ${response.status}).`;
      return {
        ok: false,
        statusCode: response.status,
        httpStatus: response.status,
        correlationId,
        data: null,
        error: msg,
        errorMessage: msg,
      };
    }

    return {
      ok: response.ok,
      statusCode: response.status,
      httpStatus: response.status,
      correlationId,
      data: parsed as T,
      error: null,
      errorMessage: null,
    };
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError' && signal?.aborted) {
      throw err;
    }
    const isTimeout = err instanceof DOMException && err.name === 'AbortError';
    const errMsg = isTimeout
      ? 'Probe timed out while reaching the API server.'
      : err instanceof Error
        ? err.message
        : 'Network error while reaching API';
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

export function listEligibleAssignees(
  signal?: AbortSignal,
): Promise<InternalAssigneeSummary[]> {
  return requestJson<InternalAssigneeSummary[]>('/internal/assignees', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function getInternalWorkbenchSummary(
  signal?: AbortSignal,
): Promise<InternalWorkbenchSummaryResponse> {
  return requestJson<InternalWorkbenchSummaryResponse>('/internal/workbench/summary', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listInternalTickets(
  params: {
    view?: WorkbenchView;
    organization_id?: string;
    status?: TicketStatus | '';
    priority?: TicketPriority | '';
    assigned_engineer_user_id?: string;
    unassigned_only?: boolean;
    product_service?: string;
    updated_since?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<InternalTicketListResponse> {
  const searchParams = new URLSearchParams();
  if (params.view) {
    searchParams.set('view', params.view);
  }
  if (params.organization_id) {
    searchParams.set('organization_id', params.organization_id);
  }
  if (params.status) {
    searchParams.set('status', params.status);
  }
  if (params.priority) {
    searchParams.set('priority', params.priority);
  }
  if (params.assigned_engineer_user_id) {
    searchParams.set('assigned_engineer_user_id', params.assigned_engineer_user_id);
  }
  if (params.unassigned_only) {
    searchParams.set('unassigned_only', 'true');
  }
  if (params.product_service && params.product_service.trim()) {
    searchParams.set('product_service', params.product_service.trim());
  }
  if (params.updated_since) {
    searchParams.set('updated_since', params.updated_since);
  }
  if (params.search && params.search.trim()) {
    searchParams.set('search', params.search.trim());
  }
  if (params.limit !== undefined) {
    searchParams.set('limit', String(params.limit));
  }
  if (params.offset !== undefined) {
    searchParams.set('offset', String(params.offset));
  }
  const qs = searchParams.toString();
  return requestJson<InternalTicketListResponse>(
    `/internal/tickets${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function getInternalTicket(
  ticketId: string,
  signal?: AbortSignal,
): Promise<InternalTicketDetail> {
  return requestJson<InternalTicketDetail>(`/internal/tickets/${ticketId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function assignInternalTicket(
  ticketId: string,
  assignedEngineerUserId: string | null,
): Promise<InternalTicketDetail> {
  const csrf = await fetchCsrfToken();
  return requestJson<InternalTicketDetail>(`/internal/tickets/${ticketId}/assignment`, {
    method: 'PATCH',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ assigned_engineer_user_id: assignedEngineerUserId }),
  });
}

export async function updateInternalTicketStatus(
  ticketId: string,
  status: TicketStatus,
): Promise<InternalTicketDetail> {
  const csrf = await fetchCsrfToken();
  return requestJson<InternalTicketDetail>(`/internal/tickets/${ticketId}/status`, {
    method: 'PATCH',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ status }),
  });
}

export async function updateInternalTicketPriority(
  ticketId: string,
  priority: TicketPriority,
): Promise<InternalTicketDetail> {
  const csrf = await fetchCsrfToken();
  return requestJson<InternalTicketDetail>(`/internal/tickets/${ticketId}/priority`, {
    method: 'PATCH',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ priority }),
  });
}

export async function postInternalTicketMessage(
  ticketId: string,
  visibility: TicketMessageVisibility,
  body: string,
): Promise<InternalTicketMessageRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<InternalTicketMessageRead>(`/internal/tickets/${ticketId}/messages`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ visibility, body }),
  });
}

export function listTicketEvidence(
  ticketId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<EvidenceListResponse> {
  const searchParams = new URLSearchParams();
  if (params.limit !== undefined) {
    searchParams.set('limit', String(params.limit));
  }
  if (params.offset !== undefined) {
    searchParams.set('offset', String(params.offset));
  }
  const qs = searchParams.toString();
  return requestJson<EvidenceListResponse>(
    `/internal/tickets/${ticketId}/evidence${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createTicketEvidence(
  ticketId: string,
  payload: EvidenceCreatePayload,
): Promise<InvestigationEvidenceRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<InvestigationEvidenceRead>(`/internal/tickets/${ticketId}/evidence`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function updateTicketEvidence(
  ticketId: string,
  evidenceId: string,
  payload: EvidenceUpdatePayload,
): Promise<InvestigationEvidenceRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<InvestigationEvidenceRead>(
    `/internal/tickets/${ticketId}/evidence/${evidenceId}`,
    {
      method: 'PATCH',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export function getTicketTimeline(
  ticketId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<TimelineListResponse> {
  const searchParams = new URLSearchParams();
  if (params.limit !== undefined) {
    searchParams.set('limit', String(params.limit));
  }
  if (params.offset !== undefined) {
    searchParams.set('offset', String(params.offset));
  }
  const qs = searchParams.toString();
  return requestJson<TimelineListResponse>(
    `/internal/tickets/${ticketId}/timeline${qs ? `?${qs}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export type AgentDeviceStatus = 'active' | 'revoked';

export interface AgentDeviceRead {
  id: string;
  owner_user_id: string;
  owner_display_name: string;
  device_name: string;
  status: AgentDeviceStatus;
  agent_version: string;
  os_family: string;
  os_version: string;
  capabilities: string[];
  health_status: string;
  last_seen_at: string | null;
  is_stale: boolean;
  credential_rotated_at?: string | null;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

export type AgentEnrollmentCodeStatus = 'pending' | 'used' | 'expired' | 'revoked';

export interface AgentEnrollmentCodeRead {
  id: string;
  created_by_user_id: string;
  created_by_display_name: string;
  device_name_hint: string | null;
  status: AgentEnrollmentCodeStatus;
  used_by_device_id: string | null;
  expires_at: string;
  used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface AgentEnrollmentCodeRevokeResponse {
  code_id: string;
  status: 'revoked';
  revoked_at: string;
}

export interface AgentInstallerMetadataRead {
  available: boolean;
  filename: string | null;
  version: string | null;
  sha256: string | null;
  size_bytes: number | null;
  platform: string;
  signed: boolean;
  min_os: string;
  reason: string | null;
}

export interface AgentEnrollmentCodeCreatePayload {
  device_name_hint?: string | null;
  expires_in_minutes?: number;
}

export interface AgentEnrollmentCodeCreateResponse {
  code_id: string;
  enrollment_code: string;
  device_name_hint: string | null;
  expires_at: string;
}

export interface AgentRevokeResponse {
  device_id: string;
  status: AgentDeviceStatus;
  revoked_at: string;
}

export function listAgentDevices(signal?: AbortSignal): Promise<AgentDeviceRead[]> {
  return requestJson<AgentDeviceRead[]>('/internal/agents', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createAgentEnrollmentCode(
  payload: AgentEnrollmentCodeCreatePayload,
): Promise<AgentEnrollmentCodeCreateResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<AgentEnrollmentCodeCreateResponse>('/internal/agents/enrollment-codes', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function revokeAgentDevice(deviceId: string): Promise<AgentRevokeResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<AgentRevokeResponse>(`/internal/agents/${deviceId}/revoke`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export function listAgentEnrollmentCodes(signal?: AbortSignal): Promise<AgentEnrollmentCodeRead[]> {
  return requestJson<AgentEnrollmentCodeRead[]>('/internal/agents/enrollment-codes', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function revokeAgentEnrollmentCode(
  codeId: string,
): Promise<AgentEnrollmentCodeRevokeResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<AgentEnrollmentCodeRevokeResponse>(
    `/internal/agents/enrollment-codes/${codeId}/revoke`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
    },
  );
}

export function getAgentInstallerMetadata(
  signal?: AbortSignal,
): Promise<AgentInstallerMetadataRead> {
  return requestJson<AgentInstallerMetadataRead>('/internal/agents/installer/metadata', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function getAgentInstallerDownloadUrl(): string {
  return buildApiUrl('/internal/agents/installer/download');
}

export type DiagnosticJobStatus =
  | 'pending'
  | 'queued'
  | 'claimed'
  | 'validating'
  | 'running'
  | 'delivered'
  | 'succeeded'
  | 'failed'
  | 'expired'
  | 'rejected'
  | 'timed_out'
  | 'cancelled'
  | 'sandbox_unavailable';

export interface DiagnosticCapabilityRead {
  capability_id: string;
  version: string;
  name: string;
  description: string;
  risk_classification: 'low' | 'medium';
  required_permission: string;
  timeout_seconds: number;
  output_limit_bytes: number;
  requires_sandbox: boolean;
  requires_network: boolean;
}

export interface DiagnosticJobRead {
  id: string;
  organization_id: string;
  ticket_id: string;
  device_id: string;
  device_name: string;
  issued_by_user_id: string;
  issued_by_display_name: string;
  capability_id: string;
  capability_version: string;
  status: DiagnosticJobStatus;
  correlation_id: string;
  parameters: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error_code: string | null;
  error_message: string | null;
  evidence_id: string | null;
  sandbox_provider: string | null;
  image_digest: string | null;
  duration_ms: number | null;
  claimed_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  expires_at: string;
  created_at: string;
}

export interface DiagnosticJobCreatePayload {
  device_id: string;
  capability_id: string;
  parameters: Record<string, unknown>;
  expires_in_minutes?: number;
}

export function listDiagnosticCapabilities(
  signal?: AbortSignal,
): Promise<DiagnosticCapabilityRead[]> {
  return requestJson<DiagnosticCapabilityRead[]>('/internal/diagnostics/capabilities', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listTicketDiagnosticJobs(
  ticketId: string,
  signal?: AbortSignal,
): Promise<DiagnosticJobRead[]> {
  return requestJson<DiagnosticJobRead[]>(`/internal/tickets/${ticketId}/diagnostic-jobs`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createTicketDiagnosticJob(
  ticketId: string,
  payload: DiagnosticJobCreatePayload,
): Promise<DiagnosticJobRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<DiagnosticJobRead>(`/internal/tickets/${ticketId}/diagnostic-jobs`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function cancelDiagnosticJob(jobId: string): Promise<DiagnosticJobRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<DiagnosticJobRead>(`/internal/diagnostic-jobs/${jobId}/cancel`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export type SlaClockStatus = 'active' | 'paused' | 'met' | 'breached';
export type SlaMetric = 'first_response' | 'resolution';
export type EscalationStatus = 'open' | 'acknowledged' | 'resolved';
export type EscalationTargetType = 'assigned_pse' | 'support_manager' | 'org_support_lead';

export interface TicketSlaRead {
  id: string;
  organization_id: string;
  ticket_id: string;
  sla_policy_id: string | null;
  policy_name: string;
  policy_version: number;
  first_response_deadline_at: string;
  resolution_deadline_at: string;
  first_response_met_at: string | null;
  resolution_met_at: string | null;
  first_response_breached_at: string | null;
  resolution_breached_at: string | null;
  first_response_status: SlaClockStatus;
  resolution_status: SlaClockStatus;
  first_response_remaining_seconds: number | null;
  resolution_remaining_seconds: number | null;
  is_paused: boolean;
  paused_at: string | null;
  accumulated_paused_seconds: number;
  last_calculated_at: string;
}

export interface TicketSlaEventRead {
  id: string;
  ticket_id: string;
  event_type: string;
  summary: string;
  actor_user_id: string | null;
  actor_display_name: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface TicketEscalationRead {
  id: string;
  organization_id: string;
  ticket_id: string;
  ticket_sla_instance_id: string;
  level_order: number;
  sla_metric: SlaMetric;
  target_type: EscalationTargetType;
  target_user_id: string | null;
  target_display_name: string | null;
  status: EscalationStatus;
  triggered_at: string;
  acknowledged_at: string | null;
  acknowledged_by_user_id: string | null;
  acknowledged_by_display_name: string | null;
  resolved_at: string | null;
  resolved_by_user_id: string | null;
  notes: string | null;
}

export interface BusinessCalendarRead {
  id: string;
  organization_id: string;
  name: string;
  timezone: string;
  working_days: number[];
  working_intervals: Array<{ start: string; end: string }>;
  holidays: string[];
  exceptional_working_days: Record<string, Array<{ start: string; end: string }>>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface EscalationPolicyRead {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  levels: Array<{
    id: string;
    level_order: number;
    sla_metric: SlaMetric;
    trigger_offset_minutes: number;
    target_type: EscalationTargetType;
    require_acknowledgement: boolean;
    is_active: boolean;
  }>;
}

export interface SlaPolicyRead {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  version: number;
  is_active: boolean;
  priorities: string[];
  categories: string[] | null;
  first_response_target_minutes: number;
  resolution_target_minutes: number;
  use_business_hours: boolean;
  business_calendar_id: string | null;
  pause_on_waiting_on_customer: boolean;
  escalation_policy_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface OrganizationSlaSummaryRead {
  organization_id: string;
  total_tracked: number;
  active_count: number;
  paused_count: number;
  response_met_count: number;
  response_breached_count: number;
  resolution_met_count: number;
  resolution_breached_count: number;
  open_escalations_count: number;
}

export function getTicketSla(ticketId: string, signal?: AbortSignal): Promise<TicketSlaRead> {
  return requestJson<TicketSlaRead>(`/internal/tickets/${ticketId}/sla`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listTicketSlaEvents(
  ticketId: string,
  signal?: AbortSignal,
): Promise<TicketSlaEventRead[]> {
  return requestJson<TicketSlaEventRead[]>(`/internal/tickets/${ticketId}/sla/events`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listEscalations(
  params: { ticketId?: string; status?: EscalationStatus } = {},
  signal?: AbortSignal,
): Promise<TicketEscalationRead[]> {
  const qs = new URLSearchParams();
  if (params.ticketId) qs.set('ticket_id', params.ticketId);
  if (params.status) qs.set('status', params.status);
  const query = qs.toString();
  return requestJson<TicketEscalationRead[]>(
    `/internal/escalations${query ? `?${query}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function acknowledgeEscalation(
  escalationId: string,
  notes?: string,
): Promise<TicketEscalationRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<TicketEscalationRead>(`/internal/escalations/${escalationId}/acknowledge`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(notes ? { notes } : {}),
  });
}

export async function resolveEscalation(
  escalationId: string,
  notes?: string,
): Promise<TicketEscalationRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<TicketEscalationRead>(`/internal/escalations/${escalationId}/resolve`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(notes ? { notes } : {}),
  });
}

export function listBusinessCalendars(
  organizationId: string,
  signal?: AbortSignal,
): Promise<BusinessCalendarRead[]> {
  return requestJson<BusinessCalendarRead[]>(
    `/internal/organizations/${organizationId}/sla/calendars`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createBusinessCalendar(
  organizationId: string,
  payload: {
    name: string;
    timezone: string;
    working_days: number[];
    working_intervals: Array<{ start: string; end: string }>;
    holidays?: string[];
  },
): Promise<BusinessCalendarRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<BusinessCalendarRead>(
    `/internal/organizations/${organizationId}/sla/calendars`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export function listEscalationPolicies(
  organizationId: string,
  signal?: AbortSignal,
): Promise<EscalationPolicyRead[]> {
  return requestJson<EscalationPolicyRead[]>(
    `/internal/organizations/${organizationId}/sla/escalation-policies`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function listSlaPolicies(
  organizationId: string,
  signal?: AbortSignal,
): Promise<SlaPolicyRead[]> {
  return requestJson<SlaPolicyRead[]>(
    `/internal/organizations/${organizationId}/sla/policies`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createSlaPolicy(
  organizationId: string,
  payload: {
    name: string;
    priorities: string[];
    first_response_target_minutes: number;
    resolution_target_minutes: number;
    use_business_hours: boolean;
    business_calendar_id?: string | null;
    pause_on_waiting_on_customer: boolean;
    escalation_policy_id?: string | null;
  },
): Promise<SlaPolicyRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<SlaPolicyRead>(`/internal/organizations/${organizationId}/sla/policies`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function updateSlaPolicy(
  organizationId: string,
  policyId: string,
  payload: { is_active?: boolean },
): Promise<SlaPolicyRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<SlaPolicyRead>(
    `/internal/organizations/${organizationId}/sla/policies/${policyId}`,
    {
      method: 'PATCH',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export function getOrganizationSlaSummary(
  organizationId: string,
  signal?: AbortSignal,
): Promise<OrganizationSlaSummaryRead> {
  return requestJson<OrganizationSlaSummaryRead>(
    `/internal/organizations/${organizationId}/sla/summary`,
    { method: 'GET', signal: signal ?? null },
  );
}

// ---------------------------------------------------------------------------
// M09: Incident, Problem & Post-Incident Review Management
// ---------------------------------------------------------------------------

export type IncidentSeverity = 'sev1' | 'sev2' | 'sev3' | 'sev4';
export type IncidentStatus =
  | 'detected'
  | 'investigating'
  | 'identified'
  | 'mitigating'
  | 'monitoring'
  | 'resolved'
  | 'closed';
export type ProblemStatus =
  | 'new'
  | 'investigating'
  | 'root_cause_identified'
  | 'known_error'
  | 'fix_in_progress'
  | 'resolved'
  | 'closed';
export type PostIncidentReviewStatus =
  | 'draft'
  | 'in_review'
  | 'approved'
  | 'rejected'
  | 'published';
export type CorrectiveActionStatus = 'open' | 'in_progress' | 'completed' | 'cancelled';

export interface IncidentOrganizationRead {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  added_by_user_id: string;
  created_at: string;
}

export interface IncidentLinkedTicketRead {
  link_id: string;
  ticket_id: string;
  organization_id: string;
  organization_name: string;
  reference: string;
  title: string;
  status: string;
  priority: string;
  impact: string;
  sla_status: string | null;
  first_response_due_at: string | null;
  resolution_due_at: string | null;
  escalation_count: number;
  linked_at: string;
  unlinked_at: string | null;
  unlink_reason: string | null;
}

export interface IncidentEvidenceLinkRead {
  id: string;
  evidence_id: string;
  organization_id: string;
  ticket_id: string;
  title: string;
  category: string;
  visibility: string;
  linked_at: string;
}

export interface IncidentTimelineEventRead {
  id: string;
  incident_id: string;
  actor_user_id: string | null;
  actor_name: string | null;
  event_type: string;
  visibility: string;
  summary: string;
  body: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface IncidentCustomerUpdateRead {
  id: string;
  incident_id: string;
  incident_reference: string;
  incident_severity: string;
  organization_id: string;
  organization_name: string | null;
  title: string;
  body: string;
  status_snapshot: string;
  published_at: string;
}

export interface PostIncidentActionRead {
  id: string;
  review_id: string;
  title: string;
  description: string | null;
  owner_user_id: string | null;
  owner_name: string | null;
  target_date: string | null;
  status: CorrectiveActionStatus;
  created_at: string;
  updated_at: string;
}

export interface PostIncidentReviewRead {
  id: string;
  incident_id: string;
  status: PostIncidentReviewStatus;
  summary: string;
  customer_service_impact: string;
  timeline_summary: string;
  detection_method: string;
  root_cause: string | null;
  contributing_factors: string | null;
  what_went_well: string | null;
  what_went_poorly: string | null;
  author_user_id: string;
  reviewer_user_id: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  published_at: string | null;
  published_by_user_id: string | null;
  actions: PostIncidentActionRead[];
  created_at: string;
  updated_at: string;
}

export interface IncidentSummaryRead {
  id: string;
  reference: string;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  category: string;
  affected_services: string[];
  is_shared: boolean;
  detected_at: string;
  resolved_at: string | null;
  owner_user_id: string | null;
  owner_name: string | null;
  commander_user_id: string | null;
  commander_name: string | null;
  organization_count: number;
  linked_ticket_count: number;
  created_at: string;
  updated_at: string;
}

export interface IncidentDetailRead extends IncidentSummaryRead {
  description: string;
  impact_description: string | null;
  mitigation_summary: string | null;
  started_at: string | null;
  mitigated_at: string | null;
  closed_at: string | null;
  created_by_user_id: string;
  organizations: IncidentOrganizationRead[];
  linked_tickets: IncidentLinkedTicketRead[];
  linked_evidence: IncidentEvidenceLinkRead[];
  timeline: IncidentTimelineEventRead[];
  customer_updates: IncidentCustomerUpdateRead[];
  linked_problem_ids: string[];
  post_incident_review: PostIncidentReviewRead | null;
}

export interface ProblemTimelineEventRead {
  id: string;
  problem_id: string;
  actor_user_id: string | null;
  actor_name: string | null;
  event_type: string;
  summary: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ProblemLinkedIncidentRead {
  incident_id: string;
  reference: string;
  title: string;
  severity: string;
  status: string;
  linked_at: string;
}

export interface ProblemSummaryRead {
  id: string;
  reference: string;
  title: string;
  status: ProblemStatus;
  priority: string;
  category: string;
  has_confirmed_root_cause: boolean;
  has_workaround: boolean;
  owner_user_id: string | null;
  owner_name: string | null;
  linked_incident_count: number;
  linked_ticket_count: number;
  detected_at: string;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProblemDetailRead extends ProblemSummaryRead {
  description: string;
  suspected_root_cause: string | null;
  confirmed_root_cause: string | null;
  root_cause_confirmed_at: string | null;
  workaround: string | null;
  permanent_corrective_action: string | null;
  closed_at: string | null;
  created_by_user_id: string;
  linked_incidents: ProblemLinkedIncidentRead[];
  linked_tickets: IncidentLinkedTicketRead[];
  linked_evidence: IncidentEvidenceLinkRead[];
  timeline: ProblemTimelineEventRead[];
}

export function listInternalIncidents(
  params?: { status?: string; severity?: string; organization_id?: string },
  signal?: AbortSignal,
): Promise<IncidentSummaryRead[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set('status', params.status);
  if (params?.severity) qs.set('severity', params.severity);
  if (params?.organization_id) qs.set('organization_id', params.organization_id);
  const query = qs.toString();
  return requestJson<IncidentSummaryRead[]>(
    `/internal/incidents${query ? `?${query}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createInternalIncident(payload: {
  title: string;
  description: string;
  severity: IncidentSeverity;
  category?: string;
  affected_services?: string[];
  impact_description?: string;
  is_shared?: boolean;
  organization_ids?: string[];
}): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>('/internal/incidents', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getInternalIncidentDetail(
  incidentId: string,
  signal?: AbortSignal,
): Promise<IncidentDetailRead> {
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function transitionInternalIncident(
  incidentId: string,
  payload: { status: IncidentStatus; justification?: string; mitigation_summary?: string },
): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}/transition`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function changeInternalIncidentSeverity(
  incidentId: string,
  payload: { severity: IncidentSeverity; reason: string },
): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}/severity`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function addIncidentNote(
  incidentId: string,
  payload: { summary: string; body: string },
): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}/notes`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function publishIncidentCustomerUpdate(
  incidentId: string,
  payload: {
    organization_ids: string[];
    title: string;
    body: string;
    confirm_customer_visible: boolean;
  },
): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}/customer-updates`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function linkTicketToIncident(
  incidentId: string,
  ticketId: string,
): Promise<IncidentDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<IncidentDetailRead>(`/internal/incidents/${incidentId}/tickets`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ ticket_id: ticketId }),
  });
}

export async function upsertIncidentPostmortem(
  incidentId: string,
  payload: {
    summary: string;
    customer_service_impact: string;
    timeline_summary: string;
    detection_method: string;
    root_cause?: string;
    contributing_factors?: string;
    what_went_well?: string;
    what_went_poorly?: string;
  },
): Promise<PostIncidentReviewRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<PostIncidentReviewRead>(`/internal/incidents/${incidentId}/postmortem`, {
    method: 'PUT',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function submitIncidentPostmortem(
  incidentId: string,
): Promise<PostIncidentReviewRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<PostIncidentReviewRead>(
    `/internal/incidents/${incidentId}/postmortem/submit`,
    { method: 'POST', headers: { [csrf.header_name]: csrf.csrf_token } },
  );
}

export async function reviewIncidentPostmortem(
  incidentId: string,
  payload: { decision: 'approved' | 'rejected'; review_notes?: string },
): Promise<PostIncidentReviewRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<PostIncidentReviewRead>(
    `/internal/incidents/${incidentId}/postmortem/review`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export async function publishIncidentPostmortem(
  incidentId: string,
): Promise<PostIncidentReviewRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<PostIncidentReviewRead>(
    `/internal/incidents/${incidentId}/postmortem/publish`,
    { method: 'POST', headers: { [csrf.header_name]: csrf.csrf_token } },
  );
}

export async function addPostmortemAction(
  incidentId: string,
  payload: { title: string; description?: string; target_date?: string },
): Promise<PostIncidentReviewRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<PostIncidentReviewRead>(
    `/internal/incidents/${incidentId}/postmortem/actions`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export function listCustomerIncidentUpdates(
  organizationId: string,
  signal?: AbortSignal,
): Promise<IncidentCustomerUpdateRead[]> {
  return requestJson<IncidentCustomerUpdateRead[]>(
    `/organizations/${organizationId}/incidents`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function listInternalProblems(
  params?: { status?: string },
  signal?: AbortSignal,
): Promise<ProblemSummaryRead[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set('status', params.status);
  const query = qs.toString();
  return requestJson<ProblemSummaryRead[]>(
    `/internal/problems${query ? `?${query}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createInternalProblem(payload: {
  title: string;
  description: string;
  priority?: string;
  category?: string;
  suspected_root_cause?: string;
  workaround?: string;
}): Promise<ProblemDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ProblemDetailRead>('/internal/problems', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getInternalProblemDetail(
  problemId: string,
  signal?: AbortSignal,
): Promise<ProblemDetailRead> {
  return requestJson<ProblemDetailRead>(`/internal/problems/${problemId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function updateInternalProblem(
  problemId: string,
  payload: {
    suspected_root_cause?: string;
    confirmed_root_cause?: string;
    workaround?: string;
    permanent_corrective_action?: string;
  },
): Promise<ProblemDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ProblemDetailRead>(`/internal/problems/${problemId}`, {
    method: 'PATCH',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function transitionInternalProblem(
  problemId: string,
  payload: { status: ProblemStatus; justification?: string },
): Promise<ProblemDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ProblemDetailRead>(`/internal/problems/${problemId}/transition`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function linkIncidentToProblem(
  problemId: string,
  incidentId: string,
): Promise<ProblemDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ProblemDetailRead>(`/internal/problems/${problemId}/incidents`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ incident_id: incidentId }),
  });
}

// ---------------------------------------------------------------------------
// M10: Knowledge Base & Runbook Management
// ---------------------------------------------------------------------------

export type ArticleType =
  | 'troubleshooting_guide'
  | 'technical_reference'
  | 'known_error'
  | 'faq'
  | 'configuration_guide'
  | 'resolution_guide'
  | 'internal_procedure';

export type KnowledgePublicationStatus =
  | 'draft'
  | 'in_review'
  | 'approved'
  | 'published'
  | 'archived'
  | 'superseded';

export type KnowledgeVisibility =
  | 'internal_only'
  | 'customer_visible'
  | 'organization_restricted';

export type RunbookStepType =
  | 'instruction'
  | 'check'
  | 'decision'
  | 'validation'
  | 'warning'
  | 'approval_required'
  | 'manual_action';

export type RunbookSessionStatus =
  | 'in_progress'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'abandoned';

export type RunbookStepExecutionStatus =
  | 'pending'
  | 'completed'
  | 'skipped'
  | 'failed'
  | 'validated';

export interface ArticleRevisionRead {
  id: string;
  article_id: string;
  version_number: number;
  title: string;
  summary: string;
  body: string;
  tags: string[];
  status: KnowledgePublicationStatus;
  is_immutable: boolean;
  author_user_id: string;
  author_name: string | null;
  reviewer_user_id: string | null;
  reviewer_name: string | null;
  review_notes: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  published_at: string | null;
  source_ticket_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ArticleSummaryRead {
  id: string;
  reference: string;
  article_type: ArticleType;
  category: string;
  product_service: string | null;
  visibility: KnowledgeVisibility;
  organization_id: string | null;
  is_archived: boolean;
  superseded_by_article_id: string | null;
  latest_version_number: number;
  latest_status: KnowledgePublicationStatus;
  title: string;
  summary: string;
  tags: string[];
  published_version_number: number | null;
  last_reviewed_at: string | null;
  next_review_due_at: string | null;
  is_review_overdue: boolean;
  updated_at: string;
}

export interface ArticleDetailRead extends ArticleSummaryRead {
  current_published_revision_id: string | null;
  revisions: ArticleRevisionRead[];
  events: {
    id: string;
    article_id: string;
    revision_id: string | null;
    actor_user_id: string | null;
    actor_name: string | null;
    event_type: string;
    summary: string;
    created_at: string;
  }[];
  links: {
    id: string;
    article_id: string;
    target_type: string;
    target_id: string;
    organization_id: string | null;
    relationship_kind: string;
    created_at: string;
  }[];
  feedback_summary: {
    helpful_count: number;
    not_helpful_count: number;
    outdated_report_count: number;
    incorrect_report_count: number;
  };
}

export interface CustomerArticleSummaryRead {
  id: string;
  reference: string;
  article_type: string;
  category: string;
  product_service: string | null;
  version_number: number;
  revision_id: string;
  title: string;
  summary: string;
  tags: string[];
  published_at: string | null;
}

export interface CustomerArticleDetailRead extends CustomerArticleSummaryRead {
  body: string;
  helpful_count: number;
  not_helpful_count: number;
}

export interface RunbookStepRead {
  id: string;
  step_order: number;
  step_type: RunbookStepType;
  title: string;
  instructions: string;
  expected_result: string | null;
  validation_instructions: string | null;
  is_mandatory: boolean;
  diagnostic_capability_id: string | null;
}

export interface RunbookRevisionRead {
  id: string;
  runbook_id: string;
  version_number: number;
  title: string;
  description: string;
  preconditions: string | null;
  safety_warnings: string | null;
  failure_rollback_guidance: string | null;
  status: KnowledgePublicationStatus;
  is_immutable: boolean;
  author_user_id: string;
  author_name: string | null;
  reviewer_user_id: string | null;
  reviewer_name: string | null;
  review_notes: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  published_at: string | null;
  steps: RunbookStepRead[];
  created_at: string;
  updated_at: string;
}

export interface RunbookSummaryRead {
  id: string;
  reference: string;
  category: string;
  product_service: string | null;
  severity_applicability: string;
  required_permission: string | null;
  organization_id: string | null;
  is_archived: boolean;
  latest_version_number: number;
  latest_status: KnowledgePublicationStatus;
  title: string;
  description: string;
  published_version_number: number | null;
  step_count: number;
  updated_at: string;
}

export interface RunbookDetailRead extends RunbookSummaryRead {
  current_published_revision_id: string | null;
  revisions: RunbookRevisionRead[];
}

export interface RunbookStepExecutionRead {
  id: string;
  runbook_step_id: string;
  step_order: number;
  step_type: string;
  title: string;
  instructions: string;
  expected_result: string | null;
  validation_instructions: string | null;
  is_mandatory: boolean;
  diagnostic_capability_id: string | null;
  status: RunbookStepExecutionStatus;
  notes: string | null;
  skip_reason: string | null;
  failure_reason: string | null;
  user_confirmed_at: string | null;
  validation_result: string | null;
  validation_source: 'none' | 'user_confirmed' | 'system_verified';
  validated_at: string | null;
}

export interface RunbookSessionRead {
  id: string;
  runbook_id: string;
  runbook_reference: string;
  runbook_title: string;
  runbook_revision_id: string;
  runbook_version_number: number;
  ticket_id: string | null;
  incident_id: string | null;
  organization_id: string | null;
  executed_by_user_id: string;
  executor_name: string | null;
  status: RunbookSessionStatus;
  current_step_order: number;
  outcome_summary: string | null;
  cancellation_reason: string | null;
  started_at: string;
  completed_at: string | null;
  steps: RunbookStepExecutionRead[];
}

export interface KnowledgeSuggestionItemRead {
  resource_type: 'article' | 'runbook';
  id: string;
  reference: string;
  title: string;
  summary: string;
  category: string;
  product_service: string | null;
  match_reasons: string[];
  is_recommendation_only: boolean;
}

export interface TicketKnowledgeSuggestionsRead {
  ticket_id: string;
  suggested_articles: KnowledgeSuggestionItemRead[];
  suggested_runbooks: KnowledgeSuggestionItemRead[];
  linked_articles: ArticleSummaryRead[];
  linked_runbooks: RunbookSummaryRead[];
  execution_sessions: RunbookSessionRead[];
}

export function listInternalArticles(
  params?: { q?: string; status?: string; visibility?: string },
  signal?: AbortSignal,
): Promise<ArticleSummaryRead[]> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set('q', params.q);
  if (params?.status) qs.set('status', params.status);
  if (params?.visibility) qs.set('visibility', params.visibility);
  const query = qs.toString();
  return requestJson<ArticleSummaryRead[]>(
    `/internal/knowledge/articles${query ? `?${query}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function createInternalArticle(payload: {
  title: string;
  summary: string;
  body: string;
  article_type: ArticleType;
  category: string;
  product_service?: string;
  tags?: string[];
  visibility: KnowledgeVisibility;
  organization_id?: string;
}): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>('/internal/knowledge/articles', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getInternalArticleDetail(
  articleId: string,
  signal?: AbortSignal,
): Promise<ArticleDetailRead> {
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function updateInternalArticleDraft(
  articleId: string,
  payload: { title?: string; summary?: string; body?: string; tags?: string[] },
): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}`, {
    method: 'PATCH',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function submitInternalArticle(articleId: string): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}/submit`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export async function reviewInternalArticle(
  articleId: string,
  payload: { decision: 'approved' | 'rejected'; review_notes?: string },
): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}/review`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function publishInternalArticle(
  articleId: string,
  payload: { confirm_customer_visible: boolean },
): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}/publish`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function archiveInternalArticle(articleId: string): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}/archive`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export async function linkArticleToResource(
  articleId: string,
  payload: { target_type: 'article' | 'ticket' | 'incident' | 'problem'; target_id: string },
): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(`/internal/knowledge/articles/${articleId}/links`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getTicketKnowledgeSuggestions(
  ticketId: string,
  signal?: AbortSignal,
): Promise<TicketKnowledgeSuggestionsRead> {
  return requestJson<TicketKnowledgeSuggestionsRead>(`/internal/tickets/${ticketId}/knowledge`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createArticleDraftFromTicket(
  ticketId: string,
  payload: {
    title: string;
    summary: string;
    resolution_summary: string;
    visibility: KnowledgeVisibility;
    evidence_ids?: string[];
  },
): Promise<ArticleDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<ArticleDetailRead>(
    `/internal/tickets/${ticketId}/knowledge/draft-article`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export function listInternalRunbooks(
  params?: { q?: string },
  signal?: AbortSignal,
): Promise<RunbookSummaryRead[]> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set('q', params.q);
  const query = qs.toString();
  return requestJson<RunbookSummaryRead[]>(`/internal/runbooks${query ? `?${query}` : ''}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createInternalRunbook(payload: {
  title: string;
  description: string;
  category: string;
  product_service?: string;
  preconditions?: string;
  safety_warnings?: string;
  failure_rollback_guidance?: string;
  steps: {
    step_order: number;
    step_type: RunbookStepType;
    title: string;
    instructions: string;
    expected_result?: string;
    validation_instructions?: string;
    is_mandatory: boolean;
  }[];
}): Promise<RunbookDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookDetailRead>('/internal/runbooks', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getInternalRunbookDetail(
  runbookId: string,
  signal?: AbortSignal,
): Promise<RunbookDetailRead> {
  return requestJson<RunbookDetailRead>(`/internal/runbooks/${runbookId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function submitInternalRunbook(runbookId: string): Promise<RunbookDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookDetailRead>(`/internal/runbooks/${runbookId}/submit`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export async function reviewInternalRunbook(
  runbookId: string,
  payload: { decision: 'approved' | 'rejected'; review_notes?: string },
): Promise<RunbookDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookDetailRead>(`/internal/runbooks/${runbookId}/review`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export async function publishInternalRunbook(runbookId: string): Promise<RunbookDetailRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookDetailRead>(`/internal/runbooks/${runbookId}/publish`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export async function startRunbookSession(
  runbookId: string,
  payload: { ticket_id?: string; incident_id?: string },
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(`/internal/runbooks/${runbookId}/sessions`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify(payload),
  });
}

export function getRunbookSession(
  sessionId: string,
  signal?: AbortSignal,
): Promise<RunbookSessionRead> {
  return requestJson<RunbookSessionRead>(`/internal/runbook-sessions/${sessionId}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function completeRunbookStep(
  sessionId: string,
  stepOrder: number,
  notes?: string,
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(
    `/internal/runbook-sessions/${sessionId}/steps/${stepOrder}/complete`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify({ ...(notes ? { notes } : {}) }),
    },
  );
}

export async function validateRunbookStep(
  sessionId: string,
  stepOrder: number,
  payload: { validation_result: string; validation_source?: 'user_confirmed' | 'system_verified' },
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(
    `/internal/runbook-sessions/${sessionId}/steps/${stepOrder}/validate`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

export async function skipRunbookStep(
  sessionId: string,
  stepOrder: number,
  reason: string,
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(
    `/internal/runbook-sessions/${sessionId}/steps/${stepOrder}/skip`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify({ reason }),
    },
  );
}

export async function failRunbookStep(
  sessionId: string,
  stepOrder: number,
  failureReason: string,
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(
    `/internal/runbook-sessions/${sessionId}/steps/${stepOrder}/fail`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify({ failure_reason: failureReason }),
    },
  );
}

export async function completeRunbookSession(
  sessionId: string,
  outcomeSummary: string,
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(`/internal/runbook-sessions/${sessionId}/complete`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ outcome_summary: outcomeSummary }),
  });
}

export async function cancelRunbookSession(
  sessionId: string,
  reason: string,
): Promise<RunbookSessionRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<RunbookSessionRead>(`/internal/runbook-sessions/${sessionId}/cancel`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
    body: JSON.stringify({ reason }),
  });
}

export function listCustomerArticles(
  organizationId: string,
  params?: { q?: string },
  signal?: AbortSignal,
): Promise<CustomerArticleSummaryRead[]> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set('q', params.q);
  const query = qs.toString();
  return requestJson<CustomerArticleSummaryRead[]>(
    `/organizations/${organizationId}/knowledge/articles${query ? `?${query}` : ''}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function getCustomerArticleDetail(
  organizationId: string,
  articleId: string,
  signal?: AbortSignal,
): Promise<CustomerArticleDetailRead> {
  return requestJson<CustomerArticleDetailRead>(
    `/organizations/${organizationId}/knowledge/articles/${articleId}`,
    { method: 'GET', signal: signal ?? null },
  );
}

export async function submitCustomerArticleFeedback(
  organizationId: string,
  articleId: string,
  payload: { is_helpful: boolean; reason?: string; is_outdated_report?: boolean },
): Promise<{ helpful_count: number; not_helpful_count: number }> {
  const csrf = await fetchCsrfToken();
  return requestJson<{ helpful_count: number; not_helpful_count: number }>(
    `/organizations/${organizationId}/knowledge/articles/${articleId}/feedback`,
    {
      method: 'POST',
      headers: { [csrf.header_name]: csrf.csrf_token },
      body: JSON.stringify(payload),
    },
  );
}

// ---------------------------------------------------------------------------
// M11: Secure File Attachments & Investigation Evidence Storage
// ---------------------------------------------------------------------------

export type AttachmentVisibility = 'customer_visible' | 'internal_only';
export type AttachmentScanStatus =
  | 'not_scanned'
  | 'pending_scan'
  | 'clean'
  | 'quarantined'
  | 'rejected';
export type AttachmentAvailabilityStatus = 'available' | 'deleted' | 'quarantined';

export interface CustomerAttachmentRead {
  id: string;
  ticket_id: string;
  display_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_checksum: string;
  scan_status: AttachmentScanStatus;
  created_at: string;
}

export interface InternalAttachmentRead {
  id: string;
  organization_id: string;
  ticket_id: string;
  evidence_id: string | null;
  visibility: AttachmentVisibility;
  display_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_checksum: string;
  uploaded_by_user_id: string;
  uploaded_by_display_name: string | null;
  storage_provider: string;
  scan_status: AttachmentScanStatus;
  availability_status: AttachmentAvailabilityStatus;
  deleted_at: string | null;
  created_at: string;
}

export interface AttachmentDeleteResponse {
  id: string;
  availability_status: AttachmentAvailabilityStatus;
  deleted_at: string;
}

export const ALLOWED_ATTACHMENT_EXTENSIONS = [
  '.txt',
  '.log',
  '.csv',
  '.json',
  '.png',
  '.jpg',
  '.jpeg',
  '.pdf',
] as const;

export const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024;

export function validateAttachmentFile(file: File): string | null {
  if (file.size <= 0) {
    return `"${file.name}" is empty (0 bytes) and cannot be uploaded.`;
  }
  if (file.size > MAX_ATTACHMENT_BYTES) {
    return `"${file.name}" exceeds the 10 MiB per-file upload limit.`;
  }
  const dotIdx = file.name.lastIndexOf('.');
  const ext = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : '';
  if (!ALLOWED_ATTACHMENT_EXTENSIONS.includes(ext as (typeof ALLOWED_ATTACHMENT_EXTENSIONS)[number])) {
    return `"${file.name}" has an unsupported file type. Allowed: ${ALLOWED_ATTACHMENT_EXTENSIONS.join(', ')}.`;
  }
  return null;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

async function uploadMultipartWithProgress<T>(
  path: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<T> {
  const csrf = await fetchCsrfToken();
  const formData = new FormData();
  formData.append('file', file);

  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', buildApiUrl(path), true);
    xhr.withCredentials = true;
    xhr.setRequestHeader(csrf.header_name, csrf.csrf_token);

    xhr.upload.onprogress = (event) => {
      if (onProgress && event.lengthComputable && event.total > 0) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError(0, 'Upload failed due to a network error.', undefined, { code: 'NETWORK_ERROR' }));
    };

    xhr.onabort = () => {
      reject(new ApiError(0, 'Upload was cancelled.', undefined, { code: 'ABORTED' }));
    };

    xhr.onload = () => {
      let parsed: unknown = null;
      try {
        parsed = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        parsed = null;
      }

      if (xhr.status >= 200 && xhr.status < 300 && parsed !== null) {
        resolve(parsed as T);
        return;
      }

      const corrId = xhr.getResponseHeader('X-Correlation-ID');
      const errObj =
        parsed && typeof parsed === 'object' && 'error' in parsed
          ? (parsed as { error?: { code?: string; message?: string; correlation_id?: string } }).error
          : undefined;
      reject(
        new ApiError(
          xhr.status,
          errObj?.message ?? `Upload failed with status ${xhr.status}`,
          undefined,
          {
            code: errObj?.code ?? `HTTP_${xhr.status}`,
            correlationId: errObj?.correlation_id ?? corrId,
          },
        ),
      );
    };

    xhr.send(formData);
  });
}

export function listCustomerTicketAttachments(
  organizationId: string,
  ticketId: string,
  signal?: AbortSignal,
): Promise<CustomerAttachmentRead[]> {
  return requestJson<CustomerAttachmentRead[]>(
    `/organizations/${organizationId}/tickets/${ticketId}/attachments`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function uploadCustomerTicketAttachment(
  organizationId: string,
  ticketId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<CustomerAttachmentRead> {
  return uploadMultipartWithProgress<CustomerAttachmentRead>(
    `/organizations/${organizationId}/tickets/${ticketId}/attachments`,
    file,
    onProgress,
  );
}

export function getCustomerAttachmentDownloadUrl(
  organizationId: string,
  ticketId: string,
  attachmentId: string,
): string {
  return buildApiUrl(
    `/organizations/${organizationId}/tickets/${ticketId}/attachments/${attachmentId}/download`,
  );
}

export function listInternalTicketAttachments(
  ticketId: string,
  signal?: AbortSignal,
): Promise<InternalAttachmentRead[]> {
  return requestJson<InternalAttachmentRead[]>(`/internal/tickets/${ticketId}/attachments`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listInternalEvidenceAttachments(
  ticketId: string,
  evidenceId: string,
  signal?: AbortSignal,
): Promise<InternalAttachmentRead[]> {
  return requestJson<InternalAttachmentRead[]>(
    `/internal/tickets/${ticketId}/evidence/${evidenceId}/attachments`,
    { method: 'GET', signal: signal ?? null },
  );
}

export function uploadInternalEvidenceAttachment(
  ticketId: string,
  evidenceId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<InternalAttachmentRead> {
  return uploadMultipartWithProgress<InternalAttachmentRead>(
    `/internal/tickets/${ticketId}/evidence/${evidenceId}/attachments`,
    file,
    onProgress,
  );
}

export async function deleteInternalAttachment(
  ticketId: string,
  attachmentId: string,
): Promise<AttachmentDeleteResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<AttachmentDeleteResponse>(
    `/internal/tickets/${ticketId}/attachments/${attachmentId}`,
    {
      method: 'DELETE',
      headers: { [csrf.header_name]: csrf.csrf_token },
    },
  );
}

export function getInternalAttachmentDownloadUrl(ticketId: string, attachmentId: string): string {
  return buildApiUrl(`/internal/tickets/${ticketId}/attachments/${attachmentId}/download`);
}

// ---------------------------------------------------------------------------
// M12 Notification & Communication Engine
// ---------------------------------------------------------------------------

export type NotificationAudience = 'customer' | 'internal';

export type NotificationCategory =
  | 'ticket_updates'
  | 'incident_updates'
  | 'sla_escalations'
  | 'knowledge_reviews'
  | 'security_alerts';

export type NotificationChannel = 'in_app' | 'email';

export interface NotificationRead {
  id: string;
  organization_id: string | null;
  audience: NotificationAudience;
  event_type: string;
  category: NotificationCategory;
  channel: NotificationChannel;
  title: string;
  safe_summary: string;
  resource_type: string;
  resource_id: string | null;
  resource_path: string | null;
  is_mandatory: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationRead[];
  total: number;
  unread_count: number;
  limit: number;
  offset: number;
}

export interface NotificationUnreadCountResponse {
  unread_count: number;
}

export interface NotificationMarkAllReadResponse {
  updated_count: number;
}

export interface NotificationPreferenceItem {
  category: NotificationCategory;
  label: string;
  description: string;
  in_app_enabled: boolean;
  email_enabled: boolean;
  non_essential_enabled: boolean;
  is_mandatory: boolean;
  email_provider_configured: boolean;
}

export interface NotificationPreferenceListResponse {
  items: NotificationPreferenceItem[];
}

export interface NotificationPreferenceUpdateItem {
  category: NotificationCategory;
  in_app_enabled: boolean;
  email_enabled: boolean;
  non_essential_enabled: boolean;
}

export interface NotificationDeliveryHealthResponse {
  pending_count: number;
  processing_count: number;
  delivered_count: number;
  failed_count: number;
  cancelled_count: number;
  permanently_failed_count: number;
  expired_lease_count: number;
  email_enabled: boolean;
  email_provider: string;
  recent_error_codes: string[];
}

export function listNotifications(
  params?: { unreadOnly?: boolean; limit?: number; offset?: number },
  signal?: AbortSignal,
): Promise<NotificationListResponse> {
  const qs = new URLSearchParams();
  if (params?.unreadOnly) qs.set('unread_only', 'true');
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  if (params?.offset !== undefined) qs.set('offset', String(params.offset));
  const query = qs.toString();
  return requestJson<NotificationListResponse>(
    query ? `/notifications?${query}` : '/notifications',
    { method: 'GET', signal: signal ?? null },
  );
}

export function getUnreadNotificationCount(
  signal?: AbortSignal,
): Promise<NotificationUnreadCountResponse> {
  return requestJson<NotificationUnreadCountResponse>('/notifications/unread-count', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function markNotificationRead(notificationId: string): Promise<NotificationRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<NotificationRead>(`/notifications/${notificationId}/read`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export async function markAllNotificationsRead(): Promise<NotificationMarkAllReadResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<NotificationMarkAllReadResponse>('/notifications/read-all', {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export function getNotificationPreferences(
  signal?: AbortSignal,
): Promise<NotificationPreferenceListResponse> {
  return requestJson<NotificationPreferenceListResponse>('/notifications/preferences', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function updateNotificationPreferences(
  preferences: NotificationPreferenceUpdateItem[],
): Promise<NotificationPreferenceListResponse> {
  const csrf = await fetchCsrfToken();
  return requestJson<NotificationPreferenceListResponse>('/notifications/preferences', {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      [csrf.header_name]: csrf.csrf_token,
    },
    body: JSON.stringify({ preferences }),
  });
}

export function getInternalNotificationHealth(
  signal?: AbortSignal,
): Promise<NotificationDeliveryHealthResponse> {
  return requestJson<NotificationDeliveryHealthResponse>('/internal/notifications/health', {
    method: 'GET',
    signal: signal ?? null,
  });
}

// ---------------------------------------------------------------------------
// M14 / M15: Platform Administration & Operational Health
// ---------------------------------------------------------------------------

export type DependencyState = 'ok' | 'not_configured' | 'unavailable';

export interface AdminOverviewResponse {
  organization_count: number;
  user_count: number;
  active_membership_count: number;
  active_support_grant_count: number;
  database_status: DependencyState;
  storage_status: DependencyState;
}

export interface AdminOrganizationRead {
  id: string;
  name: string;
  slug: string;
  status: 'active' | 'suspended' | 'disabled';
  active_member_count: number;
  active_grant_count: number;
  created_at: string;
  updated_at: string;
}

export interface AdminOrganizationListResponse {
  items: AdminOrganizationRead[];
  total: number;
}

export interface AdminUserMembershipSummary {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  role_key: string;
  status: 'invited' | 'active' | 'suspended' | 'removed';
}

export interface AdminUserRead {
  id: string;
  email: string;
  display_name: string;
  account_type: 'internal' | 'customer';
  status: 'active' | 'suspended' | 'disabled';
  global_roles: string[];
  memberships: AdminUserMembershipSummary[];
  created_at: string;
}

export interface AdminUserListResponse {
  items: AdminUserRead[];
  total: number;
}

export interface AdminSupportGrantRead {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  internal_user_id: string;
  internal_user_email: string;
  internal_user_display_name: string;
  granted_by_user_id: string;
  granted_by_display_name: string;
  reason: string;
  expires_at: string;
  revoked_at: string | null;
  created_at: string;
  status: 'active' | 'expired' | 'revoked';
}

export interface AdminSupportGrantListResponse {
  items: AdminSupportGrantRead[];
  total: number;
}

export interface WorkerHealthSummary {
  worker_name: string;
  worker_instance_id: string;
  worker_version: string;
  status: string;
  heartbeat_age_seconds: number;
  is_stale: boolean;
  poll_interval_seconds: number;
  batch_size: number;
  last_started_at: string;
  last_heartbeat_at: string;
  last_success_at: string | null;
  last_failure_at: string | null;
  consecutive_failures: number;
  last_error_code: string | null;
  last_stats: Record<string, unknown> | null;
}

export interface OperationalHealthResponse {
  service: string;
  environment: string;
  database: { status: DependencyState };
  storage: { provider: string; status: DependencyState };
  workers: WorkerHealthSummary[];
  notifications_queue: NotificationDeliveryHealthResponse;
  sla_scheduler: {
    active_instances: number;
    breached_instances: number;
    unacknowledged_escalations: number;
  };
  config_posture: Record<string, unknown>;
}

export function getAdminOverview(signal?: AbortSignal): Promise<AdminOverviewResponse> {
  return requestJson<AdminOverviewResponse>('/internal/admin/summary', {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listAdminOrganizations(
  params?: { search?: string; status?: string },
  signal?: AbortSignal,
): Promise<AdminOrganizationListResponse> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set('search', params.search);
  if (params?.status) qs.set('status', params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestJson<AdminOrganizationListResponse>(`/internal/admin/organizations${suffix}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createAdminOrganization(payload: {
  name: string;
  slug: string;
}): Promise<AdminOrganizationRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<AdminOrganizationRead>('/internal/admin/organizations', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      [csrf.header_name]: csrf.csrf_token,
    },
    body: JSON.stringify(payload),
  });
}

export function listAdminUsers(
  params?: { search?: string; account_type?: string },
  signal?: AbortSignal,
): Promise<AdminUserListResponse> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set('search', params.search);
  if (params?.account_type) qs.set('account_type', params.account_type);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestJson<AdminUserListResponse>(`/internal/admin/users${suffix}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export function listAdminSupportGrants(
  params?: { status?: string },
  signal?: AbortSignal,
): Promise<AdminSupportGrantListResponse> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set('status', params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestJson<AdminSupportGrantListResponse>(`/internal/admin/support-grants${suffix}`, {
    method: 'GET',
    signal: signal ?? null,
  });
}

export async function createAdminSupportGrant(payload: {
  organization_id: string;
  internal_user_id: string;
  reason: string;
  duration_days: number;
}): Promise<AdminSupportGrantRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<AdminSupportGrantRead>('/internal/admin/support-grants', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      [csrf.header_name]: csrf.csrf_token,
    },
    body: JSON.stringify(payload),
  });
}

export async function revokeAdminSupportGrant(grantId: string): Promise<AdminSupportGrantRead> {
  const csrf = await fetchCsrfToken();
  return requestJson<AdminSupportGrantRead>(`/internal/admin/support-grants/${grantId}/revoke`, {
    method: 'POST',
    headers: { [csrf.header_name]: csrf.csrf_token },
  });
}

export function getOperationalHealth(signal?: AbortSignal): Promise<OperationalHealthResponse> {
  return requestJson<OperationalHealthResponse>('/internal/operations/health', {
    method: 'GET',
    signal: signal ?? null,
  });
}
