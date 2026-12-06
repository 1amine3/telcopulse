locals {
  config = yamldecode(file("${path.module}/../config/pipeline.yaml"))
}