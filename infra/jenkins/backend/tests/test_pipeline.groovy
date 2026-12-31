// Jenkinsfile 의 배포 순서 테스트. SSH, shell, HTTP 는 실행하지 않는다.
// 저장소 루트에서 실행: groovy infra/jenkins/backend/tests/test_pipeline.groovy
def simulate(Map input) {
    def trace = []
    def commands = []
    def logs = []
    def checks = []
    def env = [BUILD_NUMBER: '42', JOB_BASE_NAME: input.job]
    def build = [currentResult: 'SUCCESS']
    def host = null
    def haproxy = [input.haproxy, input.haproxyAfter]
    def vars = new Binding([env: env, currentBuild: build, any: 'any',
                            params: [ACTIVATE_SHIPMENT_LOTS: input.activateLots ?: false]])
    def enabled = true
    // Publish Over SSH 처럼 실패해도 예외를 내지 않고 결과만 바꾼다.
    def step = { String name, Map args ->
        trace << name
        if (name == input.abortAt) { throw new IllegalStateException('중단') }
        if (name in [input.failAt, input.failAlso]) { build.currentResult = args.failOnError ? 'FAILURE' : 'UNSTABLE' }
    }
    ['pipeline', 'stages', 'script', 'post', 'success', 'failure'].each { name -> vars[name] = { Closure body -> body() } }
    ['unsuccessful', 'always'].each { name -> vars[name] = { Closure body -> } }
    ['agent', 'options', 'parameters', 'triggers'].each { name -> vars[name] = { arg -> } }
    vars.environment = { Closure body ->
        body.delegate = env
        body.resolveStrategy = Closure.DELEGATE_FIRST
        body()
    }
    vars.echo = { arg -> logs << arg.toString() }
    vars.error = { message -> throw new IllegalStateException(message.toString()) }
    vars.stage = { name, body -> enabled = true; body() }
    vars.expression = { body -> body() }
    vars.when = { body -> enabled = body() }
    vars.steps = { body -> if (enabled) { body() } }
    vars.checkout = { arg -> [GIT_COMMIT: 'a' * 40, GIT_PREVIOUS_SUCCESSFUL_COMMIT: 'b' * 40] }
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body -> body() }
    vars.withEnv = { list, Closure body ->
        host = list.find { it.startsWith('DEPLOY_HOST=') }?.toString()?.minus('DEPLOY_HOST=')
        try { body() } finally { host = null }
    }
    vars.timeout = { Map args, Closure body -> body() }
    vars.readFile = { arg -> arg instanceof Map ? input.labels : 'SWITCH_SCRIPT' }
    vars.sh = { arg ->
        if (arg instanceof String && arg.contains('wait_for_lot_revision.py')) {
            if (input.staleLotRevision) { throw new IllegalStateException('LOT revision mismatch') }
            return null
        }
        if (host && host == input.lostAfterDeploy && trace.any { it.startsWith('deploy') }) { throw new IllegalStateException('SSH 접속 불가') }
        if (host && host == input.unreachable) { throw new IllegalStateException('SSH 접속 불가') }
        if (!(arg instanceof Map)) { return null }
        def state = haproxy.remove(0)
        if (!state) { throw new IllegalStateException('통계 조회 실패') }
        return state
    }
    ['sshTransfer', 'sshPublisherDesc'].each { name -> vars[name] = { Map args -> args } }
    vars.sshPublisher = { Map args ->
        if (build.currentResult in ['FAILURE', 'ABORTED']) { return } // 플러그인이 실행하지 않고 건너뛴다
        def server = args.publishers[0]
        def transfer = server.transfers[0]
        commands << transfer.execCommand.toString()
        if (server.configName == 'mlo-01-haproxy') {
            def call = (commands[-1] =~ /--service '(\w+)' --backend '([\w-]+)' --port '(\d+)' --action '([\w-]+)'(?: --target '([\d.]+)')?/)[0]
            step([call[4], call[5]].findAll().join(' '), args)
            trace[-1] += " ${call[1]} ${call[2]} ${call[3]}"
        } else if (server.configName == 'mlo-01-connector') {
            step('install-lot', args)
        } else if (transfer.execCommand.contains('.deploy_result')) {
            checks << server.configName - 'mlo-01-fastapi-'
            if (input.unverified) { build.currentResult = args.failOnError ? 'FAILURE' : 'UNSTABLE' }
        } else if (transfer.execCommand.contains('flock')) {
            step("wait ${server.configName - 'mlo-01-fastapi-'}", args)
        } else {
            step("deploy ${server.configName - 'mlo-01-fastapi-'}", args)
            trace[-1] += " ${transfer.remoteDirectory}"
        }
    }
    def failure = null
    try {
        new GroovyShell(vars).evaluate(new File('infra/jenkins/backend/Jenkinsfile'))
    } catch (IllegalStateException err) {
        failure = err.message
    }
    return [trace: trace, commands: commands, logs: logs, failure: failure, env: env, build: build,
            steps: trace.collect { it.split(' ')[0] }, notice: env.FAILOVER_NOTICE ?: '',
            checks: checks, rollback: env.ROLLBACK_NOTICE ?: '']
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
assert result.steps == ['standby-off', 'deploy', 'switch']

// 활성 서버에만 배포하면 재시작하는 동안 서비스가 중단되므로 아무것도 바꾸지 않고 실패한다.
[['order', 'blue backup', 'blue', 'Green'], ['order', 'green disabled', 'green', 'Blue'],
 ['backend', 'blue disabled', 'blue', 'Green']].each { job, haproxy, color, other ->
    result = simulate(job: job, labels: "#1|${job} ${color}\n".toString(), haproxy: haproxy)
    assert result.trace.isEmpty() && result.failure.contains("${other} 라벨을 추가")
    assert result.build.description.contains("${other} 라벨 추가 필요")
}
// HAProxy에 연결하기 전의 첫 설치는 한 서버만 배포할 수 있다.
result = simulate(job: 'inventory', labels: '#1|inventory blue\n', haproxy: 'none none')
assert result.failure == null && result.steps == ['deploy']

// HAProxy에 연결하기 전에는 배포만 한다.
result = simulate(job: 'inventory', labels: both, haproxy: 'none none')
assert result.failure == null
assert result.trace == ["deploy blue omni_inventory/incoming/${release}", "deploy green omni_inventory/incoming/${release}"]*.toString()

// LOT 전환은 재고 작업을 ACTIVATE_SHIPMENT_LOTS 로 직접 실행할 때만 한다. 머지 배포는 다른 서비스의 버전을 기다리지 않는다.
result = simulate(job: 'inventory', labels: both, haproxy: 'none none', staleLotRevision: true)
assert result.failure == null && result.steps == ['deploy', 'deploy']
result = simulate(job: 'inventory', labels: both, haproxy: 'none none', activateLots: true)
assert result.failure == null && result.steps == ['deploy', 'deploy', 'install-lot']
assert result.commands[-1].contains("setup_shipment_lots.sh backend_release.tar.gz ${'a' * 40}")
// 새로 배포할 PR이 없어도 전환할 수 있다.
result = simulate(job: 'inventory', labels: '#1|frontend\n', activateLots: true)
assert result.failure == null && result.steps == ['install-lot']
assert result.commands[-1].contains("omni_shipment_lots/incoming/${release}")
assert result.build.description == '출고 LOT 전환 완료 (커밋 aaaaaaa)'
result = simulate(job: 'inventory', labels: both, haproxy: 'none none', activateLots: true, staleLotRevision: true)
assert result.failure == 'LOT revision mismatch' && result.steps == ['deploy', 'deploy']
// 다른 서비스 작업에서는 켜도 전환하지 않는다.
result = simulate(job: 'order', labels: '#1|frontend\n', activateLots: true)
assert result.failure == null && result.trace.isEmpty()

// 사용자·상품도 같은 방식으로 처리하고, 다른 서비스 라벨만 있으면 배포하지 않는다.
[['search', '8001'], ['user', '8002'], ['product', '8003']].each { job, port ->
    def labels = "#1|${job} 🔵 blue 🟢 green\n".toString()
    result = simulate(job: job, labels: labels, haproxy: 'none none')
    assert result.failure == null
    assert result.trace == ["deploy blue omni_${job}/incoming/${release}", "deploy green omni_${job}/incoming/${release}"]*.toString()
    assert result.commands[0].contains("SERVICE_NAME='omni_${job}' APP_PORT='${port}' APP_MODULE='services.${job}.main:app' bash")
    result = simulate(job: job, labels: labels, haproxy: 'green backup')
    assert result.failure == null
    def expectedTrace = ["standby-off ${job} ${job}-server ${port}", "deploy blue omni_${job}/incoming/${release}",
                            "switch 192.168.0.127 ${job} ${job}-server ${port}", "deploy green omni_${job}/incoming/${release}",
                            "standby-on ${job} ${job}-server ${port}"]*.toString()
    if (job == 'user') expectedTrace += ['ensure-behavior-route user user-server 8002']
    assert result.trace == expectedTrace
    result = simulate(job: job, labels: both, haproxy: 'none none')
    assert result.failure == null && result.trace.isEmpty()
}

// 실패하면 그 뒤 배포·전환은 하지 않고, 서버의 배포가 끝나기를 기다린 뒤 복구를 시도한다.
def all = ['standby-off', 'deploy', 'switch', 'deploy']
[['standby-off', 1, 0], ['deploy blue', 2, 1], ['switch 192.168.0.127', 3, 1], ['deploy green', 4, 2]].each { failAt, count, waits ->
    result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: failAt)
    assert result.failure.startsWith('SSH 작업 실패')
    assert result.steps == all.take(count) + ['wait'] * waits + ['standby-restore']
    assert result.notice.contains('order(8004) 켜짐')
}
// 예비 서버를 빼지 못하고 중단하면(버전 확인 실패 등) 배포하지 않고, 설정이 배포 전과 같다고 알린다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: 'standby-off', failAlso: 'standby-restore')
assert result.failure.startsWith('SSH 작업 실패') && result.steps == ['standby-off', 'standby-restore']
assert result.notice.contains('order(8004) 설정 유지') && !result.notice.contains('확신할 수 없습니다')
assert !result.commands.any { it.contains('--allow-unknown-revision') } // 사람이 직접 실행할 때만 쓴다
// 그사이 활성 서버가 바뀌었거나 배포를 시작한 뒤라면 그대로라고 말하지 않는다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'blue backup', failAt: 'standby-off', failAlso: 'standby-restore')
assert result.notice.contains('확신할 수 없습니다')
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: 'deploy blue', failAlso: 'standby-restore')
assert result.notice.contains('확신할 수 없습니다')
// 첫 대상에 SSH로 연결하지 못하면 배포가 시작되지 않았으므로 바로 복구한다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', unreachable: '192.168.0.127')
assert result.failure == 'SSH 접속 불가' && result.steps == ['standby-off', 'standby-restore']
assert result.notice.contains('order(8004) 켜짐')
// 빌드를 중단해도 복구한다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', abortAt: 'deploy blue')
assert result.failure == '중단' && result.steps == ['standby-off', 'deploy', 'wait', 'standby-restore']

// 복구하지 못하면 꺼져 있다는 것과 수동 복구가 필요하다는 것을 알린다.
['standby-restore', 'wait blue'].each { failAlso ->
    result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green disabled', failAt: 'deploy blue', failAlso: failAlso)
    assert result.steps.contains('standby-restore') == (failAlso == 'standby-restore')
    assert result.notice.contains('order(8004) 꺼짐') && result.notice.contains('수동 복구가 필요')
}
result = simulate(job: 'order', labels: both, haproxy: 'green backup', failAt: 'deploy blue')
assert result.notice.contains('확신할 수 없습니다')
// 배포 전부터 꺼져 있었으면 켜지 않고 알리기만 한다. 자동 전환을 쓰지 않는 통합 앱은 알리지 않는다.
result = simulate(job: 'order', labels: both, haproxy: 'green disabled', haproxyAfter: 'green disabled', failAt: 'deploy blue')
assert result.steps == ['deploy'] && result.notice.contains('꺼짐')
result = simulate(job: 'backend', labels: both, haproxy: 'green disabled', failAt: 'deploy blue')
assert result.failure && result.steps == ['deploy'] && result.notice == ''

// 배포에 실패한 서버가 배포 전 버전인지 먼저 확인하고, 확인했을 때만 예비 서버로 되돌린다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: 'deploy blue')
assert result.checks == ['blue'] && result.rollback.contains('fastapi-blue') && !result.rollback.contains('복구 미확인')
def check = result.commands.find { it.contains('.deploy_result') }
assert check.contains("'${release} unchanged'|'${release} restored')") && check.contains("lock='/home/test/omni_order/.deploy.lock'")
assert result.commands.indexOf(check) < result.commands.findIndexOf { it.contains('standby-restore') }
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green disabled', failAt: 'deploy blue', unverified: true)
assert result.steps == ['standby-off', 'deploy'] && !result.commands.any { it.contains('standby-restore') }
assert result.notice.contains('order(8004) 꺼짐') && result.notice.contains('수동 복구가 필요')
assert result.checks == ['blue'] && result.rollback.contains('복구 미확인') && result.rollback.contains('수동으로 롤백')
// 배포 중 SSH 연결이 끊겨 결과를 읽지 못해도 되돌리지 않고 알린다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green disabled', failAt: 'deploy blue', lostAfterDeploy: '192.168.0.127')
assert result.failure.startsWith('SSH 작업 실패') && result.steps == ['standby-off', 'deploy'] && result.checks.isEmpty()
assert result.rollback.contains('복구 미확인') && result.notice.contains('order(8004) 꺼짐')
// 롤백은 확인했지만 예비 서버 복구가 실패하면 두 결과를 따로 알린다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green disabled', failAt: 'deploy blue', failAlso: 'standby-restore')
assert result.checks == ['blue'] && !result.rollback.contains('복구 미확인') && result.notice.contains('order(8004) 꺼짐')
// 통합 앱도 확인하고, 두 번째 서버에서 실패하면 그 서버를 확인한다.
result = simulate(job: 'backend', labels: both, haproxy: 'green disabled', failAt: 'deploy green')
assert result.checks == ['green'] && result.rollback.contains('fastapi-green')
// 배포가 아니라 전환에서 실패했거나 성공했으면 확인하지 않는다.
['switch 192.168.0.127', null].each { failAt ->
    result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: failAt)
    assert result.checks.isEmpty() && result.rollback == ''
}

// 서비스 라벨과 색상 라벨이 같은 PR에 있어야 배포한다.
['#1|backend blue\n', '#1|order\n', '#1|order\n#2|backend blue\n', '#1|border blue\n', ''].each { labels ->
    result = simulate(job: 'order', labels: labels, haproxy: 'blue disabled')
    assert result.failure == null && result.trace.isEmpty()
}
result = simulate(job: 'backend', labels: '#1|order blue\n', haproxy: 'blue disabled')
assert result.trace.isEmpty()

// 배포하지 않은 이유를 빌드 설명에 남겨, 성공한 빌드를 배포 완료로 오해하지 않게 한다.
['#1|inventory\n#2|backend blue\n#3|infra inventory\n': '배포 생략 — 색상 라벨 없음 (#1, #3)',
 '#1|backend blue\n': '배포 대상 아님 — inventory 라벨 없음',
 '': '배포 대상 아님 — 머지된 PR 없음'].each { labels, description ->
    result = simulate(job: 'inventory', labels: labels, haproxy: 'none none')
    assert result.failure == null && result.trace.isEmpty()
    assert result.build.description == description
}
// 배포를 마치면 배포한 서버(배포한 순서)와 커밋, 배포를 시작하게 한 PR을 남긴다.
// main 전체를 배포하므로, 색상 라벨이 없어도 함께 배포되는 같은 서비스의 PR은 로그에 남긴다.
result = simulate(job: 'inventory', labels: '#1|inventory\n#2|inventory blue green\n', haproxy: 'none none')
assert result.build.description == '배포 완료: mlo-01-fastapi-blue, mlo-01-fastapi-green (커밋 aaaaaaa, 배포 트리거 #2)'
assert result.logs.contains('색상 라벨이 없지만 이번 커밋에 포함된 inventory PR: #1')
result = simulate(job: 'backend', labels: both, haproxy: 'blue disabled')
assert result.build.description == '배포 완료: mlo-01-fastapi-green, mlo-01-fastapi-blue (커밋 aaaaaaa, 배포 트리거 #1)'
assert !result.logs.any { it.contains('색상 라벨이 없지만') }
// 배포에 실패하면 완료라고 적지 않는다.
result = simulate(job: 'order', labels: both, haproxy: 'green backup', haproxyAfter: 'green backup', failAt: 'deploy blue')
assert result.failure && !result.build.description.contains('완료')

// 모르는 작업 이름이면 아무것도 하지 않고 실패한다.
result = simulate(job: 'backend-copy', labels: both, haproxy: 'blue disabled')
assert result.failure.contains('알 수 없는 작업 이름') && result.trace.isEmpty()

println '백엔드 파이프라인 테스트 통과'
