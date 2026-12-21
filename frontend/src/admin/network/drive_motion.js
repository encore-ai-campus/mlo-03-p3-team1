// Great-circle segment lengths for the simulated route (metres).
export function routeLength(path) {
  const radians = Math.PI/180
  let length = 0
  for (let i=1; i<path.length; i++) {
    const [x,y] = path[i-1]
    const [lon,lat] = path[i]
    const a = Math.sin((lat-y)*radians/2)**2 +
      Math.cos(lat*radians)*Math.cos(y*radians)*Math.sin((lon-x)*radians/2)**2
    length += 12742000*Math.asin(Math.sqrt(a))
  }
  return length
}

export function travel(distance, length, seconds) {
  const kph = 44 + 5*Math.sin(distance/93) + 2*Math.sin(distance/32)
  const next = Math.min(length, distance + kph*seconds/3.6)
  return {distance:next, kph:next===length ? 0 : Math.round(kph)}
}

// Local map coordinates have +Y pointing south. Positive is a right bend.
export function roadTurn([ax,ay], [bx,by], [cx,cy]) {
  const ux=bx-ax, uy=by-ay, vx=cx-bx, vy=cy-by
  if (!Math.hypot(ux,uy) || !Math.hypot(vx,vy)) return 0
  const angle = Math.atan2(ux*vy-uy*vx, ux*vx+uy*vy)
  return Math.tanh(angle*2)*.005
}

// 모의 주행의 기준 속도 44 km/h와 예정 도착 시각을 비교한다.
export function arrivalPlan(metres, now, scheduled) {
  const eta = now + Math.max(0, metres) * 3600 / 44
  const delay = Math.max(0, Math.floor((eta - scheduled) / 60000))
  return { eta, delay }
}
