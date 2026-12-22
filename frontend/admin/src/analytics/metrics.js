export function summarize(rows) {
  const sum = key => rows.reduce((total, row) => total + row[key], 0)
  const ratio = (value, base, scale = 1) =>
    sum(base) ? Math.round(sum(value) * scale * 10 / sum(base)) / 10 : null
  const demand = rows[0].demand.map((_, day) =>
    rows.reduce((total, row) => total + row.demand[day], 0))
  return {
    productivity: ratio('outbound', 'hours'),
    delayRate: ratio('delayed', 'deliveries', 100),
    fillRate: ratio('fulfilled', 'requested', 100),
    demand,
    forecast: Math.round(demand.slice(-3).reduce((a,b) => a+b) / 3),
  }
}
