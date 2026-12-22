pipeline {
  agent any

  options {
    timestamps()
    disableConcurrentBuilds()
    skipDefaultCheckout()
    timeout(time: 30, unit: 'MINUTES')
  }

  triggers { githubPush() }

  parameters {
    string(name: 'ROLLBACK_TAG', defaultValue: '',
           description: 'Leave empty for a normal build. To recover, enter a known-good image tag.')
  }

  // DOCKER_IMAGE, DOCKERHUB_CREDENTIAL_ID, RESOURCE_GROUP, WEBAPP_NAME and APP_URL are global variables
  // set in Manage Jenkins > System, so the same file works for any environment.

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script {
          env.GIT_SHA = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
          env.ROLLBACK = params.ROLLBACK_TAG?.trim() ?: ''
          if (env.ROLLBACK && !(env.ROLLBACK ==~ /(jenkins|gha)-[0-9a-f]{40}/)) {
            error('ROLLBACK_TAG must look like jenkins-<sha> or gha-<sha>')
          }
          env.TAG = env.ROLLBACK ?: "jenkins-${env.GIT_SHA}"
          env.EXPECTED_SHA = env.TAG.replaceFirst(/^(jenkins|gha)-/, '')
        }
      }
    }

    stage('Install dependencies') {
      when { expression { !env.ROLLBACK } }
      steps {
        sh '''
          python3 -m venv .venv
          .venv/bin/pip install --quiet -r requirements-dev.txt
        '''
      }
    }

    stage('Build') {
      when { expression { !env.ROLLBACK } }
      steps {
        sh '''
          .venv/bin/python -m compileall -q app wsgi.py
          .venv/bin/flask --app wsgi routes
        '''
      }
    }

    stage('Test') {
      when { expression { !env.ROLLBACK } }
      steps { sh '.venv/bin/pytest -v --junitxml=reports/tests.xml' }
      post { always { junit 'reports/tests.xml' } }
    }

    stage('Docker build') {
      when { expression { !env.ROLLBACK } }
      steps {
        sh 'docker build --build-arg GIT_SHA="$GIT_SHA" --build-arg BUILT_BY=Jenkins -t "$DOCKER_IMAGE:$TAG" .'
      }
    }

    stage('Publish image') {
      when { expression { !env.ROLLBACK } }
      steps {
        withCredentials([usernamePassword(credentialsId: env.DOCKERHUB_CREDENTIAL_ID,
            usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_TOKEN')]) {
          sh '''
            echo "$DOCKER_TOKEN" | docker login -u "$DOCKER_USER" --password-stdin
            docker push "$DOCKER_IMAGE:$TAG"
          '''
        }
      }
      post { always { sh 'docker logout' } }
    }

    stage('Deploy to Azure') {
      steps {
        // The Jenkins VM's managed identity signs in, so no Azure secret is stored.
        sh '''
          az login --identity --output none
          IMAGE="$DOCKER_IMAGE:$TAG" ./scripts/deploy.sh
        '''
      }
    }

    stage('Verify') {
      steps { sh './scripts/verify.sh "$APP_URL" "$EXPECTED_SHA"' }
    }
  }

  post {
    success { echo "Deployed ${env.TAG}" }
    failure { echo 'Pipeline failed. Read the first red stage, then its log.' }
    cleanup { sh 'docker image prune -f || true' }
  }
}
