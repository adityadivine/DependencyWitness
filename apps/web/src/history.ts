import { categories, type ManifestSnapshot } from './github';
export interface DependencyChange {
  kind: 'added' | 'removed' | 'range_changed' | 'category_changed';
  before: string | null;
  after: string | null;
  category: string;
  fromSha: string;
  toSha: string;
}
export function compareSnapshots(
  older: ManifestSnapshot,
  newer: ManifestSnapshot,
  name: string,
): DependencyChange[] {
  if (
    older.path !== newer.path ||
    older.repository.toLowerCase() !== newer.repository.toLowerCase()
  )
    throw new Error('Cannot compare different manifest paths.');

  const changes: DependencyChange[] = [];
  const removed: string[] = [],
    added: string[] = [];
  const emit = (
    kind: DependencyChange['kind'],
    category: string,
    before: string | null,
    after: string | null,
  ) =>
    changes.push({
      kind,
      category,
      before,
      after,
      fromSha: older.sha,
      toSha: newer.sha,
    });
  for (const category of categories) {
    const key = category + ':' + name;
    const before = older.declarations[key],
      after = newer.declarations[key];
    if (before === undefined && after !== undefined) added.push(category);
    else if (before !== undefined && after === undefined)
      removed.push(category);
    else if (before !== undefined && after !== undefined && before !== after)
      emit('range_changed', category, before, after);
  }
  if (removed.length === 1 && added.length === 1) {
    const from = removed[0]!,
      to = added[0]!;
    emit(
      'category_changed',
      from + ' → ' + to,
      older.declarations[from + ':' + name]!,
      newer.declarations[to + ':' + name]!,
    );
  } else {
    for (const c of removed)
      emit('removed', c, older.declarations[c + ':' + name]!, null);
    for (const c of added)
      emit('added', c, null, newer.declarations[c + ':' + name]!);
  }
  return changes;
}
