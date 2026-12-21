// cartography.js의 z9 기준 좌표를 현재 화면에 보이는 XYZ 타일로 변환한다.
export function visibleTiles({ x, y, k }, width, height, ratio) {
  if (k < 1.5) return []
  const z = Math.min(15, 9 + Math.round(Math.log2(k * ratio)))
  const size = 256 / 2 ** (z - 9)
  const left = 433 * 256
  const top = 196 * 256
  const tiles = []
  for (let i = Math.floor((left - x/k)/size); i < (left + (width-x)/k)/size; i++) {
    for (let j = Math.floor((top - y/k)/size); j < (top + (height-y)/k)/size; j++) {
      if (i*size < left || i*size >= left+2304 || j*size < top || j*size >= top+2816) continue
      tiles.push({ key: [z,i,j].join('/'), x:i*size-left, y:j*size-top, size })
    }
  }
  return tiles
}

export function detailTiles(redraw) {
  const cache = new Map()
  let timer
  function update(view, width, height, ratio) {
    clearTimeout(timer)
    timer = setTimeout(() => {
      const tiles = visibleTiles(view,width,height,ratio)
      const keys = new Set(tiles.map(t => t.key))
      for (const key of cache.keys()) if (!keys.has(key)) cache.delete(key)
      for (const tile of tiles) {
        if (cache.has(tile.key)) continue
        const image = new Image()
        image.onload = () => { if (cache.has(tile.key)) redraw() }
        image.src = 'https://tile.openstreetmap.org/' + tile.key + '.png'
        cache.set(tile.key, { ...tile, image })
      }
    }, 220)
  }
  function draw(ctx, k) {
    if (k < 1.5) return
    let drawn = 0
    ctx.save()
    ctx.filter = 'invert(1) hue-rotate(175deg) saturate(.36) brightness(1.35) contrast(.86)'
    for (const {image,x,y,size} of cache.values()) {
      if (image.complete && image.naturalWidth) {
        ctx.drawImage(image,x,y,size+.4/k,size+.4/k)
        drawn++
      }
    }
    ctx.restore()
    return drawn > 0 && drawn === cache.size
  }
  return { update, draw, dispose() { clearTimeout(timer); cache.clear() } }
}
