import type { SourceRef } from "../types/api";

export interface GroupedCitation {
  key: string;
  page: number;
  paragraph_id: string;
  excerpts: string[];
}

/**
 * Group source references by (page, paragraph_id) because a long textbook
 * paragraph can be split into multiple matched chunks with different `text`.
 */
export function groupCitations(sources: SourceRef[]): GroupedCitation[] {
  const map = new Map<string, GroupedCitation>();

  for (const src of sources) {
    const key = `${src.page}:${src.paragraph_id}`;
    let group = map.get(key);
    if (!group) {
      group = {
        key,
        page: src.page,
        paragraph_id: src.paragraph_id,
        excerpts: [],
      };
      map.set(key, group);
    }
    const text = src.text?.trim();
    if (text && !group.excerpts.includes(text)) {
      group.excerpts.push(text);
    }
  }

  return Array.from(map.values()).sort((a, b) => {
    if (a.page !== b.page) return a.page - b.page;
    return a.paragraph_id.localeCompare(b.paragraph_id, undefined, { numeric: true });
  });
}
