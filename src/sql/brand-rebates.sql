  select
  c.bin_number||c.group_id as HierarchyLevel1,
  CASE
      WHEN c.valid_from < '{0}' THEN 'R' -- reversals
      WHEN c.valid_to::date > '{1}' THEN 'P' -- fills
    ELSE ''
  END AS ClaimType,
  CASE
    WHEN ClaimType = 'P' THEN c.correlation_id
    WHEN ClaimType = 'R' THEN r.correlation_id
    ELSE ''
  END as correlation_id,
  CASE
    WHEN ClaimType = 'P' THEN NULL
    WHEN ClaimType = 'R' THEN r.fill_correlation_id
    ELSE ''
  END as fill_correlation_id,
  p.cardholder_id,
  c.total_paid_response,
  c.prescription_reference_number,
  b.claim_date_of_service,
  CASE
    WHEN c.basis_of_reimbursement_determination_resp = '04' THEN 'U&C'
    WHEN c.basis_of_reimbursement_determination_resp = '03' THEN 'AWP'
    WHEN c.basis_of_reimbursement_determination_resp = '07' THEN 'MAC'
    WHEN c.basis_of_reimbursement_determination_resp = '20' THEN 'NADAC'
    WHEN c.basis_of_reimbursement_determination_resp = '13' THEN 'WAC'
    ELSE ''
  END AS PricingSource,
  CASE
    WHEN c.basis_of_reimbursement_determination_resp = '07' THEN 'Y'
    WHEN ClaimType = 'R' THEN ''
    ELSE 'N'
  END AS MACIdentifier,
  ROUND(NULLIF(nch.awp, '')::decimal(18, 4) * c.quantity_dispensed::decimal(12, 4), 0)::BIGINT as TotalAWP,
  COALESCE(c.amount_attributed_to_sales_tax_response, 0) as ClientSalesTax,
  0 as PlanCopay,
  c.patient_pay_resp as TotalPatientPayAmount,
  c.ingredient_cost_paid_resp,
  c.dispensing_fee_paid_resp,
  c.product_id,
  c.product_id_type,
  n.drug_name,
  ndcsh.name_type_code,
  b.days_supply,
  b.quantity_dispensed,
  isnull(c.fill_number,0) as fill_number,
  b.npi::bigint,
  c.state,
  c.prescriber_id,
  c.prescriber_id_type,
  CASE
    WHEN ClaimType = 'P' THEN c.authorization_number
    WHEN ClaimType = 'R' THEN r.authorization_number
    ELSE ''
  END as authorization_number,
  -- When it's a reversal, we need to get the original fill auth number that is being reversed
  CASE
    WHEN ClaimType = 'R' THEN c.authorization_number
    ELSE NULL
  END as fill_auth_number,
  CASE
    WHEN ClaimType = 'P' THEN to_char(c.valid_from::date,'YYYYMMDD')
    ELSE to_char(r.valid_from::date,'YYYYMMDD')
  END as valid_from,
  CASE
    WHEN ClaimType = 'P' THEN c.valid_to
    ELSE r.valid_to
  END as valid_to,
  c.group_id,
  mv1v.unit as UnitofMeasure
FROM brand_claims_router.brands_claim_eligibility b
left join reporting.claims c on b.correlation_id = c.correlation_id
left join reporting.claims r on c.correlation_id = r.fill_correlation_id
join reporting.cardholders p on c.n_cardholder_id = p.cardholder_id
join historical_data_bin_019876.ndcs_v2_history ndcsh ON ndcsh.id = c.product_id AND c.claim_date_of_service::timestamp + interval '12 hours' >= ndcsh.valid_from::timestamp AND c.claim_date_of_service::timestamp + interval '12 hours' < ndcsh.valid_to::timestamp
left join historical_data_bin_019876.ndc_costs_v2_history nch ON nch.ndc = ndcsh.id AND c.claim_date_of_service::timestamp + interval '12 hours' >= nch.valid_from::timestamp AND c.claim_date_of_service::timestamp + interval '12 hours' < nch.valid_to::timestamp
left join mf.mf2name n on n.drug_descriptor_id::BIGINT = ndcsh.variant_id
left join medications_v1.medication_mappings mv1mm on mv1mm.ndc = c.product_id
left join medications_v1.variants mv1v on mv1mm.variant_id = mv1v.id
where
  b.brand_claim_eligibility = 'True'
  and c.fill_status = 'filled'
  and b.brand_aggregator_name = 'buzzrx'
  and b.brand_channel_name = '{2}'
    and (
      (c.valid_to::date > '{1}'::date and c.valid_from::date >= '{0}'::date and c.valid_from::date <= '{1}'::date)                                  -- fills
      OR                                                                                                                                            -- and
      (c.valid_from < '{0}'::date and c.valid_from >= '2024-01-01'::date and c.valid_to::date >= '{0}'::date and c.valid_to::date <= '{1}'::date)   -- reversals
    )
