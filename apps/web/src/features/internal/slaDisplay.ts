import type { SlaClockStatus } from '@/lib/apiClient';

export function formatDurationSeconds(
  seconds: number | null | undefined,
  status?: SlaClockStatus,
  isPaused?: boolean,
): string {
  if (status === 'met') {
    return 'Completed';
  }
  if (typeof seconds !== 'number' || !Number.isFinite(seconds)) {
    if (status === 'paused' || isPaused) {
      return 'Paused';
    }
    if (status === 'breached') {
      return 'Breached (overdue)';
    }
    return seconds === null && status === undefined ? 'Completed' : 'Remaining time unavailable';
  }
  const abs = Math.abs(seconds);
  const hours = Math.floor(abs / 3600);
  const mins = Math.floor((abs % 3600) / 60);
  const formatted = hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  if (seconds < 0) {
    return `Overdue by ${formatted}`;
  }
  if (status === 'paused' || isPaused) {
    return `Paused (${formatted} remaining)`;
  }
  return `${formatted} remaining`;
}
