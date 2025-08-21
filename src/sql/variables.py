
from datetime import datetime, timedelta
from hippo import logger

log = logger.getLogger('variables.py: processing first and last days of the period')

def last_day_of_previous_month():
    log.info("adding last day of previous month to sql")
    last_day_of_previous_month = datetime.utcnow().replace(day=1) - timedelta(days=1)
    last_day_of_previous_month = last_day_of_previous_month.strftime("%Y%m%d")
    return last_day_of_previous_month

def first_day_of_previous_month():
    log.info("adding first day of previous month to sql")
    last_day_of_previous_month = datetime.utcnow().replace(day=1) - timedelta(days=1)
    first_day_of_previous_month = last_day_of_previous_month.replace(day=1)
    first_day_of_previous_month = first_day_of_previous_month.strftime("%Y%m%d")
    return first_day_of_previous_month

def partner_name(partner_name):
    log.info("adding partner name to sql")
    return f'{partner_name} buzzrx'
