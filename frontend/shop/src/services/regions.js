import {loadStores,nearestStores,storeList} from './catalog.js'

export {regionalStores} from './catalog.js'
export function regionFor(id){
  return storeList.find(store=>store.i===id)?.region||''
}
export function nearest(lat,lon){
  if(!(lat>=32 && lat<=39 && lon>=124 && lon<=132))return null
  return nearestStores({lat,lon})[0]?.i??null
}

export async function locateStore(){
  await loadStores()
  const response=await fetch('https://ipapi.co/json/',{
    credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(5000)
  })
  if(response.status===429) throw new Error('IP 위치 서비스의 사용량이 초과됐어요. 지금은 지역과 매장을 직접 선택해 주세요. 임의의 지역으로 설정하지 않습니다.')
  if(!response.ok) throw new Error('IP 위치 서비스에 연결하지 못했어요. 지역과 매장을 직접 선택해 주세요.')
  const data=await response.json()
  if(data.error) throw new Error('IP 위치를 확인하지 못했어요. 지역과 매장을 직접 선택해 주세요.')
  return data.country_code==='KR'?nearest(data.latitude,data.longitude):null
}
