import { test } from 'node:test'
import { assertDeployedFrontend } from './deploy_assertions.js'

test('Blue가 Jenkins에서 빌드한 프론트엔드를 제공한다', async () => {
  await assertDeployedFrontend('FRONTEND_BLUE_URL')
})
