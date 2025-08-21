import pandas as pd
from hippo.transform.pos_formulas import dedup_ndcs_by_priority_score


def pull_admin_fee_rules(pricing_client_name, brand_ndc_buzzrx_config_df, brand_ndc_goodrx_config_df,
                         brand_channel_distribution_buzzrx_config_df, brand_channel_distribution_goodrx_config_df, **kwargs):
    default_formulas_df = _pull_default_admin_fee_rules(pricing_client_name)
    brand_channel_distribution_config_df = pd.concat(
        [brand_channel_distribution_buzzrx_config_df, brand_channel_distribution_goodrx_config_df],
        ignore_index=True
    )

    brand_ndc_config_df = dedup_ndcs_by_priority_score(
        brand_channel_ndc_goodrx_config_v2=brand_ndc_goodrx_config_df,
        brand_channel_ndc_buzzrx_config_v2=brand_ndc_buzzrx_config_df
    )
    allowed_pos_ndcs = brand_channel_distribution_config_df[
        brand_channel_distribution_config_df['pricing_client_name'] == pricing_client_name]['ndc'].unique()

    brand_pos_buydowns_schedule_a_overrides_df = _pull_admin_brand_pos_buydowns_schedule_a_overrides(pricing_client_name, brand_ndc_config_df, allowed_pos_ndcs)
    brand_pos_buydowns_schedule_b_overrides_df = _pull_admin_brand_pos_buydowns_schedule_b_overrides(pricing_client_name, brand_ndc_config_df, allowed_pos_ndcs)

    brand_ndc_buzzrx_config_df['payout_price'] = pd.to_numeric(brand_ndc_buzzrx_config_df['payout_price'], errors='raise') # Should never be NaN so let's raise
    brand_ndc_buzzrx_eligible_ndcs_df = brand_ndc_buzzrx_config_df[brand_ndc_buzzrx_config_df['payout_price'] != 0][['ndc']] # we don't discount OTCs and other garbage we can't collect rebates from
    brand_ndc_buzzrx_eligible_ndcs_df = brand_ndc_buzzrx_eligible_ndcs_df[
        # POS should always take precedence over brand rebates. 
        # Potential FIXME: rely on brand_ndc_config_df 'priority' field to invalidate what should go where instead of manually invalidating
        (~brand_ndc_buzzrx_eligible_ndcs_df['ndc'].isin(brand_pos_buydowns_schedule_a_overrides_df['ndc'])) & 
        (~brand_ndc_buzzrx_eligible_ndcs_df['ndc'].isin(brand_pos_buydowns_schedule_b_overrides_df['ndc']))
    ][['ndc']].drop_duplicates().reset_index(drop=True)

    brand_rebates_overrides_df = _pull_brand_rebates_overrides(
        pricing_client_name, brand_ndc_buzzrx_eligible_ndcs_df
    )

    # Keep first as POS takes precedence
    return pd.concat([
        default_formulas_df,
        brand_pos_buydowns_schedule_a_overrides_df,
        brand_pos_buydowns_schedule_b_overrides_df,
        brand_rebates_overrides_df], ignore_index=True).drop_duplicates().reset_index(drop=True)

def _pull_default_admin_fee_rules(pricing_client_name):
    return pd.DataFrame({
        'ndc': None,
        'generics': '''
            if DAYS_SUPPLY < 84 {
                Margin min: {probability weights [0.02, 0.6, 0.3, 0.06, 0.02], values: [{Random min: 10 max: 11 step: 1}, {Random min: 12 max: 15 step: 1}, {Random min: 16 max: 49 step: 1}, {Random min: 50 max: 295 step: 5}, 300]} DF_SWAP_THRESHOLD $3
            } else {
                Margin min: {probability weights [0.02, 0.6, 0.3, 0.06, 0.02], values: [{Random min: 10 max: 11 step: 1}, {Random min: 12 max: 15 step: 1}, {Random min: 16 max: 49 step: 1}, {Random min: 50 max: 295 step: 5}, 300]} DF_SWAP_THRESHOLD $3
            }
        ''',
        'brands': '''
            Margin min: 10 DF_SWAP_THRESHOLD $3
        ''',
        'chain_name': 'cvs',
        'pricing_client_name': pricing_client_name
    }, index=range(1))

def _pull_admin_brand_pos_buydowns_schedule_a_overrides(pricing_client_name, brand_ndc_config_df, allowed_pos_ndcs):
    df = brand_ndc_config_df[brand_ndc_config_df['ndc'].isin(allowed_pos_ndcs)]
    df = df[(df['payout_type'] == 'buydown_price') | (df['payout_type'] == 'fixed_buydown')]
    df = df.drop_duplicates(subset=['ndc'], keep='last').reset_index(drop=True)
    df = df[['ndc']]

    df['generics'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['generics']
    df['brands'] = 'Margin min: 0'

    df['chain_name'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['chain_name']
    df['pricing_client_name'] = pricing_client_name

    return df

def _pull_admin_brand_pos_buydowns_schedule_b_overrides(pricing_client_name, brand_ndc_config_df, allowed_pos_ndcs):
    df = brand_ndc_config_df[brand_ndc_config_df['ndc'].isin(allowed_pos_ndcs)]
    df = df[df['payout_type'] == 'buydown_offset']
    df = df.drop_duplicates(subset=['ndc'], keep='last').reset_index(drop=True)
    df = df[['ndc']]

    df['generics'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['generics']
    df['brands'] = 'Margin min: 0'

    df['chain_name'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['chain_name']
    df['pricing_client_name'] = pricing_client_name

    return df

def _pull_brand_rebates_overrides(pricing_client_name, brand_ndc_config_df):
    brand_ndc_config_df['generics'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['generics']
    brand_ndc_config_df['brands'] = 'Margin min: 10'

    brand_ndc_config_df['chain_name'] = _pull_default_admin_fee_rules(pricing_client_name).iloc[0]['chain_name']
    brand_ndc_config_df['pricing_client_name'] = pricing_client_name

    return brand_ndc_config_df

