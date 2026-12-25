// Jenkinsfile 의 배포 순서 테스트. SSH, shell, HTTP 는 실행하지 않는다.
// 저장소 루트에서 실행: groovy infra/jenkins/backend/tests/test_pipeline.groovy
def simulate(Map input) {
    def trace = []
    def commands = []
    def env = [BUILD_NUMBER: '42', JOB_BASE_NAME: input.job]
    def vars = new Binding([env: env, currentBuild: [currentResult: 'SUCCESS'], any: 'any'])
    def enabled = true
    def step = { String name ->
        trace << name
        if (name == input.failAt) { throw new IllegalStateException(name) }
    }
    ['pipeline', 'stages', 'script', 'post', 'success', 'failure'].each { name -> vars[name] = { Closure body -> body() } }
    ['unsuccessful', 'always'].each { name -> vars[name] = { Closure body -> } }
    ['agent', 'options', 'triggers'].each { name -> vars[name] = { arg -> } }
    vars.environment = { Closure body ->
        body.delegate = env
        body.resolveStrategy = Closure.DELEGATE_FIRST
        body()
    }
    vars.echo = { arg -> }
    vars.error = { message -> throw new IllegalStateException(message.toString()) }
    vars.stage = { name, body -> enabled = true; body() }
    vars.expression = { body -> body() }
    vars.when = { body -> enabled = body() }
    vars.steps = { body -> if (enabled) { body() } }
    vars.checkout = { arg -> [GIT_COMMIT: 'a' * 40, GIT_PREVIOUS_SUCCESSFUL_COMMIT: 'b' * 40] }
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body -> body() }
    vars.withEnv = { list, Closure body -> body() }
    vars.readFile = { arg -> arg instanceof Map ? input.labels : 'SWITCH_SCRIPT' }
    vars.sh = { arg -> arg instanceof Map ? input.haproxy : null }
    ['sshTransfer', 'sshPublisherDesc'].each { name -> vars[name] = { Map args -> args } }
    vars.sshPublisher = { Map args ->
        def server = args.publishers[0]
        def transfer = server.transfers[0]
        commands << transfer.execCommand.toString()
        if (server.configName == 'mlo-01-haproxy') {
            def call = (commands[-1] =~ /--service '(\w+)' --backend '([\w-]+)' --port '(\d+)' --action '([\w-]+)'(?: --target '([\d.]+)')?/)[0]
            step([call[4], call[5]].findAll().join(' '))
            trace[-1] += " ${call[1]} ${call[2]} ${call[3]}"
        } else {
            step("deploy ${server.configName - 'mlo-01-fastapi-'}")
            trace[-1] += " ${transfer.remoteDirectory}"
        }
    }
    def failure = null
    try {
        new GroovyShell(vars).evaluate(new File('infra/jenkins/backend/Jenkinsfile'))
    } catch (IllegalStateException err) {
        failure = err.message
    }
    return [trace: trace, commands: commands, failure: failure, env: env]
}

def release = '42-aaaaaaa'
def both = '#1|⚙️ backend order inventory 🔵 blue 🟢 green\n'

// 통합 앱: 지금과 같은 순서이고, 예비 서버를 backup 으로 바꾸지 않는다.
def result = simulate(job: 'backend', labels: both, haproxy: 'blue disabled')
assert result.failure == null
assert result.trace == ["deploy green omni_backend/incoming/${release}", 'switch 192.168.0.128 backend fastapi-server 8000',
                        "deploy blue omni_backend/incoming/${release}"]*.toString()
def deploy = result.commands[0]
assert deploy.contains("DEPLOY_ROOT='/home/test/omni_backend' SERVICE_NAME='omni_backend' APP_PORT='8000' APP_MODULE='app.main:app' bash")
assert deploy.count("APP_MODULE='app.main:app' bash") == 2 // root 접속과 test 접속 두 경우 모두

// 주문: 예비 서버를 먼저 빼고, 두 서버 배포가 끝나면 다시 대기시킨다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup')
assert result.failure == null
assert result.trace == ['standby-off order order-server 8004', "deploy blue omni_order/incoming/${release}",
                        'switch 192.168.0.127 order order-server 8004', "deploy green omni_order/incoming/${release}",
                        'standby-on order order-server 8004']*.toString()
assert result.commands[1].contains("DEPLOY_ROOT='/home/test/omni_order' SERVICE_NAME='omni_order' APP_PORT='8004' APP_MODULE='services.order.main:app' bash")
assert !result.commands[1].contains('omni_backend')

// 한 서버만 배포하면 두 서버의 버전이 다르므로 예비 서버는 꺼 둔다.
result = simulate(job: 'order', labels: '#1|order blue\n', haproxy: 'green backup')
assert result.trace*.split(' ')*.getAt(0) == ['standby-off', 'deploy', 'switch']
result = simulate(job: 'order', labels: '#1|order green\n', haproxy: 'green disabled')
assert result.trace*.split(' ')*.getAt(0) == ['deploy']

// HAProxy에 연결하기 전에는 배포만 한다.
result = simulate(job: 'inventory', labels: both, haproxy: 'none none')
assert result.failure == null
assert result.trace == ["deploy blue omni_inventory/incoming/${release}", "deploy green omni_inventory/incoming/${release}"]*.toString()

// 실패하면 그 뒤 단계는 진행하지 않는다.
[['standby-off', 1], ['deploy blue', 2], ['switch 192.168.0.127', 3], ['deploy green', 4]].each { failAt, count ->
    result = simulate(job: 'order', labels: both, haproxy: 'green backup', failAt: failAt)
    assert result.failure == failAt && result.trace.size() == count
}

// 서비스 라벨과 색상 라벨이 같은 PR에 있어야 배포한다.
['#1|backend blue\n', '#1|order\n', '#1|order\n#2|backend blue\n', '#1|border blue\n', ''].each { labels ->
    result = simulate(job: 'order', labels: labels, haproxy: 'blue disabled')
    assert result.failure == null && result.trace.isEmpty()
}
result = simulate(job: 'backend', labels: '#1|order blue\n', haproxy: 'blue disabled')
assert result.trace.isEmpty()

// 모르는 작업 이름이면 아무것도 하지 않고 실패한다.
result = simulate(job: 'backend-copy', labels: both, haproxy: 'blue disabled')
assert result.failure.contains('알 수 없는 작업 이름') && result.trace.isEmpty()

println '백엔드 파이프라인 테스트 통과'
