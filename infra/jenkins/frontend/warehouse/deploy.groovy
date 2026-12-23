// 가상 물류센터(frontend/warehouse)를 두 Nginx 서버의 관리자 루트 아래 /warehouse/에 게시한다.
def publish() {
    if (!(env.RELEASE ==~ /[0-9a-f]{40}-[0-9]+/)) { error('Invalid warehouse release') }
    sh '''
        set -eu
        cd frontend/warehouse/dist
        # --base 없이 빌드하면 /warehouse/ 아래에서 화면이 뜨지 않는다.
        grep -q 'src="/warehouse/assets/' index.html
        test -z "$(find . ! -type f ! -type d -print -quit)"
        echo "<!-- omni-warehouse $RELEASE -->" >> index.html
        find . -type f ! -name manifest.sha256 -print0 | sort -z | xargs -0 sha256sum > ../manifest.sha256
        mv ../manifest.sha256 manifest.sha256
    '''
    def digest = sh(script: 'sha256sum frontend/warehouse/dist/manifest.sha256 | cut -d " " -f1', returnStdout: true).trim()
    if (!(digest ==~ /[0-9a-f]{64}/)) { error('Invalid warehouse manifest') }

    def inactive = readInactiveColor()
    if (!(inactive in ['blue','green'])) { error('Unexpected HAProxy state') }
    def active = inactive == 'blue' ? 'green' : 'blue'
    for (color in [inactive, active]) {
        if (color == active && readInactiveColor() != inactive) {
            error('HAProxy changed during warehouse deployment')
        }
        def ip = color == 'blue' ? '192.168.0.125' : '192.168.0.126'
        def command = "bash -s -- ${ip} ${env.RELEASE} ${digest} <<'OMNI_WAREHOUSE'\n" +
            readFile('infra/jenkins/frontend/warehouse/publish.sh') + "\nOMNI_WAREHOUSE"
        echo "Publishing warehouse ${env.RELEASE} to ${color}"
        sshPublisher(failOnError: true, continueOnError: false, publishers: [
            sshPublisherDesc(configName: "mlo-01-nginx-${color}", transfers: [
                sshTransfer(sourceFiles: 'frontend/warehouse/dist/**', removePrefix: 'frontend/warehouse/dist',
                    remoteDirectory: "omni-stage-warehouse-${env.RELEASE}", execCommand: command,
                    execTimeout: 300000, usePty: false, flatten: false, cleanRemote: false)
            ])
        ])
        if (currentBuild.currentResult != 'SUCCESS') { error("Warehouse deploy failed: ${ip}") }
    }
    sh '''
        set -eu
        curl --noproxy '*' -fsS --max-time 10 https://admin.omni.o-r.kr/warehouse/ | cmp - frontend/warehouse/dist/index.html
    '''
}

def readInactiveColor() {
    return sh(script: 'python3 infra/jenkins/frontend/inactive_color.py', returnStdout: true).trim()
}

return this
