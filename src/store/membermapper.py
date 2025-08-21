import pandas as pd
from hippo.sources.dynamodb import DynamoDb


def get_members(data):
    dynamodb = DynamoDb()
    member_ids = dynamodb.pull(
        table_name='kinesis-member-mapper',
        key_name='correlation_id',
        key_values=data['correlation_id']
    )
    data = pd.merge(
        data, member_ids,
        left_on=['correlation_id'],
        right_on=['correlation_id'],
        how='left',
        suffixes=('_hashed', '')
    )
    return data
