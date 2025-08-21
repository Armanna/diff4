import os
from datetime import datetime, timedelta
from airflow import DAG
from lib.operators.glue import HippoGlueJobOperator
from lib.v2 import utils

default_args = {
    'owner': 'airflow',
    'depends_on_past': False,
    'start_date': datetime(2018, 1, 31, 12, 00, 00),
    'email': ['pedro@hellohippo.com'],
    'email_on_failure': False,
    'email_on_retry': False,
    'concurrency': 1,
    'retries': 1,
    'on_failure_callback': utils.send_slack_message,
    'on_retry_callback': utils.send_slack_message,
    'retry_delay': timedelta(minutes=30)
}

AWS_ACCOUNT_ID = os.getenv("AWS_ACCOUNT_ID")
AWS_REGION = os.getenv("AWS_REGION")
S3_BUCKET = 'etl-partner-buzzrx-{}-{}'.format(AWS_ACCOUNT_ID, AWS_REGION)
CUR_DATE = utils.get_current_date()

ENV = {
    'S3_BUCKET': S3_BUCKET,
    'HSDK_ENV': utils.get_hippo_env(),
    'AWS_REGION': AWS_REGION,
    'AWS_DEFAULT_REGION': AWS_REGION,
    'REBATES_PREFIX': 'exports/rebates/oui/{}/'.format(CUR_DATE),
    'BUZZ_BUCKET_NAME': 'hippobuzz',
    'REDSHIFT_SCHEMA': 'partner_buzzrx',
    'REDSHIFT_EXPORTER_ENABLED': 'no' if utils.get_hippo_env() == 'dev' else 'yes',
}

# Schedule interval is set to None to ensure this DAG is triggered manually only.
dag = DAG(
    'etl-partner-buzzrx_brand-export-buzz-rebates',
    default_args=default_args,
    schedule_interval=None,  # Manual trigger only
    max_active_runs=1
)

kwargs = {
    'repository_name': 'etl-partner-buzzrx',
    'execution_timeout': timedelta(minutes=30),
    'dag': dag
}

export_rebates_buzz = HippoGlueJobOperator(
    task_id='send_rebates',
    script_args={**ENV, **{'TASK': 'send_rebates'}},
    **kwargs
)

export_rebates_buzz.doc_md = """\
# This job uploads the final BuzzRx rebates file to two S3 buckets: 
# the internal bucket (s3://etl-partner-buzzrx-$HSDK_ENV$/exports/rebates/oui/YYYY.MM.DD/);
# the external bucket (s3://hippobuzz).
"""

export_rebates_buzz
