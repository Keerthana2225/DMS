import database as db

# Drop all existing tables
print("Dropping all tables...")
db.Base.metadata.drop_all(bind=db.engine)

# Recreate them
print("Recreating tables with correct String bounds...")
db.Base.metadata.create_all(bind=db.engine)
print("Done.")
