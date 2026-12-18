import test from 'node:test'
import assert from 'node:assert/strict'
import { categories, products, stores } from '../src/stores/services/catalog.js'

test('각 카테고리에서 인기 상품 6개를 표시할 수 있다', () => {
  assert.equal(categories.length, 11)
  categories.forEach((category, group) => {
    const items = products.filter(item => item.group === group)
    assert.ok(items.length >= 6, category.name)
    assert.ok(items.every(item => category.subs.includes(item.sub)))
  })
})

test('상품 번호와 매장별 재고 및 판매가가 유효하다', () => {
  products.forEach((item, index) => {
    assert.equal(item.id, index)
    assert.equal(item.stock.length, stores.length)
    assert.ok(item.stock.every(n => Number.isInteger(n) && n >= 0))
    assert.ok(item.price > 0 && item.price <= item.list)
  })
})
