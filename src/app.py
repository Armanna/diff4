#!/usr/bin/env python3

import click
import os

from hippo import reload_files_for_glue
from hippo.dags.lib.v2 import secrets
reload_files_for_glue()

from tasks import hippo_buzzrx_overrides, brand_routing_config, brand_rebates, rebates_crosschecks, send_rebates
from tasks import metadata


@click.command(context_settings=dict(
    ignore_unknown_options=True,
    allow_extra_args=True,
))
@click.option("--task", help="task to run")
@click.option("--s3-bucket", default=os.getenv("S3_BUCKET"))
@click.option("--pbm-overrides-prefix", default=os.getenv("PBM_OVERRIDES_PREFIX"))
@click.option("--goodrx-bucket", default=os.getenv("GOODRX_BUCKET"))
@click.option("--partner-overrides-prefix", default="exports/overrides/pricing_clients", envvar="PARTNER_OVERRIDES_PREFIX")
@click.option('--price-bucket', envvar="PRICE_BUCKET", help='price s3 bucket')
@click.option('--formula-costs-export-prefix', envvar='FORMULA_COSTS_EXPORT_PREFIX')
@click.option("--s3-exporter-enabled", default=os.getenv("S3_EXPORTER_ENABLED", True), type=click.BOOL)
@click.option("--historical-s3-exporter-enabled", default=os.getenv("HISTORICAL_S3_EXPORTER_ENABLED", True), type=click.BOOL)
@click.option("--redshift-schema", envvar='REDSHIFT_SCHEMA', default='partner_buzzrx')
@click.option("--redshift-exporter-enabled", envvar='REDSHIFT_EXPORTER_ENABLED', default=False, type=click.BOOL)
@click.option("--redshift-job-name", envvar='REDSHIFT_JOB_NAME')
@click.option("--redshift-db-groups", envvar='REDSHIFT_DB_GROUPS')
@click.option('--hsdk-env', envvar="HSDK_ENV")
@click.option('--execution-date', envvar="EXECUTION_DATE")
@click.option("--brand-routing-config-prefix", envvar="BRAND_ROUTING_CONFIG_PREFIX")
@click.option('--partners-bucket', envvar="PARTNERS_BUCKET", help='partners s3 bucket')
@click.option('--clients-prefix', envvar="CLIENTS_PREFIX", help='clients s3 prefix')
@click.option("--pharmacies-bucket", default=os.getenv("PHARMACIES_BUCKET"), help="Pharmacy s3 bucket")
@click.option("--pharmacies-prefix", default=os.getenv("PHARMACIES_PREFIX"), help="Pharmacy s3 prefix")
@click.option("--reconciliation-bucket", default=os.getenv("RECONCILIATION_BUCKET"))
@click.option("--lookups-popular-quantities-prefix", default=os.getenv("LOOKUPS_POPULAR_QUANTITIES_PREFIX"))
@click.option("--medications-bucket", default=os.getenv("MEDICATIONS_BUCKET"), help="Medications s3 bucket")
@click.option("--medications-prefix", default=os.getenv("MEDICATIONS_PREFIX"), help="Medications s3 prefix to pull data from")
@click.option("--historic-data-prefix", envvar="HISTORIC_DATA_PREFIX", default='exports/history')
@click.option('--rebates-prefix', envvar="REBATES_PREFIX")
@click.option('--buzz-key', envvar="BUZZ_KEY", default=secrets.read_aws_secret("app/etl-member-feeds/buzz_rx")["access_key"])
@click.option('--buzz-secret', envvar="BUZZ_SECRET", default=secrets.read_aws_secret("app/etl-member-feeds/buzz_rx")["secret_access_key"])
@click.option('--buzz-bucket-name', envvar="BUZZ_BUCKET_NAME")
@click.option("--slack-channel", envvar='SLACK_CHANNEL', default='C040JE2S06A') # C040JE2S06A --> #data-monitor
@click.option("--temp-slack-channel", envvar='TEMP_SLACK_CHANNEL', default='C057UP179AB') # for test purpose only 'C057UP179AB' --> #temp-invoices
@click.option("--slack-bot-token", envvar='SLACK_BOT_TOKEN', default=secrets.read_aws_parameter("/terraform/etl-runtime-config/SLACK_BOT_TOKEN"))
def main(task, **kwargs):
    if task == 'program_overrides':
        hippo_buzzrx_overrides.run(**kwargs)
    elif task == 'brand_routing_config':
        brand_routing_config.run(**kwargs)
    elif task == 'brand_rebates_oui':
        brand_rebates.run(**kwargs)
    elif task == 'cross_rebates_check':
        rebates_crosschecks.run(**kwargs)
    elif task == 'send_rebates':
        send_rebates.run(**kwargs)
    elif task == 'metadata':
        metadata.run(**kwargs)
    else:
        raise Exception("unknown task: '{}'".format(task))


if __name__ == '__main__':
    try:
        main()
    except SystemExit as e:
        if e.code != 0:
            raise
