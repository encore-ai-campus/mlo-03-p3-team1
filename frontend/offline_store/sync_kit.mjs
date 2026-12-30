import { copyFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = dirname(fileURLToPath(import.meta.url))

function stage(source, target) {
  const destination = resolve(root, target)
  mkdirSync(dirname(destination), { recursive: true })
  copyFileSync(resolve(root, source), destination)
}

for (const file of [
  'game/kit/builder.ts',
  'game/kit/palette.ts',
  'game/kit/people.ts',
  'game/kit/custom.ts',
  'game/kit/kitAssets.ts',
  'game/world/geometry.ts',
  'game/world/layoutData.ts',
  'domain/types.ts',
  'data/warehouse-layout.json',
])
  stage('../warehouse/src/' + file, '.kit/src/' + file)

const assets = {
  people: ['merchA', 'merchB', 'driver'],
  props: ['carton', 'cartonWhite', 'cartonOpen', 'binGreen', 'lampWall'],
  signs: ['signExit'],
}
for (const [category, ids] of Object.entries(assets)) {
  for (const id of ids) {
    const path = `${category}/${id}.glb`
    stage(`../warehouse/public/kit/${path}`, `.kit/models/${path}`)
  }
}
assets.store = ['terminal', 'card_reader', 'shelf_module', 'storefront']
for (const id of assets.store) {
  stage(`models/${id}.glb`, `.kit/models/store/${id}.glb`)
}
writeFileSync(resolve(root, '.kit/src/game/kit/kit-assets.json'), JSON.stringify({ assets }))
