// Shared by the labelled frontend pipeline and the manual recovery job.
def publish() {
    if (!(env.RELEASE ==~ /[0-9a-f]{40}-[0-9]+/)) { error('Invalid admin release') }
    sh '''
        set -eu
        cd frontend/dist_admin
        test -s index.html
        test ! -e shop
        test -z "$(find . ! -type f ! -type d -print -quit)"
        echo "<!-- omni-admin $RELEASE -->" >> index.html
        sha256sum index.html assets/* > manifest.sha256
    '''
    def digest = sh(script: 'sha256sum frontend/dist_admin/manifest.sha256 | cut -d " " -f1', returnStdout: true).trim()
    if (!(digest ==~ /[0-9a-f]{64}/)) { error('Invalid admin manifest') }

    def inactive = readInactiveColor()
    if (!(inactive in ['blue','green'])) { error('Unexpected HAProxy state') }
    def active = inactive == 'blue' ? 'green' : 'blue'
    for (color in [inactive, active]) {
        if (color == active && readInactiveColor() != inactive) {
            error('HAProxy changed during admin deployment')
        }
        def ip = color == 'blue' ? '192.168.0.125' : '192.168.0.126'
        def command = "bash -s -- ${ip} ${env.RELEASE} ${digest} <<'OMNI_ADMIN'\n" +
            readFile('infra/jenkins/frontend/admin/publish.sh') + "\nOMNI_ADMIN"
        echo "Publishing admin ${env.RELEASE} to ${color}"
        sshPublisher(failOnError: true, continueOnError: false, publishers: [
            sshPublisherDesc(configName: "mlo-01-nginx-${color}", transfers: [
                sshTransfer(sourceFiles: 'frontend/dist_admin/**', removePrefix: 'frontend/dist_admin',
                    remoteDirectory: "omni-admin-${env.RELEASE}", execCommand: command,
                    execTimeout: 300000, usePty: false, flatten: false, cleanRemote: false)
            ])
        ])
        if (currentBuild.currentResult != 'SUCCESS') { error("Admin deploy failed: ${ip}") }
    }
}

def readInactiveColor() {
    return sh(script: 'python3 infra/jenkins/frontend/inactive_color.py', returnStdout: true).trim()
}

return this
