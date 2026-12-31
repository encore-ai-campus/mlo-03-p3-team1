// 배포 계산 작업(Jenkinsfile) 테스트. shell 과 HTTP 는 실행하지 않는다.
// 저장소 루트에서 실행: groovy infra/jenkins/deploy/tests/test_pipeline.groovy
def simulate(Map input) {
    def shells = []
    def logs = []
    def env = [:]
    def build = [currentResult: 'SUCCESS', previousBuild: input.previous]
    def passed = [:]
    def vars = new Binding([env: env, currentBuild: build, any: 'any', none: 'none'])
    ['pipeline', 'stages', 'script', 'steps', 'post', 'always'].each { name -> vars[name] = { Closure body -> body() } }
    ['options', 'triggers'].each { name -> vars[name] = { arg -> } }
    vars.agent = { arg -> }
    vars.stage = { name, body -> body() }
    vars.environment = { Closure body ->
        body.delegate = env
        body.resolveStrategy = Closure.DELEGATE_FIRST
        body()
    }
    vars.echo = { arg -> logs << arg.toString() }
    vars.error = { message -> throw new IllegalStateException(message.toString()) }
    vars.checkout = { arg -> [GIT_COMMIT: 'a' * 40, GIT_PREVIOUS_SUCCESSFUL_COMMIT: 'b' * 40] }
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body ->
        if (input.noToken) { throw new IllegalStateException('Credential 없음') }
        body()
    }
    vars.withEnv = { list, Closure body ->
        list.each { def pair = it.toString(); passed[pair.substring(0, pair.indexOf('='))] = pair.substring(pair.indexOf('=') + 1) }
        body()
    }
    vars.sh = { arg ->
        shells << arg.toString()
        if (input.failPlan) { throw new IllegalStateException('계산 중단') }
    }
    vars.readFile = { Map args -> args.file.endsWith('record.txt') ? 'order.blue=1' : 'aaaaaaa · 배포 대상 없음' }
    vars.deleteDir = { -> logs << 'deleteDir' }
    // 1단계에서는 쓰면 안 되는 단계
    ['build', 'sshPublisher', 'input'].each { name -> vars[name] = { Object[] arg -> throw new AssertionError("${name} 호출") } }
    def failure = null
    try {
        new GroovyShell(vars).evaluate(new File('infra/jenkins/deploy/Jenkinsfile'))
    } catch (IllegalStateException err) {
        failure = err.message
    }
    return [shells: shells, logs: logs, env: env, build: build, passed: passed, failure: failure]
}

// 커밋을 고정해 계산하고, 결과와 서버 버전 기록을 남긴다.
def previous = [result: 'SUCCESS', number: 6, buildVariables: [DEPLOY_RECORD: 'order.blue=0']]
def result = simulate(previous: previous)
assert result.failure == null
assert result.env.COMMIT_ID == 'a' * 40
assert result.shells.size() == 1 && result.shells[0].contains('infra/jenkins/deploy/plan.py --commit "$COMMIT_ID"')
assert result.passed.PREVIOUS_RECORD == 'order.blue=0'
assert result.env.DEPLOY_RECORD == 'order.blue=1'
assert result.build.description == '계산만 · aaaaaaa · 배포 대상 없음'
assert result.logs.any { it.contains('직전 빌드 #6 SUCCESS') && it.contains('기록 읽음') }

// 첫 빌드이거나 기록이 없어도 계산한다.
result = simulate(previous: null)
assert result.failure == null && result.passed.PREVIOUS_RECORD == ''
assert result.logs.any { it.contains('직전 빌드가 없습니다') }
result = simulate(previous: [result: 'FAILURE', number: 6, buildVariables: [:]])
assert result.failure == null && result.passed.PREVIOUS_RECORD == ''
assert result.logs.any { it.contains('직전 빌드 #6 FAILURE') && it.contains('기록 없음') }

// 스크립트 승인이 필요해 기록을 읽지 못하면 이유를 남기고 계산한다.
def blocked = new Object() {
    def getResult() { throw new SecurityException('Scripts not permitted') }
}
result = simulate(previous: blocked)
assert result.failure == null && result.passed.PREVIOUS_RECORD == ''
assert result.logs.any { it.contains('읽지 못했습니다') && it.contains('Scripts not permitted') }

// 토큰이 없어도 한 번만 계산한다.
result = simulate(previous: previous, noToken: true)
assert result.failure == null && result.shells.size() == 1

// 계산에 실패하면 결과를 추측하지 않고 실패한다. 다시 실행하지도 않는다.
result = simulate(previous: previous, failPlan: true)
assert result.failure == '계산 중단' && result.shells.size() == 1
assert result.env.DEPLOY_RECORD == null && result.build.description == null

println '배포 계산 파이프라인 테스트 통과'
