export function liveStages(stageIds, rows, active, manifestReady) {
  const received = new Map(rows.map(row => [row.id, row]));
  const ids = stageIds.filter(id => (id !== 'card' || received.has(id) || !rows.length) &&
    (active || received.has(id)));
  if (typeof manifestReady === 'boolean') {
    ids.unshift('prepare');
    if (manifestReady) received.set('prepare', {id:'prepare'});
  }
  return {ids, received, next: active ? ids.find(id => !received.has(id)) : null};
}
