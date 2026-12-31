// 배포 작업(Jenkinsfile) 테스트. shell, HTTP, 다른 Jenkins 작업은 실행하지 않는다.
// 저장소 루트에서 실행: groovy infra/jenkins/deploy/tests/test_pipeline.groovy
def simulate(Map input) {
    def plans = []
    def builds = []
    def verified = []
    def notices = []
    def nodes = 0
    def env = [:]
    def build = [currentResult: 'SUCCESS', previousBuild: input.previous]
    def passed = [:]
    def files = [:]
    def params = [RESUME: input.resume ?: false, DRY_RUN: input.dryRun ?: false]
    def vars = new Binding([env: env, currentBuild: build, any: 'any', none: 'none', params: input.firstBuild ? [:] : params])
    def enabled = true
    ['pipeline', 'script', 'always'].each { name -> vars[name] = { Closure body -> body() } }
    ['options', 'triggers', 'parameters', 'agent'].each { name -> vars[name] = { arg -> } }
    def unsuccessful = null
    def failure = null
    // 단계가 실패해도 post 는 실행된다.
    vars.stages = { Closure body ->
        try {
            body()
        } catch (IllegalStateException err) {
            failure = err.message
            build.result = 'FAILURE'
        }
    }
    vars.post = { Closure body -> body() }
    vars.unsuccessful = { Closure body -> unsuccessful = body }
    vars.stage = { name, body -> enabled = true; body() }
    vars.expression = { body -> body() }
    vars.when = { body -> enabled = body() }
    vars.steps = { body -> if (enabled) { body() } }
    vars.node = { Closure body -> nodes++; body() }
    vars.echo = { arg -> }
    vars.error = { message -> throw new IllegalStateException(message.toString()) }
    vars.checkout = { arg -> [GIT_COMMIT: 'a' * 40] }
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body -> body() }
    vars.withEnv = { list, Closure body ->
        list.each { def pair = it.toString(); passed[pair.substring(0, pair.indexOf('='))] = pair.substring(pair.indexOf('=') + 1) }
        body()
    }
    vars.sh = { arg ->
        def command = arg.toString()
        if (command.contains('NOTIFY_DISCORD')) { notices << passed.NOTIFY_DETAIL + '\n' + passed.NOTIFY_REASON; return }
        if (command.contains('affected_services.py')) { return }
        if (command.contains('--verify')) {
            verified << passed.VERIFY_APP + ' ' + passed.VERIFY_COLORS
            if (input.wrongVersion == passed.VERIFY_APP) { throw new IllegalStateException('버전 다름') }
            files['record.txt'] = passed.PREVIOUS_RECORD + ' ' + passed.VERIFY_APP + '=new'
            return
        }
        plans << [command: command, result: passed.PREVIOUS_RESULT, record: passed.PREVIOUS_RECORD]
        if (input.failPlan) { throw new IllegalStateException('계산 중단') }
        def held = !input.resume && input.hold
        files = ['description.txt': 'aaaaaaa · 계산 결과', 'record.txt': held ? passed.PREVIOUS_RECORD : 'now', 'base.txt': 'b' * 40,
                 'hold.txt': held ? input.hold : '', 'targets.txt': (input.targets ?: []).join('\n')]
    }
    vars.readFile = { Map args -> files[args.file - 'deploy_plan/'] }
    vars.stash = { Map args -> }
    vars.unstash = { arg -> }
    vars.deleteDir = { -> }
    vars.build = { Map args ->
        builds << [job: args.job, wait: args.wait, propagate: args.propagate, params: args.parameters.collectEntries { [it.name, it.value] }]
        return [result: input.childResults?.get(args.job) ?: 'SUCCESS', number: 7]
    }
    ['sshPublisher', 'input'].each { name -> vars[name] = { Object[] arg -> throw new AssertionError("${name} 호출") } }
    new GroovyShell(vars).evaluate(new File('infra/jenkins/deploy/Jenkinsfile'))
    build.currentResult = build.result ?: 'SUCCESS'
    if (build.currentResult != 'SUCCESS' && unsuccessful) { unsuccessful() }
    return [plans: plans, builds: builds, jobs: builds*.job, verified: verified, notices: notices, env: env, build: build, failure: failure]
}

def ok = [result: 'SUCCESS', number: 6, buildVariables: [DEPLOYED_VERSIONS: 'old']]
def two = ['inventory|재고|blue,green|#3 #4', 'order|주문|green|#4']

// 배포할 것이 없으면 서버 버전만 기록하고 성공한다.
def result = simulate(previous: ok)
assert result.failure == null && result.build.currentResult == 'SUCCESS' && result.jobs.isEmpty()
assert result.plans.size() == 1 && result.plans[0].result == 'SUCCESS' && result.plans[0].record == 'old'
assert !result.plans[0].command.contains('--resume')
assert result.env.DEPLOYED_VERSIONS == 'now' && result.notices.isEmpty()

// 같은 커밋을 순서대로 넘기고, 끝날 때마다 서버 버전을 확인한다.
result = simulate(previous: ok, targets: two)
assert result.failure == null && result.jobs == ['inventory', 'order']
assert result.builds.every { it.wait && !it.propagate && it.params.COMMIT == 'a' * 40 }
assert result.builds[0].params == [COMMIT: 'a' * 40, DEPLOY_COLORS: 'blue,green', DEPLOY_PRS: '#3 #4']
assert result.verified == ['inventory blue,green', 'order green']
assert result.env.DEPLOYED_VERSIONS == 'now inventory=new order=new'
assert result.build.description == '배포 완료: 재고, 주문 · aaaaaaa · 계산 결과'

// 작업이 실패하거나 버전이 다르면 남은 앱을 배포하지 않는다. 확인한 앱까지만 기록한다.
['FAILURE', 'UNSTABLE', 'ABORTED'].each { state ->
    result = simulate(previous: ok, targets: two, childResults: [inventory: state])
    assert result.failure.contains(state) && result.jobs == ['inventory'] && result.verified.isEmpty()
    assert result.env.DEPLOYED_VERSIONS == 'now' && result.build.currentResult == 'FAILURE'
}
result = simulate(previous: ok, targets: two, wrongVersion: 'order')
assert result.failure == '버전 다름' && result.env.DEPLOYED_VERSIONS == 'now inventory=new'
assert result.build.description.startsWith('배포 중단: 주문 (완료: 재고)')
assert result.notices.size() == 1 && result.notices[0].contains('배포 중단: 주문') && result.notices[0].contains('RESUME')

// 멈춘 상태면 배포하지 않고 다음 빌드도 멈추도록 UNSTABLE 로 끝내며, 마지막 기록을 이어 간다.
def failed = [result: 'FAILURE', number: 7, buildVariables: [DEPLOYED_VERSIONS: 'old']]
result = simulate(previous: failed, targets: two, hold: '직전 빌드 실패')
assert result.failure == null && result.build.currentResult == 'UNSTABLE' && result.jobs.isEmpty()
assert result.plans[0].result == 'FAILURE' && result.env.DEPLOYED_VERSIONS == 'old'
assert result.build.description.startsWith('멈춤') && result.notices[0].contains('직전 빌드 실패')
// RESUME 으로 다시 시작한다.
result = simulate(previous: failed, targets: two, hold: '직전 빌드 실패', resume: true)
assert result.plans[0].command.contains('--resume') && result.jobs == ['inventory', 'order'] && result.build.currentResult == 'SUCCESS'

// 첫 빌드이거나 1단계 기록만 있으면 빈 값을 넘긴다. (plan.py 가 멈춘다)
result = simulate(previous: null, firstBuild: true, hold: '기록 없음', targets: two)
assert result.plans[0].result == '' && result.plans[0].record == '' && result.jobs.isEmpty()
result = simulate(previous: [result: 'SUCCESS', number: 2, buildVariables: [DEPLOY_RECORD: 'stage1']], hold: '기록 없음', targets: two)
assert result.plans[0].record == '' && result.jobs.isEmpty()

// DRY_RUN 은 배포도 알림도 하지 않고, 다음 빌드는 DRY_RUN 을 건너뛰고 그 앞 빌드를 본다. 실패한 DRY_RUN 도 같다.
result = simulate(previous: failed, targets: two, hold: '직전 빌드 실패', dryRun: true)
assert result.jobs.isEmpty() && result.notices.isEmpty() && result.build.currentResult == 'SUCCESS'
assert result.env.DRY_RUN_BUILD == 'true' && result.build.description.startsWith('계산만 · 멈춤')
def dry = [result: 'FAILURE', number: 9, buildVariables: [DRY_RUN_BUILD: 'true'], previousBuild:
          [result: 'SUCCESS', number: 8, buildVariables: [DRY_RUN_BUILD: 'true'], previousBuild: ok]]
result = simulate(previous: dry)
assert result.plans[0].result == 'SUCCESS' && result.plans[0].record == 'old'

// 계산에 실패하거나 직전 기록을 읽지 못하면 배포하지 않고 실패한다.
result = simulate(previous: ok, targets: two, failPlan: true)
assert result.failure == '계산 중단' && result.plans.size() == 1 && result.jobs.isEmpty() && result.notices.size() == 1

println '배포 파이프라인 테스트 통과'
