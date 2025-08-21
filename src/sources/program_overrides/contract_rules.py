import importlib
import pkgutil


def dynamic_import(module_path, attribute_name):
    module = importlib.import_module(module_path)
    return getattr(module, attribute_name)


def list_packages(package_name):
    package = importlib.import_module(package_name)
    return [name for _, name, is_pkg in pkgutil.iter_modules(package.__path__)]


def pull_contract_data(pricing_client_name, **kwargs):
    data = {
    }
    contracts_package = f'sources.program_overrides.pricing_clients.{pricing_client_name}.contracts'
    for contract_name in list_packages(contracts_package):
        data[contract_name] = {}
        contract_package = f'sources.program_overrides.pricing_clients.{pricing_client_name}.contracts.{contract_name}.v1.programs'
        for program_name in list_packages(contract_package):
            try:
                ingr_cost_rules = dynamic_import(
                    f"{contract_package}.{program_name}.ingr_cost_rules",
                    "pull_ingr_cost_rules"
                )
            except ModuleNotFoundError:
                ingr_cost_rules = None
            try:
                admin_fee_rules = dynamic_import(
                    f"{contract_package}.{program_name}.admin_fee_rules",
                    "pull_admin_fee_rules"
                )
            except ModuleNotFoundError:
                admin_fee_rules = None

            data[contract_name][program_name] = {
                'ingr_cost_rules': ingr_cost_rules(pricing_client_name, **kwargs) if ingr_cost_rules else None,
                'admin_fee_rules': admin_fee_rules(pricing_client_name, **kwargs) if admin_fee_rules else None
            }

    return data


def pull_partner_margins():
    data = {}
    base_package = 'sources.program_overrides.pricing_clients'
    for pricing_client_name in list_packages(base_package):
        data[pricing_client_name] = {}
        pricing_client_overrides_package = f'{base_package}.{pricing_client_name}'
        try:
            admin_fee_rules = dynamic_import(
                f"{pricing_client_overrides_package}.admin_fee_rules",
                "pull_admin_fee_rules"
            )
        except ModuleNotFoundError:
            admin_fee_rules = None

        data[pricing_client_name] = {
            'admin_fee_rules': admin_fee_rules(pricing_client_name) if admin_fee_rules else None
        }

    return data
