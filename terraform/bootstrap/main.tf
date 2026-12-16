provider "google" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true
}

module "ci_oidc" {
  source = "../modules/ci-oidc"

  project_id      = var.project_id
  github_repo     = var.github_repo
  billing_account = var.billing_account
  budget_amount   = var.budget_amount
}
