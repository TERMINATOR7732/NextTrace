const rawApiBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';

export const appEnv = {
  apiBaseUrl: rawApiBaseUrl.replace(/\/+$/, ''),
  apiV1Prefix: '/api/v1',
  milestone: 'M02',
  mode: import.meta.env.MODE,
} as const;
