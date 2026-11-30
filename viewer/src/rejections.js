/** Candidate rejections that search loops used to drop silently.
 * Behaviour is unchanged: a rejected candidate is still skipped. Only the
 * reason is counted, so a real code error no longer looks like "no layout". */
const counts = new Map();
export function noteRejection(stage, error) {
  const message = String(error?.message ?? error);
  const kind = message.startsWith('Invalid home data:') ? 'validation' : 'unexpected';
  const key = stage + '\u0000' + kind + '\u0000' + message.replace(/-?\d+(\.\d+)?/g, '#').slice(0, 160);
  counts.set(key, (counts.get(key) || 0) + 1);
}
export function rejectionSummary() {
  return [...counts].map(([key, count]) => { const [stage, kind, message] = key.split('\u0000'); return {stage, kind, message, count}; })
    .sort((a, b) => b.count - a.count || a.stage.localeCompare(b.stage));
}
export function resetRejections() { counts.clear(); }
