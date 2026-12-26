import type { CardVariable, QuickAction, RawQuickAction } from "./types";

const VAR_TOKEN_RE = /\{\{\s*([^{}]+?)\s*\}\}/g;

export function resolveTemplate(template: string, variables: CardVariable[]): string {
  if (!template) return "";
  const exactMap = new Map<string, string>();
  const lowerMap = new Map<string, string>();
  for (const item of variables || []) {
    if (!item || !item.name) continue;
    const val = String(item.value || "");
    exactMap.set(item.name, val);
    const lower = item.name.toLowerCase();
    if (!lowerMap.has(lower)) {
      lowerMap.set(lower, val);
    }
  }
  return String(template)
    .replace(VAR_TOKEN_RE, (_match, rawKey: string) => {
      const key = String(rawKey || "").trim();
      if (exactMap.has(key)) return exactMap.get(key) ?? "";
      const lower = key.toLowerCase();
      if (lowerMap.has(lower)) return lowerMap.get(lower) ?? "";
      return "";
    })
    .trim();
}

export function hasTemplateVars(text: string): boolean {
  return /\{\{[^{}]+\}\}/.test(text);
}

export function normalizeQuickActions(list?: RawQuickAction[]): QuickAction[] {
  if (!Array.isArray(list)) return [];
  const result: QuickAction[] = [];
  for (const item of list) {
    if (typeof item === "string") {
      const cleaned = item.trim();
      if (cleaned) result.push({ label: cleaned, prompt: cleaned });
      continue;
    }
    if (item && typeof item === "object") {
      const label = String(item.label || item.name || "").trim();
      const prompt = String(item.prompt || item.content || "").trim();
      if (!label && !prompt) continue;
      result.push({ label: label || prompt.slice(0, 24), prompt: prompt || label });
    }
  }
  return result;
}

export interface SlashTriggerHit {
  start: number;
  end: number;
  query: string;
}

export function detectSlashTrigger(value: string, selectionStart: number | null): SlashTriggerHit | null {
  const pos = selectionStart ?? value.length;
  const before = value.slice(0, pos);
  const match = before.match(/\/([^\s/{}]*)$/);
  if (!match) return null;
  const slashIndex = pos - match[0].length;
  if (slashIndex > 0) {
    const prevChar = before[slashIndex - 1];
    if (prevChar === ":" || prevChar === "/") return null;
  }
  return {
    start: slashIndex,
    end: pos,
    query: match[1] || "",
  };
}

export function getEffectiveVariables(
  cardVariables: CardVariable[],
  noteTypeFields: Record<string, string[]>,
  activeNoteType: string,
): CardVariable[] {
  if (cardVariables.length > 0) return cardVariables;
  const fields = noteTypeFields[activeNoteType || "Basic"] || ["Front", "Back"];
  const entries: CardVariable[] = fields.map((name) => ({
    name,
    token: `{{${name}}}`,
    kind: "field",
    value: "",
    preview: "",
    hasValue: false,
  }));
  for (const name of ["FrontSide", "BackSide", "Deck", "Tags", "NoteType"]) {
    entries.push({
      name,
      token: `{{${name}}}`,
      kind: "builtin",
      value: "",
      preview: "",
      hasValue: false,
    });
  }
  return entries;
}
