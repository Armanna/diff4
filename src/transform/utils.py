import boto3
import json
from datetime import datetime

from store.sqlfileparser import SQLFileParser
from store import membermapper
from store import piihashmapper
from hippo.exporters import Registry
from hippo.exporters import s3 as s3_exporter
import sql.variables as sql_variables

from hippo import logger
from hippo.sources.redshift import RedshiftDownloader
from hippo.dags.lib.v2 import utils as lib_utils


log = logger.getLogger('utils.py')
ENVIRON = lib_utils.get_hippo_env()
    

def extract(sql_file, sql_substitutions, hash_type, partner_name):
    parameters = []
    for param in sql_substitutions:
        if param == 'partner_name':
            parameter_method = getattr(sql_variables, param)
            parameters.append(parameter_method(partner_name))
        else:
            parameter_method = getattr(sql_variables, param)
            parameters.append(parameter_method())
    sqlParser = SQLFileParser(sql_file)
    sql = sqlParser.generate_sql(*parameters)
    rs_downloader = RedshiftDownloader()
    log.info(sql)
    results_df = rs_downloader.pull(sql)
    if results_df.empty:
        return results_df
    results_df = results_df.drop_duplicates(subset=['correlation_id'], keep='first')
    results_df = results_df.dropna(subset=['correlation_id'])
    log.info(results_df.head(10))
    if ENVIRON == 'prod':
        if hash_type == "correlation":
            results_df = membermapper.get_members(results_df)
        else:
            results_df = piihashmapper.get_members(results_df)

    return results_df

def transform(dataframe, rename_columns, output_format, remove_prefix=[]):

    dataframe = dataframe.rename(index=str, columns=rename_columns)
    formatted = dataframe[output_format]

    # Remove the first two characters of columns in remove_prefix
    for col in remove_prefix:
        if col in formatted.columns:
            formatted[col] = formatted[col].astype(str).apply(lambda x: x[2:])

    # Change record_status_code for reversals from 1 to 2 as it was requested by Buzz
    formatted.loc[formatted['claimtype'] == 'R', ['record_status_code']] = '2'

    return formatted

def load(file_name, data, bucket, prefix):
    to_export = {
        file_name: data
        }
    export = Registry()\
        .add_exporter('s3', s3_exporter.S3Exporter(
            bucket,
            prefix
        ))
    for name, df in to_export.items():
        export.emit(name, df)

def add_columns(add_columns, dataframe):
    for col_name, value in add_columns.items():
        dataframe[col_name] = value
    return dataframe

def cast_cents_to_dollars(df, column_names):
  df.update(df.loc[:, column_names].divide(100))
  return df

def upload_file_to_buzz_s3(file_bytes, buzz_key, buzz_secret, buzz_bucket_name):
    """
    Uploads file to external Buzz S3 bucket.
    """
    s3 = boto3.client('s3', 
                      aws_access_key_id=buzz_key,
                      aws_secret_access_key=buzz_secret)

    file_name = 'GTWY_HIPPO_' + datetime.utcnow().replace(day=1).strftime("%Y%m%d") + '.txt' # we don't have permission to delete files from buzz s3 bucket so it make sense to overwrite files in their bucket while keeping more detailed history in our personal s3 bucket

    try:
        file_bytes.seek(0)
        s3.upload_fileobj(file_bytes, buzz_bucket_name, file_name)
        log.info(f"File uploaded successfully to s3://{buzz_bucket_name}")
    except Exception as e:
        error_message = f"Error uploading file to s3://{buzz_bucket_name}: {e}"
        log.error(error_message)
        raise Exception(error_message)

def exclude_claim_by_correlation_id(df, excluded_claims_df):
    excluded_ids = excluded_claims_df.correlation_id
    df = df[~df.correlation_id.isin(excluded_ids)]  # exclude rows where correlation_id is in the excluded list (related to POS buydown)
    df = df[~df.fill_correlation_id.isin(excluded_ids)]  # exclude rows where fill correlation_id is in the excluded list (related to POS buydown)
    return df

def exclude_claim_by_authorization_number(df, excluded_authorization_numbers):
    excluded_authorization_numbers = excluded_authorization_numbers.authorization_number
    df = df[~df.authorization_number.isin(excluded_authorization_numbers)]  # exclude rows where correlation_id is in the excluded list (related to POS buydown)
    return df

def load_transform_config(config_path='transform/brand-rebates.json'):
    with open(config_path) as json_file:
        return json.load(json_file)

def _process_oui_dataframe(dataframe, excluded_correlation_ids_df):
    df = dataframe.copy()
    df = cast_cents_to_dollars(df, column_names=["totalawp","clientsalestax","plancopay","totalpatientpayamount","ingredient_cost_paid_resp","dispensing_fee_paid_resp"]) # Buzz requested to transform cents to $
    df = exclude_claim_by_correlation_id(df, excluded_correlation_ids_df)
    return df

def process_rebates(raw_df, excluded_claims, partner_config):
        results_df = _process_oui_dataframe(raw_df, excluded_claims)
        results_df = add_columns(partner_config['columns_to_add'], results_df)
        columns = partner_config['columns']
        if ENVIRON != 'prod':
            columns.remove('cardholder_id_hashed')
        formatted_df = transform(
            results_df,
            partner_config['rename_columns'],
            partner_config['columns']
        )
        return formatted_df
