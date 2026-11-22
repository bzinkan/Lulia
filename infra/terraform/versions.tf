terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.90, < 7.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Created once by infra/bootstrap/create_state_bucket.ps1. Private, versioned, encrypted.
  backend "s3" {
    bucket       = "lulia-terraform-state"
    key          = "prod/terraform.tfstate"
    region       = "us-east-1"
    profile      = "lulia" # never the machine's default login, which belongs to another product
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  # The account is shared. Refusing every other account, and using Lulia's own
  # profile, keeps a stray credential from touching another product.
  allowed_account_ids = [var.aws_account_id]
  profile             = var.aws_profile

  default_tags {
    tags = {
      Project     = "Lulia"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
