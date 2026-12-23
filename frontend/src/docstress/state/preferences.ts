/** Theme and motion preferences, kept in this browser (localStorage). */
import { useCallback, useEffect, useState } from "react";

export type ThemeChoice = "dark" | "light" | "system";
export type MotionChoice = "system" | "reduce";

function read<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const value = window.localStorage.getItem(key);
    return allowed.includes(value as T) ? (value as T) : fallback;
  } catch {
    return fallback;
  }
}

function write(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // storage may be disabled; the choice still applies to this page
  }
}

function systemDark(): boolean {
  return typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)").matches : true;
}

export function resolvedTheme(choice: ThemeChoice): "dark" | "light" {
  return choice === "system" ? (systemDark() ? "dark" : "light") : choice;
}

export function applyTheme(choice: ThemeChoice) {
  document.documentElement.dataset.theme = resolvedTheme(choice);
}

export function applyMotion(choice: MotionChoice) {
  document.documentElement.dataset.motion = choice;
}

/** Dark is the default. */
export function usePreferences() {
  const [theme, setThemeState] = useState<ThemeChoice>(() => read("docstress.theme", ["dark", "light", "system"], "dark"));
  const [motion, setMotionState] = useState<MotionChoice>(() => read("docstress.motion", ["system", "reduce"], "system"));

  useEffect(() => {
    applyTheme(theme);
    if (theme !== "system" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => applyTheme("system");
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, [theme]);

  useEffect(() => applyMotion(motion), [motion]);

  const setTheme = useCallback((value: ThemeChoice) => {
    write("docstress.theme", value);
    setThemeState(value);
  }, []);
  const setMotion = useCallback((value: MotionChoice) => {
    write("docstress.motion", value);
    setMotionState(value);
  }, []);
  return { theme, setTheme, motion, setMotion, resolved: resolvedTheme(theme) };
}

export function readFlag(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}

export function writeFlag(key: string, value: boolean) {
  write(key, value ? "1" : "0");
}
