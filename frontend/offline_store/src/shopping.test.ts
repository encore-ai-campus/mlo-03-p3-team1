import { expect, test } from 'vitest'
import { available, depth, displays, distanceTo, obstacles, status } from './layout'
import { Shopping } from './shopping'

function sample() {
  const layout = structuredClone(displays)
  const shop = new Shopping(layout, () => .42)
  const sunscreen = layout.find(d => d.code === 'H01')!.items[0]
  return {shop, sunscreen, items:layout.flatMap(d=>d.items)}
}

test('the last sunscreen is reserved, charged once at checkout, then the buyer leaves',()=>{
  const {shop,sunscreen}=sample()
  const buyer = shop.customers[0]
  expect(status(sunscreen)).toBe('부족')
  shop.tick(1.6)
  expect(buyer.action.kind).toBe('picking')
  expect(sunscreen).toMatchObject({count:1,reserved:1})
  expect(status(sunscreen)).toBe('품절')
  expect(shop.sales).toBe(0)
  for(let t=0;t<150 && buyer.action.kind!=='paying';t++)shop.tick(.1)
  expect(buyer.action.kind).toBe('paying')
  expect(buyer.x).toBeCloseTo(-4.45)
  shop.tick(2.8)
  expect(buyer.action.kind).toBe('leaving')
  expect(shop.sales).toBe(1)
  expect(shop.units).toBe(1)
  expect(sunscreen).toMatchObject({count:0,reserved:0})
  expect(available(sunscreen)).toBe(0)
  expect(shop.events.filter(e=>e.customer===1).map(e=>e.kind)).toEqual(['결제','담기'])
  shop.tick(10)
  expect(buyer.id).toBeGreaterThan(1)
})

test.each([[0,'품절'],[1,'부족'],[10,'부족'],[11,'정상']] as const)('threshold based on %i available units', (qty,expected)=>{
  expect(status({name:'테스트',count:qty+2,reserved:2})).toBe(expected)
})

test('restocking during a reservation never releases it or exceeds the display limit',()=>{
  const {shop,sunscreen}=sample()
  shop.tick(1.6)
  shop.restock(sunscreen)
  expect(sunscreen.reserved).toBe(1)
  expect(available(sunscreen)).toBe(1)
  for(let i=0;i<40;i++) shop.restock(sunscreen)
  expect(sunscreen.count).toBe(30)
  expect(available(sunscreen)).toBe(29)
  const before=JSON.stringify(shop)
  shop.tick(0)
  expect(JSON.stringify(shop)).toBe(before)
})

test('all customers stay in aisles and the store balances after repeated visits',()=>{
  const {shop,items}=sample()
  const original=items.reduce((n,p)=>n+p.count,0)
  let clearance=Infinity
  let maxPaying=0
  for(let i=0;i<1800;i++){
    shop.tick(.1)
    maxPaying=Math.max(maxPaying,shop.customers.filter(c=>c.action.kind==='paying').length)
    for(const c of shop.customers) {
      for(const box of obstacles)clearance=Math.min(clearance,distanceTo(c,box))
    }
  }
  expect(clearance).toBeGreaterThanOrEqual(.33-1e-8)
  expect(maxPaying).toBe(1)
  expect(shop.sales).toBeGreaterThan(10)
  expect(items.reduce((n,p)=>n+p.count,0)+shop.units).toBe(original)
  const carts=shop.customers.flatMap(c=>c.cart)
  for(const item of items){
    expect(available(item)).toBeGreaterThanOrEqual(0)
    expect(item.reserved).toBe(carts.filter(c=>c.item===item).length)
  }
})

test('out of stock items stay unavailable, then a restock can sell exactly once',()=>{
  const layout=structuredClone(displays)
  for(const d of layout)for(const p of d.items)p.count=0
  const shop=new Shopping(layout,()=>.3)
  const customer=shop.customers[0]
  const door=depth/2
  shop.tick(.1)
  expect(customer.action.kind).toBe('entering')
  expect(customer.z).toBeGreaterThan(door)
  shop.tick(1.15)
  expect(customer.action.kind).toBe('entering')
  expect(customer.z).toBeLessThan(door)
  for(let i=0;i<40 && !(customer.action.kind==='leaving' && customer.z>door);i++)shop.tick(.1)
  expect(customer.action).toMatchObject({kind:'leaving'})
  expect(customer.z).toBeGreaterThan(door)
  expect(customer.cart).toHaveLength(0)
  shop.tick(30)
  expect(shop.sales).toBe(0)
  shop.restock(layout[1].items[2])
  shop.tick(90)
  expect(shop.sales).toBe(1)
  expect(shop.units).toBe(1)
  expect(layout[1].items[2]).toMatchObject({count:0,reserved:0})
})


test('live customer count releases removed baskets without selling and new customers can enter', () => {
  const { shop, sunscreen, items } = sample()
  shop.tick(1.6)
  expect(sunscreen.reserved).toBe(1)
  shop.setCustomerCount(0)
  expect(shop.customers).toHaveLength(0)
  expect(sunscreen).toMatchObject({ count: 1, reserved: 0 })
  expect(items.every(item => item.reserved === 0)).toBe(true)
  shop.tick(5)
  expect(shop.sales).toBe(0)
  shop.setCustomerCount(20)
  expect(shop.customers).toHaveLength(20)
  shop.tick(3)
  expect(shop.customers.some(customer => customer.action.kind === 'entering')).toBe(true)
})
