import pandas as pd
import numpy as np

from hippo import logger
from hippo.exporters import Registry
from hippo.exporters import fs as fs_exporter
from hippo.exporters import s3 as s3_exporter
from hippo.exporters import redshift as redshift_exporter
from sources.models import BrandChannelNdcConfig, ConfigList
from sources.brand_routing_rules import pull_brand_routing_rules
from hippo.sources.s3 import S3Downloader
from hippo.sources.metadata import Metadata
from transform import brand_routing_config
from hippo.exporters.historical import HistoricalExporter


log = logger.getLogger('brand_routing_config')


def run(s3_bucket, brand_routing_config_prefix, redshift_job_name, s3_exporter_enabled, medications_bucket,
        redshift_exporter_enabled, redshift_db_groups, redshift_schema, execution_date, medications_prefix,
        partners_bucket, clients_prefix, historic_data_prefix, pharmacies_bucket, pharmacies_prefix,
        historical_s3_exporter_enabled, **kwargs):
    days_delta = 1 if historical_s3_exporter_enabled else 2
    metadata_df = S3Downloader(s3_bucket, 'data/buzzrx', 'metadata').pull()[0]

    brands_config_df = S3Downloader(
        s3_bucket, None, None,
        Metadata(metadata_df[metadata_df['dataset_name'] == 'OUI Brands Config'], execution_date)).pull()[0]
    drug_ndcs_df = S3Downloader(medications_bucket, medications_prefix, 'drug_ndcs').pull(days_delta=days_delta)[0]
    pharmacy_df = S3Downloader(pharmacies_bucket, pharmacies_prefix, 'pharmacy').pull(days_delta=days_delta)[0]
    clients_df = S3Downloader(partners_bucket, clients_prefix, 'clients').pull()[0]
    rejected_last_quarter_ndcs_df = S3Downloader(s3_bucket, brand_routing_config_prefix, 'rejections').pull()[0]

    schedule_b_brands_file_bytes = S3Downloader(
        s3_bucket, None, None,
        Metadata(metadata_df[metadata_df['dataset_name'] == 'Schedule B'], execution_date)).pull_bytes_raw()

    ndcs_rules_df = brand_routing_config.process_ndc_rules(
        brands_config_df, execution_date, drug_ndcs_df, rejected_last_quarter_ndcs_df, schedule_b_brands_file_bytes
    )

    brand_channel_distribution_pricing_client_name_config_df, brand_channel_distribution_ndc_config_df, brand_channel_distribution_chain_name_config_df, brand_channel_distribution_config_df = pull_brand_routing_rules(list(ndcs_rules_df['ndc'].unique()), clients_df, pharmacy_df)

    ndcs_rules_v2_df = brand_channel_distribution_config_df[['brand_channel_name']].drop_duplicates().merge(
        ndcs_rules_df,
        how='cross'
    )

    ## export registry
    historical_redshift_exporter = redshift_exporter.RedshiftExporter(
        s3_bucket, historic_data_prefix, "historical_data_partner_buzzrx",
        redshift_table_suffix='history', enabled=redshift_exporter_enabled, redshift_col_length=128
    )

    export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter("/tmp")) \
        .add_exporter('s3', s3_exporter.S3Exporter(s3_bucket, brand_routing_config_prefix, enabled=s3_exporter_enabled)) \
        .add_exporter('s3_parquet', s3_exporter.S3Exporter(s3_bucket, brand_routing_config_prefix, format='parquet', enabled=s3_exporter_enabled)) \
        .add_exporter('redshift', redshift_exporter.RedshiftExporter(
        s3_bucket, brand_routing_config_prefix,
        job_name=redshift_job_name, db_groups=redshift_db_groups,
        schema=redshift_schema, enabled=redshift_exporter_enabled
    )) \
        .add_exporter('historical', HistoricalExporter(
        s3_bucket, historic_data_prefix, export_date=f"{execution_date}T10:00:00",
        redshift_exporter=historical_redshift_exporter,
        enabled=historical_s3_exporter_enabled
    ))
    to_export = {
        'brand_channel_distribution_config': {
            'dataframe': brand_channel_distribution_config_df,
            'skip_historical': True,
            'df_key': ['ndc', 'pricing_client_name', 'chain_name']
        },
        'brand_channel_distribution_pricing_client_name_config': {
            'dataframe': brand_channel_distribution_pricing_client_name_config_df,
            'df_key': ['pricing_client_name']
        },
        'brand_channel_distribution_ndc_config': {
            'dataframe': brand_channel_distribution_ndc_config_df,
            'df_key': ['ndc']
        },
        'brand_channel_distribution_chain_name_config': {
            'dataframe': brand_channel_distribution_chain_name_config_df,
            'df_key': ['chain_name']
        },
        'brand_channel_ndc_config_v2': {
            'dataframe': ndcs_rules_v2_df,
            'df_key': ['ndc', 'brand_channel_name', 'min_quantity', 'max_quantity', 'min_ds', 'max_ds']
        }
    }
    for name, df_values in to_export.items():
        export.emit(name, **df_values)

    ConfigList(configs = ndcs_rules_df.to_dict('records'))

