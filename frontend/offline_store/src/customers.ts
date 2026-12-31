import * as T from 'three'
import { C } from '../.kit/src/game/kit/palette'
import { createActor } from './actor'
import { paint, shadow } from './art'
import { depth, obstacles, width } from './layout'
import { move } from './motion'
import type { Shopper } from './shopping'
import type { Visitor } from './visitors'

// Hair, jacket, accent, trousers. The lime vest stays exclusive to store staff.
const outfits = [
  [0x432e35,0xf78293,0xffb9a1,0x37415b],
  [0x292836,0x5685d6,0xbee0fe,0x413c51],
  [0xe89949,0x8274c3,0xafa5f4,0x3c4056],
  [0x4a3630,0x26a89b,0xb5f1cf,0x273248],
  [0x251f36,0xffb433,0xffdd79,0x614347],
  [0x784327,0xdd6551,0xf9be93,0x36586b],
]

function badge(text:string, color:string) {
  const canvas=document.createElement('canvas')
  canvas.width=256
  canvas.height=96
  const ctx=canvas.getContext('2d')!
  ctx.fillStyle='#1f2e29'
  ctx.beginPath()
  ctx.roundRect(5,4,246,87,38)
  ctx.fill()
  ctx.fillStyle=color
  ctx.textAlign='center'
  ctx.textBaseline='middle'
  ctx.font='bold 49px "Malgun Gothic", sans-serif'
  ctx.fillText(text,128,46)
  const map=new T.CanvasTexture(canvas)
  map.colorSpace=T.SRGBColorSpace
  return new T.SpriteMaterial({ map, depthTest:false, depthWrite:false })
}

function createCustomer(scene:T.Object3D,index:number,scale:number) {
  const [hair,top,trim,pants]=outfits[index % outfits.length]
  const actor=createActor(index%2 ? 'driver' : 'merchB',[
    [C.hair,hair],[C.brown,pants],[C.blue,pants],[C.vest,top],[0xf2f5ee,top],[C.teal,trim],
    [C.red,top],[0xf0a08c,trim],[0xc07a41,hair],[0xf0d9a0,trim],
  ])
  const {root,hands}=actor
  root.scale.multiplyScalar(.89+(index%3)*.037)
  root.scale.x /= scale
  root.scale.z /= scale
  const basket=new T.Group()
  const goods=new T.Group()
  const bag=new T.Group()
  paint(basket,k=>{
    k.box(.345,.034,.31,C.dark,0,-.16,0)
    for(const s of [-1,1]) {
      k.box(.36,.035,.025,C.dark,0,.012,s*.15)
      k.box(.025,.035,.31,C.dark,s*.167,.012,0)
      k.box(.018,.18,.018,C.black,s*.16,.09,0)
      for(let i=-3;i<=3;i++){
        k.box(.024,.163,.024,0xacce3c,i*.052,-.075,s*.145)
        k.box(.024,.163,.024,0xacce3c,s*.16,-.075,i*.044)
      }
    }
    k.box(.334,.024,.024,C.black,0,.17,0)
  })
  paint(goods,k=>{
    k.box(.115,.23,.14,trim,-.071,-.023,0)
    k.cyl(.061,.061,.175,8,C.pink,.068,-.04,0)
    k.cyl(.046,.046,.042,8,C.white,.068,.066,0)
  })
  basket.add(goods)
  paint(bag,k=>{
    k.box(.32,.347,.165,0xc2e53c,0,-.046,0)
    k.box(.33,.038,.172,C.white,0,.11,0)
    for(const x of [-.088,.088])k.box(.018,.098,.015,C.dark,x,.165,0)
    k.box(.19,.018,.015,C.dark,0,.213,0)
    for(const s of [-1,1]) {
      k.cyl(.073,.073,.008,12,C.white,0,-.053,s*.084,Math.PI/2)
      k.cyl(.032,.032,.008,10,C.orange,.017,-.035,s*.09,Math.PI/2)
    }
  })
  hands[1].add(basket,bag)
  basket.position.set(.077,-.156,0)
  bag.position.set(.085,-.205,0)
  const foot=shadow(scene,0,0,.77,.77,.35,true)
  root.traverse(part=>{part.castShadow=false})
  scene.add(root)
  return {root,foot,basket,goods,bag,animate:actor.animate}
}

export function createCrowd(scene:T.Object3D, people:readonly (Shopper | Visitor)[], scale:number) {
  const picking=badge('담기 +1','#daff77')
  const paying=badge('결제 중','#ffda7a')
  const paid=badge('결제 완료','#a2f8db')
  const actors: (ReturnType<typeof createCustomer> & { label: T.Sprite })[] = []
  function addActor(i: number) {
    const label=new T.Sprite(picking)
    label.scale.set(1.37,.51,1)
    label.renderOrder=10
    scene.add(label)
    actors.push({ ...createCustomer(scene, i, scale), label })
  }

  function sync(dt:number,player:T.Vector3) {
    while (actors.length < people.length) addActor(actors.length)
    for (let i = people.length; i < actors.length; i++) {
      actors[i].root.visible = actors[i].foot.visible = actors[i].label.visible = false
    }
    const visible = people.filter(customer => !('action' in customer) || customer.action.kind !== 'away')
    const neighbors = [...visible, player]
    for(const [i,customer] of people.entries()){
      const {root,foot,animate,basket,goods,bag,label}=actors[i]
      const {x,z}=customer
      const action = 'action' in customer ? customer.action : undefined
      root.visible=foot.visible=action?.kind!=='away'
      label.visible=false
      if(!root.visible) continue
      root.rotation.y=customer.yaw
      root.position.set(x,0,z)
      // Keep the route stable while customers step aside for people passing them.
      // Door lanes already separate entry and exit. Indoor collision bounds stop at the facade.
      const nearby = Math.abs(x)<1.1 && z>depth/2-.8 ? [] : neighbors
      for(const other of nearby){
        if(other===customer)continue
        const dx=x-other.x,dz=z-other.z
        const gap=Math.hypot(dx,dz)
        if(gap<.78) {
          const push=(.78-gap)*(other===player ? .97 : .5)
          const angle=gap>.01 ? Math.atan2(dx,dz) : i*Math.PI/3
          move(root.position,Math.sin(angle)*push,Math.cos(angle)*push,obstacles,width,depth)
        }
      }
      const receiptSeconds=action?.kind==='leaving' ? action.receiptSeconds : undefined
      const purchased=receiptSeconds!==undefined
      const reach=action?.kind==='picking' ? Math.sin(action.seconds/1.15*Math.PI) : 0
      animate(dt,customer.speed,reach)
      basket.visible=Boolean(action) && !purchased
      goods.visible='cart' in customer && customer.cart.length>0
      bag.visible=purchased
      foot.position.set(root.position.x,.019,root.position.z)
      if(action?.kind==='picking' || action?.kind==='paying' || (receiptSeconds ?? 0)>0){
        label.visible=true
        label.material=purchased ? paid : action?.kind==='paying' ? paying : picking
        label.position.copy(root.position)
        label.position.y=1.96+.14*reach
      }
    }
  }

  function frame(cameraPosition:T.Vector3,overview:boolean) {
    for(const {root,label} of actors) {
      label.visible=label.visible && overview
      if(!overview && root.position.distanceToSquared(cameraPosition)<.64)root.visible=false
    }
  }
  return {sync,frame}
}
