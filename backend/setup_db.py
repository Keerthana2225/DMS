import pyodbc

# Driver can vary, trying the standard ones
DRIVERS = [
    '{ODBC Driver 17 for SQL Server}',
    '{ODBC Driver 18 for SQL Server}',
    '{SQL Server Native Client 11.0}',
    '{SQL Server}'
]

server = r'localhost\SQLEXPRESS01'
database = 'master'

# Connect to the master database to create our new database
conn = None
connected_driver = None
for d in DRIVERS:
    conn_str = f"DRIVER={d};SERVER={server};DATABASE={database};Trusted_Connection=yes;"
    try:
        conn = pyodbc.connect(conn_str, autocommit=True)
        connected_driver = d
        print(f"Connected successfully using driver: {d}")
        break
    except pyodbc.Error as e:
        continue

if conn is None:
    print("Failed to connect with any available driver.")
    exit(1)

cursor = conn.cursor()

# Check if DMS database exists
cursor.execute("SELECT name FROM sys.databases WHERE name = 'DMS'")
row = cursor.fetchone()

if row:
    print("Database 'DMS' already exists.")
else:
    print("Creating database 'DMS'...")
    cursor.execute("CREATE DATABASE DMS")
    print("Database created successfully.")

conn.close()
