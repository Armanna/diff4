import pandas as pd

def pull_ingr_cost_rules(pricing_client_name, **kwargs):
    default_formulas_df = _pull_default_ingr_cost_rules(pricing_client_name)
    
    final_df = default_formulas_df

    return final_df


def _pull_default_ingr_cost_rules(pricing_client_name):
    return pd.DataFrame({
        'brands': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, WAC + 1.325% + $16.50 disp fee (COMPENSATE $3), AWP - 18% + $16.50 disp fee if (WAC == nil)
            } else {
                Lower of U&C, WAC + 1.325% + $24.50 disp fee (COMPENSATE $3), AWP - 18% + $16.50 disp fee if (WAC == nil)
            }
        ''',
        'generics': '''
            if DAYS_SUPPLY < 84 {
                Lower of U&C, MAC + $16.50 disp fee (COMPENSATE $3), AWP - 18% + $16.50 disp fee if (MAC == nil)
            } else {
                Lower of U&C, MAC + $24.50 disp fee (COMPENSATE $3), AWP - 18% + $16.50 disp fee if (MAC == nil)
            }
        ''', 
        'ndc': None,
        'chain_name': 'cvs',
        'pricing_client_name': pricing_client_name,
    }, index=range(1))

