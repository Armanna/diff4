import json
import io
from datetime import datetime
from transform import utils
from hippo.sources.s3 import S3Downloader
from hippo.exporters import Registry
from hippo.exporters import redshift as redshift_exporter
from hippo.exporters import fs as fs_exporter
from hippo.exporters import s3 as s3_exporter
from hippo import s3
from hippo import logger

log = logger.getLogger('Running export-rebates-buzz task')

def run(hsdk_env, s3_bucket, rebates_prefix, buzz_key, buzz_secret, buzz_bucket_name,
        s3_exporter_enabled, redshift_exporter_enabled, redshift_schema, **kwargs):

    with open('transform/brand-rebates.json') as json_file:
        transform_json = json.load(json_file)

    rebates_json = transform_json['brand_rebates']
    partner_json = rebates_json['partners']['OUI']
    file_name = partner_json['output']['file_name'] + datetime.utcnow().strftime("%Y%m%d") + partner_json['output']['file_type']
    final_df = S3Downloader(bucket=s3_bucket, prefix=rebates_prefix, name=file_name).pull()[0]
    bytes_io = io.BytesIO()
    # save final dataframe to io.BytesIO object. This dataframe will be sent to BuzzRx
    final_df.to_csv(bytes_io, partner_json['output']['delimiter'], index=False)
    final_df = final_df.drop(columns=['cardholder_id']) # we don't want to save unhashed cardholder_id in redshift and s3

    # export resulting monthly feed to redshift to perform checks before appending it to the real historical redshift table and sending to Buzz S3 bucket
    temp_export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter("/tmp"))\
        .add_exporter('s3', s3_exporter.S3Exporter(
            s3_bucket,
            rebates_prefix,
            wipe=True,
            enabled=s3_exporter_enabled
        ))\
        .add_exporter('redshift', redshift_exporter.RedshiftExporter(
        s3_bucket, rebates_prefix,
        append=True,
        schema=redshift_schema, enabled=redshift_exporter_enabled))
    to_export = {'buzzrx_brand_rebates': final_df}
    for name, df in to_export.items():
        temp_export.emit(name, df)

    utils.load(file_name, bytes_io, s3_bucket, prefix=rebates_prefix) # uploads file to hippo s3 bucket

    if hsdk_env == 'production':
        utils.upload_file_to_buzz_s3(bytes_io, buzz_key, buzz_secret, buzz_bucket_name) # uploads file to external buzz s3 bucket
