import logging
import os

import pandas as pd
import numpy as np

from hippo.transform import pos_formulas
from hippo.transform.pos_formulas import process_pos_formulas, dedup_ndcs_by_priority_score

MIN_DS_DISP_FEE = 17
MAX_DS_DISP_FEE = 25

def _pull_unc_generics_overrides(default_generic_formula, default_brand_formula, pricing_client_name):
    path = 'sources/program_overrides/pricing_clients/buzzrx_tpdt/contracts/hippo_cvs_tpdt/v1/programs/regular/unc_generic_formulas_overrides.csv'
    df_overrides = pd.read_csv(path, dtype=object)
    df_overrides['quantity'] = df_overrides['quantity'].astype(float)
    unc_overrides_dfs = []
    for ndc, ndc_group in df_overrides.groupby('ndc'):
        quantities = sorted(ndc_group['quantity'].values)
        formula = (
            f'if QUANTITY in {quantities} {{\n'
            f'    Lower of U&C, MAC + $999 disp fee, AWP - 18% + $999 disp fee if (MAC == nil)\n'
            f'}} else {{\n'
            f'  {default_generic_formula}\n'
            f'}}'
        )
        new_df = pd.DataFrame({
            'ndc': [ndc],
            'generics': [formula]
        })
        unc_overrides_dfs.append(new_df)
    df_overrides = pd.concat(unc_overrides_dfs)
    df_overrides['brands'] = default_brand_formula
    df_overrides['chain_name'] = 'cvs'
    df_overrides['pricing_client_name'] = pricing_client_name
    return df_overrides


def pull_ingr_cost_rules(pricing_client_name, brand_ndc_goodrx_config_df, ndc_costs_df, brand_ndc_buzzrx_config_df,
                         brand_channel_distribution_buzzrx_config_df, brand_channel_distribution_goodrx_config_df, lookups_ndc_quantity_popularity_df, **kwargs):
    default_formulas_df = _pull_default_ingr_cost_rules(pricing_client_name)
    default_brand_rebate_formulas_df = _pull_default_ingr_cost_brand_rebates_rules(pricing_client_name)

    brand_channel_distribution_config_df = pd.concat(
        [brand_channel_distribution_buzzrx_config_df, brand_channel_distribution_goodrx_config_df],
        ignore_index=True
    )

    brand_ndc_config_df = dedup_ndcs_by_priority_score(
        brand_channel_ndc_goodrx_config_v2=brand_ndc_goodrx_config_df,
        brand_channel_ndc_buzzrx_config_v2=brand_ndc_buzzrx_config_df
    )

    pos_formula_template = _get_pos_formula_template()
    brand_pos_buydowns_schedule_a_overrides_df = _pull_brand_pos_buydowns_schedule_a_overrides(
        pricing_client_name, brand_ndc_config_df, brand_channel_distribution_config_df, ndc_costs_df,
        default_brand_rebate_formulas_df['brands'].values[0], pos_formula_template, lookups_ndc_quantity_popularity_df
    )
    brand_pos_buydowns_schedule_a_overrides_df = _apply_manual_overrides(
        brand_pos_buydowns_schedule_a_overrides_df, default_brand_rebate_formulas_df['brands'].values[0],
        brand_ndc_config_df, brand_channel_distribution_config_df, pricing_client_name
    )
    brand_pos_buydowns_schedule_b_overrides_df = _pull_brand_pos_buydowns_schedule_b_overrides(
        pricing_client_name, brand_ndc_config_df, brand_channel_distribution_config_df, ndc_costs_df,
        default_brand_rebate_formulas_df['brands'].values[0], pos_formula_template, lookups_ndc_quantity_popularity_df
    )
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

    generics_overrides = _pull_unc_generics_overrides(
        default_formulas_df['generics'].values[0], default_formulas_df['brands'].values[0],
        pricing_client_name
    )

    final_df = pd.concat([
        default_formulas_df, brand_pos_buydowns_schedule_a_overrides_df,
        brand_pos_buydowns_schedule_b_overrides_df, brand_rebates_overrides_df,
        generics_overrides
    ]).drop_duplicates().reset_index(drop=True)

    # Quick check to make sure we are on safe side
    duplicate_ndcs = final_df['ndc'][final_df['ndc'].duplicated(keep=False)]
    if not duplicate_ndcs.empty:
        raise ValueError(f"Duplicate NDC values detected:\n{duplicate_ndcs.to_list()}")

    return final_df


def _get_pos_formula_template():
    return '''
    if DAYS_SUPPLY < 84 {
        Lower of U&C, WAC {value}% + $17.00 disp fee
    } else {
        Lower of U&C, WAC {value}% + $25.00 disp fee
    }
    '''


def _pull_default_ingr_cost_rules(pricing_client_name):
    return pd.DataFrame({
        'generics': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, MAC + $17 disp fee, AWP - 18% + $17 disp fee if (MAC == nil)
            } else {
                Lower of U&C, MAC + $25 disp fee, AWP - 18% + $25 disp fee if (MAC == nil)
            }
        ''',
        'brands': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, WAC + 1.325% + $17.00 disp fee, AWP - 18% + $17 disp fee if (WAC == nil)
            } else {
                Lower of U&C, WAC + 1.325% + $25.00 disp fee, AWP - 18% + $25 disp fee if (WAC == nil)
            }
        ''',
        'ndc': None,
        'chain_name': 'cvs',
        'pricing_client_name': pricing_client_name,
    }, index=range(1))


def _apply_manual_overrides(
    brand_pos_buydowns_schedule_a_overrides_df, default_brand_formula, brand_ndc_config_df,
    brand_channel_distribution_config_df, pricing_client_name
):
    path = 'sources/program_overrides/pricing_clients/buzzrx_tpdt/contracts/hippo_cvs_tpdt/v1/programs/regular/brand_pos_buydowns_fixed_price_overrides.csv'
    fixed_price_overrides_df = pd.read_csv(path, dtype=object)

    for ndc, quantity, min_fixed_price_usd, max_fixed_price_usd, spread_usd, comment in fixed_price_overrides_df.values:
        _apply_fixed_price(
            default_brand_formula, brand_ndc_config_df, brand_channel_distribution_config_df, pricing_client_name,
            brand_pos_buydowns_schedule_a_overrides_df, ndc, min_fixed_price_usd, max_fixed_price_usd, spread_usd,
            quantity
        )

    return brand_pos_buydowns_schedule_a_overrides_df


def _apply_fixed_price(
    default_brand_formula, brand_ndc_config_df, brand_channel_distribution_config_df, pricing_client_name,
    brand_pos_buydowns_overrides_df, ndc, min_fixed_price_usd, max_fixed_price_usd=None, spread_usd=None, quantity=None
):
    spread_usd = int(spread_usd) if spread_usd and pd.notna(spread_usd) else None
    max_fixed_price_usd = int(max_fixed_price_usd) if max_fixed_price_usd and pd.notna(max_fixed_price_usd) else None
    quantity = float(quantity) if quantity and pd.notna(quantity) else None
    fixed_quantity_formula = _create_fixed_price_formula(int(min_fixed_price_usd), max_fixed_price_usd, spread_usd)
    # brand_channel_distribution_config_df = brand_channel_distribution_config_df[]
    fixed_quantity_formula = pos_formulas.apply_pos_restrictions(
        ndc, default_brand_formula, fixed_quantity_formula, brand_ndc_config_df,
        brand_channel_distribution_config_df, pricing_client_name
    )
    if brand_pos_buydowns_overrides_df.query(f"ndc == '{ndc}'").empty:
        logging.warning(f'No POS formulas found for ndc {ndc}. Ignoring fixed price')
        return
    pos_formula = brand_pos_buydowns_overrides_df.query(f"ndc == '{ndc}'")['brands'].values[0]
    if quantity:
        fixed_quantity_formula = pos_formulas.apply_fixed_quantity(fixed_quantity_formula, pos_formula, quantity)
    fixed_quantity_formula = " ".join(fixed_quantity_formula.split())
    brand_pos_buydowns_overrides_df.loc[
        brand_pos_buydowns_overrides_df['ndc'] == ndc, 'brands'
    ] = fixed_quantity_formula


def _create_fixed_price_formula(min_fixed_price_usd, max_fixed_price_usd=None, spread_usd=None):
    fixed_price_ics = []
    for disp_fee in [MIN_DS_DISP_FEE, MAX_DS_DISP_FEE]:
        if max_fixed_price_usd and spread_usd:
            random_min = min_fixed_price_usd - disp_fee
            random_max = max_fixed_price_usd - disp_fee
            fixed_price_ics.append(f'${{Random min: {random_min} max: {random_max} step: {spread_usd}}} fixed_ic')
        else:
            fixed_price_ics.append(f'${min_fixed_price_usd - disp_fee} fixed_ic')
    addyi_manual_formula = f"""
        if DAYS_SUPPLY < 84 {{
            Lower of U&C, WAC - 100% + {fixed_price_ics[0]} + ${MIN_DS_DISP_FEE}.00 disp fee 
        }} else {{
            Lower of U&C, WAC - 100% + {fixed_price_ics[1]} + ${MAX_DS_DISP_FEE}.00 disp fee 
        }}
    """
    return addyi_manual_formula


def _pull_brand_pos_buydowns_schedule_a_overrides(
    pricing_client_name, brand_ndc_config_df, brand_channel_distribution_config_df, ndc_costs_df, default_brand_formula,
    formula_template, lookups_ndc_quantity_popularity_df
):
    default_spread = {
        'spread_min': '30',
        'spread_max': '90',
        'spread_step': '6'
    }

    df = brand_ndc_config_df
    df = df[(df['payout_type'] == 'buydown_price') | (df['payout_type'] == 'fixed_buydown')]
    df = df.drop_duplicates(subset=['ndc'], keep='last').reset_index(drop=True)
    df = df[['ndc']]
    default_schedule_a = df
    for key in default_spread:
        default_schedule_a[key] = default_spread[key]

    path = 'sources/program_overrides/pricing_clients/buzzrx_tpdt/contracts/hippo_cvs_tpdt/v1/programs/regular/brand_pos_buydowns_schedule_a.csv'
    return _pull_brand_pos_buydowns_overrides(
        pricing_client_name, path, brand_ndc_config_df, brand_channel_distribution_config_df,
        ndc_costs_df, default_brand_formula, default_schedule_a, formula_template, lookups_ndc_quantity_popularity_df
    )


def _pull_brand_pos_buydowns_schedule_b_overrides(
    pricing_client_name, brand_ndc_config_df, brand_channel_distribution_config_df,
    ndc_costs_df, default_brand_formula, formula_template, lookups_ndc_quantity_popularity_df
):
    default_spread = {
        'spread_min': '30',
        'spread_max': '90',
        'spread_step': '6'
    }

    df = brand_ndc_config_df
    df = df[df['payout_type'] == 'buydown_offset']
    df = df.drop_duplicates(subset=['ndc'], keep='last').reset_index(drop=True)
    df = df[['ndc']]
    default_schedule_b = df

    for key in default_spread:
        default_schedule_b[key] = default_spread[key]

    path = ('sources/program_overrides/pricing_clients/buzzrx_tpdt/contracts/hippo_cvs_tpdt/v1/programs/regular'
            '/brand_pos_buydowns_schedule_b.csv')
    return _pull_brand_pos_buydowns_overrides(
        pricing_client_name, path, brand_ndc_config_df, brand_channel_distribution_config_df,
        ndc_costs_df, default_brand_formula, default_schedule_b, formula_template, lookups_ndc_quantity_popularity_df
    )


def _pull_brand_pos_buydowns_overrides(
        pricing_client_name, overrides_file_path, brand_ndc_config_df, brand_channel_distribution_config_df, ndc_costs_df,
        default_brand_formula, default_schedule, formula_template, lookups_ndc_quantity_popularity_df
):
    if os.path.exists(overrides_file_path):
        df_overrides = pd.read_csv(overrides_file_path, dtype=object)
        df = pd.concat([default_schedule, df_overrides]).drop_duplicates(subset=['ndc', 'quantity'], keep='last').reset_index(drop=True)
    else:
        df = default_schedule

    df = df.drop(columns='comment')

    if not df.empty:
        df = process_pos_formulas(
            default_brand_formula, formula_template, brand_ndc_config_df, brand_channel_distribution_config_df, ndc_costs_df,
            df, lookups_ndc_quantity_popularity_df, pricing_client_name, chain_name='cvs'
        )
        if df is None:
            logging.warning(f'No overrides found for pricing client {pricing_client_name}')
            return pd.DataFrame(columns=['ndc'])
        brand_channel_distribution_config_df = brand_channel_distribution_config_df[
            brand_channel_distribution_config_df.ndc.isin(df['ndc'].values.tolist())
        ]
        df['brands'] = df.apply(
            lambda row: pos_formulas.apply_pos_restrictions(
                row['ndc'], default_brand_formula, row['brands'], brand_ndc_config_df,
                brand_channel_distribution_config_df, pricing_client_name
            ),
            axis=1
        )
    else:
        return pd.DataFrame(columns=['ndc'])

    df['generics'] = _pull_default_ingr_cost_rules(pricing_client_name)['generics'][0]
    df['chain_name'] = 'cvs'
    df['pricing_client_name'] = pricing_client_name

    return df

def _pull_default_ingr_cost_brand_rebates_rules(pricing_client_name):
    return pd.DataFrame({
        'generics': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, MAC + $17 disp fee, AWP - 18% + $17 disp fee if (MAC == nil)
            } else {
                Lower of U&C, MAC + $25 disp fee, AWP - 18% + $25 disp fee if (MAC == nil)
            }
        ''',
        'brands': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, WAC + 1.325% + ${probability weights [0.9, 0.05, 0.05], values: [{Random min: -12 max: -9 step: 0.5}, {Random min: -15.5 max: -12.5 step: 0.5}, {Random min: -8.5 max: -5.5 step: 0.5}]} fixed_ic + $17.00 disp fee, AWP - 18% + $25 disp fee if (WAC == nil)
            } else {
                Lower of U&C, WAC + 1.325% + ${probability weights [0.9, 0.05, 0.05], values: [{Random min: -19 max: -16 step: 0.5}, {Random min: -24.5 max: -19.5 step: 0.5}, {Random min: -15.5 max: -9.5 step: 0.5}]} fixed_ic + $25.00 disp fee, AWP - 18% + $25 disp fee if (WAC == nil)
            }
        ''',
        'chain_name': 'cvs',
        'pricing_client_name': pricing_client_name,
    }, index=range(1))

def _pull_brand_rebates_overrides(pricing_client_name, brand_ndc_config_df):
    df = _pull_default_ingr_cost_brand_rebates_rules(pricing_client_name)
    df = df.merge(brand_ndc_config_df, how='cross')

    df['chain_name'] = 'cvs'
    df['pricing_client_name'] = pricing_client_name

    return df
