import test from 'node:test'
import assert from 'node:assert/strict'
import { categories, products, byId, storeList, quantity, installCatalog } from '../src/stores/services/catalog.js'
import {orderStatus} from '../src/stores/services/account.js'

test('매장 1,360곳은 서로 다른 ST 코드로 조회하고 수량은 새로 조회해도 같다',()=>{
  assert.equal(storeList.length,1360)
  assert.equal(new Set(storeList.map(b=>b.i)).size,1360)
  assert.equal(storeList[0].code,'ST-01')
  for(const {i,code} of storeList){
    assert.ok(code.startsWith('ST-'))
    const n=quantity(96,i)
    assert.ok(Number.isInteger(n) && n>=0 && n<=30)
    assert.equal(quantity(96,i),n)
  }
})

test('목록 위치와 무관하게 상품 ID와 복수 카테고리를 유지한다',()=>{
  assert.equal(products.length,0)
  installCatalog({
    categories:[{id:10,name:'색조',parent:null},{id:11,name:'립',parent:10},{id:12,name:'치크',parent:10}],
    products:[{id:97,category:11,price:8000,list:10000,brand:'A',name:'B'}],
    links:[{id:97,category:11,position:2},{id:97,category:12,position:1}],
  })
  assert.equal(products.length,1)
  assert.equal(byId[97].sale,20)
  assert.deepEqual(byId[97].paths.map(p=>p.sub),categories[0].subs)
  assert.equal(byId[0],undefined)
})

test('주문과 클레임 상태를 구분한다',()=>{
  assert.equal(orderStatus({stage:3}),'배송 완료')
  assert.equal(orderStatus({stage:3,claim:'교환 신청'}),'교환 신청')
  assert.equal(orderStatus({cancelled:true}),'취소 완료')
})

import {orderLabel,shortTitle} from '../src/stores/services/account.js'
import {regionalStores,nearest} from '../src/stores/services/regions.js'

test('주문번호는 한국 시각과 ID를 유지하며 긴 제목은 20자로 자른다',()=>{
  assert.deepEqual(orderLabel({date:'2026-12-21T15:01:02',id:4}),
    {day:'2026.12.22',number:'20261222000102-000004'})
  assert.equal(shortTitle('12345678901234567890가',4),'12345678901234567890... 외 3건')
  assert.equal(shortTitle('크림',1),'크림')
})

test('8개 권역에 모든 매장이 한 번씩만 포함된다',()=>{
  const areas=Object.values(regionalStores)
  assert.equal(areas.length,8)
  assert.equal(areas.flat().length,1360)
  assert.equal(new Set(areas.flat().map(s=>s.i)).size,1360)
  assert.equal(nearest(37.53752,127.07915),1)
  assert.equal(nearest(0,0),null)
})
