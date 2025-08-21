import pandas as pd
from hippo.sources.dynamodb import DynamoDb


def get_members(data):
    dynamodb = DynamoDb()
    member_ids = dynamodb.pull(
        table_name='pii',
        key_name='hash',
        key_valuse=data['hashed_member_id']
    )
    data = pd.merge(
        data, member_ids,
        left_on=['hashed_member_id'],
        right_on=['hash'],
        how='left',
        suffixes=('_redshift', '_membersapi')
    )
    return data
