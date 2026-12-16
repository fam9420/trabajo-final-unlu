resource "google_service_account" "ci_writer" {
  account_id   = "ci-artifact-writer"
  display_name = "CI: push de imágenes a Artifact Registry"
}

resource "google_project_iam_member" "ci_writer_ar" {
  project = var.project_id
  role    = "roles/artifactregistry.writer"
  member  = "serviceAccount:${google_service_account.ci_writer.email}"
}

resource "google_service_account" "deployer" {
  account_id   = "gh-deployer"
  display_name = "CD: terraform apply + helm"
}

locals {
  deploy_roles = [
    "roles/compute.admin",
    "roles/container.admin",
    "roles/artifactregistry.admin",
    "roles/iam.serviceAccountUser",
    "roles/storage.admin",
  ]
}

resource "google_project_iam_member" "deployer_roles" {
  for_each = toset(local.deploy_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.deployer.email}"
}

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github-pool"
  display_name              = "GitHub Actions"
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-provider"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
    "attribute.ref"        = "assertion.ref"
  }

  attribute_condition = "assertion.repository == \"${var.github_repo}\""

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

locals {
  wif_member = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repo}"
}

resource "google_service_account_iam_member" "ci_writer_wif" {
  service_account_id = google_service_account.ci_writer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.wif_member
}

resource "google_service_account_iam_member" "deployer_wif" {
  service_account_id = google_service_account.deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.wif_member
}

resource "google_billing_budget" "monthly" {
  count           = var.billing_account == "" ? 0 : 1
  billing_account = var.billing_account
  display_name    = "M2 monthly budget"

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(ceil(var.budget_amount))
    }
  }

  budget_filter {
    projects = ["projects/${var.project_id}"]
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.9
  }
  threshold_rules {
    threshold_percent = 1.0
  }
}
