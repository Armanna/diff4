import os
from datetime import datetime, timedelta
from airflow import DAG
from lib.operators.glue import HippoGlueJobOperator
from airflow.operators.dummy_operator import DummyOperator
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

dag = DAG(
    'etl-partner-buzzrx_brand-rebates',
    default_args=default_args,
    schedule_interval='0 11 1 * *',
    max_active_runs=1,
    catchup=False
)

kwargs = {
    'repository_name': 'etl-partner-buzzrx',
    'execution_timeout': timedelta(minutes=60),
    'dag': dag
}

brand_rebates_oui = HippoGlueJobOperator(
    task_id='brand_rebates_oui',
    script_args={**ENV, **{'TASK': 'brand_rebates_oui'}},
    **kwargs
)

brand_rebates_oui.doc_md = """\
# 
Creates a feed for brand claims without exporting it to the partner BuzzRx. This job generates two files containing the same subset of data:
1st without unhashed data - used to create a temporary Redshift table required for validation checks.
2nd - a copy of the file that will be sent to BuzzRx.
"""

cross_rebates_check = HippoGlueJobOperator(
    task_id='cross_rebates_check',
    script_args={**ENV, **{'TASK': 'cross_rebates_check'}},
    **kwargs
)

cross_rebates_check.doc_md = """\
#
This job runs two SQL checks:
1. It checks if any correlation_id, fill_correlation_id, or authorization_number from the GoodRx feed exists in the BuzzRx feed. If any intersection is found, the job will fail.
2. It looks for intersections based on the first 36 characters of correlation_id and a combination of npi, prescription_reference_number, and claim_date_of_service. If any suspicious claims are found, a message will be sent to Slack.
"""

brand_rebates_oui >> cross_rebates_check
