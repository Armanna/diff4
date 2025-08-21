# ETL Partner BuzzRX

BuzzRx ETL for pricing experiments/analytics/custom formulas etc.

## Data Sources
```mermaid
flowchart TD
a(etl-partner-buzzrx_formula-overrides)
```

## Running on localhost

Before running this ETL it's supposed that python is in your environment.
Currently, python 3.9 environment is used by default. 
Given all is set, there's a need to run `pip install -r src/requirements.txt`

### ETL flow

In order to execute on localhost it's recommended to take contents of [.local.sh_template] and copy it to [.local.sh]. Then the following steps are needed to be taken to work on _dev_ environment:
1. Set AWS environment `$(hsdk se d)`;
2. cd `src` to jump into execution folder;
3. `source local.sh` to prepare python for execution;
4. `./app.py --task='hippo_buzzrx_overrides'` in order to run specific task and wait for its result.

## Updating brand files

Currently both pricing configs and rejections from last month are stored in s3 prefix `data/brand_pricing` with following files:
- oui_brands_config (pricing)
- rejections_last (rejection list that not eligible for rebate)

Those needs to be updated each quarter for rejections and each year for pricing for every account (dev/stage/prod). E.g. 
```
aws s3 cp ~/Downloads/Hippo\ 2024Q3\ Claim\ Detail\ -\ Rejections\ 01142025.csv s3://etl-partner-buzzrx-${HSDK_ENV_ID}/data/brand_pricing/
aws s3 cp ~/Downloads/Hippo\ 2024Q3\ Claim\ Detail\ -\ Rejections\ 01142025.csv s3://etl-partner-buzzrx-${HSDK_ENV_ID}/data/brand_pricing/rejections_last.csv
```
Similar yearly changes should be done for `oui_brands_config`
