terraform {
  backend "gcs" {
    prefix = "m2/prod"
  }
}
