import sqlite3
import pandas as pd
conn = sqlite3.connect('e:/DMS/backend/dms_enterprise.db')
df = pd.read_sql_query('SELECT * FROM rules', conn)
print(df[df['mapped_value'] == 'LVBU - ABS'])
print(df[df['mapped_value'] == 'Time Based Maintenance'])
