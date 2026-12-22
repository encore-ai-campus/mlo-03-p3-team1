import { CanvasTexture, SRGBColorSpace } from 'three'

// Materials are drawn once. No external tile, model or camera feeds.
function paint(width, height, draw) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  draw(canvas.getContext('2d'), width, height)
  const texture = new CanvasTexture(canvas)
  texture.colorSpace = SRGBColorSpace
  texture.anisotropy = 4
  return texture
}

function fill(c, color, ...rect) {
  c.fillStyle = color
  c.fillRect(...rect)
}

function halo(c, x, y, w, h, color) {
  c.save()
  c.translate(x,y)
  c.scale(w,h)
  const g = c.createRadialGradient(0,0,0,0,0,1)
  g.addColorStop(0,color)
  g.addColorStop(1,'transparent')
  fill(c,g,-1,-1,2,2)
  c.restore()
}

export function glow() {
  return paint(128,128,c => {
    halo(c,64,64,64,64,'#ffffff80')
    halo(c,64,64,27,27,'white')
    halo(c,64,64,11,11,'white')
  })
}

export function asphalt(random) {
  return paint(1024,2048,(c,w,h) => {
    fill(c,'#70787b',0,0,w,h)
    for (const x of [128,384,640,896]) {
      halo(c,x,1024,136,2600,'#93999c52')
      for (const off of [-52,52]) fill(c,'#10142128',x+off-13,0,26,h)
    }
    for (const y of [256,1280]) {
      halo(c,120,y,480,440,'#c6dae222')
      halo(c,900,y+310,470,455,'#ffedd320')
    }
    for (let i=0;i<8500;i++) {
      fill(c,random()>.5?'#04061614':'#c2d7fa12',random()*w,random()*h,random()*4,random()*34)
    }
    const pixels = c.getImageData(0,0,w,h)
    for (let i=0;i<pixels.data.length;i+=4) {
      const grain = (random()-.5)*34
      for (let j=0;j<3;j++) pixels.data[i+j]+=grain
    }
    c.putImageData(pixels,0,0)
  })
}

const signs = ['서울서점','OLIVE  COFFEE','모아약국 +','STUDIO  05','한강식당','24  MARKET','도시문고','BAKE  HOUSE']
const colors = ['#75baff','#ffaf6e','#73f7cf','#adbaff','#ff7676','#75daff','#eb9dff','#ffe6ae']

export function facade(index,random) {
  return paint(512,1024,(c,w,h) => {
    const tint = colors[index]
    fill(c,['#e5e3d9','#b5c4c0','#e0cfc2','#c2d0dc'][index%4],0,0,w,h)
    for (let row=0;row<10;row++) {
      const y = row*88
      fill(c,'#909999aa',0,y+77,w,9)
      fill(c,'#899ac137',0,y+86,w,2)
      for (let col=0;col<8;col++) {
        const x = col*64
        const lit = random()>.66
        const light = random()>.55 ? '#fff5d8' : '#b1e4ff'
        fill(c,'#637c85',x+6,y+10,53,61)
        if (lit) halo(c,x+32,y+40,69,75,light+'63')
        fill(c,lit?light+ (random()>.5?'d0':'80'):'#6591a3',x+10,y+13,45,52)
        fill(c,'#c8e0ed66',x+10,y+13,45,random()*36)
        fill(c,'#141e328c',x+29,y+13,3,52)
        fill(c,'#ffffff22',x+11,y+55,43,3)
      }
    }
    fill(c,'#101524',0,880,w,144)
    for (let i=0;i<8;i++) {
      fill(c,tint+'99',i*64+4,925,55,94)
      for (let j=0;j<5;j++) {
        const y=943+j*15
        fill(c,'#202538ba',i*64+4,y,55,3)
        for(let k=0;k<6;k++) fill(c,'#26345088',i*64+6+k*8,y-random()*11,6,9)
      }
    }
    halo(c,256,920,410,155,tint+'88')
    fill(c,'#101327',0,879,w,45)
    c.shadowColor=tint
    c.shadowBlur=12
    c.font='bold 31px sans-serif'
    c.textAlign='center'
    c.fillStyle=tint
    c.fillText(signs[index],256,912)
    c.fillText(signs[index],256,912)
    fill(c,tint,0,922,w,3)
  })
}

export function cargo() {
  return paint(512,512,(c,w,h) => {
    const g=c.createLinearGradient(0,0,w,h)
    g.addColorStop(0,'#f0f6ff')
    g.addColorStop(.6,'#bbc6d6')
    g.addColorStop(1,'#8897b6')
    fill(c,g,0,0,w,h)
    fill(c,'#50df00',0,330,w,86)
    fill(c,'#ff7878',0,416,w,8)
    c.textAlign='center'
    c.fillStyle='#143d24'
    c.font='italic 900 99px Arial'
    c.fillText('OMNI',256,236)
    c.font='bold 24px Arial'
    c.fillText('L O G I S T I C S',256,278)
    for (const x of [8,252,498]) fill(c,'#4b5871',x,0,6,h)
    for (const x of [30,473]) {
      fill(c,'#6c7b93',x,0,9,h)
      fill(c,'#e8f0ff',x,0,3,h)
      for(const y of [22,249,460]) fill(c,'#3c4b62',x-13,y,32,12)
    }
    for (const x of [180,270]) fill(c,'#233047',x,364,64,12)
    for (const x of [30,400]) fill(c,'#dc3929',x,472,80,12)
  })
}

export function guide() {
  return paint(256,1024,(c,w,h) => {
    const g=c.createLinearGradient(0,0,0,h)
    g.addColorStop(0,'#50df0000')
    g.addColorStop(.55,'#50df00a0')
    g.addColorStop(1,'#2eaf00cc')
    fill(c,g,0,0,w,h)
    for (const x of [0,251]) fill(c,'#50df0099',x,300,5,724)
    for (const y of [440,560,680]) {
      c.beginPath()
      c.moveTo(55,y+28)
      c.lineTo(128,y)
      c.lineTo(201,y+28)
      c.lineWidth=10
      c.strokeStyle='#e1faff'
      c.stroke()
    }
  })
}
