from datetime import datetime
import pandas as pd

from transform import utils
from hippo.exporters import Registry
from hippo.exporters import redshift as redshift_exporter
from hippo.exporters import fs as fs_exporter
from hippo.exporters import s3 as s3_exporter
from hippo import logger
from hippo.dags.lib.v2 import utils as lib_utils
ENVIRON = lib_utils.get_hippo_env()

log = logger.getLogger('Running brand-rebates task')

def run(s3_bucket, rebates_prefix,
        s3_exporter_enabled, redshift_exporter_enabled, redshift_schema, **kwargs):
    transform_config = utils.load_transform_config()
    excluded_claims = pd.read_csv('sources/excluded_claims.csv')
    sql_file = 'sql/brand-rebates.sql'
    rebates_config = transform_config['brand_rebates']
    sql_substitutions = rebates_config['input']
    raw_df = utils.extract(sql_file, sql_substitutions, "correlation", 'OUI')
    partner_config = rebates_config['partners']['OUI']['output']
    formatted_df = utils.process_rebates(raw_df, excluded_claims, partner_config)
    file_name = partner_config['file_name'] + datetime.utcnow().strftime("%Y%m%d") + partner_config['file_type']

    columns_to_drop = partner_config['columns_to_drop']
    if ENVIRON != 'prod':
        columns_to_drop.remove('cardholder_id_hashed')

    final_df = formatted_df.drop(columns=columns_to_drop)
    temp_rebates_df = formatted_df.drop(columns=['cardholder_id'])
    temp_df_export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter("/tmp"))\
        .add_exporter('s3', s3_exporter.S3Exporter(
            s3_bucket,
            rebates_prefix,
            enabled=s3_exporter_enabled,
        ))\
        .add_exporter('redshift', redshift_exporter.RedshiftExporter(
        s3_bucket, rebates_prefix,
        schema=redshift_schema+'_test', enabled=redshift_exporter_enabled))
    final_df_export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter("/tmp"))\
        .add_exporter('s3', s3_exporter.S3Exporter(
            s3_bucket,
            rebates_prefix,
            enabled=s3_exporter_enabled,
        ))
    to_export = {
        'buzzrx_brand_rebates': temp_rebates_df,
        file_name: final_df
        }
    for name, df in to_export.items():
        if name == 'buzzrx_brand_rebates':
            temp_df_export.emit(name, df)
        if name == file_name:
            final_df_export.emit(name, df)


