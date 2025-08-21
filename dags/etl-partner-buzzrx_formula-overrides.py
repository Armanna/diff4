import os
from datetime import datetime, timedelta, time
from airflow import DAG

from lib.operators.glue import HippoGlueJobOperator
from lib.v2 import utils, secrets
from airflow.sensors.s3_key_sensor import S3KeySensor
from airflow.operators.datetime import BranchDateTimeOperator

default_args = {
    'owner': 'airflow',
    'depends_on_past': False,
    'start_date': datetime(2024, 8, 5, 12, 00, 00),
    'email': ['pedro@hellohippo.com'],
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 3,
    'on_failure_callback': utils.send_slack_message,
    'on_retry_callback': utils.send_slack_message,
    'retry_delay': timedelta(minutes=30)
}


AWS_ACCOUNT_ID = os.getenv("AWS_ACCOUNT_ID")
AWS_REGION = os.getenv("AWS_REGION")
S3_BUCKET = "etl-partner-buzzrx-{}-{}".format(AWS_ACCOUNT_ID, AWS_REGION)
GOODRX_BUCKET = "etl-partner-goodrx-files-{}-{}".format(AWS_ACCOUNT_ID, AWS_REGION)
MEDICATIONS_BUCKET = 'etl-medications-{}-{}'.format(AWS_ACCOUNT_ID, AWS_REGION)
RECONCILIATION_BUCKET = 'etl-reconciliation-files-{}-{}'.format(AWS_ACCOUNT_ID, AWS_REGION)
PHARMACIES_BUCKET = 'etl-pharmacy-{}-{}'.format(AWS_ACCOUNT_ID, AWS_REGION)
PARTNERS_BUCKET = "etl-partners-files-{}-{}".format(AWS_ACCOUNT_ID, AWS_REGION)
PRICE_BUCKET = "etl-price-bin-{}-{}".format(AWS_ACCOUNT_ID, AWS_REGION)
EXECUTION_DATE = '{{ macros.ds_format(next_ds, "%Y-%m-%d", "%Y.%m.%d") }}'
YESTERDAY_EXECUTION_DATE = '{{ macros.ds_format(macros.ds_add(next_ds, -1), "%Y-%m-%d", "%Y.%m.%d") }}'

REPOSITORY_NAME = 'etl-partner-buzzrx'
JOB_NAME = REPOSITORY_NAME + '_formula-overrides'

ENV = {
    'S3_BUCKET': S3_BUCKET,
    'PRICE_BUCKET': PRICE_BUCKET,
    'FORMULA_COSTS_EXPORT_PREFIX': '019901/exports/formula_costs/{}'.format(YESTERDAY_EXECUTION_DATE),
    'PHARMACIES_BUCKET': PHARMACIES_BUCKET,
    'PHARMACIES_PREFIX': f'v1/{EXECUTION_DATE}',
    'GOODRX_BUCKET': GOODRX_BUCKET,
    'RECONCILIATION_BUCKET': RECONCILIATION_BUCKET,
    'LOOKUPS_POPULAR_QUANTITIES_PREFIX': f'exports/drugs_common_quantity/{YESTERDAY_EXECUTION_DATE}',
    'MEDICATIONS_BUCKET': MEDICATIONS_BUCKET,
    'MEDICATIONS_PREFIX': f'v1/drugs/export/{EXECUTION_DATE}',
    'PBM_OVERRIDES_PREFIX': 'exports/overrides/pbm',
    'BRAND_ROUTING_CONFIG_PREFIX': 'exports/brand_routing_config/{}'.format(EXECUTION_DATE),
    'PARTNERS_BUCKET': PARTNERS_BUCKET,
    'CLIENTS_PREFIX': f'exports/clients/{EXECUTION_DATE}',
    'PARTNER_OVERRIDES_PREFIX': 'exports/overrides/pricing_clients',
    'EXECUTION_DATE': EXECUTION_DATE,
    'REDSHIFT_SCHEMA': 'partner_buzzrx',
    'REDSHIFT_EXPORTER_ENABLED': 'no' if utils.get_hippo_env() == 'dev' else 'yes',
    'HSDK_ENV': utils.get_hippo_env(),
}
if utils.get_hippo_env() != 'dev':
    ENV.update({
        'REDSHIFT_JOB_NAME': JOB_NAME,
        'REDSHIFT_DB_GROUPS': ','.join([
            'readonly', 'partner_buzzrx_group_write'
        ]),
    })

dag = DAG(
    JOB_NAME,
    default_args=default_args,
    schedule_interval='0 1,12 * * *',
    catchup=False,
    max_active_runs=1
)

kwargs = {
    'repository_name': REPOSITORY_NAME,
    'execution_timeout': timedelta(minutes=30),
    'dag': dag
}

# We need to wait until POS GoodRx distributes it's NDC config (in case of buydown price changes)
brand_channel_distribution_config_s3_sensor = S3KeySensor(
    task_id='brand_channel_distribution_config_s3_sensor',
    bucket_name=GOODRX_BUCKET,
    bucket_key=f"{ENV['BRAND_ROUTING_CONFIG_PREFIX']}/brand_channel_ndc_config_v2.csv",
    timeout=1 * 60 * 60,  # Timeout in seconds (1 hour in this case)
    poke_interval=300,  # Checking interval in seconds
    mode='reschedule',
    dag=dag,
)


program_overrides = HippoGlueJobOperator(
    task_id="program_overrides",
    script_args={**ENV, **{'TASK': 'program_overrides'}},
    worker_type='G.2X',
    **kwargs
)

brand_routing_config = HippoGlueJobOperator(
    task_id="brand_routing_config",
    script_args={**ENV, **{'TASK': "brand_routing_config", 'HISTORICAL_S3_EXPORTER_ENABLED': True}},
    **kwargs
)

brand_routing_config_without_history = HippoGlueJobOperator(
    task_id="brand_routing_config_without_history",
    script_args={**ENV, **{'TASK': "brand_routing_config", 'HISTORICAL_S3_EXPORTER_ENABLED': False }},
    **kwargs
)

keep_brand_routing_historical = BranchDateTimeOperator(
    task_id='keep_brand_routing_historical',
    use_task_logical_date=True,
    follow_task_ids_if_true=['brand_routing_config'],
    follow_task_ids_if_false=['metadata'],
    target_lower=time(0, 0, 1, 0),
    target_upper=time(8, 0, 0, 0),
    dag=dag,
)

metadata = HippoGlueJobOperator(
    task_id="metadata",
    script_args={**ENV, **{'TASK': 'metadata'}},
    **kwargs
)

keep_brand_routing_historical >> [brand_routing_config, metadata]
brand_channel_distribution_config_s3_sensor >> program_overrides
metadata >> brand_routing_config_without_history >> program_overrides
