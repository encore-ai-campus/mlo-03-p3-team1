import { available, status, type Display } from './layout'
import type { Shopping, Shopper } from './shopping'

function doing({action}:Shopper) {
  switch(action.kind) {
    case 'away': return ''
    case 'entering': return '입장'
    case 'shopping': return action.choice.display.name + ' 이동'
    case 'browsing': return action.choice.display.name + ' 둘러보기'
    case 'picking': return action.choice.item.name + ' 담기'
    case 'toQueue': return '계산대로 이동'
    case 'waiting': return '결제 대기'
    case 'paying': return '결제 중'
    case 'leaving': return action.receiptSeconds===undefined ? '퇴장' : '구매 완료 · 퇴장'
  }
}

const id=(name:string)=>document.getElementById(name)!
const clock=(t:number)=>[Math.floor(t/60),Math.floor(t%60)].map(n=>String(n).padStart(2,'0')).join(':')

export function operations(shop:Shopping,inspect:(display:Display)=>void) {
  const products=shop.displays.flatMap(display=>display.items.map(item=>({display,item})))
  let version=-1
  let speed=1
  let paused=false
  let showAlerts=false
  const stockRows: Array<()=>void>=[]
  id('simulation').hidden=false
  id('speed').onclick=()=>{
    speed=speed===4 ? 1 : speed*2
    id('speed').textContent=speed+'×'
  }
  id('pauseSales').onclick=()=>{
    paused=!paused
    id('simulation').classList.toggle('paused',paused)
    const label=paused ? '고객 시뮬레이션 재개' : '고객 일시정지'
    id('pauseSales').title=label
    id('pauseSales').setAttribute('aria-label',label)
    id('pauseSales').querySelector('use')!.setAttribute('href',paused ? '#play' : '#pause')
    id('live').textContent=paused ? '강남점 일시정지' : '강남점 시뮬레이션'
  }

  function showStock(display:Display) {
    stockRows.length=0
    id('items').replaceChildren()
    stockRows.push(()=>{
      id('sum').textContent=display.items.reduce((total,item)=>total+available(item),0)+'개'
    })
    for(const item of display.items) {
      const row=document.createElement('div')
      row.className='item'
      const info=document.createElement('div')
      const detail=document.createElement('span')
      info.append(item.name,detail)
      const count=document.createElement('b')
      const button=document.createElement('button')
      button.setAttribute('aria-label',item.name+' 1개 보충')
      button.onclick=()=>{shop.restock(item);refresh()}
      stockRows.push(()=>{
        detail.textContent='보유 '+item.count+' · 예약 '+item.reserved
        count.textContent=status(item)+' '+available(item)+'개'
        count.dataset.level=status(item)
        button.textContent=item.count>=30?'완료':'+ 보충'
        button.disabled=item.count>=30
      })
      row.append(info,count,button)
      id('items').append(row)
    }
    for(const update of stockRows)update()
  }

  function refresh(force=false) {
    if(!force && version===shop.version)return
    version=shop.version
    const active=shop.customers.filter(person=>person.action.kind!=='away')
    id('flow').textContent='고객 '+active.length+'명 · 결제 '+shop.sales+'건'
    if(!id('stock').hidden) for(const update of stockRows)update()
    if(id('report').hidden)return
    const alerts=products.filter(({item})=>available(item)<=10)
      .sort((a,b)=>available(a.item)-available(b.item))
    const soldOut=alerts.filter(({item})=>!available(item)).length
    id('metrics').textContent='판매 '+shop.units+'개 · 부족 '+(alerts.length-soldOut)+'종 · 품절 '+soldOut+'종'
    id('alertsTab').textContent='재고 경보 '+alerts.length
    if(showAlerts) {
      const rows=alerts.map(({display,item})=>{
        const button=document.createElement('button')
        const count=document.createElement('b')
        count.dataset.level=status(item)
        count.textContent=status(item)+' '+available(item)+'개'
        button.append(display.code+' · '+item.name,count)
        button.onclick=()=>inspect(display)
        return button
      })
      id('warnings').replaceChildren(...rows)
      if(!rows.length)id('warnings').textContent='부족하거나 품절된 품목이 없습니다.'
    }else{
      id('shoppers').replaceChildren(...active.map(person=>{
        const row=document.createElement('div')
        const label=document.createElement('strong')
        label.textContent='고객 '+person.id
        row.append(label,doing(person))
        return row
      }))
      const events=shop.events.map(event=>{
        const row=document.createElement('div')
        const meta=document.createElement('span')
        meta.textContent=clock(event.time)+' · '+(event.customer ? '고객 '+event.customer : '직원')+' · '+event.kind
        row.append(meta,event.products.join(', '))
        return row
      })
      id('events').replaceChildren(...events)
      if(!events.length)id('events').textContent='아직 재고 변동이 없습니다.'
    }
  }
  function tab(alerts:boolean) {
    showAlerts=alerts
    id('alertsTab').setAttribute('aria-pressed',String(alerts))
    id('historyTab').setAttribute('aria-pressed',String(!alerts))
    id('alerts').hidden=!alerts
    id('history').hidden=alerts
    refresh(true)
  }
  id('alertsTab').onclick=()=>tab(true)
  id('historyTab').onclick=()=>tab(false)

  function tick(dt:number) {
    const seconds=paused ? 0 : dt*speed
    shop.tick(seconds)
    refresh()
    return seconds
  }
  return {tick,tab,showStock}
}
