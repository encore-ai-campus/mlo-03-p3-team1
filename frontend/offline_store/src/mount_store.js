import storeHtml from '../index.html?raw'
import logoUrl from '../public/olive.svg?url'
import './style.css'

export function mountStore(preview = false) {
  const template = storeHtml.replaceAll('/olive.svg', logoUrl)
  const { body } = new DOMParser().parseFromString(template, 'text/html')
  body.querySelectorAll('script').forEach(script => script.remove())
  body.querySelector('canvas').tabIndex = 0
  if (preview) document.body.dataset.storePreview = 'true'
  document.body.replaceChildren(...body.childNodes)

  import('./main.ts').catch(error => {
    console.error(error)
    document.getElementById('loading').textContent = '3D 매장을 열 수 없습니다. 새로고침 후 다시 시도해 주세요.'
  })
}
