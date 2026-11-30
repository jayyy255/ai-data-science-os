import { Moon, Sun } from 'lucide-react';
import { useThemeStore } from '../store/useThemeStore';

export default function ThemeToggle() {
  const { theme, toggleTheme } = useThemeStore();
  const label = `Switch to ${theme === 'light' ? 'dark' : 'light'} mode`;
  const Icon = theme === 'light' ? Moon : Sun;
  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className="theme-toggle inline-flex items-center justify-center w-9 h-9 rounded-full border border-[var(--border-hover)] text-[var(--ink)] hover:bg-[var(--surface-subtle)] transition-colors cursor-pointer"
    >
      <Icon className="h-4 w-4" />
    </button>
  );
}
