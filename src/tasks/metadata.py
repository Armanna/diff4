
import pandas as pd

from hippo.exporters import Registry
from hippo.exporters import fs as fs_exporter
from hippo.exporters import s3 as s3_exporter
from hippo.sources.metadata import Metadata
from hippo import logger

log = logger.getLogger("metadata")

HISTORIC_CONSTANTS_DICT = {
    'datasets': [
        {'name': 'OUI Brands Config', 'versions': [
            {'source_key': 'data/brand_pricing/oui_brands_config.csv',
             'valid_from': '2025.04.01',
             'valid_to': None
             },
        ]},
        {'name': 'Rejections', 'versions': [
            {'source_key': 'data/brand_pricing/Hippo 2024Q4 Claim Detail - Rejections 05132025.xlsx',
             'valid_from': '2025.02.01',
             'valid_to': '2025.06.29'
             },
            {'source_key': 'data/brand_pricing/2025.06.30/Hippo 2025Q1 Claim Detail - Rejections 06242025.xlsx',
             'valid_from': '2025.06.30',
             'valid_to': None
             },
        ]},
        {'name': 'Schedule B', 'versions': [
            {'source_key': 'data/brand_pricing/BuzzRx Schedule B drugs 20250801.xlsx',
             'valid_from': '2025.08.01',
             'valid_to': None
             },
        ]},
    ]
}

def run(s3_bucket, s3_exporter_enabled, execution_date, brand_routing_config_prefix, **kwargs):
    # Flatten the nested dictionary structure
    metadata_df = pd.json_normalize(
        HISTORIC_CONSTANTS_DICT['datasets'],
        record_path='versions',
        meta=['name'],
        meta_prefix='dataset_'
    )

    export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter('/tmp')) \
        .add_exporter('s3', s3_exporter.S3Exporter(
        s3_bucket, 'data/buzzrx', enabled=s3_exporter_enabled,
    ))
    export.emit('metadata', metadata_df)

    rejections_df = process_rejections(s3_bucket, metadata_df, execution_date)

    export = Registry() \
        .add_exporter('fs', fs_exporter.FSExporter('/tmp')) \
        .add_exporter('s3', s3_exporter.S3Exporter(
        s3_bucket, brand_routing_config_prefix, enabled=s3_exporter_enabled,
    ))
    export.emit('rejections', rejections_df)

def process_rejections(s3_bucket, metadata_df, current_date):
    known_reasons = {
        "340B", "Biosimilar", "Covid", "Duplicate", "Generic",
        "LTC", "NetZero", "OTC", "Stale Date", "nonFDA", "Indian Health",
        "DietarySupp", "Device"
    }

    rejections_src = Metadata(metadata_df[metadata_df['dataset_name'] == 'Rejections'], current_date)

    file_path = f's3://{s3_bucket}/{rejections_src.get_current_s3_key()}'
    log.info(f'Reading Rejections from {file_path}')
    rejections_df = pd.read_excel(file_path, dtype={'Reject_Reason': str, 'NDC': str})

    def standardize_column_name(col):
        # we need to make sure column names for each file formatted the same way. E.g. in one file it's "Reject_Reason" but in another "Reject Reason"
        if col.lower() == 'ndc':
            return 'NDC'
        else:
            import re
            words = re.split(r'[\s_]+', col.strip())
            words = [w.capitalize() for w in words if w]
            return '_'.join(words)

    rejections_df.columns = [standardize_column_name(col) for col in rejections_df.columns]
    rejections_df = rejections_df[['NDC', 'Reject_Reason']].drop_duplicates().reset_index(drop=True)

    raw_rejections = rejections_df['Reject_Reason'].unique()
    current_reasons = set([rejection for raw_rejection in raw_rejections for rejection in raw_rejection.replace('Ineligible-', '').split(',')])

    assert known_reasons.issuperset(current_reasons), f'Unknown Reject_Reason {current_reasons.difference(known_reasons)}'

    return rejections_df
