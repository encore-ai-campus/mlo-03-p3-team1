// Run from the repository root with Groovy. Never execute SSH, shell or HTTP calls.
def simulate(String labels, String standby, String failure = '', boolean manual = false) {
    def trace = []
    def proxyModes = []
    def vars = new Binding([
        env: [BUILD_NUMBER:'42'], currentBuild:[currentResult:'SUCCESS'], any:'any', scm:[:]
    ])
    def shell = new GroovyShell(vars)
    shell.classLoader.parseClass('package hudson; class AbortException extends Exception {}')
    def enabled = true
    def record = { String step ->
        trace << step
        if (step == failure || (failure == 'recheck' && step == 'verify' && trace.count('verify') == 2)) {
            throw new IllegalStateException(failure)
        }
    }
    ['pipeline','stages','script'].each { name -> vars[name] = { Closure body -> body() } }
    ['agent','options','triggers','echo','checkout'].each { name -> vars[name] = { arg -> [:] } }
    def notifyHandlers = []
    vars.post = { Closure body -> body() }
    vars.unsuccessful = { Closure body -> notifyHandlers << body }
    vars.deleteDir = { -> }
    vars.error = { message -> throw new IllegalStateException(message) }
    vars.stage = { name, body -> enabled = true; body() }
    vars.expression = { body -> body() }
    vars.when = { body -> enabled = body() }
    vars.steps = { body -> if (enabled) body() }
    vars.load = { path -> shell.evaluate(new File(path)) }
    vars.readFile = { path -> new File(path).getText('UTF-8') }
    vars.sh = { arg ->
        def cmd = arg instanceof Map ? arg.script : arg
        if (cmd == 'git rev-parse HEAD') return 'a'*40
        if (cmd.contains('def select(prs)')) return labels
        if (cmd.contains('npm ci')) {
            // 독립 앱 구조: 관리자는 frontend/admin, 쇼핑몰은 frontend/shop에서 각자 빌드한다.
            assert cmd.contains('cd frontend/admin') || cmd.contains('cd ../admin && npm ci && npm run build')
            assert !cmd.contains('build:admin') && !cmd.contains('build:user')
            if (!manual) {
                assert cmd.contains('cd frontend/shop') && cmd.contains('cp -R dist ../../omni-upload')
                assert cmd.contains('cd frontend/warehouse') && cmd.contains('npm run build -- --base=/warehouse/')
            }
            record('build')
        }
        if (cmd.startsWith('sha256sum frontend/')) {
            if (cmd.contains('frontend/warehouse/')) return 'c'*64
            assert cmd.startsWith(manual || cmd.contains('manifest') ? 'sha256sum frontend/admin/dist/' : 'sha256sum frontend/shop/dist/')
        }
        if (cmd.startsWith('sha256sum ')) return 'b'*64
        if (cmd.contains('inactive_color.py')) return standby
        if (cmd.contains('check_admin.sh')) {
            assert cmd.endsWith(' frontend/admin/dist/index.html')
            record('verify')
        }
        if (cmd.contains('https://admin.omni.o-r.kr/warehouse/')) {
            assert cmd.contains('cmp - frontend/warehouse/dist/index.html')
            record('verify-warehouse')
        }
    }
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body -> body() }
    vars.sshTransfer = { args -> args }
    vars.sshPublisherDesc = { args -> args }
    vars.sshPublisher = { args ->
        def target = args.publishers.first()
        def transfer = target.transfers.first()
        def color = target.configName.tokenize('-').last()
        def proxy = transfer.execCommand =~ /admin\.sock (inspect-only|inspect) /
        if (proxy.find()) proxyModes << proxy.group(1)
        if (transfer.sourceFiles == 'frontend/admin/dist/**') {
            assert transfer.removePrefix == 'frontend/admin/dist'
            assert transfer.remoteDirectory == "omni-admin-${vars.env.RELEASE}"
            assert transfer.execCommand.contains("bash -s -- 192.168.0.")
            assert args.failOnError && !args.continueOnError
            record("admin-${color}")
        } else if (transfer.sourceFiles == 'frontend/warehouse/dist/**') {
            assert transfer.removePrefix == 'frontend/warehouse/dist'
            assert transfer.remoteDirectory == "omni-stage-warehouse-${vars.env.RELEASE}"
            assert transfer.execCommand.contains("bash -s -- 192.168.0.${color == 'blue' ? 125 : 126} ${vars.env.RELEASE} ${'c'*64} ")
            assert args.failOnError && !args.continueOnError
            record("warehouse-${color}")
        } else if (transfer.sourceFiles == 'omni-upload/**') {
            record("www-${color}")
        } else if (transfer.execCommand.contains('admin.sock switch ')) {
            record('switch')
        }
    }
    try {
        shell.evaluate(new File('infra/jenkins/frontend/' + (manual ? 'admin/' : '') + 'Jenkinsfile'))
        assert !failure
        assert notifyHandlers.size() == 1
        if (!manual && labels.startsWith('none|admin|')) assert proxyModes == ['inspect-only']
        if (!manual && labels.startsWith('blue|noadmin|nowarehouse|')) assert proxyModes == ['inspect']
    } catch (IllegalStateException ex) {
        assert failure && ex.message == failure
    }
    return trace
}

// Calls notifyDiscord() from a Jenkinsfile with mocked steps and returns what it would send.
def notify(String file, String result, boolean sendFails = false) {
    def sent = [credentials: null, env: null, script: null, echo: []]
    def vars = new Binding([
        env: [ROLLBACK_NOTICE: '롤백 확인 안내', FAILOVER_NOTICE: '자동 장애 전환 안내'],
        currentBuild: [currentResult: result, description: 'main -> mlo-01-vue-blue']
    ])
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body -> sent.credentials = list; body() }
    vars.withEnv = { list, Closure body -> sent.env = list.collect { it.toString() }; body() }
    vars.sh = { cmd -> sent.script = cmd; if (sendFails) throw new IllegalStateException('script returned exit code 1') }
    vars.echo = { msg -> sent.echo << msg.toString() }
    def shell = new GroovyShell(vars)
    shell.classLoader.parseClass('package hudson; class AbortException extends Exception {}')
    def script = shell.parse(new File(file))
    script.notifyDiscord()
    return sent
}

['infra/jenkins/frontend/Jenkinsfile', 'infra/jenkins/frontend/admin/Jenkinsfile', 'infra/jenkins/backend/Jenkinsfile'].each { file ->
    def sent = notify(file, 'FAILURE')
    assert sent.credentials == [[credentialsId: 'discord-webhook-url', variable: 'DISCORD_WEBHOOK_URL']]
    // 백엔드는 롤백 확인 결과와 자동 장애 전환 상태도 함께 알린다.
    def failover = file.contains('/backend/') ? ['NOTIFY_ROLLBACK=롤백 확인 안내', 'NOTIFY_FAILOVER=자동 장애 전환 안내'] : []
    assert sent.env == ['NOTIFY_STATUS=실패', 'NOTIFY_DETAIL=main -> mlo-01-vue-blue'] + failover
    // The webhook URL is read inside the shell from the environment, never interpolated into the script.
    assert sent.script.contains('env["DISCORD_WEBHOOK_URL"]') && !sent.script.contains('${')
    assert sent.script.contains('"\\n".join(') && sent.script.contains('"allowed_mentions": {"parse": []}')
    assert notify(file, 'ABORTED').env.first() == 'NOTIFY_STATUS=중단(타임아웃 포함)'
    assert notify(file, 'UNSTABLE').env.first() == 'NOTIFY_STATUS=불안정'
    // A failed notification is logged and does not raise.
    assert notify(file, 'FAILURE', true).echo.first().startsWith('Discord 알림 전송 실패')
}

// withGithubToken()으로 감싼 단계가 토큰이 있을 때와 없을 때 몇 번 실행되는지 확인한다.
def withToken(String file, boolean registered, boolean bodyFails = false) {
    def seen = [credentials: null, runs: 0, echo: [], result: null, error: null]
    def vars = new Binding([:])
    vars.string = { args -> args }
    vars.withCredentials = { list, Closure body ->
        seen.credentials = list
        if (!registered) throw new IllegalStateException('Could not find credentials entry')
        body()
    }
    vars.echo = { msg -> seen.echo << msg.toString() }
    def shell = new GroovyShell(vars)
    shell.classLoader.parseClass('package hudson; class AbortException extends Exception {}')
    def script = shell.parse(new File(file))
    try {
        seen.result = script.withGithubToken { seen.runs++; if (bodyFails) throw new IllegalStateException('HTTP 401'); 'labels' }
    } catch (IllegalStateException ex) {
        seen.error = ex.message
    }
    return seen
}

['infra/jenkins/frontend/Jenkinsfile', 'infra/jenkins/backend/Jenkinsfile'].each { file ->
    def ok = withToken(file, true)
    assert ok.credentials == [[credentialsId: 'github-api-token', variable: 'GITHUB_API_TOKEN']]
    assert ok.runs == 1 && ok.result == 'labels' && ok.echo.isEmpty()
    def missing = withToken(file, false)
    assert missing.runs == 1 && missing.result == 'labels' && missing.echo.size() == 1
    def failed = withToken(file, true, true)
    assert failed.runs == 1 && failed.error == 'HTTP 401'
}

assert simulate('skip','blue') == []
// 앱 라벨 없음(예전 방식): 관리자 + 쇼핑몰
assert simulate('green|admin|nowarehouse|#60','blue') == ['build','admin-blue','admin-green','verify','www-green']
assert simulate('blue|admin|nowarehouse|#60','blue') == ['build','admin-blue','admin-green','verify','www-blue','verify','switch']
assert simulate('blue,green|admin|nowarehouse|#60','green') == ['build','admin-green','admin-blue','verify','www-green','verify','switch','www-blue']
assert simulate('blue|admin|nowarehouse|#60','blue','admin-blue') == ['build','admin-blue']
assert simulate('blue|admin|nowarehouse|#60','blue','admin-green') == ['build','admin-blue','admin-green']
assert simulate('blue|admin|nowarehouse|#60','blue','verify') == ['build','admin-blue','admin-green','verify']
assert simulate('blue|admin|nowarehouse|#60','blue','recheck') == ['build','admin-blue','admin-green','verify','www-blue','verify']
assert simulate('blue|admin|nowarehouse|#60','unknown','Unexpected HAProxy state') == ['build']
// Shop만: 관리자 배포와 관리자 버전 확인 없이 쇼핑몰만
assert simulate('blue|noadmin|nowarehouse|#60','blue') == ['build','www-blue','switch']
assert simulate('blue,green|noadmin|nowarehouse|#60','green') == ['build','www-green','switch','www-blue']
assert simulate('green|noadmin|nowarehouse|#60','blue') == ['build','www-green']
// Admin만: 쇼핑몰 배포·트래픽 전환 없음
assert simulate('none|admin|nowarehouse|#60','blue') == ['build','admin-blue','admin-green','verify']
assert simulate('none|admin|nowarehouse|#60','green') == ['build','admin-green','admin-blue','verify']
// Warehouse만: 대기 → 활성 서버에 배포하고 쇼핑몰·관리자·트래픽은 건드리지 않음
assert simulate('none|noadmin|warehouse|#60','blue') == ['build','warehouse-blue','warehouse-green','verify-warehouse']
assert simulate('none|noadmin|warehouse|#60','green') == ['build','warehouse-green','warehouse-blue','verify-warehouse']
assert simulate('none|noadmin|warehouse|#60','blue','warehouse-blue') == ['build','warehouse-blue']
assert simulate('none|noadmin|warehouse|#60','blue','verify-warehouse') == ['build','warehouse-blue','warehouse-green','verify-warehouse']
assert simulate('none|noadmin|warehouse|#60','unknown','Unexpected HAProxy state') == ['build']
// 함께 배포할 때는 관리자·쇼핑몰이 끝난 뒤 마지막에 배포
assert simulate('blue|admin|warehouse|#60','blue') == ['build','admin-blue','admin-green','verify','www-blue','verify','switch','warehouse-blue','warehouse-green','verify-warehouse']
assert simulate('blue|admin|warehouse|#60','blue','www-blue') == ['build','admin-blue','admin-green','verify','www-blue']
assert simulate('','green','',true) == ['build','admin-green','admin-blue']
println 'Pipeline simulations passed'
