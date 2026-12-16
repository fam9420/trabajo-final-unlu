output "ci_artifact_writer_email" {
  value = module.ci_oidc.ci_artifact_writer_email
}

output "deployer_email" {
  value = module.ci_oidc.deployer_email
}

output "workload_identity_provider" {
  value = module.ci_oidc.workload_identity_provider
}
