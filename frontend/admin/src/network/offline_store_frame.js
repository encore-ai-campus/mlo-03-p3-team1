import storeHtml from '@offline_store/index.html?raw'
import logoUrl from '@offline_store/public/olive.svg?url'
import '@offline_store/src/style.css'

const template = storeHtml.replaceAll('/olive.svg', logoUrl).replaceAll('강남점', '매장')
const { body } = new DOMParser().parseFromString(template, 'text/html')
body.querySelectorAll('script').forEach(script => script.remove())
body.querySelector('canvas').tabIndex = 0
document.body.replaceChildren(...body.childNodes)

import('@offline_store/src/main.ts').catch(error => {
  console.error(error)
  document.getElementById('loading').textContent = '3D 매장을 열 수 없습니다. 새로고침 후 다시 시도해 주세요.'
})
