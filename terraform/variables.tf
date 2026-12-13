locals {
  config = yamldecode(file("${path.module}/../config/pipeline.yaml"))
}
variable "image_tag" {
  type        = string
  description = "Tag de version des images Docker dans Artifact Registry"
  default     = "v1"
}