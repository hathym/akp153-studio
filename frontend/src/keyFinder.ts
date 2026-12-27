import type { ActionTypeMeta, DeckProfile, DeckPage } from './types/studio';
import type { SlotTarget } from './api/studioApi';

export const filters = ['All keys', 'Shortcuts', 'Long press', 'Two-state', 'Folders'] as const;
export type Filter = typeof filters[number];
export interface KeyResult {
  target: SlotTarget;
  key: number;
  title: string;
  path: string;
  actions: string;
  shortcut: string;
  features: Filter[];
  search: string;
}

export function indexKeys(profiles: DeckProfile[], actions: ActionTypeMeta[]) {
  const labels = new Map(actions.map(a => [a.id, a.label]));
  const results: KeyResult[] = [];
  for (const profile of profiles) for (const page of profile.pages) {
    const visit = (slots: DeckPage['slots'], folders: number[], names: string[]) => {
      for (const [id, slot] of Object.entries(slots || {})) {
        if (!slot) continue;
        const key = Number(id);
        const folder = slot.action?.type === 'folder';
        const title = slot.style?.title || (folder && slot.folder_name) || slot.style?.subtitle || 'Untitled';
        const types = [...new Set([slot.action?.type, slot.toggle_enabled && slot.action_on?.type,
          slot.long_press_enabled && slot.action_long?.type].filter((t): t is string => !!t))];
        const actions = types.map(t => labels.get(t) || t.replaceAll('_', ' ')).join(' / ');
        const features: Filter[] = [];
        if (slot.shortcut) features.push('Shortcuts');
        if (slot.long_press_enabled) features.push('Long press');
        if (slot.toggle_enabled) features.push('Two-state');
        if (folder) features.push('Folders');
        const path = names.join(' / ');
        // Only index display metadata. Never stringify scripts, URLs or action parameters.
        const search = [path, title, slot.style?.subtitle, folder && slot.folder_name,
          slot.toggle_enabled && slot.style_on?.title, slot.toggle_enabled && slot.style_on?.subtitle,
          slot.shortcut, actions, ...types, ...features].filter(Boolean).join(' ').toLowerCase();
        results.push({ target: { profile: profile.id, page: page.id, folders }, key, title,
          path, actions, shortcut: slot.shortcut || '', features, search });
        if (folder && slot.folder_slots) {
          visit(slot.folder_slots, [...folders, key], [...names, slot.folder_name || title]);
        }
      }
    };
    visit(page.slots, [], [profile.name, page.name]);
  }
  return results;
}

export function findKeys(index: KeyResult[], query: string, filter: Filter, profile?: string) {
  const terms = query.toLowerCase().trim().split(/\s+/);
  return index.filter(r => (!profile || r.target.profile === profile) &&
    (filter === 'All keys' || r.features.includes(filter)) &&
    terms.every(t => r.search.includes(t)));
}
