provider "aws" {
}

terraform {
  backend "s3" {
  }
}

module "etl_partner_buzzrx_bucket_name" {
  source = "s3::https://s3.amazonaws.com/hippo-tf/modules.zip//wrappers/utils/resource-name/v3"
  name   = "etl-partner-buzzrx"
}

module "etl_partner_buzzrx_tags" {
  source                 = "s3::https://s3.amazonaws.com/hippo-tf/modules.zip//wrappers/utils/resource-tags/v6"
  module_name            = "etl"
  contains_PHI_data      = "false"
  contains_PII_data      = "false"
  contains_PCI_data      = "false"
  data_classification    = "confidential"
  data_owner             = "Alex Talashkevich"
}

module "logs_bucket_name" {
  source = "s3::https://s3.amazonaws.com/hippo-tf/modules.zip//wrappers/utils/resource-name/v3"
  name   = "hippo-access-logs"
}

module "s3_etl_partner_buzzrx_bucket" {
  source      = "s3::https://s3.amazonaws.com/hippo-tf/modules.zip//wrappers/storage/s3-bucket/v7"
  bucket_name = module.etl_partner_buzzrx_bucket_name.qualified_name
  logs_bucket = module.logs_bucket_name.qualified_name
  tags        = module.etl_partner_buzzrx_tags.default
}
