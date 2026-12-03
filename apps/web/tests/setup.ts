import '@testing-library/jest-dom';

// Node 22's global Request (undici) rejects jsdom's AbortSignal during React Router navigations.
const OriginalRequest = globalThis.Request;
globalThis.Request = class PatchedRequest extends OriginalRequest {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    if (init?.signal) {
      const { signal: _signal, ...rest } = init;
      void _signal;
      super(input, rest);
      return;
    }
    super(input, init);
  }
};
