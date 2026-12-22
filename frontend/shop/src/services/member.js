import {computed,ref,watch} from 'vue'
import {newAccount} from './account'

async function request(path,body){
  const res=await fetch('/api/v1/user/auth/'+path,{
    method:body?'POST':'GET', credentials:'same-origin', cache:'no-store',
    headers:{'Content-Type':'application/json','X-Omni-Request':'1'},
    body:JSON.stringify(body),signal:AbortSignal.timeout(15000)
  })
  const json=await res.json()
  if(!res.ok) throw new Error(json.error?.message || '요청에 실패했습니다.')
  return json.data
}

export function useMember(guestCart,guestLikes,go,toast){
  const user=ref(null),account=ref(newAccount()),busy=ref(false),error=ref('')
  const orders=computed(()=>user.value?.orders || [])
  function scoped(key,guest){
    return computed({get:()=>user.value?account.value[key]:guest.value,
      set:v=>{if(user.value) account.value[key]=v
              else guest.value=v}})
  }
  const likes=scoped('likes',guestLikes),cart=scoped('cart',guestCart)
  let pending=Promise.resolve()
  function install(data){
    user.value=data?{...data}:null
    account.value=data||newAccount()
  }
  function run(work){
    pending=pending.then(async()=>{
      busy.value=true
      error.value=''
      try {await work()}
      catch(e){
        error.value=e.message.includes(' ') && /[가-힣]/.test(e.message)?e.message:'서비스 연결을 확인해 주세요.'
        toast(error.value)
        try {install(await request('session'))} catch {install(null)}
      } finally {busy.value=false}
    })
    return pending
  }
  const revision=()=>({user_id:user.value.user_id,revision:user.value.revision})
  watch(account,(a,previous)=>{
    if(!user.value || a!==previous) return
    const {name,addresses,likes,cart,favorites,alerts}=a
    const body=JSON.parse(JSON.stringify({name,addresses,likes,cart,favorites,alerts}))
    run(async()=>{
      if(a!==account.value) return
      const result=await request('preferences',{...body,...revision()})
      user.value.revision=result.revision
      toast('저장했습니다.')
    })
  },{deep:true,flush:'post'})
  function action(path,body={},next){
    const owner=user.value
    return run(async()=>{
      if(owner!==user.value) return
      const auth=['login','logout','withdraw'].includes(path)
      const result=await request(path,auth?body:{...body,...revision()})
      install(result)
      if(path==='login' && (Object.keys(guestCart.value).length || guestLikes.value.length)){
        const merged={...result.cart}
        for(const [id,n] of Object.entries(guestCart.value)) merged[id]=Math.min(20,(merged[id]||0)+n)
        const prefs={name:result.name,addresses:result.addresses,alerts:result.alerts,favorites:result.favorites,
          likes:[...new Set([...result.likes,...guestLikes.value])],cart:merged}
        const updated=await request('preferences',{...prefs,...revision()})
        install({...result,...prefs,...updated})
        guestCart.value={}
        guestLikes.value=[]
      }
      if(next) go(next)
      if(path==='password') toast('비밀번호를 변경했어요. 다시 로그인해 주세요.')
      if(path==='profile') toast('회원정보를 저장했습니다.')
    })
  }
  const refresh=()=>run(async()=>install(await request('session')))
  const sessionReady=ref(false)
  refresh().finally(()=>{sessionReady.value=true})
  const waitForSave=()=>pending
  return {user,account,busy,error,cart,likes,orders,action,refresh,waitForSave,sessionReady}
}
