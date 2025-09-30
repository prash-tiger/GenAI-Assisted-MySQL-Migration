import os, json
import glob
import mysql.connector
from groq import Groq

class Migration:
    mysql_conn =  None

mig = Migration()
mig.mysql_conn = mysql.connector.connect(

        host='localhost',
        user='root',
        password='Root@123',
        port = '3306',
        connection_timeout=60
    )
    
print(mig.mysql_conn.is_connected())

try:
    # Establish MySQL connection
    mysql_conn = mysql.connector.connect(
        host='localhost',
        user='root',
        password='Root@123'
    )
    
    if mysql_conn.is_connected():
        print("Successfully connected to MySQL")
        
        # Create cursor
        cur = mysql_conn.cursor()
        
        # Show all databases
        cur.execute("SHOW DATABASES")
        print("\nAvailable databases:")
        for db in cur:
            print(db[0])
        
except mysql.connector.Error as err:
    print(f"Error: {err}")

finally:
    # Close connections
    if 'cur' in locals():
        cur.close()
    if 'mysql_conn' in locals() and mysql_conn.is_connected():
        mysql_conn.close()
        print("\nMySQL connection closed")