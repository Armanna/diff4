import pandas as pd


def pull_admin_fee_rules(pricing_client_name, **kwargs):
    return pd.DataFrame({
        'generics': '''
            Margin min: 50
        ''',
        'brands': '''
            Margin min: 50
        ''',
        'ndc': None,
        'chain_name': 'cvs',
        'pricing_client_name': pricing_client_name,
    }, index=range(1))
