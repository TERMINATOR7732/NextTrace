import { appEnv } from './env';

export interface HealthPayload {
  status: 'ok';
  service: string;
}

export interface ReadinessPayload {
  status: 'ready' | 'not_ready';
  service: string;
  dependencies: {
    database: {
      status: 'ok' | 'not_configured' | 'unavailable';
    };
  };
}

export interface ApiProbeResult<T> {
  ok: boolean;
  httpStatus: number | null;
  correlationId: string | null;
  data: T | null;
  errorMessage: string | null;
}

async function probeEndpoint<T>(path: string, signal?: AbortSignal): Promise<ApiProbeResult<T>> {
  const url = `${appEnv.apiBaseUrl}${appEnv.apiV1Prefix}${path}`;
  try {
    const requestInit: RequestInit = {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
    };
    if (signal !== undefined) {
      requestInit.signal = signal;
    }

    const response = await fetch(url, requestInit);

    const correlationId = response.headers.get('X-Correlation-ID');
    const contentType = response.headers.get('content-type') ?? '';
    const isJson = contentType.includes('application/json');
    const payload = isJson ? ((await response.json()) as T) : null;

    return {
      ok: response.ok,
      httpStatus: response.status,
      correlationId,
      data: payload,
      errorMessage: response.ok ? null : `HTTP ${response.status}`,
    };
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    return {
      ok: false,
      httpStatus: null,
      correlationId: null,
      data: null,
      errorMessage: 'API endpoint unreachable from browser',
    };
  }
}

export function fetchHealth(signal?: AbortSignal): Promise<ApiProbeResult<HealthPayload>> {
  return probeEndpoint<HealthPayload>('/health', signal);
}

export function fetchReadiness(signal?: AbortSignal): Promise<ApiProbeResult<ReadinessPayload>> {
  return probeEndpoint<ReadinessPayload>('/ready', signal);
}
