import {stations,storeList} from './catalog.js'

// 광역시는 인접 권역에 포함하며, 관리자 ST 코드의 숫자 부분을 그대로 저장한다.
export const provinces = {
  '서울·인천·경기':'서울 강남 인천 수원 고양 성남 용인 부천 남양주 안양 화성 안산 평택 파주 의정부 이천',
  '강원':'춘천 강릉 원주 속초 동해',
  '대전·세종·충청':'대전 청주 천안 세종 아산 충주 제천 서산 공주 당진',
  '전북':'전주 익산 군산 남원',
  '광주·전남':'광주 순천 목포 여수 나주',
  '대구·경북':'대구 경주 포항 안동 구미 경산',
  '부산·울산·경남':'부산 창원 울산 진주 김해 양산 거제',
  '제주':'애월 제주 서귀포'
}
export const regionalStores = Object.fromEntries(Object.entries(provinces).map(([region,names])=>{
  const cities=names.split(' ')
  return [region,storeList.filter(b=>cities.includes(b.name.split(' ')[0]))]
}))
export function regionFor(id){
  return Object.keys(regionalStores).find(r=>regionalStores[r].some(b=>b.i===id))||''
}
export function nearest(lat,lon){
  if(!(lat>=32 && lat<=39 && lon>=124 && lon<=132))return null
  let best=Infinity, id=null
  for(const b of storeList){
    const [,y,x]=stations[b.i]
    const d=(y-lat)**2+((x-lon)*Math.cos(lat*Math.PI/180))**2
    if(d<best){best=d; id=b.i}
  }
  return id
}

export async function locateStore(){
  const response=await fetch('https://ipapi.co/json/',{
    credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(5000)
  })
  if(!response.ok) return null
  const data=await response.json()
  return data.country_code==='KR'?nearest(data.latitude,data.longitude):null
}
