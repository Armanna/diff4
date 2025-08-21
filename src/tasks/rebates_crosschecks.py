import io
from hippo.sources.redshift import RedshiftDownloader
from hippo import logger
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

log = logger.getLogger('Running checks to ensure no claims from GoodRx POS feed included into BuzzRx feed')

def run(s3_bucket, rebates_prefix, slack_channel, slack_bot_token, s3_exporter_enabled, **kwargs):
    check1(slack_channel, slack_bot_token)
    check2(s3_bucket, rebates_prefix, slack_channel, slack_bot_token, s3_exporter_enabled)

def check1(slack_channel, slack_bot_token):
    sql_text = """
        WITH all_goodrx AS (
            SELECT pgd.claim_id, pgd.claim_reference_id, pgd.authorization_number 
            FROM partner_goodrx.dcaw_brand_claims_feed pgd
            UNION ALL 
            SELECT pgr.claim_id, pgr.claim_reference_id, pgr.authorization_number 
            FROM partner_goodrx.rb_brand_claims_feed pgr
        ),
        oui_feed AS (
            SELECT bz.correlation_id, bz.fill_correlation_id, bz.transaction_id
            FROM partner_buzzrx_test.buzzrx_brand_rebates bz
        ),
        matching_records_1 AS (
            SELECT 
                bz.*
            FROM oui_feed bz
            JOIN all_goodrx gr 
            ON gr.claim_id = bz.correlation_id
            OR (gr.claim_reference_id = bz.fill_correlation_id 
                AND bz.fill_correlation_id != '' 
                AND gr.claim_reference_id != '')
        ),
        matching_records_2 AS (
            SELECT 
                bz.*
            FROM oui_feed bz
            JOIN all_goodrx gr 
            ON gr.authorization_number = bz.transaction_id
        ),
        combined_matching_records AS (
            SELECT * FROM matching_records_1
            UNION ALL
            SELECT * FROM matching_records_2
        )

        SELECT COUNT(*) AS record_count FROM combined_matching_records
    """
    log.info(f"Running check #1")
    log.info(f"Executing SQL: \n{sql_text}")

    redshift_src = RedshiftDownloader()
    
    try:
        check_df = redshift_src.pull(sql_text=sql_text)

        if not check_df.empty and check_df['record_count'].iloc[0] > 0:
            slack_message = f"""
            @echo There are {check_df['record_count'].iloc[0]} brand claims that require attention. Intersections found in GoodRx and BuzzRx feeds. Run the query and investigate: \n{sql_text}
            """
            send_message_with_dataframe_to_slack(slack_channel, slack_bot_token, slack_message, dataframe=check_df)
            raise Exception(
                "Data validation failed! Some correlation IDs or authorization numbers are present in both GoodRx and BuzzRx feeds. "
                "Please review the SQL query printed above and investigate the issue manually."
            )
        else:
            log.info(f"\nFinishing check #1: All good. No intersections found between GoodRx and BuzzRx feeds.\n")
    except Exception as e:
        log.error(f"Error occurred while executing the query: {e}")
        raise

def check2(bucket, rebates_prefix, slack_channel, slack_bot_token, s3_exporter_enabled):
    sql_text = """
        WITH all_goodrx AS (
            SELECT dbcf.claim_id as correlation_id, c.npi, c.prescription_reference_number, c.claim_date_of_service, c.valid_from
            FROM partner_goodrx.dcaw_brand_claims_feed dbcf
            JOIN reporting.claims c 
            ON dbcf.claim_id = c.correlation_id
            UNION ALL 
            SELECT rbcf.claim_id as correlation_id, c.npi, c.prescription_reference_number, c.claim_date_of_service, c.valid_from
            FROM partner_goodrx.rb_brand_claims_feed rbcf
            JOIN reporting.claims c
            ON rbcf.claim_id = c.correlation_id
            UNION ALL
            SELECT dbcf.claim_reference_id as correlation_id, c.npi, c.prescription_reference_number, c.claim_date_of_service, c.valid_from
            FROM partner_goodrx.dcaw_brand_claims_feed dbcf
            JOIN reporting.claims c 
            ON dbcf.claim_id = c.correlation_id
            UNION ALL 
            SELECT rbcf.claim_reference_id as correlation_id, c.npi, c.prescription_reference_number, c.claim_date_of_service, c.valid_from 
            FROM partner_goodrx.rb_brand_claims_feed rbcf
            JOIN reporting.claims c
            ON rbcf.claim_id = c.correlation_id
        ),
        oui_feed AS (
            SELECT bz.correlation_id, c.npi, c.prescription_reference_number, c.claim_date_of_service, c.valid_from
            FROM partner_buzzrx_test.buzzrx_brand_rebates bz
            JOIN reporting.claims c
            ON bz.correlation_id = c.correlation_id
        ),
        matching_records_1 AS (
            SELECT 
                bz.*,
                'match_1'::text as match_type
            FROM oui_feed bz
            JOIN all_goodrx gr ON LEFT(gr.correlation_id, 36) = LEFT(bz.correlation_id, 36)
            WHERE bz.valid_from::timestamp >= gr.valid_from::timestamp
        ),
        matching_records_2 AS (
            SELECT 
                bz.*,
                'match_2'::text as match_type
            FROM oui_feed bz
            JOIN all_goodrx gr
                ON gr.npi = bz.npi
                AND gr.prescription_reference_number = bz.prescription_reference_number
                AND gr.claim_date_of_service::date = bz.claim_date_of_service::date
            WHERE bz.valid_from::timestamp >= gr.valid_from::timestamp
        ),
        combined_matching_records AS (
            SELECT * FROM matching_records_1
            UNION ALL
            SELECT * FROM matching_records_2
        )

        SELECT 'goodrx_dcaw' as source, claim_id as correlation_id, claim_reference_id as fill_correlation_id, client_admin_fee as margin FROM partner_goodrx.dcaw_brand_claims_feed where LEFT(claim_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records) or LEFT(claim_reference_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records)
        UNION ALL
        SELECT 'goodrx_rb' as source, claim_id as correlation_id, claim_reference_id as fill_correlation_id, client_admin_fee as margin FROM partner_goodrx.rb_brand_claims_feed where LEFT(claim_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records) or LEFT(claim_reference_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records)
        UNION ALL
        select 'buzzrx' as source, correlation_id, fill_correlation_id, total_paid_response as margin from partner_buzzrx_test.buzzrx_brand_rebates where LEFT(correlation_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records) or LEFT(fill_correlation_id, 36) in (select LEFT(correlation_id, 36) from combined_matching_records)
        ORDER BY correlation_id
    """
    
    log.info(f"Executing SQL: \n{sql_text}")

    redshift_src = RedshiftDownloader()
    
    try:
        check_df = redshift_src.pull(sql_text=sql_text)

        if not check_df.empty:
            slack_message = f"""
                @echo There are {check_df.shape[0]} brand claims that require attention. These claims could be included in both the GoodRx and BuzzRx feeds, either based on the leading 36 characters of their correlation_id or the combination of NPI, prescription_reference_number, and claim_date_of_service.\nPlease investigate this issue before sending the rebates file to BuzzRx. Once resolved, manually trigger the DAG to send the file to the BuzzRx S3 bucket.
                """
            send_message_with_dataframe_to_slack(slack_channel, slack_bot_token, slack_message, dataframe=check_df)
        else:
            log.info(f"\nFinishing check #2: All good. No intersections found between GoodRx and BuzzRx feeds.\n")
    except Exception as e:
        log.error(f"Error occurred while executing the query: {e}")
        raise

def send_message_with_dataframe_to_slack(slack_channel, slack_bot_token, text_msg, dataframe=None, filename="data.csv"):
    client = WebClient(token=slack_bot_token)
    
    try:
        result = client.chat_postMessage(
            channel=slack_channel,
            text=text_msg
        )
        log.info("Message sent successfully.")
        log.info(result)
        
        if dataframe is not None:
            csv_buffer = io.BytesIO()
            dataframe.to_csv(csv_buffer, index=False)
            csv_buffer.seek(0)
            
            upload_result = client.files_upload(
                channels=slack_channel,
                file=csv_buffer,
                filename=filename,
                title="Attached CSV File"
            )
            log.info("DataFrame uploaded successfully as a CSV.")
            log.info(upload_result)

    except SlackApiError as e:
        log.error(f"Error interacting with Slack: {e.response['error']}")
    except Exception as e:
        log.error(f"An unexpected error occurred: {e}")
