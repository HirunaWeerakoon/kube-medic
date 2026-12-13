# Deploy the latest main branch to the cluster
git switch main
git pull
$tag = git rev-parse HEAD

# Stop if the pipeline hasn't pushed this image yet
aws ecr describe-images --repository-name kube-medic --region us-east-1 --image-ids imageTag=$tag | Out-Null
if ($LASTEXITCODE -ne 0) { throw "No image for $tag yet. Wait for the push job to go green." }

# Put the new tag into the deployment file
$file = "k8s/deployment.yaml"
(Get-Content $file) -replace 'kube-medic:[0-9a-f]{40}', "kube-medic:$tag" | Set-Content $file -Encoding ascii

kubectl apply -f $file
kubectl rollout status deployment/kube-medic -n kube-medic