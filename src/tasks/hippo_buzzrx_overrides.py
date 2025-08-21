from hippo.sources.s3 import S3Downloader
from hippo.exporters import Registry
from hippo.exporters import fs as fs_exporter
from hippo.exporters import redshift as redshift_exporter
from hippo.exporters import s3 as s3_exporter
from sources.program_overrides import contract_rules

def run(
    s3_bucket, partner_overrides_prefix, price_bucket, formula_costs_export_prefix, redshift_schema,
    s3_exporter_enabled, redshift_exporter_enabled, execution_date, goodrx_bucket,
    brand_routing_config_prefix, reconciliation_bucket, lookups_popular_quantities_prefix, **kwargs
):

    brand_ndc_goodrx_config_df = S3Downloader(
        goodrx_bucket, brand_routing_config_prefix, 'brand_channel_ndc_config_v2'
    ).pull()[0]
    brand_ndc_buzzrx_config_df = S3Downloader(
        s3_bucket, brand_routing_config_prefix, 'brand_channel_ndc_config_v2'
    ).pull()[0]
    brand_channel_distribution_goodrx_config_df = S3Downloader(
        goodrx_bucket, brand_routing_config_prefix, 'brand_channel_distribution_config'
    ).pull()[0]
    brand_channel_distribution_buzzrx_config_df = S3Downloader(
        s3_bucket, brand_routing_config_prefix, 'brand_channel_distribution_config'
    ).pull()[0]
    lookups_ndc_quantity_popularity_df = S3Downloader(
        reconciliation_bucket, lookups_popular_quantities_prefix, 'lookups_ndc_quantity_popularity'
    ).pull()[0]

    ndc_costs_df = S3Downloader(
        price_bucket, formula_costs_export_prefix, 'ndc_costs_v2'
    ).pull(days_delta=1)[0]
    partner_data = contract_rules.pull_partner_margins()

    for pricing_client_name, data in partner_data.items():
        s3_prefix = f'{partner_overrides_prefix}/{pricing_client_name}/{execution_date}'
        _run_program(
            data, s3_bucket, s3_prefix,
            redshift_schema, f'hippo_{pricing_client_name}_partner', s3_exporter_enabled,
            redshift_exporter_enabled
        )

    pricing_clients_list = []
    pricing_clients_package = f'sources.program_overrides.pricing_clients'
    for pricing_client_name in contract_rules.list_packages(pricing_clients_package):
        pricing_clients_list.append(pricing_client_name)
    
    for pricing_client_name in pricing_clients_list:
        config = contract_rules.pull_contract_data(
            pricing_client_name,
            brand_ndc_goodrx_config_df=brand_ndc_goodrx_config_df, 
            brand_ndc_buzzrx_config_df=brand_ndc_buzzrx_config_df,
            brand_channel_distribution_buzzrx_config_df=brand_channel_distribution_buzzrx_config_df,
            brand_channel_distribution_goodrx_config_df=brand_channel_distribution_goodrx_config_df,
            ndc_costs_df=ndc_costs_df,
            lookups_ndc_quantity_popularity_df=lookups_ndc_quantity_popularity_df,
            **kwargs
        )

        for contract_name, program_dict in config.items():
            for program_name, data in program_dict.items():
                pbm_overrides_prefix = f'{partner_overrides_prefix}/{pricing_client_name}/pbm'
                s3_prefix = f'{pbm_overrides_prefix}/{contract_name}/{program_name}/{execution_date}'
                _run_program(
                    data, s3_bucket, s3_prefix,
                    redshift_schema, f'hippo_buzzrx_{contract_name}_{program_name}', s3_exporter_enabled,
                    redshift_exporter_enabled
                )


def _run_program(
    contract, s3_bucket, overrides_prefix, redshift_schema, redshift_table_name, s3_exporter_enabled, redshift_exporter_enabled
):

    export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter("/tmp")) \
        .add_exporter('s3', s3_exporter.S3Exporter(s3_bucket, overrides_prefix, enabled=s3_exporter_enabled)) \
        .add_exporter('redshift', redshift_exporter.RedshiftExporter(
            s3_bucket, overrides_prefix, redshift_table_prefix=redshift_table_name,
            schema=redshift_schema, enabled=redshift_exporter_enabled
        ))

    to_export = {}

    admin_fee_df = contract.get('admin_fee_rules')
    ingr_cost_rules_df = contract.get('ingr_cost_rules')
    if admin_fee_df is not None:
        to_export['margin_formulas'] = {
            'dataframe': admin_fee_df,
            'custom_column_varchar_size': {
                'brands': 1024,
                'generics': 1024
            }
        }
    if ingr_cost_rules_df is not None:
        to_export['ingr_cost_formulas'] = {
            'dataframe': ingr_cost_rules_df,
            'custom_column_varchar_size': {
                'brands': 8192,
                'generics': 8192
            }
        }

    for name, df_values in to_export.items():
        export.emit(name, **df_values)
