# Let the GitHub role into the cluster, as a member of "deployers"
resource "aws_eks_access_entry" "github" {
  cluster_name      = aws_eks_cluster.main.name
  principal_arn     = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/kube-medic-github"
  kubernetes_groups = ["deployers"]
}