const rawApiBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000';

export const appEnv = {
  apiBaseUrl: rawApiBaseUrl.replace(/\/+$/, ''),
  apiV1Prefix: '/api/v1',
  milestone: 'M00',
  mode: import.meta.env.MODE,
} as const;
