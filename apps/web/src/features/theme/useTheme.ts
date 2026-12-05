import { useContext } from 'react';

import { ThemeContext, type ThemeContextValue } from './themeContextValue';

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    return {
      theme: 'light',
      setTheme: () => undefined,
      toggleTheme: () => undefined,
    };
  }
  return ctx;
}
