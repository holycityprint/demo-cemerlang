import sqlite3
import os

# Define the path to your database file
# Adjust 'instance/company.db' if your database is located elsewhere
DB_PATH = os.path.join("instance", "company.db") 

def add_column():
    if not os.path.exists(DB_PATH):
        print(f"Error: Database not found at {DB_PATH}")
        return

    try:
        print(f"Connecting to database at: {DB_PATH}")
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # SQL command to add the missing column
        print("Adding column 'is_posted' to table 'production_steps'...")
        cursor.execute("ALTER TABLE production_steps ADD COLUMN is_posted BOOLEAN DEFAULT 0")
        
        conn.commit()
        print("✅ SUCCESS! Column 'is_posted' has been added.")
        
    except sqlite3.OperationalError as e:
        if "duplicate column" in str(e):
            print("⚠️ INFO: Column 'is_posted' already exists. No changes needed.")
        else:
            print(f"❌ SQL Error: {e}")
            
    except Exception as e:
        print(f"❌ General Error: {e}")
        
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    add_column()