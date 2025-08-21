from hippo import logger

log = logger.getLogger('sqlfileparser.py: updating SQL with appropriate dates for currently processed period')

"""
    Can open files with SQL in them and substitute in variables
    For example if you want an SQL query which can run for any date
    Add {0} where you want the date then pass in the date variable
    to this class to perform the substitution
"""
class SQLFileParser:

    """
        Opens the file and reads the contents
    """
    def __init__(self, file_name):

        with open(file_name, 'r') as myfile:
            self.sql = myfile.read()

    """
        Takes in an sql string
        Expects variables in the string of the format {0}, {1} etc
        loops through the variable argument list and replaces variables with passed in data
        This allows for running a query with different date parameters etc
    """
    def generate_sql(self, *args):

        for i in range(len(args)):
            self.sql = self.sql.replace('{' + str(i) + '}', args[i])

        return (self.sql)
