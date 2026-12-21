import network from '../../admin/network/network.json' with {type:'json'}

export const stations = Object.fromEntries(network.places
  .filter(([,code])=>code.startsWith('ST-'))
  .map(([,code,name,lon,lat])=>[Number(code.slice(3)), [name,lat,lon]]))
export const stores = Object.fromEntries(Object.entries(stations).map(([id,[name]])=>[id,name]))
export const storeList = Object.entries(stores).map(([id,name])=>({i:Number(id),name,code:'ST-'+id.padStart(2,'0')}))
export function quantity(productId, storeId) {
  // 상품과 매장 코드로 고정된 모의 수량을 계산한다. 실제 재고 원장은 변경하지 않는다.
  const seed = Math.imul(productId, 2654435761) ^ Math.imul(storeId, 1597334677)
  return ((seed ^ (seed >>> 16)) >>> 0) % 31
}
export const campaigns = [
  ['pink','엄니도영 PICK','뷰티 베스트전','오늘의 세일','할인 중인 상품을 한눈에','세일'],
  ['water','SKIN CARE','피부에 차오르는','깊은 수분감','나에게 맞는 보습 아이템 찾기','보습'],
  ['gloss','MAKE UP','입술 위에 더하는','맑은 빛','촉촉하게 빛나는 립 컬러','립'],
]
export const products = []
export const categories = []
export const byId = Object.create(null)
const normalize = s => s.toLowerCase().replaceAll(' ', '')

export function installCatalog(data) {
  const groups = data.categories.filter(c => c.parent == null)
  const children = new Map()
  groups.forEach((g, group) => {
    g.subs = data.categories.filter(c => c.parent === g.id).map(c => {
      children.set(c.id, {group, sub:c.name})
      return c.name
    })
  })
  const links = new Map()
  for (const {id,category,position} of data.links) {
    if (!links.has(id)) links.set(id, new Map())
    links.get(id).set(category, position)
  }
  const items = data.products.map(p => {
    const primary = children.get(p.category)
    if (!primary) throw Error('상품 분류를 확인해 주세요.')
    const positions = links.get(p.id) || new Map()
    if (!positions.has(p.category)) positions.set(p.category, 99999)
    const paths = [...positions].filter(([id])=>children.has(id))
      .map(([id,rank])=>({...children.get(id),rank}))
    let backgroundImage = 'none'
    if (p.image && /^https:\/\/image\.oliveyoung\.co\.kr\//.test(p.image))
      backgroundImage = 'url("' + encodeURI(p.image) + '")'
    return {...p, ...primary, paths,
      sale: p.list ? Math.max(0, Math.round(100*(1-p.price/p.list))) : 0,
      photo:{backgroundImage,backgroundSize:'contain',backgroundPosition:'center',backgroundRepeat:'no-repeat'},
      keywords:normalize([p.brand,p.name,...paths.flatMap(c=>[groups[c.group].name,c.sub])].join(' '))}
  })
  if (!items.length) throw Error('등록된 상품이 없습니다.')
  categories.splice(0,categories.length,...groups)
  products.splice(0,products.length,...items)
  for (const id in byId) delete byId[id]
  for (const p of items) byId[p.id]=p
}
