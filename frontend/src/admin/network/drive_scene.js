import * as T from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { asphalt, cargo, facade, glow, guide } from './drive_textures'

const blockLength = 112

// Agree on one local coordinate frame: metres, +Y up, travel toward -Z.
// Recycle city blocks around the vehicle so long journeys never lose precision.
export function createStreet(canvas) {
  const renderer = new T.WebGLRenderer({canvas, antialias:true, alpha:false})
  const scene = new T.Scene()
  scene.background = new T.Color(0x364775)
  scene.fog = new T.FogExp2(0x344575,.0135)
  const camera = new T.PerspectiveCamera(47,1,.15,230)
  const resources = new Set()
  function own(item) {
    resources.add(item)
    return item
  }
  let seed=714
  function random() {
    seed = (Math.imul(1664525,seed)+1013904223)>>>0
    return seed/4294967296
  }
  const cube = own(new T.BoxGeometry())
  const strip = own(new T.BoxGeometry(1,1,1,1,1,24))
  const flat = own(new T.PlaneGeometry())
  const road = own(new T.PlaneGeometry(1,1,1,16))
  const turn = { value:0 }
  const plain = own(new T.MeshBasicMaterial())
  const lit = own(new T.MeshLambertMaterial())
  const glass = own(new T.MeshPhongMaterial({specular:0x99bfff,shininess:25}))
  const glowMap=own(glow())
  const lamp = own(new T.MeshBasicMaterial({
    map:glowMap,transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,
  }))
  const shadow = own(new T.MeshBasicMaterial({
    map:glowMap,transparent:true,color:0x000000,depthWrite:false,opacity:.95,
  }))
  function mapped(map,transparent=false) {
    return own(new T.MeshBasicMaterial({map:own(map),transparent,depthWrite:!transparent}))
  }
  const pavement = mapped(asphalt(random))
  const facades = Array.from({length:8},(_,i)=>mapped(facade(i,random)))
  const door = mapped(cargo())
  const ribbon = mapped(guide(),true)
  const rounded = own(new RoundedBoxGeometry(1,1,1,2,.12))
  const cabin = own(new RoundedBoxGeometry(1,1,1,3,.16))
  const vertices = cabin.attributes.position
  for (let i=0;i<vertices.count;i++) {
    const t=vertices.getY(i)+.5
    vertices.setZ(i,vertices.getZ(i)*(1-.4*t)+.06*t)
    vertices.setX(i,vertices.getX(i)*(1-.15*t))
  }
  cabin.computeVertexNormals()
  const tire = own(new T.CylinderGeometry(1,1,1,18).rotateZ(Math.PI/2))
  const foliage = own(new T.IcosahedronGeometry(1,1))
  const sun = new T.DirectionalLight(0xd5e2ff,1.95)
  sun.position.set(-12,20,7)
  scene.add(sun,new T.HemisphereLight(0xb1c9ff,0x636381,1.55))

  // Batch the repeated shapes (windows, road markings, light pools, wheels).
  function group(build) {
    const result = new T.Group()
    const batches = new Map()
    const pose = new T.Object3D()
    function part(geometry,material,color,x,y,z,w,h,d,rx=0,ry=0) {
      pose.position.set(x,y,z)
      pose.scale.set(w,h,d)
      pose.rotation.set(rx,ry,0)
      pose.updateMatrix()
      const key = geometry.id + '/' + material.id
      if (!batches.has(key)) batches.set(key,{geometry,material,items:[]})
      batches.get(key).items.push([pose.matrix.clone(),new T.Color(color)])
    }
    const box=(color,x,y,z,w,h,d,material=plain)=>part(d>18?strip:cube,material,color,x,y,z,w,h,d)
    const ground=(material,color,x,y,z,w,d)=>part(d>12?road:flat,material,color,x,y,z,w,d,1,-Math.PI/2)
    const shine=(color,x,y,z,w,h=w)=>part(flat,lamp,color,x,y,z,w,h,1)
    build({part,box,ground,shine})
    for(const {geometry,material,items} of batches.values()) {
      const mesh=own(new T.InstancedMesh(geometry,material,items.length))
      // A bend can bring distant geometry back into view.
      mesh.frustumCulled=false
      items.forEach(([matrix,color],i)=>{
        mesh.setMatrixAt(i,matrix)
        mesh.setColorAt(i,color)
      })
      result.add(mesh)
    }
    scene.add(result)
    return result
  }

  function street({box,part,ground,shine}) {
    for(let i=0;i<4;i++) ground(pavement,0xffffff,0,0,14+i*28,15,28)
    ground(plain,0x272c3a,0,-.04,89,160,16)
    for(const side of [-1,1]) {
      const edge=side*7.6
      for(const [z,length] of [[40.5,81],[104.5,15]]) {
        box(0x4b5265,side*11,.06,z,7,.12,length)
        box(0x9fa5b4,edge,.09,z,.24,.18,length)
        ground(plain,0xeac379,side*.095,.018,z,.095,length)
        ground(plain,0xb2b7c6,side*7.24,.016,z,.12,length)
      }
      for(let z=2;z<112;z+=7) {
        if (z<76 || z>99) ground(plain,0xd3d6db,side*3.68,.02,z,.135,3.5)
      }
      for(const z of [78.5,99]) {
        for(let x=.52;x<7.4;x+=.88) ground(plain,0xb9bdc9,side*x,.025,z,.54,3.4)
      }
      ground(plain,0xd3d7e0,side*3.67,.026,side>0?102:75.5,7,.4)
      for(const z of [6,32,59,104]) {
        box(0x626f86,edge*1.09,3.65,z,.14,7.3,.14,lit)
        box(0x748098,edge*.94,7.25,z,2.55,.105,.11,lit)
        box(0xf8f3ee,edge*.79,7.19,z,1.23,.12,.42)
        shine(0x9dbdff,edge*.79,7.19,z+.24,6,5)
        shine(0xfff5d5,edge*.79,7.2,z+.26,2.9,1.6)
        ground(lamp,0x7789ac,edge*.85,.032,z,9,18)
        ground(lamp,0x7283a5,edge*.85,.032,z+3,1.15,23)
        box(0x192137,edge*1.09,.61,z,.33,1,.33)
      }
      // Sidewalks, isolated shop fronts and towers set back from the street.
      for(let i=0;i<6;i++) {
        const z=i===5?104.5:8+i*16
        const h=21+random()*24
        const x=side*(11.8+random()*1.7)
        const face=facades[(i*3+(side===1?2:0)+Math.floor(random()*2))%8]
        box(0x242c43,x+side*8,h/2,z,16,h,15.8,lit)
        part(flat,face,0xffffff,x-side*.025,h/2,z,15.8,h,1,0,-side*Math.PI/2)
        part(flat,face,0xbabdd7,x+side*8,h/2,z+7.92,16,h,1)
        const tint=[0x96aaff,0xe58b5f,0x5999bf,0xdc6482][i%4]
        box(0x191e32,x-side*.58,4.65,z,1.35,.25,15.8)
        box(tint,x-side*1.28,4.5,z,.08,.075,15.5)
        ground(lamp,tint,side*10,.19,z,7,22)
        ground(lamp,tint,side*6,.029,z,1.55,19)
        box(0x283247,x-side*1.1,6.8,z+4.2,1.9,3.7,.42)
        for(let j=0;j<4;j++) box(tint,x-side*1.1,5.6+j*.76,z+4.43,1.52,.39,.03)
        shine(tint,x-side*1.1,6.8,z+4.53,4,7)
        // A recessed glass storefront, canopy and trees along the curb.
        box(0x101d33,x-side*.14,1.78,z,2*.14,3.5,2.9)
        for(const offset of [-.68,.68]) {
          box(0x3b5366,x-side*.29,1.94,z+offset,.04,2.9,1.23)
          box(0xdde4ee,x-side*.33,1.25,z+offset*.4,.05,.65,.05)
        }
        if (i%2===0) {
          const tx=side*9.15, tz=z-1.2
          box(0x242635,tx,.34,tz,1.25,.45,1.25,lit)
          box(0x372d30,tx,1.96,tz,.21,3.4,.21,lit)
          for(let j=0;j<14;j++) {
            part(foliage,lit,j%2?0x193d3b:0x225048,tx+random()*1.65-.82,
              3.2+random()*2.2,tz+random()*2.4-1.2,.83,1.06,.83)
          }
          ground(shadow,0xffffff,tx,.17,tz,5,5)
        }
        const tower=45+random()*60
        part(flat,face,0x8798bb,side*29,tower/2,z,22,tower,1)
        for(let j=-6;j<=6;j+=3) {
          const p=z+j
          box(0x272c39,side*8.1,.59,p,.13,1.05,.13)
          box(0xa9a49d,side*8.1,.97,p,.14,.12,.14)
          box(0x343848,side*10,.128,p,4.9,.01,.032)
        }
      }
      box(0x404d64,edge*1.07,3.18,78,.2,6.36,.2,lit)
      box(0x526076,edge*.53,6.34,78,8.2,.13,.15)
      box(0x101725,side*3.7,5.94,78,2.1,.71,.4)
      for(let i=0;i<3;i++) box(i===2?0x5fffc1:0x292c33,side*3.7-.62+i*.62,5.93,78.22,.4,.4,.06)
      shine(0x36ffac,side*3.7+.62,5.93,78.32,2.7)
    }
  }
  const blocks = [group(street),group(street),group(street)]

  function vehicle(color,truck,oncoming=false) {
    const car = group(({part,box,ground,shine})=>{
      const body=(paint,x,y,z,w,h,d,mat=lit)=>part(rounded,mat,paint,x,y,z,w,h,d)
      ground(shadow,0xffffff,0,.045,0,5.8,11.5)
      box(0x111725,0,.39,0,1.78,.23,4.12)
      for(const side of [-1,1]) {
        for (const z of [-1.42,1.4]) {
          part(tire,lit,0x10131a,side*.87,.352,z,.24,.35,.35)
          part(tire,lit,0x9aa4af,side*.88,.352,z,.25,.19,.19)
        }
        body(color,side*1.03,1.08,-.81,.23,.14,.26)
      }
      if (truck) {
        body(0xe0edff,0,1.01,-1.65,1.98,1.37,1.78)
        body(0x192a3e,0,1.57,-1.52,1.99,.72,1.42,glass)
        body(0xeaf0ff,0,1.98,-1.5,2,.17,1.56)
        box(0xb3c5df,0,1.57,.65,2.04,1.86,3.68,lit)
        for (const side of [-1,1]) {
          box(0x4768b9,side*1.025,1.04,.65,.025,.29,3.68)
          box(0x859eb9,side*.98,2.51,.65,.08,.055,3.68,lit)
        }
        for(let i=0;i<8;i++) box(0xbecce0,-.833+i*.238,2.508,.65,.054,.02,3.63,lit)
        part(flat,door,0xffffff,0,1.57,2.498,2.03,1.86,1)
        box(0x2b3242,0,.49,2.39,2.05,.32,.29)
        box(0x9fabbf,0,.31,2.47,2.07,.08,.27,lit)
        box(0x861e25,0,2.45,2.51,.54,.057,.017)
      } else {
        body(color,0,.72,0,1.92,.78,4.48)
        part(cabin,glass,0x192c4b,0,1.22,.08,1.85,.7,3.34)
        body(color,0,1.54,.26,1.54,.1,1.98)
        for (const side of [-1,1]) {
          box(0x151b28,side*.858,1.25,.2,.035,.41,.109)
          box(0x101b2c,side*.92,.87,-.2,.04,.035,3.04)
          body(0x151c26,side*.68,.52,-2.18,.32,.16,.09)
        }
        box(0x171c28,0,.41,2.16,1.66,.18,.23)
        box(0xe84147,0,.89,2.246,1.66,.042,.025)
        box(0x101420,0,.74,-2.25,.99,.29,.045)
        for (let j=0;j<4;j++) box(0x465062,0,.63+j*.066,-2.28,.94,.018,.021)
        box(0xd3d6dc,0,.51,-2.255,.44,.13,.025)
      }
      const rear=truck?2.55:2.26
      const level=truck ? .51 : .87
      box(0xffe3a5,0,.52,rear,.42,.16,.035)
      for (const side of [-1,1]) {
        const x=side*.72
        box(0xff302a,x,level,rear,.45,.14,.035)
        box(0xffb5a8,x,level,rear+.024,.35,.046,.02)
        box(0xdcefff,x,.85,-2.252,.42,.14,.045)
        if (!oncoming) {
          shine(0xff201d,x,level,rear+.08,2.15,1.46)
          ground(lamp,0xe92228,x,.052,rear+.8,.95,6.1)
        } else {
          shine(0xa4d4ff,x,.85,-2.3,3.9,3.8)
          shine(0xffffff,x,.85,-2.35,1.5,.98)
        }
        ground(lamp,0xaacfff,x,.049,-4.4,2.3,11)
      }
    })
    if(oncoming) car.rotation.y=Math.PI
    return car
  }
  const hero=vehicle(0xffffff,true)
  hero.position.x=1.84
  const guideLane=group(({ground})=>ground(ribbon,0xffffff,1.84,.063,-17.1,2.94,29.5))
  const traffic = [
    [-1.84,-8,0x9d3840],[-1.84,-25,0xc3d2eb],[-1.84,-58,0x26324a],[-1.84,-84,0x8e9bad],
    [-5.5,-16,0x193253],[-5.5,-45,0x5d748c],[-5.5,-79,0xc0cee3],
    [5.5,-3,0x293448],[5.5,-32,0xb39269],[5.5,-69,0x414c62],[5.5,-98,0xb6c1cd],
    [1.84,-39,0xb4c6d6],[1.84,-72,0x575d76],[1.84,-93,0x787d95],
  ].map(([x,z,color])=>{
    const car=vehicle(color,false,x<0)
    car.position.x=x
    return {car,z,x}
  })
  // Apply the same local change in heading to the road, guide, traffic and buildings.
  // The curve is capped so sharp turns on the overview map don't whip the camera.
  for (const material of resources) {
    if (!material.isMaterial) continue
    material.onBeforeCompile = shader => {
      shader.uniforms.roadTurn = turn
      shader.vertexShader = 'uniform float roadTurn;\n' + shader.vertexShader.replace(
        '#include <project_vertex>',
        `vec4 positionWorld = modelMatrix * instanceMatrix * vec4(transformed, 1.0);
         float ahead = max(0.0, -positionWorld.z);
         positionWorld.x += roadTurn * ahead * ahead / (1.0 + ahead / 130.0);
         vec4 mvPosition = viewMatrix * positionWorld;
         gl_Position = projectionMatrix * mvPosition;`
      )
    }
  }
  function resize(w,h) {
    if (!w || !h) return
    camera.aspect=w/h
    camera.fov=camera.aspect<1 ? 62 : 47
    camera.updateProjectionMatrix()
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.5,Math.sqrt(1900000/(w*h))))
    renderer.setSize(w,h,false)
  }
  function draw(distance,angle,high,quiet,curve,delivery) {
    turn.value=curve
    hero.scale.setScalar(delivery ? .83 : 1)
    const offset=distance % blockLength
    blocks.forEach((block,i)=>{block.position.z=offset-blockLength*i})
    for (const {car,z,x} of traffic) {
      if(x<0) car.position.z=15-((15-z-distance*1.86)%115+115)%115
      else if(x>3) car.position.z=15-(15-z+distance*.14)%115
      else car.position.z=z+Math.sin(distance*.012)*4
    }
    hero.position.x=1.84+.055*Math.sin(distance*.04)
    const portrait=camera.aspect<1
    const height=high ? 12.6 : 7.1
    const back=high ? 15.6 : portrait ? 11.8 : 14.2
    camera.position.set(hero.position.x+Math.sin(angle)*back,height,Math.cos(angle)*back)
    camera.lookAt(hero.position.x,1.12,high ? -3.5 : portrait ? -5.6 : -4.8)
    guideLane.visible=!quiet
    renderer.render(scene,camera)
  }
  return {resize,draw,dispose() {
    resources.forEach(item=>item.dispose())
    renderer.dispose()
  }}
}
