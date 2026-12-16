pipeline {
  agent any
  options { disableConcurrentBuilds() }
  parameters {
    choice(name: 'TARGET', choices: ['private', 'public-ec2', 'public-lambda'], description: 'Where to deploy')
    string(name: 'EC2_HOST', defaultValue: '', description: 'EC2 public IP')
  }
  environment {
    IMAGE = "omkardocker063/hybridapp:${BUILD_NUMBER}"
    KUBECONFIG = '/var/lib/jenkins/.kube/config'
  }
  stages {
    stage('Test') {
      steps { sh '''python3 -c "import app; assert app.handler(None, None)['statusCode'] == 200"''' }
    }
    stage('Build and push image') {
      when { expression { params.TARGET != 'public-lambda' } }
      steps {
        withCredentials([usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'U', passwordVariable: 'P')]) {
          sh '''
            echo "$P" | docker login -u "$U" --password-stdin
            docker build -t $IMAGE .
            docker push $IMAGE
            docker save $IMAGE | sudo /usr/local/bin/k3s ctr images import -
          '''
        }
      }
    }
    stage('Private: Kubernetes') {
      when { expression { params.TARGET == 'private' } }
      steps {
        sh '''
          sed "s|IMAGE_NAME|$IMAGE|" k8s.yaml | kubectl apply --validate=false -f -
          kubectl rollout status deployment/web --timeout=300s
        '''
      }
    }
    stage('Public: EC2') {
      when { expression { params.TARGET == 'public-ec2' } }
      steps {
        sshagent(['ec2-key']) {
          sh '''
            ssh -o StrictHostKeyChecking=accept-new ubuntu@$EC2_HOST "docker pull $IMAGE && (docker rm -f web || true) && docker run -d --name web --restart unless-stopped -p 80:8000 $IMAGE"
          '''
        }
      }
    }
    stage('Public: Lambda') {
      when { expression { params.TARGET == 'public-lambda' } }
      steps {
        withCredentials([string(credentialsId: 'aws-id', variable: 'AWS_ACCESS_KEY_ID'),
                         string(credentialsId: 'aws-secret', variable: 'AWS_SECRET_ACCESS_KEY')]) {
          sh '''
            python3 lambda_deploy.py
          '''
        }
      }
    }
  }
}


