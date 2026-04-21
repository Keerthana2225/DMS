import sqlite3
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import database as db

def migrate():
    print("Connecting to old SQLite database (dms_rules.db)...")
    try:
        sqlite_conn = sqlite3.connect("dms_rules.db")
        
        # Read data from SQLite
        print("Reading rules and ignored tokens...")
        rules_df = pd.read_sql("SELECT * FROM mapping_rules", sqlite_conn)
        tokens_df = pd.read_sql("SELECT * FROM ignored_tokens", sqlite_conn)
        sqlite_conn.close()
    except Exception as e:
        print(f"Error reading SQLite: {e}")
        return

    print(f"Found {len(rules_df)} rules and {len(tokens_df)} ignored tokens.")

    # Connect to new SQL Server database
    print("Connecting to SQL Server Express...")
    engine = db.engine
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        # Clear existing data in SQL Server to prevent duplicates
        print("Clearing existing data bounds in SQL Server...")
        session.query(db.Rule).delete()
        session.query(db.IgnoredToken).delete()
        session.commit()

        # Insert rules
        print("Migrating rules...")
        if not rules_df.empty:
            rules_records = rules_df.to_dict(orient="records")
            for r in rules_records:
                # exclude id to let SQL Server handle auto-increment safely, or map explicitly
                new_rule = db.Rule(
                    category=r.get("category"),
                    keyword=r.get("keyword"),
                    mapped_value=r.get("mapped_value"),
                    match_mode=r.get("match_mode", "auto"),
                    priority=r.get("priority", 0),
                    unit_scope=r.get("unit_scope", "ALL")
                )
                session.add(new_rule)
            
        # Insert ignored tokens
        print("Migrating ignored tokens...")
        if not tokens_df.empty:
            tokens_records = tokens_df.to_dict(orient="records")
            for t in tokens_records:
                new_token = db.IgnoredToken(
                    token=t.get("token")
                )
                session.add(new_token)

        session.commit()
        print("Migration successful!")

    except Exception as e:
        session.rollback()
        print(f"Error during migration to SQL Server: {e}")
    finally:
        session.close()

if __name__ == "__main__":
    migrate()
