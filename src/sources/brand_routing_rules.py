import pandas as pd
from hippo import logger

log = logger.getLogger('brand_routing_rules')

def pull_brand_routing_rules(ndcs, clients_df, pharmacies_df):
    brand_routing_rules_df = pd.DataFrame({
        'brand_aggregator_name': 'buzzrx',
        'brand_channel_name': 'OUI buzzrx',
    }, index=range(1))

    pricing_client_names = sorted(list(clients_df['client_name'].unique()))
    allowed_chains = sorted(list(pharmacies_df['chain_name'].unique()))

    log.info(pricing_client_names)
    log.info(allowed_chains)

    brand_channel_distribution_pricing_client_name_config_df   = brand_routing_rules_df.merge(pd.DataFrame({'pricing_client_name': pricing_client_names}), how='cross')
    brand_routing_config_df                                 = brand_routing_rules_df.merge(pd.DataFrame({'pricing_client_name': pricing_client_names}), how='cross')

    brand_channel_distribution_ndc_config_df    = brand_routing_rules_df.merge(pd.DataFrame({'ndc': ndcs}), how='cross')
    brand_routing_config_df                     = brand_routing_config_df.merge(pd.DataFrame({'ndc': ndcs}), how='cross')

    brand_channel_distribution_chain_name_config_df = brand_routing_rules_df.merge(pd.DataFrame({'chain_name': allowed_chains}), how='cross')
    brand_routing_config_df                         = brand_routing_config_df.merge(pd.DataFrame({'chain_name': allowed_chains}), how='cross')

    return brand_channel_distribution_pricing_client_name_config_df, brand_channel_distribution_ndc_config_df, brand_channel_distribution_chain_name_config_df, brand_routing_config_df
