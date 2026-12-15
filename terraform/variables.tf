locals {
  config = yamldecode(file("${path.module}/../config/pipeline.yaml"))
}
variable "image_tag" {
  type        = string
  description = "Tag de version des images Docker dans Artifact Registry"
  default     = "v1"
}

variable "enable_composer" {
  type        = bool
  description = "Active ou détruit l'environnement Cloud Composer 3 (facturé à l'heure)"
  default     = false
}