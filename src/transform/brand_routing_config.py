import pandas as pd
import numpy as np
import re
from hippo import logger

from sources.models import BrandChannelNdcConfig

log = logger.getLogger('brand_routing_config_transform')


def process_ndc_rules(brands_config_df, execution_date, ndcs_df, rejections_ndc_df, schedule_b_brands_file_bytes):
    regular_ndc_rules = process_regular_brands_config(brands_config_df, execution_date, ndcs_df, rejections_ndc_df)
    schedule_b_ndc_rules = process_schedule_b_file(schedule_b_brands_file_bytes, execution_date)
    concat_df = pd.concat([regular_ndc_rules, schedule_b_ndc_rules])
    concat_df['priority'] = concat_df['priority'].astype(int)
    return concat_df


def process_regular_brands_config(brands_config_df, execution_date, ndcs_df, rejections_ndc_df):
    # process rejection NDCs for further consumption
    non_eligible_ndcs_df = _filter_rejected_ndcs(rejections_ndc_df)

    year = execution_date[:4]
    ndcs_df['ndc'] = ndcs_df.id.map(lambda x: x.zfill(11))
    brands_ndcs_df = ndcs_df[(ndcs_df['multi_source_code'].isin(['M', 'N', 'O'])) & (ndcs_df['name_type_code'].isin(['T', 'B']))]
    pricing_rules_df = brands_config_df[brands_config_df.year == year].copy()
    assert pricing_rules_df.shape[0] > 0, f'brands_config_df has no prices for year {year}'

    pricing_rules_df['max_ds'] = np.where(pd.isnull(pricing_rules_df['max_ds']), None, pricing_rules_df['max_ds'])
    pricing_rules_df['min_quantity'] = None
    pricing_rules_df['max_quantity'] = None
    pricing_rules_df['default_quantity'] = None
    pricing_rules_df['payout_type'] = 'fixed_offset'
    pricing_rules_df['min_age'] = None
    pricing_rules_df['max_age'] = None
    pricing_rules_df['expected_buyout'] = None
    pricing_rules_df['gender_restriction'] = None
    pricing_rules_df['state_restriction'] = None
    pricing_rules_df['priority'] = 80
    pricing_rules_df['target_admin_fee'] = None
    pricing_rules_df['min_price_per_unit'] = None
    pricing_rules_df = brands_ndcs_df[['ndc']].merge(pricing_rules_df, how='cross')

    pricing_rules_df['payout_price'] = np.where(
        pricing_rules_df['ndc'].isin(non_eligible_ndcs_df['ndc11']),
        0,
        pricing_rules_df['payout_price']
    )
    pricing_rules_df["payout_price"] = pd.to_numeric(pricing_rules_df["payout_price"]) # avoid errors in parquet exporter

    return pricing_rules_df[BrandChannelNdcConfig.model_fields.keys()]

def _filter_rejected_ndcs(df):
    # Allowed reject reasons. Make sure to review any new ones if those arrive
    allowed_reject_reasons = {
        "340B", "Biosimilar", "Covid", "Duplicate", "Generic",
        "LTC", "NetZero", "OTC", "Stale Date", "nonFDA", "Indian Health",
        "DietarySupp", "Device"
    }

    df['ndc11'] = df['NDC'].fillna(0).astype(int).astype(str).str.zfill(11)
    df['Reject_Reason'] = df['Reject_Reason'].str.replace('Ineligible-', '', regex=False)

    filtered_df = df[['ndc11', 'Reject_Reason']].drop_duplicates()
    filtered_df['Reject_Reason'] = filtered_df['Reject_Reason'].str.split(',')
    filtered_df = filtered_df.explode('Reject_Reason', ignore_index=True)

    # Extract unique reject reasons from the column
    unique_reject_reasons = set(filtered_df['Reject_Reason'].unique())
    invalid_reject_reasons = unique_reject_reasons - allowed_reject_reasons
    assert not invalid_reject_reasons, f"Invalid reject reasons found: {invalid_reject_reasons}. Manually review if those should be excluded or included in final rejection lit"

    # Leave all rejections apart of ['Duplicate', 'NetZero', '340B', 'LTC', 'Stale Date'] since those might be still eligible
    filtered_df = filtered_df[~filtered_df['Reject_Reason'].isin(['Duplicate', 'NetZero', '340B', 'LTC', 'Stale Date'])]

    return filtered_df[['ndc11']].drop_duplicates().reset_index(drop=True)


def process_schedule_b_file(schedule_b_brands_file_bytes, execution_date):
    pricing_rules_df = pd.read_excel(schedule_b_brands_file_bytes, dtype={
        'Brand Name': str,
        'NDC': str,
        'Common Qty': float,
        'Total Reb at Offer': str,
        'Effective Date': str,
        'Expiration Date': str
    })

    pricing_rules_df = pricing_rules_df[
        pd.notnull(pricing_rules_df['Brand Name']) &
        pd.notnull(pricing_rules_df['NDC']) &
        pd.notnull(pricing_rules_df['Common Qty']) &
        pd.notnull(pricing_rules_df['Total Reb at Offer']) &
        pd.notnull(pricing_rules_df['Effective Date'])
    ]

    log.info(pricing_rules_df['Brand Name'].unique())

    pricing_rules_df['Expiration Date'] = pd.to_datetime(pricing_rules_df['Expiration Date'])
    pricing_rules_df = pricing_rules_df[
        (pricing_rules_df['Expiration Date'].isna()) | (pricing_rules_df['Expiration Date'] > execution_date)
    ]

    pricing_rules_df['Effective Date'] = pd.to_datetime(pricing_rules_df['Effective Date'])
    pricing_rules_df = pricing_rules_df[
        (pricing_rules_df['Effective Date'] <= execution_date)
    ]

    pricing_rules_df['ndc'] = pricing_rules_df['NDC'].apply(lambda ndc: ndc.zfill(11))
    pricing_rules_df['min_quantity'] = None
    pricing_rules_df['max_quantity'] = None
    pricing_rules_df['default_quantity'] = pricing_rules_df['Common Qty']
    pricing_rules_df['payout_price'] = pricing_rules_df['Total Reb at Offer'].apply(get_payout_price)
    pricing_rules_df['payout_type'] = 'buydown_offset'
    pricing_rules_df['min_ds'] = None
    pricing_rules_df['max_ds'] = None
    pricing_rules_df['min_age'] = None
    pricing_rules_df['max_age'] = None
    pricing_rules_df['expected_buyout'] = None
    pricing_rules_df['gender_restriction'] = None
    pricing_rules_df['state_restriction'] = None
    pricing_rules_df['priority'] = 20
    pricing_rules_df['target_admin_fee'] = None
    pricing_rules_df['min_price_per_unit'] = None

    pricing_rules_df["payout_price"] = pd.to_numeric(pricing_rules_df["payout_price"])

    return pricing_rules_df[BrandChannelNdcConfig.model_fields.keys()]


def get_payout_price(column):
    if pd.notnull(column):
        price_usd = column.replace('$', '').strip().split('-')[-1]
        price = float(price_usd) * 100
        return '{0:.0f}'.format(price)
    return None
