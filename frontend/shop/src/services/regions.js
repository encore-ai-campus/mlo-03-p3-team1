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
  if(!response.ok) return null
  const data=await response.json()
  return data.country_code==='KR'?nearest(data.latitude,data.longitude):null
}
