output "ci_artifact_writer_email" {
  value = google_service_account.ci_writer.email
}

output "deployer_email" {
  value = google_service_account.deployer.email
}

output "workload_identity_provider" {
  value = google_iam_workload_identity_pool_provider.github.name
}
