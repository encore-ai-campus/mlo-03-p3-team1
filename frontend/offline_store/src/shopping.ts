import { available, depth, viewingSpot, type Display, type Product } from './layout'
import { path, type Point } from './navigation/path'

const capacity = 6
const doorIn = { x: .55, z: depth / 2 - .43 }
const doorOut = { x: -.55, z: doorIn.z }
const porchIn = { x: doorIn.x, z: depth / 2 + 1.35 }
const porchOut = { x: doorOut.x, z: porchIn.z }
const payDesk = { x: -4.45, z: 3.03 }
const startOfLine = { x: -1.14, z: 2.57 }
const maxLine = 4

type Choice = { display: Display; item: Product }
type Action =
  | { kind:'away'; seconds:number }
  | { kind:'entering' }
  | { kind:'shopping'; route:Point[]; choice:Choice }
  | { kind:'browsing' | 'picking'; seconds:number; choice:Choice }
  | { kind:'toQueue'; route:Point[] }
  | { kind:'leaving'; route:Point[]; receiptSeconds?:number }
  | { kind:'waiting' }
  | { kind:'paying'; seconds:number }

export type Shopper = Point & {
  id:number
  yaw:number
  speed:number
  pace:number
  cart:Choice[]
  goal:number
  action:Action
}

type Activity = {
  kind: '담기' | '결제' | '보충'
  customer:number | null
  products:string[]
  time:number
}

function turn(shopper:Shopper, angle:number, dt:number) {
  const diff=angle-shopper.yaw
  shopper.yaw+=Math.atan2(Math.sin(diff),Math.cos(diff))*Math.min(1,dt*11)
}

function approach(shopper:Shopper, target:Point, dt:number) {
  const dx=target.x-shopper.x, dz=target.z-shopper.z
  const distance=Math.hypot(dx,dz)
  if(distance<.001) return true
  const step=Math.min(shopper.pace*dt,distance)
  shopper.x+=dx*step/distance
  shopper.z+=dz*step/distance
  turn(shopper,Math.atan2(dx,dz),dt)
  shopper.speed=step/dt
  return distance<=step
}

function travel(shopper:Shopper, route:Point[],dt:number) {
  if(route.length && approach(shopper,route[0],dt)) route.shift()
  return !route.length
}

export class Shopping {
  readonly customers: Shopper[]=[]
  readonly events:Activity[]=[]
  private readonly line:Shopper[]=[]
  private nextId=1
  private nextArrival=0
  time=0
  sales=0
  units=0
  version=0

  constructor(readonly displays: Display[], private readonly random = Math.random, customerCount = capacity) {
    // Open with customers already in the aisles. New arrivals use the front door.
    const opening=['H01','B01','J01','D01']
    for(let i=0;i<customerCount;i++){
      const customer = this.newCustomer((i - opening.length) * 2.7)
      this.customers.push(customer)
      const display=displays.find(d=>d.code===opening[i])
      if(!display) continue
      const item=display.items.find(p=>available(p)>0)
      if(!item) continue
      this.arrive(customer)
      const spot=viewingSpot(display)
      customer.x=spot.x
      customer.z=spot.z
      customer.yaw=spot.yaw+Math.PI
      customer.goal=i===0 ? 1 : 2+i%2
      customer.action={kind:'browsing',seconds:1.4+i*1.15,choice:{display,item}}
    }
  }

  private newCustomer(delay: number): Shopper {
    return { ...porchIn, id: 0, speed: 0, yaw: Math.PI, pace: 1.4, cart: [], goal: 1,
      action: { kind: 'away', seconds: delay } }
  }

  setCustomerCount(count: number) {
    if (count === this.customers.length) return
    if (count < this.customers.length) {
      for (const customer of this.customers.splice(count)) {
        const place = this.line.indexOf(customer)
        if (place !== -1) this.line.splice(place, 1)
        for (const { item } of customer.cart) item.reserved--
      }
    }
    while (this.customers.length < count) this.customers.push(this.newCustomer(0))
    this.version++
  }

  private arrive(customer:Shopper) {
    customer.id=this.nextId++
    customer.pace=1.25+this.random()*.48
    customer.goal=1+Math.floor(this.random()*3)
    customer.x=porchIn.x
    customer.z=porchIn.z
    customer.yaw=Math.PI
  }

  private choose(customer:Shopper) {
    const options=this.displays.filter(display=>
      display.items.some(item=>available(item)>0)
      && !customer.cart.some(line=>line.display===display)
      && !this.customers.some(({action})=>'choice' in action && action.choice.display===display))
    if (customer.cart.length>=customer.goal || !options.length) {
      if(!customer.cart.length) {
        customer.action={kind:'leaving',route:[...path(customer,doorOut),porchOut]}
        return
      }
      customer.action={kind:'toQueue',route:path(customer,startOfLine)}
      return
    }
    const display=options[Math.floor(this.random()*options.length)]
    const items=display.items.filter(item=>available(item)>0)
    const item=items[Math.floor(this.random()*items.length)]
    customer.action={kind:'shopping',choice:{display,item},route:path(customer,viewingSpot(display))}
  }

  private record(kind:Activity['kind'],customer:number|null,products:string[]) {
    this.events.unshift({kind,customer,products,time:this.time})
    if(this.events.length>30) this.events.pop()
    this.version++
  }

  restock(item:Product) {
    if(item.count>=30)return
    item.count++
    this.record('보충',null,[item.name])
  }

  private advance(customer:Shopper,dt:number) {
    const a=customer.action
    customer.speed=0
    switch(a.kind) {
      case 'away':
        a.seconds-=dt
        if(a.seconds<=0 && this.time>=this.nextArrival){
          this.nextArrival=this.time+2.4
          this.arrive(customer)
          customer.action={kind:'entering'}
        }
        break
      case 'entering':
        if(approach(customer,doorIn,dt))this.choose(customer)
        break
      case 'shopping':
        if(travel(customer,a.route,dt)) customer.action={kind:'browsing',choice:a.choice,seconds:1.7+this.random()*2.5}
        break
      case 'browsing': {
        turn(customer,viewingSpot(a.choice.display).yaw+Math.PI,dt)
        if((a.seconds-=dt)>0) break
        if(available(a.choice.item)<=0) {
          this.choose(customer)
          break
        }
        a.choice.item.reserved++
        customer.cart.push(a.choice)
        customer.action={kind:'picking',choice:a.choice,seconds:1.15}
        this.record('담기',customer.id,[a.choice.item.name])
        break
      }
      case 'picking':
        if((a.seconds-=dt)<=0)this.choose(customer)
        break
      case 'toQueue':
        if(travel(customer,a.route,dt) && this.line.length<maxLine) {
          this.line.push(customer)
          customer.action={kind:'waiting'}
        }
        break
      case 'waiting': {
        const place=this.line.indexOf(customer)
        const slot={x:payDesk.x+place*.97,z:payDesk.z}
        if(!approach(customer,slot,dt))break
        turn(customer,-Math.PI/2,dt)
        if(!place) customer.action={kind:'paying',seconds:2.65}
        break
      }
      case 'paying':
        turn(customer,-Math.PI/2,dt)
        if((a.seconds-=dt)>0)break
        // Reserved units already left the available balance when picked.
        for(const {item} of customer.cart) {
          item.count--
          item.reserved--
        }
        this.sales++
        this.units+=customer.cart.length
        this.record('결제',customer.id,customer.cart.map(line=>line.item.name))
        customer.cart.length=0
        this.line.shift()
        customer.action={
          kind:'leaving',
          route:[{x:payDesk.x,z:3.97},{x:-1.53,z:3.97},doorOut,porchOut],
          receiptSeconds:1.4,
        }
        break
      case 'leaving':
        if(a.receiptSeconds!==undefined)a.receiptSeconds=Math.max(0,a.receiptSeconds-dt)
        if(travel(customer,a.route,dt)) customer.action={kind:'away',seconds:1.5+this.random()*2.5}
        break
    }
  }

  tick(seconds:number) {
    while(seconds>0) {
      const dt=Math.min(.05,seconds)
      seconds-=dt
      this.time+=dt
      for (const customer of this.customers) {
        const before=customer.action
        this.advance(customer,dt)
        if(before!==customer.action) this.version++
      }
    }
  }
}
